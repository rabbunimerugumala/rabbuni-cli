"""CLI entry point, prompt_toolkit REPL, slash commands, and subcommands."""

from __future__ import annotations

import argparse
import getpass
import html as html_lib
import os
import platform
import shutil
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
from .api_client import OpenAICompatClient
from .config import (
    PROVIDER_PRESETS,
    THEMES,
    Config,
    get_config_path,
    get_history_path,
    get_memory_path,
    mask_secret,
)
from .memory import (
    append_memory,
    clear_memory,
    create_skill_template,
    init_project_rules,
    list_sessions,
    list_skills,
    load_memory,
    load_project_rules,
    load_session,
    save_session,
)
from .ollama_client import OllamaClient, OllamaError, find_ollama_binary
from .ui import TerminalUI, copy_to_clipboard, extract_last_code_block

SLASH_COMMANDS = {
    "/help": "Show commands & shortcuts table",
    "/models": "List available models (Ollama or active API)",
    "/model": "Switch active model: /model <name>",
    "/provider": "Switch backend: ollama | google | openai_compat",
    "/url": "View or set custom API base URL live",
    "/key": "Set/view/clear API key securely (hidden input)",
    "/start": "Start local Ollama server",
    "/tools": "Show available agent tools",
    "/plan": "Show the current task checklist",
    "/skills": "List reusable on-demand skills",
    "/skill": "Load or create skill: /skill <name|new <name>>",
    "/init": "Create a starter RABBUNI.md rules file in this folder",
    "/compact": "Summarize older chat turns to free context space",
    "/mode": "Switch approval mode: /mode <ask|auto>",
    "/theme": "Switch theme: ocean | emerald | amber | rose",
    "/textcolor": "Set output text color: /textcolor <color|reset>",
    "/banner": "Redraw the startup banner to fit current window size",
    "/verse": "Show today's daily Bible verse (/verse random for another)",
    "/greeting": "Toggle startup greeting & verse: /greeting <on|off>",
    "/memory": "Manage MEMORY.md: /memory [add <text>|clear]",
    "/save": "Save current session: /save [name]",
    "/load": "Load saved session: /load <name>",
    "/sessions": "List saved sessions",
    "/export": "Export chat to Markdown: /export [file.md]",
    "/undo": "Undo the last user/assistant turn",
    "/retry": "Re-run the last prompt",
    "/diff": "Show git status and diff summary",
    "/update": "Pull the latest Rabbuni CLI updates from GitHub",
    "/setup": "Run interactive first-time setup wizard",
    "/status": "Show session & system status table",
    "/copy": "Copy last answer or code: /copy [code]",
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
            # Typed prompt line (comfortable dark-mode colors, never inverted)
            "": f"noreverse {t.text}",
            "prompt": f"noreverse bold {t.primary}",
            "prompt-sym": f"noreverse bold {t.success}",
            "placeholder": f"noreverse italic {t.muted}",
            # Sleek flat dark status bar (explicit noreverse prevents prompt_toolkit white/pink glare!)
            "bottom-toolbar": f"noreverse bg:{t.toolbar_bg} {t.toolbar_fg}",
            "bottom-toolbar.text": f"noreverse bg:{t.toolbar_bg} {t.toolbar_fg}",
            "toolbar-bar": f"noreverse bg:{t.toolbar_bg} {t.toolbar_fg}",
            "toolbar-accent": f"noreverse bg:{t.toolbar_bg} bold {t.primary}",
            "toolbar-warn": f"noreverse bg:{t.toolbar_bg} bold {t.warning}",
            "toolbar-ok": f"noreverse bg:{t.toolbar_bg} bold {t.success}",
            "toolbar-sep": f"noreverse bg:{t.toolbar_bg} {t.border}",
            # Dark-mode autocomplete dropdown menu
            "completion-menu": f"noreverse bg:{t.toolbar_bg} {t.toolbar_fg}",
            "completion-menu.completion": f"noreverse bg:{t.toolbar_bg} {t.text}",
            "completion-menu.completion.current": f"noreverse bg:{t.menu_active_bg} bold {t.primary}",
            "completion-menu.meta.completion": f"noreverse bg:{t.toolbar_bg} {t.muted}",
            "completion-menu.meta.completion.current": f"noreverse bg:{t.menu_active_bg} {t.secondary}",
            "scrollbar.background": f"noreverse bg:{t.toolbar_bg}",
            "scrollbar.button": f"noreverse bg:{t.border}",
        }
    )


def _build_client(config: Config) -> OllamaClient | OpenAICompatClient:
    """Create the right backend client for the active provider."""
    if config.is_remote_api():
        return OpenAICompatClient(
            base_url=config.effective_api_url(),
            api_key=config.effective_api_key(),
            timeout=config.timeout_seconds,
            provider_name=config.provider,
        )
    return OllamaClient(base_url=config.ollama_url, timeout=config.timeout_seconds)


def _select_best_model(config: Config, client: OllamaClient | OpenAICompatClient) -> None:
    """Auto-select an actually installed Ollama model if the default isn't present."""
    if config.is_remote_api():
        return
    models = client.list_models(include_disk_fallback=True)
    if not models:
        return
    names = [m.name for m in models]
    if config.model not in names:
        config.model = names[0]
        config.save()


def _run_doctor(config: Config, client: OllamaClient | OpenAICompatClient, ui: TerminalUI) -> int:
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

    if config.is_remote_api():
        key_state = (
            ok(f"{config.masked_api_key()} ({config.api_key_source()})")
            if config.effective_api_key()
            else warn("not set — run `/key` or `rabbuni setup`")
        )
        backend_row = (
            "API endpoint",
            ok(config.effective_api_url()) if config.effective_api_url() else bad("not configured"),
        )
        key_row = ("API key", key_state)
    else:
        backend_row = (
            "Ollama server",
            ok(f"online ({config.ollama_url}, v{version or '?'})")
            if online
            else warn("offline — start with `ollama serve` or `/start`"),
        )
        key_row = ("API key", f"[{t.muted}]not needed (local Ollama)[/]")

    rows = [
        ("App", f"{__app_name__} v{__version__} ({__owner__})"),
        ("User", config.owner_name),
        ("Provider", f"[bold {t.primary}]{config.provider}[/]"),
        ("OS / Arch", f"{platform.system()} {platform.release()} ({platform.machine()})"),
        ("Python", ok(sys.version.split()[0])),
        ("Ollama binary", ok(ollama_bin) if ollama_bin else warn("not installed (optional for API mode)")),
        backend_row,
        key_row,
        (
            "Available models",
            ok(", ".join(m.name for m in models[:8]) + (" ..." if len(models) > 8 else ""))
            if models
            else warn("none listed"),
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
    return 0 if (config.is_remote_api() or ollama_bin) else 1


def _prompt_secret(label: str) -> str:
    """Read an API key without echoing it to the terminal."""
    try:
        return getpass.getpass(f"  {label}: ").strip()
    except (EOFError, KeyboardInterrupt):
        return ""


def _run_setup_wizard(
    config: Config,
    client: OllamaClient | OpenAICompatClient,
    ui: TerminalUI,
    agent: Optional[RabbuniAgent] = None,
) -> int:
    """Interactive onboarding wizard for local Ollama OR third-party API providers."""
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

    ui.console.print(f"\n  [{t.secondary}]Choose AI backend provider:[/]")
    provider_keys = list(PROVIDER_PRESETS.keys())
    for idx, key in enumerate(provider_keys, start=1):
        label = PROVIDER_PRESETS[key]["label"]
        marker = " *" if key == config.provider else ""
        ui.console.print(f"    [{t.primary}]{idx}[/]. {key} — {label}{marker}")
    prov_choice = ask("Provider (number or name)", config.provider).lower()
    if prov_choice.isdigit() and 1 <= int(prov_choice) <= len(provider_keys):
        config.provider = provider_keys[int(prov_choice) - 1]
    elif prov_choice in PROVIDER_PRESETS:
        config.provider = prov_choice

    preset = PROVIDER_PRESETS[config.provider]
    if config.is_remote_api():
        default_url = config.api_base_url or preset["base_url"]
        config.api_base_url = ask("API base URL", default_url).rstrip("/")
        env_hint = preset.get("env_var", "")
        ui.console.print(
            f"  [{t.muted}]Tip: leave blank to keep existing key or use env var "
            f"RABBUNI_API_KEY / {env_hint or 'custom env'}.[/]"
        )
        new_key = _prompt_secret(f"API key (hidden input, current: {config.masked_api_key()})")
        if new_key:
            config.api_key = new_key
        default_model = config.model if config.model != "qwen2.5:7b" else preset["default_model"]
    else:
        config.ollama_url = ask("Ollama server URL", config.ollama_url)
        default_model = config.model

    active_client = _build_client(config)
    models = active_client.list_models(include_disk_fallback=not config.is_remote_api())
    if models:
        shown = models[:12]
        ui.console.print(f"\n  [{t.secondary}]Detected models:[/]")
        for idx, m in enumerate(shown, start=1):
            extra = f" ({m.size_human})" if m.size_bytes else ""
            ui.console.print(f"    [{t.primary}]{idx}[/]. {m.name}[{t.muted}]{extra}[/]")
        choice = ask("Default model (number or name)", default_model)
        if choice.isdigit() and 1 <= int(choice) <= len(shown):
            config.model = shown[int(choice) - 1].name
        else:
            config.model = choice
    else:
        config.model = ask("Default model name", default_model)

    theme_choice = ask(f"Color theme ({', '.join(THEMES)})", config.theme).lower()
    if theme_choice in THEMES:
        config.theme = theme_choice

    mode_choice = ask("Approval mode (ask / auto)", config.mode).lower()
    if mode_choice in ("ask", "auto"):
        config.mode = mode_choice

    if not config.is_remote_api():
        ctx_choice = ask("Context window (num_ctx)", str(config.num_ctx))
        if ctx_choice.isdigit() and int(ctx_choice) >= 1024:
            config.num_ctx = int(ctx_choice)

    saved = config.save()
    if agent is not None:
        agent.client = active_client
    ui.console.print()
    ui.print_success(f"Saved your profile to [bold]{saved}[/bold]!")
    ui.print_info(
        f"Active backend: [bold]{config.provider}[/bold] · model: [bold]{config.model}[/bold] · "
        f"key: [bold]{config.masked_api_key()}[/bold]"
    )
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
        models = agent.client.list_models(include_disk_fallback=not config.is_remote_api())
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

    if cmd == "/provider":
        if not arg:
            ui.print_info(
                f"Active provider: [bold]{config.provider}[/bold] · "
                f"Options: {', '.join(PROVIDER_PRESETS)}"
            )
            return True
        target = arg.lower()
        if target not in PROVIDER_PRESETS:
            ui.print_warning(
                f"Unknown provider '{arg}'. Choose: {', '.join(PROVIDER_PRESETS)}"
            )
            return True
        config.provider = target
        preset = PROVIDER_PRESETS[target]
        if target == "google":
            config.api_base_url = config.api_base_url or preset["base_url"]
        if target != "ollama" and config.model == "qwen2.5:7b":
            config.model = preset["default_model"]
        config.save()
        agent.client = _build_client(config)
        ui.print_success(
            f"Switched provider to [bold]{target}[/bold] (model: [bold]{config.model}[/bold])."
        )
        if config.is_remote_api() and not config.effective_api_key():
            ui.print_warning("No API key found yet. Run [bold]/key[/bold] to enter it securely.")
        return True

    if cmd == "/key":
        if arg.lower() == "clear":
            config.api_key = ""
            config.save()
            agent.client = _build_client(config)
            ui.print_success("Cleared saved API key from config.json.")
            return True
        if arg:
            config.api_key = arg
            config.save()
            agent.client = _build_client(config)
            ui.print_success(f"API key updated ({mask_secret(arg)}).")
            return True
        ui.print_info(
            f"Current key for [bold]{config.provider}[/bold]: "
            f"[bold]{config.masked_api_key()}[/bold] ({config.api_key_source()})"
        )
        new_key = _prompt_secret("Enter new API key (hidden, leave blank to keep)")
        if new_key:
            config.api_key = new_key
            config.save()
            agent.client = _build_client(config)
            ui.print_success(f"Saved API key ({mask_secret(new_key)}) to config.json.")
        return True

    if cmd == "/start":
        if config.is_remote_api():
            ui.print_info(
                f"Currently using remote API provider [bold]{config.provider}[/bold]. "
                "Switch to local Ollama with [bold]/provider ollama[/bold]."
            )
            return True
        if agent.client.is_running():
            ui.print_success(f"Ollama is already running at {config.ollama_url}.")
            return True
        ui.print_info("Starting local Ollama server (`ollama serve`)…")
        if agent.client.start_server():
            ver = agent.client.get_version() or ""
            ui.print_success(f"Ollama is now online {f'(v{ver})' if ver else ''}!")
            _select_best_model(config, agent.client)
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
        ui.apply_theme()
        ui.print_success(f"Theme switched to [bold]{arg}[/bold] (prompt & answers updated).")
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
        _run_setup_wizard(config, agent.client, ui, agent=agent)
        return True

    if cmd == "/status":
        est = estimate_tokens(agent.messages)
        online = agent.client.is_running()
        t = ui.theme
        endpoint = config.effective_api_url() if config.is_remote_api() else config.ollama_url
        key_display = (
            f"{config.masked_api_key()} ({config.api_key_source()})"
            if config.effective_api_key()
            else "(not set)"
        )
        _, rules_path = load_project_rules()
        rows = [
            ("Provider", f"[bold {t.primary}]{config.provider}[/]"),
            ("Model", f"[bold {t.secondary}]{config.model}[/]"),
            ("Status", f"[{t.success}]ready[/]" if online else f"[{t.warning}]offline / key missing[/]"),
            ("URL", endpoint or "—"),
            ("API key", key_display if config.is_remote_api() else "not needed"),
            ("Mode / Theme", f"{config.mode} / {config.theme}"),
            ("Text color", config.text_color or f"theme default ({config.get_theme().text})"),
            ("Project rules", str(rules_path) if rules_path else "none (/init to create)"),
            ("Active skills", ", ".join(agent.active_skills) if agent.active_skills else "none (/skills)"),
            ("Turns / Tools", f"{agent.stats.turns} turns · {agent.stats.tool_calls} tool calls"),
            ("Context (est.)", f"~{est:,} / {config.num_ctx:,} tokens"),
            ("Last speed", f"{agent.stats.last_tok_per_sec:.1f} tok/s ({agent.stats.last_elapsed:.1f}s)"),
            ("Memory", str(get_memory_path())),
            ("Config", str(get_config_path())),
            ("Working dir", str(Path.cwd())),
        ]
        ui.print_status_table(rows)
        return True

    if cmd == "/url":
        if not arg:
            current = config.effective_api_url() or config.ollama_url
            ui.print_info(f"Active URL ([bold]{config.provider}[/bold]): [bold]{current}[/bold]")
            ui.print_info("Usage: /url https://your-endpoint/v1")
            return True
        config.api_base_url = arg.rstrip("/")
        config.save()
        agent.client = _build_client(config)
        ui.print_success(f"Updated API base URL to [bold]{config.api_base_url}[/bold].")
        return True

    if cmd == "/verse":
        randomize = arg.lower() == "random"
        ui.print_daily_greeting(randomize=randomize)
        return True

    if cmd == "/greeting":
        if arg.lower() in ("on", "true", "yes"):
            config.show_daily_greeting = True
            config.save()
            ui.print_success("Daily greeting & Bible verse turned [bold]ON[/bold].")
        elif arg.lower() in ("off", "false", "no"):
            config.show_daily_greeting = False
            config.save()
            ui.print_info("Daily greeting & Bible verse turned [bold]OFF[/bold].")
        else:
            state = "ON" if config.show_daily_greeting else "OFF"
            ui.print_info(f"Daily greeting is currently [bold]{state}[/bold]. Usage: /greeting <on|off>")
        return True

    if cmd == "/banner":
        online = agent.client.is_running()
        version = agent.client.get_version() if online else None
        models = agent.client.list_models(include_disk_fallback=not config.is_remote_api())
        ui.print_banner(
            ollama_online=online,
            ollama_version=version,
            model_count=len(models),
            memory_loaded=bool(load_memory()),
        )
        return True

    if cmd == "/textcolor":
        if not arg:
            shown = config.text_color or f"theme default ({config.get_theme().text})"
            ui.print_info(f"Output text color: [bold]{shown}[/bold]. Usage: /textcolor <cyan|#A7F3D0|reset>")
            return True
        if arg.lower() == "reset":
            config.text_color = ""
            config.save()
            ui.apply_theme()
            ui.print_success(f"Reset output text color to theme default ([bold]{config.get_theme().text}[/bold]).")
            return True
        config.text_color = arg.strip()
        config.save()
        ui.apply_theme()
        ui.print_success(f"Output text color set to [bold]{config.text_color}[/bold].")
        return True

    if cmd == "/plan":
        ui.print_plan(agent.plan)
        return True

    if cmd == "/skills":
        ui.print_skills_table(list_skills())
        return True

    if cmd == "/skill":
        if not arg:
            ui.print_skills_table(list_skills())
            return True
        if arg.startswith("new "):
            name = arg[4:].strip()
            try:
                path = create_skill_template(name)
                ui.print_success(f"Created skill template at [bold]{path}[/bold].")
            except ValueError as exc:
                ui.print_warning(str(exc))
            return True
        try:
            agent.load_skill_into_session(arg)
            ui.print_success(f"Loaded skill [bold]{arg}[/bold] into this session.")
        except (ValueError, FileNotFoundError) as exc:
            ui.print_warning(str(exc))
        return True

    if cmd == "/init":
        path, created = init_project_rules(Path.cwd())
        if created:
            ui.print_success(f"Created project rules file: [bold]{path}[/bold].")
        else:
            ui.print_info(f"[bold]{path}[/bold] already exists — edit it to customize rules for this project.")
        return True

    if cmd == "/compact":
        before, after, used_model = agent.compact_context()
        if before == after and len(agent.messages) <= 6:
            ui.print_info(f"Context is already small (~{before:,} tokens). Nothing to compact.")
        else:
            method = "model summary" if used_model else "quick digest"
            ui.print_success(
                f"Compacted context via {method}: ~{before:,} → ~{after:,} tokens."
            )
        return True

    if cmd == "/update":
        repo_dir = Path(__file__).resolve().parents[2]
        if not (repo_dir / ".git").exists():
            ui.print_warning(
                "Installed from non-git source. Update with: "
                "[bold]pip install --upgrade git+https://github.com/rabbunimerugumala/rabbuni-cli.git[/bold]"
            )
            return True
        try:
            proc = subprocess.run(
                ["git", "-C", str(repo_dir), "pull", "--ff-only"],
                capture_output=True,
                text=True,
                timeout=30,
                encoding="utf-8",
                errors="replace",
            )
            out = (proc.stdout or proc.stderr or "").strip()
            if proc.returncode == 0:
                ui.print_success(out or "Already up to date.")
            else:
                ui.print_warning(out or "Update failed — check local git changes.")
        except (OSError, subprocess.SubprocessError) as exc:
            ui.print_warning(f"Could not run update: {exc}")
        return True

    if cmd == "/copy":
        if arg.lower() == "code":
            code = extract_last_code_block(agent.stats.last_response)
            if not code:
                ui.print_warning("No fenced code block found in the last response.")
            elif copy_to_clipboard(code):
                ui.print_success(f"Copied last code block ({len(code.splitlines())} lines) to clipboard.")
            else:
                ui.print_warning("Clipboard utility unavailable.")
            return True
        if copy_to_clipboard(agent.stats.last_response):
            ui.print_success("Copied last response to clipboard.")
        else:
            ui.print_warning("Nothing to copy or clipboard utility unavailable.")
        return True

    ui.print_warning(f"Unknown command: [bold]{cmd}[/bold]. Type [bold]/help[/bold] for all commands.")
    return True


def _format_toolbar_html(
    *,
    cols: int,
    provider: str,
    model: str,
    mode: str,
    turns: int,
    est_tokens: int,
    num_ctx: int,
    theme_name: str,
    cwd_name: str,
) -> HTML:
    """Build a strictly single-line, XML-safe bottom toolbar so prompt_toolkit never wraps."""
    max_len = max(16, cols - 1)
    mode_cls = "toolbar-warn" if mode == "auto" else "toolbar-ok"

    def _fit(s: str, limit: int) -> str:
        if limit <= 0:
            return ""
        return s if len(s) <= limit else s[: max(1, limit - 1)] + "…"

    if cols < 52:
        tail = f" │ {mode} │ {turns}t"
        m = _fit(model, max_len - len(tail) - 2)
        return HTML(
            f" <toolbar-accent>{html_lib.escape(m)}</toolbar-accent>"
            f"<toolbar-sep> │ </toolbar-sep><{mode_cls}>{html_lib.escape(mode)}</{mode_cls}>"
            f"<toolbar-sep> │ </toolbar-sep><toolbar-bar>{turns}t</toolbar-bar> "
        )

    if cols < 76:
        tail = f" │ {mode} │ {turns}t │ {theme_name}"
        head = _fit(f"{provider}:{model}", max_len - len(tail) - 4)
        return HTML(
            f" <toolbar-accent>{html_lib.escape(head)}</toolbar-accent>"
            f"<toolbar-sep> │ </toolbar-sep><{mode_cls}>{html_lib.escape(mode)}</{mode_cls}>"
            f"<toolbar-sep> │ </toolbar-sep><toolbar-bar>{turns}t</toolbar-bar>"
            f"<toolbar-sep> │ </toolbar-sep><toolbar-bar>{html_lib.escape(theme_name)}</toolbar-bar> "
        )

    # Wide layout: drop optional cwd / ctx segments cleanly if space is tight
    segments = [
        f" │ {mode}",
        f" │ {turns}t",
        f" │ ~{est_tokens}/{num_ctx} ctx",
        f" │ theme:{theme_name}",
    ]
    base_tail = "".join(segments)
    cwd_budget = max_len - len(base_tail) - len(f" {provider}:{model} ") - 5
    sep = "<toolbar-sep> │ </toolbar-sep>"
    if cwd_budget >= 10:
        cwd_short = _fit(cwd_name, min(24, cwd_budget - 3))
        tail = f"{base_tail} │ {cwd_short}"
        tail_html = (
            f"{sep}<{mode_cls}>{html_lib.escape(mode)}</{mode_cls}>"
            f"{sep}<toolbar-bar>{turns}t</toolbar-bar>"
            f"{sep}<toolbar-bar>~{est_tokens}/{num_ctx} ctx</toolbar-bar>"
            f"{sep}<toolbar-bar>theme:{html_lib.escape(theme_name)}</toolbar-bar>"
            f"{sep}<toolbar-bar>{html_lib.escape(cwd_short)}</toolbar-bar>"
        )
    else:
        tail = base_tail
        tail_html = (
            f"{sep}<{mode_cls}>{html_lib.escape(mode)}</{mode_cls}>"
            f"{sep}<toolbar-bar>{turns}t</toolbar-bar>"
            f"{sep}<toolbar-bar>~{est_tokens}/{num_ctx} ctx</toolbar-bar>"
            f"{sep}<toolbar-bar>theme:{html_lib.escape(theme_name)}</toolbar-bar>"
        )

    head_budget = max_len - len(tail) - 4
    if head_budget < 8:
        tail = f" │ {mode} │ {turns}t │ theme:{theme_name}"
        tail_html = (
            f"{sep}<{mode_cls}>{html_lib.escape(mode)}</{mode_cls}>"
            f"{sep}<toolbar-bar>{turns}t</toolbar-bar>"
            f"{sep}<toolbar-bar>theme:{html_lib.escape(theme_name)}</toolbar-bar>"
        )
        head_budget = max_len - len(tail) - 4

    head = _fit(f"{provider}:{model}", max(1, head_budget))
    return HTML(f" <toolbar-accent>{html_lib.escape(head)}</toolbar-accent>{tail_html} ")


def _run_repl(
    agent: RabbuniAgent,
    config: Config,
    client: OllamaClient,
    ui: TerminalUI,
    *,
    live_stream: bool = True,
) -> int:
    online = agent.client.is_running()
    version = agent.client.get_version() if online else None
    models = agent.client.list_models(include_disk_fallback=not config.is_remote_api())
    ui.print_banner(
        ollama_online=online,
        ollama_version=version,
        model_count=len(models),
        memory_loaded=bool(load_memory()),
    )
    if config.show_daily_greeting:
        ui.print_daily_greeting()

    kb = KeyBindings()

    @kb.add("escape", "enter")
    def _(event) -> None:
        event.current_buffer.insert_text("\n")

    history = FileHistory(str(get_history_path()))
    session: PromptSession[str] = PromptSession(
        history=history,
        completer=RabbuniCompleter(),
        complete_while_typing=True,
        complete_in_thread=False,
        reserve_space_for_menu=0,
        erase_when_done=True,
        key_bindings=kb,
    )

    def bottom_toolbar() -> HTML:
        cols = shutil.get_terminal_size((80, 24)).columns
        est = estimate_tokens(agent.messages)
        cwd_name = Path.cwd().name or str(Path.cwd())
        return _format_toolbar_html(
            cols=cols,
            provider=config.provider,
            model=config.model,
            mode=config.mode,
            turns=agent.stats.turns,
            est_tokens=est,
            num_ctx=config.num_ctx,
            theme_name=config.theme,
            cwd_name=cwd_name,
        )

    def _redraw_banner() -> None:
        if sys.stdout.isatty():
            sys.stdout.write("\x1b[2J\x1b[H")
            sys.stdout.flush()
        online_now = agent.client.is_running()
        version_now = agent.client.get_version() if online_now else None
        models_now = agent.client.list_models(include_disk_fallback=not config.is_remote_api())
        ui.print_banner(
            ollama_online=online_now,
            ollama_version=version_now,
            model_count=len(models_now),
            memory_loaded=bool(load_memory()),
        )

    last_cols = shutil.get_terminal_size((80, 24)).columns
    rule_visible = False
    while True:
        try:
            cols = shutil.get_terminal_size((80, 24)).columns
            # Auto-refit the startup banner when maximizing/resizing before first message
            if agent.stats.turns == 0 and abs(cols - last_cols) >= 8:
                _redraw_banner()
                last_cols = cols
                rule_visible = False
            if not rule_visible:
                ui.print_prompt_rule()
                rule_visible = True
            sys.stdout.flush()
            if cols < 52:
                prompt_text = HTML("<prompt>r</prompt><prompt-sym>❯</prompt-sym> ")
                placeholder = HTML("<placeholder>Ask anything or /help…</placeholder>")
            elif cols < 76:
                prompt_text = HTML("  <prompt>rabbuni</prompt> <prompt-sym>❯</prompt-sym> ")
                placeholder = HTML("<placeholder>Ask anything, /help, or @file…</placeholder>")
            else:
                prompt_text = HTML("  <prompt>rabbuni</prompt> <prompt-sym>❯</prompt-sym> ")
                placeholder = HTML(
                    "<placeholder>Ask anything, type /help for commands, or @file to attach…</placeholder>"
                )
            user_input = session.prompt(
                prompt_text,
                style=_build_pt_style(config),
                bottom_toolbar=bottom_toolbar,
                placeholder=placeholder,
                multiline=False,
            )
        except KeyboardInterrupt:
            ui.print_info("Use [bold]/exit[/bold] or Ctrl+D to quit.")
            rule_visible = False
            continue
        except EOFError:
            ui.print_info("Goodbye!")
            break

        cleaned = user_input.strip()
        if not cleaned:
            new_cols = shutil.get_terminal_size((80, 24)).columns
            if agent.stats.turns == 0 and abs(new_cols - last_cols) >= 8:
                _redraw_banner()
                last_cols = new_cols
                rule_visible = False
            continue
        if cleaned.lower() in ("exit", "quit"):
            ui.print_info("Goodbye!")
            break
        if rule_visible:
            ui.erase_last_lines(1)
            rule_visible = False
        if cleaned.startswith("/"):
            if not _handle_slash_command(cleaned, agent, config, client, ui):
                break
            continue

        try:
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
    parser.add_argument("--provider", choices=list(PROVIDER_PRESETS.keys()), help="Override backend provider.")
    parser.add_argument("-m", "--model", help="Override model for this session.")
    parser.add_argument("--ctx", type=int, help="Override context window size (num_ctx).")
    parser.add_argument("--theme", choices=list(THEMES.keys()), help="Override UI color theme.")
    parser.add_argument("--auto", action="store_true", help="Auto-approve file edits and shell commands.")
    parser.add_argument("--no-stream", action="store_true", help="Disable live streaming updates.")
    parser.add_argument("-v", "--version", action="version", version=f"{__app_name__} v{__version__}")
    return parser


def _handle_config_subcommand(args: List[str], config: Config, ui: TerminalUI) -> int:
    if not args or args[0] == "show":
        key_display = (
            f"{config.masked_api_key()} ({config.api_key_source()})"
            if config.effective_api_key()
            else "(not set)"
        )
        rows = [
            ("provider", config.provider),
            ("model", config.model),
            ("ollama_url", config.ollama_url),
            ("api_base_url", config.effective_api_url() or "—"),
            ("api_key", key_display),
            ("num_ctx", str(config.num_ctx)),
            ("temperature", str(config.temperature)),
            ("max_steps", str(config.max_steps)),
            ("theme", config.theme),
            ("text_color", config.text_color or f"(theme default: {config.get_theme().text})"),
            ("mode", config.mode),
            ("show_thinking", str(config.show_thinking)),
            ("show_daily_greeting", str(config.show_daily_greeting)),
            ("owner_name", config.owner_name),
            ("config_path", str(get_config_path())),
        ]
        ui.print_status_table(rows, title="Rabbuni CLI Config")
        return 0
    if args[0] == "set" and len(args) >= 3:
        key, val = args[1], args[2]
        if key == "provider" and val in PROVIDER_PRESETS:
            config.provider = val
        elif key == "model":
            config.model = val
        elif key == "api_base_url":
            config.api_base_url = val.rstrip("/")
        elif key == "api_key":
            config.api_key = "" if val.lower() == "clear" else val
        elif key == "theme" and val in THEMES:
            config.theme = val
        elif key == "text_color":
            config.text_color = "" if val.lower() == "reset" else val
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
        elif key == "show_daily_greeting":
            config.show_daily_greeting = val.lower() in ("1", "true", "yes", "on")
        else:
            ui.print_warning(f"Unknown or invalid setting: {key}={val}")
            return 1
        config.save()
        shown_val = mask_secret(val) if key == "api_key" and val.lower() != "clear" else val
        ui.print_success(f"Set [bold]{key}[/bold] = [bold]{shown_val}[/bold].")
        return 0
    ui.print_info("Usage: rabbuni config show | rabbuni config set <key> <value>")
    return 1


def _get_windows_startup_shortcut() -> Path:
    appdata = os.environ.get("APPDATA", str(Path.home() / "AppData" / "Roaming"))
    return Path(appdata) / "Microsoft" / "Windows" / "Start Menu" / "Programs" / "Startup" / "RabbuniCLI.lnk"


def _handle_autostart_subcommand(args: List[str], ui: TerminalUI) -> int:
    """Enable, disable, or check automatic launch of Rabbuni CLI on laptop sign-in."""
    action = args[0].lower() if args else "status"
    if os.name != "nt":
        ui.print_info(
            "Automatic shortcut setup is built for Windows. On macOS/Linux, add `rabbuni` "
            "to your Login Items or `~/.config/autostart/rabbuni-cli.desktop`."
        )
        return 0

    shortcut_path = _get_windows_startup_shortcut()
    if action == "status":
        if shortcut_path.exists():
            ui.print_success(f"Auto-start is [bold]ON[/bold] ({shortcut_path}).")
        else:
            ui.print_info("Auto-start is [bold]OFF[/bold]. Enable it with: [bold]rabbuni autostart on[/bold]")
        return 0

    if action == "off":
        if shortcut_path.exists():
            try:
                shortcut_path.unlink()
                ui.print_success("Auto-start turned [bold]OFF[/bold] (removed Startup shortcut).")
                return 0
            except OSError as exc:
                ui.print_error(f"Could not remove shortcut: {exc}")
                return 1
        ui.print_info("Auto-start is already OFF.")
        return 0

    if action == "on":
        shortcut_path.parent.mkdir(parents=True, exist_ok=True)
        wt_exe = shutil.which("wt")
        icon_path = Path(__file__).resolve().parents[2] / "assets" / "icon.ico"
        rabbuni_cmd = shutil.which("rabbuni") or "rabbuni"
        if wt_exe:
            target = wt_exe
            shortcut_args = f'cmd /c "{rabbuni_cmd}" greeting --wait'
        else:
            target = "cmd.exe"
            shortcut_args = f'/c "{rabbuni_cmd}" greeting --wait'

        def _ps_quote(value: str) -> str:
            return value.replace("'", "''")

        ps_script = (
            "$ws = New-Object -ComObject WScript.Shell; "
            f"$sc = $ws.CreateShortcut('{_ps_quote(str(shortcut_path))}'); "
            f"$sc.TargetPath = '{_ps_quote(target)}'; "
            f"$sc.Arguments = '{_ps_quote(shortcut_args)}'; "
            f"$sc.WorkingDirectory = '{_ps_quote(str(Path.home()))}'; "
            "$sc.Description = 'Rabbuni Daily Greeting — Time-aware wish & Bible verse'; "
            + (f"$sc.IconLocation = '{_ps_quote(str(icon_path))}'; " if icon_path.exists() else "")
            + "$sc.Save()"
        )
        proc = subprocess.run(
            ["powershell", "-NoProfile", "-Command", ps_script],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=10,
        )
        if proc.returncode == 0 and shortcut_path.exists():
            launcher = "Windows Terminal" if wt_exe else "Command Prompt"
            ui.print_success(
                f"Auto-start turned [bold]ON[/bold]! Only the clean Daily Greeting opens in {launcher} "
                f"every time you sign in.\n  Shortcut: {shortcut_path}"
            )
            ui.print_info("Your AI chat stays separate — open it anytime with: [bold]rabbuni[/bold]")
            ui.print_info("To disable auto-start anytime: [bold]rabbuni autostart off[/bold]")
            return 0
        ui.print_error(f"Could not create Startup shortcut: {proc.stderr.strip() or proc.stdout.strip()}")
        return 1

    ui.print_info("Usage: rabbuni autostart <on|off|status>")
    return 1


def _run_standalone_greeting(ui: TerminalUI, *, randomize: bool = False, wait: bool = False) -> str:
    """Display ONLY the clean daily greeting & Bible verse screen (separate from AI chat)."""
    t = ui.theme
    if not wait:
        ui.print_daily_greeting(randomize=randomize)
        return "exit"

    first_random = randomize
    while True:
        if sys.stdout.isatty():
            sys.stdout.write("\x1b[2J\x1b[H")
            sys.stdout.flush()
        ui.console.print()
        ui.print_daily_greeting(randomize=first_random)
        first_random = False
        ui.console.print(
            f"  [{t.muted}]Press [bold {t.primary}]Enter[/] to close · "
            f"[bold {t.secondary}]n[/] another verse · "
            f"[bold {t.success}]r[/] open Rabbuni CLI: [/]",
            end="",
        )
        try:
            choice = input().strip().lower()
        except (EOFError, KeyboardInterrupt):
            return "exit"
        if choice == "n":
            first_random = True
            continue
        if choice in ("r", "chat", "cli"):
            return "chat"
        return "exit"


def main(argv: Optional[List[str]] = None) -> None:
    _configure_stdio()
    raw_args = list(sys.argv[1:] if argv is None else argv)

    config = Config.load()
    client = _build_client(config)
    ui = TerminalUI(config)

    # Subcommand dispatch without breaking `rabbuni "freeform prompt"`
    if raw_args and raw_args[0] == "doctor":
        raise SystemExit(_run_doctor(config, client, ui))
    if raw_args and raw_args[0] == "setup":
        raise SystemExit(_run_setup_wizard(config, client, ui))
    if raw_args and raw_args[0] == "greeting":
        flags = set(raw_args[1:])
        action = _run_standalone_greeting(
            ui,
            randomize=("random" in flags),
            wait=("--wait" in flags or "-w" in flags),
        )
        if action != "chat":
            raise SystemExit(0)
        raw_args = []
    if raw_args and raw_args[0] == "autostart":
        raise SystemExit(_handle_autostart_subcommand(raw_args[1:], ui))
    if raw_args and raw_args[0] == "models":
        _select_best_model(config, client)
        ui.print_models_table(client.list_models(include_disk_fallback=not config.is_remote_api()), config.model)
        raise SystemExit(0)
    if raw_args and raw_args[0] == "config":
        raise SystemExit(_handle_config_subcommand(raw_args[1:], config, ui))

    parser = _build_main_parser()
    parsed = parser.parse_args(raw_args)

    if parsed.provider:
        config.provider = parsed.provider
        client = _build_client(config)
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
