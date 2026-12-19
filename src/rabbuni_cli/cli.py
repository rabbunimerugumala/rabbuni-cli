"""CLI entry point, prompt_toolkit REPL, slash commands, and subcommands."""

from __future__ import annotations

import argparse
import os
import platform
import subprocess
import sys
from pathlib import Path
from typing import Iterable, List, Optional

from prompt_toolkit import PromptSession
from prompt_toolkit.completion import Completer, Completion
from prompt_toolkit.document import Document
from prompt_toolkit.formatted_text import HTML
from prompt_toolkit.history import FileHistory
from prompt_toolkit.key_binding import KeyBindings
from prompt_toolkit.styles import Style as PTStyle

from . import __app_name__, __owner__, __version__
from .agent import RabbuniAgent, estimate_tokens
from .config import (
    THEMES,
    Config,
    get_config_path,
    get_history_path,
    get_memory_path,
)
from .memory import (
    append_memory,
    clear_memory,
    list_sessions,
    load_memory,
    load_session,
    save_session,
)
from .ollama_client import OllamaClient, OllamaError, find_ollama_binary
from .ui import TerminalUI, copy_to_clipboard

SLASH_COMMANDS = {
    "/help": "Show commands & shortcuts table",
    "/models": "List installed Ollama models",
    "/model": "Switch active model: /model <name>",
    "/start": "Start local Ollama server",
    "/tools": "Show available agent tools",
    "/mode": "Switch approval mode: /mode <ask|auto>",
    "/theme": "Switch theme: ocean | emerald | amber | rose",
    "/memory": "Manage MEMORY.md: /memory [add <text>|clear]",
    "/save": "Save current session: /save [name]",
    "/load": "Load saved session: /load <name>",
    "/sessions": "List saved sessions",
    "/export": "Export chat to Markdown: /export [file.md]",
    "/undo": "Undo the last user/assistant turn",
    "/retry": "Re-run the last prompt",
    "/diff": "Show git status and diff summary",
    "/setup": "Run interactive first-time setup wizard",
    "/status": "Show session & system status table",
    "/copy": "Copy last assistant response",
    "/clear": "Clear conversation context",
    "/exit": "Exit Rabbuni CLI",
}


class RabbuniCompleter(Completer):
    """Autocomplete for /slash commands and @file mentions."""

    def get_completions(self, document: Document, complete_event) -> Iterable[Completion]:
        text = document.text_before_cursor

        # Complete slash commands at start of line
        if text.startswith("/") and " " not in text:
            needle = text.lower()
            for cmd, desc in SLASH_COMMANDS.items():
                if cmd.startswith(needle):
                    yield Completion(cmd, start_position=-len(text), display_meta=desc)
            return

        # Complete @file paths anywhere in the prompt
        word = document.get_word_before_cursor(WORD=True)
        if word.startswith("@"):
            partial = word[1:]
            cwd = Path.cwd()
            if "/" in partial or "\\" in partial:
                prefix_dir = Path(partial).parent
                name_prefix = Path(partial).name
                search_dir = (cwd / prefix_dir)
                display_prefix = str(prefix_dir).replace("\\", "/") + "/"
            else:
                search_dir = cwd
                name_prefix = partial
                display_prefix = ""

            if not search_dir.exists() or not search_dir.is_dir():
                return

            try:
                for entry in sorted(search_dir.iterdir(), key=lambda p: (not p.is_dir(), p.name.lower())):
                    if entry.name.startswith(".") and not name_prefix.startswith("."):
                        continue
                    if entry.name.lower().startswith(name_prefix.lower()):
                        suffix = "/" if entry.is_dir() else ""
                        completion = f"@{display_prefix}{entry.name}{suffix}"
                        meta = "dir" if entry.is_dir() else f"{entry.stat().st_size:,} B"
                        yield Completion(completion, start_position=-len(word), display_meta=meta)
            except OSError:
                return


def _configure_stdio() -> None:
    """Ensure UTF-8 output on Windows consoles so Unicode borders/icons render crisply."""
    for stream in (sys.stdout, sys.stderr):
        reconfigure = getattr(stream, "reconfigure", None)
        if callable(reconfigure):
            try:
                reconfigure(encoding="utf-8", errors="replace")
            except (OSError, ValueError):
                pass


def _build_pt_style(config: Config) -> PTStyle:
    t = config.get_theme()
    return PTStyle.from_dict(
        {
            "prompt": f"bold {t.primary}",
            "prompt-sym": f"bold {t.success}",
            "bottom-toolbar": f"bg:{t.toolbar_bg} {t.toolbar_fg}",
            "toolbar-accent": f"bg:{t.toolbar_bg} bold {t.primary}",
            "toolbar-warn": f"bg:{t.toolbar_bg} bold {t.warning}",
            "toolbar-ok": f"bg:{t.toolbar_bg} bold {t.success}",
        }
    )


def _select_best_model(config: Config, client: OllamaClient) -> None:
    """Auto-select an actually installed Ollama model if the default isn't present."""
    models = client.list_models(include_disk_fallback=True)
    if not models:
        return
    names = [m.name for m in models]
    if config.model not in names:
        config.model = names[0]
        config.save()


def _run_doctor(config: Config, client: OllamaClient, ui: TerminalUI) -> int:
    ollama_bin = find_ollama_binary()
    online = client.is_running()
    version = client.get_version() if online else None
    models = client.list_models(include_disk_fallback=True)
    icon_path = Path(__file__).resolve().parents[2] / "assets" / "icon.png"
    ico_path = Path(__file__).resolve().parents[2] / "assets" / "icon.ico"

    t = ui.theme
    ok = lambda msg: f"[{t.success}]✓ {msg}[/]"
    warn = lambda msg: f"[{t.warning}]○ {msg}[/]"
    bad = lambda msg: f"[{t.error}]✗ {msg}[/]"

    rows = [
        ("App", f"{__app_name__} v{__version__} ({__owner__})"),
        ("OS / Arch", f"{platform.system()} {platform.release()} ({platform.machine()})"),
        ("Python", ok(sys.version.split()[0])),
        ("Ollama binary", ok(ollama_bin) if ollama_bin else bad("not found on PATH")),
        (
            "Ollama server",
            ok(f"online ({client.base_url}, v{version or '?'})")
            if online
            else warn(f"offline — start with `ollama serve` or `/start`"),
        ),
        (
            "Installed models",
            ok(", ".join(m.name for m in models)) if models else warn("none found"),
        ),
        ("Active model", f"[bold {t.secondary}]{config.model}[/] (ctx {config.num_ctx:,})"),
        ("Config file", str(get_config_path())),
        ("Memory file", f"{get_memory_path()} ({'present' if load_memory() else 'empty'})"),
        (
            "Brand icon",
            ok(f"{icon_path.name} + {ico_path.name}")
            if icon_path.exists() and ico_path.exists()
            else warn("missing in assets/"),
        ),
        ("Working directory", str(Path.cwd())),
    ]
    ui.print_status_table(rows, title="Rabbuni CLI Diagnostics")
    return 0 if ollama_bin else 1


def _run_setup_wizard(config: Config, client: OllamaClient, ui: TerminalUI) -> int:
    """Interactive onboarding wizard so any user can personalize Rabbuni CLI quickly."""
    t = ui.theme
    ui.console.print()
    ui.console.print(f"[bold {t.primary}]Rabbuni CLI Interactive Setup[/]")
    ui.console.print(f"[{t.muted}]Press Enter to keep the current value shown in brackets.[/]\n")

    def ask(label: str, default: str) -> str:
        try:
            raw = input(f"  {label} [{default}]: ").strip()
            return raw or default
        except (EOFError, KeyboardInterrupt):
            return default

    config.owner_name = ask("Your name", config.owner_name)
    config.ollama_url = ask("Ollama server URL", config.ollama_url)
    client.base_url = config.ollama_url.rstrip("/")

    models = client.list_models(include_disk_fallback=True)
    if models:
        ui.console.print(f"\n  [{t.secondary}]Detected local models:[/]")
        for idx, m in enumerate(models, start=1):
            ui.console.print(f"    [{t.primary}]{idx}[/]. {m.name} [{t.muted}]({m.size_human})[/]")
        choice = ask("Default model (number or name)", config.model)
        if choice.isdigit() and 1 <= int(choice) <= len(models):
            config.model = models[int(choice) - 1].name
        else:
            config.model = choice
    else:
        config.model = ask("Default Ollama model", config.model)

    theme_choice = ask(f"Color theme ({', '.join(THEMES)})", config.theme).lower()
    if theme_choice in THEMES:
        config.theme = theme_choice

    mode_choice = ask("Approval mode (ask / auto)", config.mode).lower()
    if mode_choice in ("ask", "auto"):
        config.mode = mode_choice

    ctx_choice = ask("Context window (num_ctx)", str(config.num_ctx))
    if ctx_choice.isdigit() and int(ctx_choice) >= 1024:
        config.num_ctx = int(ctx_choice)

    saved = config.save()
    ui.console.print()
    ui.print_success(f"Saved your profile to [bold]{saved}[/bold]!")
    ui.print_info("Run [bold]rabbuni doctor[/bold] to verify or [bold]rabbuni[/bold] to launch.\n")
    return 0


def _show_git_diff(ui: TerminalUI) -> None:
    try:
        status = subprocess.run(
            ["git", "status", "-sb"], capture_output=True, text=True, timeout=5, encoding="utf-8", errors="replace"
        )
        diff = subprocess.run(
            ["git", "diff", "--stat"], capture_output=True, text=True, timeout=5, encoding="utf-8", errors="replace"
        )
        if status.returncode != 0:
            ui.print_warning("Not inside a git repository.")
            return
        body = status.stdout.strip()
        if diff.stdout.strip():
            body += "\n\n" + diff.stdout.strip()
        ui.console.print(ui.render_markdown(f"```text\n{body}\n```"))
    except (OSError, subprocess.SubprocessError) as exc:
        ui.print_warning(f"Could not read git status: {exc}")


def _handle_slash_command(
    raw: str,
    agent: RabbuniAgent,
    config: Config,
    client: OllamaClient,
    ui: TerminalUI,
) -> bool:
    """Handle a /slash command. Return False to exit the REPL."""
    parts = raw.strip().split(maxsplit=1)
    cmd = parts[0].lower()
    arg = parts[1].strip() if len(parts) > 1 else ""

    if cmd in ("/exit", "/quit"):
        ui.print_info("Goodbye! Run [bold]rabbuni[/bold] anytime.")
        return False

    if cmd == "/help":
        ui.print_help_table()
        return True

    if cmd == "/clear":
        agent.reset()
        ui.print_success("Conversation cleared.")
        return True

    if cmd == "/models":
        models = client.list_models(include_disk_fallback=True)
        ui.print_models_table(models, config.model)
        return True

    if cmd == "/model":
        if not arg:
            ui.print_info(f"Active model: [bold]{config.model}[/bold]. Usage: /model <name>")
            return True
        config.model = arg
        config.save()
        ui.print_success(f"Switched model to [bold]{arg}[/bold] (saved to config).")
        return True

    if cmd == "/start":
        if client.is_running():
            ui.print_success(f"Ollama is already running at {config.ollama_url}.")
            return True
        ui.print_info("Starting local Ollama server (`ollama serve`)…")
        if client.start_server():
            ver = client.get_version() or ""
            ui.print_success(f"Ollama is now online {f'(v{ver})' if ver else ''}!")
            _select_best_model(config, client)
        else:
            ui.print_warning(
                "Could not start Ollama automatically. Open another terminal and run: [bold]ollama serve[/bold]"
            )
        return True

    if cmd == "/tools":
        ui.print_tools_table(agent.tools, agent.stats.always_allowed)
        return True

    if cmd == "/mode":
        if arg not in ("ask", "auto"):
            ui.print_info(f"Current mode: [bold]{config.mode}[/bold]. Usage: /mode <ask|auto>")
            return True
        config.mode = arg
        config.save()
        ui.print_success(f"Approval mode set to [bold]{arg}[/bold].")
        return True

    if cmd == "/theme":
        if arg not in THEMES:
            ui.print_info(
                f"Active theme: [bold]{config.theme}[/bold]. Available: {', '.join(THEMES)}"
            )
            return True
        config.theme = arg
        config.save()
        ui.print_success(f"Theme switched to [bold]{arg}[/bold].")
        return True

    if cmd == "/memory":
        if not arg:
            mem = load_memory()
            if mem:
                ui.console.print(ui.render_markdown(mem))
                ui.console.print()
            else:
                ui.print_info("Memory is empty. Add one with: [bold]/memory add I prefer Python[/bold]")
        elif arg.startswith("add "):
            note = arg[4:].strip()
            path = append_memory(note)
            ui.print_success(f"Saved to {path}.")
        elif arg == "clear":
            clear_memory()
            ui.print_success("Memory cleared.")
        else:
            ui.print_info("Usage: /memory | /memory add <text> | /memory clear")
        return True

    if cmd == "/save":
        path = save_session(agent.messages, name=arg or None, model=config.model)
        ui.print_success(f"Saved session to [bold]{path.name}[/bold].")
        return True

    if cmd == "/load":
        if not arg:
            ui.print_info("Usage: /load <session-name>. See /sessions for saved names.")
            return True
        try:
            data = load_session(arg)
            agent.load_messages(data.get("messages", []))
            if data.get("model"):
                config.model = data["model"]
            ui.print_success(
                f"Loaded session [bold]{data.get('name', arg)}[/bold] ({agent.stats.turns} turns)."
            )
        except FileNotFoundError as exc:
            ui.print_warning(str(exc))
        return True

    if cmd == "/sessions":
        ui.print_sessions_table(list_sessions())
        return True

    if cmd == "/export":
        filename = arg or "rabbuni-chat-export.md"
        out_path = agent.export_markdown(Path(filename).expanduser())
        ui.print_success(f"Exported conversation to [bold]{out_path}[/bold].")
        return True

    if cmd == "/undo":
        if agent.undo_last_turn():
            ui.print_success("Removed the last turn.")
        else:
            ui.print_info("Nothing to undo.")
        return True

    if cmd == "/retry":
        last = agent.stats.last_user_prompt
        if not last:
            ui.print_info("No previous prompt to retry.")
            return True
        agent.undo_last_turn()
        ui.print_info(f"Retrying with [bold]{config.model}[/bold]…")
        try:
            agent.run_turn(last)
        except OllamaError as exc:
            ui.print_error(str(exc))
        return True

    if cmd == "/diff":
        _show_git_diff(ui)
        return True

    if cmd == "/setup":
        _run_setup_wizard(config, client, ui)
        return True

    if cmd == "/status":
        est = estimate_tokens(agent.messages)
        online = client.is_running()
        t = ui.theme
        rows = [
            ("Model", f"[bold {t.secondary}]{config.model}[/]"),
            ("Ollama", f"[{t.success}]online[/]" if online else f"[{t.warning}]offline[/]"),
            ("URL", config.ollama_url),
            ("Mode / Theme", f"{config.mode} / {config.theme}"),
            ("Turns / Tools", f"{agent.stats.turns} turns · {agent.stats.tool_calls} tool calls"),
            ("Context (est.)", f"~{est:,} / {config.num_ctx:,} tokens"),
            ("Last speed", f"{agent.stats.last_tok_per_sec:.1f} tok/s ({agent.stats.last_elapsed:.1f}s)"),
            ("Memory", str(get_memory_path())),
            ("Config", str(get_config_path())),
            ("Working dir", str(Path.cwd())),
        ]
        ui.print_status_table(rows)
        return True

    if cmd == "/copy":
        if copy_to_clipboard(agent.stats.last_response):
            ui.print_success("Copied last response to clipboard.")
        else:
            ui.print_warning("Nothing to copy or clipboard utility unavailable.")
        return True

    ui.print_warning(f"Unknown command: [bold]{cmd}[/bold]. Type [bold]/help[/bold] for all commands.")
    return True


def _run_repl(
    agent: RabbuniAgent,
    config: Config,
    client: OllamaClient,
    ui: TerminalUI,
    *,
    live_stream: bool = True,
) -> int:
    online = client.is_running()
    version = client.get_version() if online else None
    models = client.list_models(include_disk_fallback=True)
    ui.print_banner(
        ollama_online=online,
        ollama_version=version,
        model_count=len(models),
        memory_loaded=bool(load_memory()),
    )

    kb = KeyBindings()

    @kb.add("escape", "enter")
    def _(event) -> None:
        event.current_buffer.insert_text("\n")

    history = FileHistory(str(get_history_path()))
    session: PromptSession[str] = PromptSession(
        history=history,
        completer=RabbuniCompleter(),
        complete_while_typing=True,
        key_bindings=kb,
    )

    def bottom_toolbar() -> HTML:
        est = estimate_tokens(agent.messages)
        cwd_name = Path.cwd().name or str(Path.cwd())
        mode_cls = "toolbar-warn" if config.mode == "auto" else "toolbar-ok"
        return HTML(
            f" <toolbar-accent> {config.model} </toolbar-accent>"
            f" │ <{mode_cls}>{config.mode}</{mode_cls}>"
            f" │ {agent.stats.turns}t"
            f" │ ~{est}/{config.num_ctx} ctx"
            f" │ theme:{config.theme}"
            f" │ {cwd_name}"
        )

    while True:
        try:
            prompt_text = HTML("<prompt>rabbuni</prompt> <prompt-sym>❯</prompt-sym> ")
            user_input = session.prompt(
                prompt_text,
                style=_build_pt_style(config),
                bottom_toolbar=bottom_toolbar,
                multiline=False,
            )
        except KeyboardInterrupt:
            ui.print_info("Use [bold]/exit[/bold] or Ctrl+D to quit.")
            continue
        except EOFError:
            ui.print_info("Goodbye!")
            break

        cleaned = user_input.strip()
        if not cleaned:
            continue
        if cleaned.lower() in ("exit", "quit"):
            ui.print_info("Goodbye!")
            break
        if cleaned.startswith("/"):
            if not _handle_slash_command(cleaned, agent, config, client, ui):
                break
            continue

        try:
            ui.console.print()
            agent.run_turn(cleaned, live_stream=live_stream)
        except KeyboardInterrupt:
            ui.print_warning("\nInterrupted.")
        except OllamaError as exc:
            ui.print_error(str(exc))

    return 0


def _build_main_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="rabbuni",
        description="Rabbuni CLI — Personal terminal-first AI agent powered by local Ollama.",
    )
    parser.add_argument("prompt", nargs="*", help="Optional one-shot prompt to run and exit.")
    parser.add_argument("-m", "--model", help="Override Ollama model for this session.")
    parser.add_argument("--ctx", type=int, help="Override context window size (num_ctx).")
    parser.add_argument("--theme", choices=list(THEMES.keys()), help="Override UI color theme.")
    parser.add_argument("--auto", action="store_true", help="Auto-approve file edits and shell commands.")
    parser.add_argument("--no-stream", action="store_true", help="Disable live streaming updates.")
    parser.add_argument("-v", "--version", action="version", version=f"{__app_name__} v{__version__}")
    return parser


def _handle_config_subcommand(args: List[str], config: Config, ui: TerminalUI) -> int:
    if not args or args[0] == "show":
        rows = [
            ("model", config.model),
            ("ollama_url", config.ollama_url),
            ("num_ctx", str(config.num_ctx)),
            ("temperature", str(config.temperature)),
            ("max_steps", str(config.max_steps)),
            ("theme", config.theme),
            ("mode", config.mode),
            ("show_thinking", str(config.show_thinking)),
            ("owner_name", config.owner_name),
            ("config_path", str(get_config_path())),
        ]
        ui.print_status_table(rows, title="Rabbuni CLI Config")
        return 0
    if args[0] == "set" and len(args) >= 3:
        key, val = args[1], args[2]
        if key == "model":
            config.model = val
        elif key == "theme" and val in THEMES:
            config.theme = val
        elif key == "mode" and val in ("ask", "auto"):
            config.mode = val
        elif key == "num_ctx":
            config.num_ctx = int(val)
        elif key == "temperature":
            config.temperature = float(val)
        elif key == "max_steps":
            config.max_steps = int(val)
        elif key == "ollama_url":
            config.ollama_url = val
        elif key == "owner_name":
            config.owner_name = val
        else:
            ui.print_warning(f"Unknown or invalid setting: {key}={val}")
            return 1
        config.save()
        ui.print_success(f"Set [bold]{key}[/bold] = [bold]{val}[/bold].")
        return 0
    ui.print_info("Usage: rabbuni config show | rabbuni config set <key> <value>")
    return 1


def main(argv: Optional[List[str]] = None) -> None:
    _configure_stdio()
    raw_args = list(sys.argv[1:] if argv is None else argv)

    config = Config.load()
    client = OllamaClient(base_url=config.ollama_url, timeout=config.timeout_seconds)
    ui = TerminalUI(config)

    # Subcommand dispatch without breaking `rabbuni "freeform prompt"`
    if raw_args and raw_args[0] == "doctor":
        raise SystemExit(_run_doctor(config, client, ui))
    if raw_args and raw_args[0] == "setup":
        raise SystemExit(_run_setup_wizard(config, client, ui))
    if raw_args and raw_args[0] == "models":
        _select_best_model(config, client)
        ui.print_models_table(client.list_models(include_disk_fallback=True), config.model)
        raise SystemExit(0)
    if raw_args and raw_args[0] == "config":
        raise SystemExit(_handle_config_subcommand(raw_args[1:], config, ui))

    parser = _build_main_parser()
    parsed = parser.parse_args(raw_args)

    if parsed.model:
        config.model = parsed.model
    else:
        _select_best_model(config, client)
    if parsed.ctx:
        config.num_ctx = parsed.ctx
    if parsed.theme:
        config.theme = parsed.theme
    if parsed.auto:
        config.mode = "auto"

    agent = RabbuniAgent(config=config, client=client, ui=ui)

    # Check piped stdin for `Get-Content app.py | rabbuni "review"`
    stdin_data = ""
    if not sys.stdin.isatty():
        try:
            stdin_data = sys.stdin.read().strip()
        except OSError:
            stdin_data = ""

    prompt_arg = " ".join(parsed.prompt).strip()
    if prompt_arg or stdin_data:
        combined = prompt_arg
        if stdin_data:
            combined = f"{prompt_arg}\n\n```\n{stdin_data}\n```" if prompt_arg else stdin_data
        try:
            agent.run_turn(combined, live_stream=not parsed.no_stream)
            raise SystemExit(0)
        except OllamaError as exc:
            ui.print_error(str(exc))
            raise SystemExit(1)

    raise SystemExit(_run_repl(agent, config, client, ui, live_stream=not parsed.no_stream))


if __name__ == "__main__":
    main()
