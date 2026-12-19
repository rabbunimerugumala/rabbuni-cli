"""Tests for Config and color themes."""

from pathlib import Path

from rabbuni_cli.config import THEMES, Config


def test_config_roundtrip(tmp_path: Path) -> None:
    cfg_path = tmp_path / "config.json"
    cfg = Config(model="qwen2.5:7b", theme="emerald", mode="auto", num_ctx=8192)
    cfg.save(cfg_path)

    loaded = Config.load(cfg_path)
    assert loaded.model == "qwen2.5:7b"
    assert loaded.theme == "emerald"
    assert loaded.mode == "auto"
    assert loaded.num_ctx == 8192


def test_config_invalid_theme_and_mode_fallback(tmp_path: Path) -> None:
    cfg_path = tmp_path / "config.json"
    cfg_path.write_text('{"theme": "neon-invalid", "mode": "yolo"}', encoding="utf-8")
    loaded = Config.load(cfg_path)
    assert loaded.theme == "ocean"
    assert loaded.mode == "ask"
    assert loaded.get_theme() == THEMES["ocean"]


def test_dark_mode_themes_and_response_panel() -> None:
    from io import StringIO

    from rich.console import Console

    from rabbuni_cli.ui import TerminalUI, build_rich_theme

    for name, theme in THEMES.items():
        rich_theme = build_rich_theme(theme)
        assert "markdown.code" in rich_theme.styles
        assert "markdown.h1" in rich_theme.styles
        assert "table.header" in rich_theme.styles
        assert theme.text.startswith("#")
        assert theme.menu_active_bg.startswith("#")

        buf = StringIO()
        cfg = Config(theme=name, model="qwen2.5:7b")
        ui = TerminalUI(cfg, console=Console(file=buf, width=80, theme=rich_theme))
        ui.console.print(ui.render_response_panel("## Hello\n\n`code()` and **bold**"))
        rendered = buf.getvalue()
        assert "rabbuni" in rendered
        assert "qwen2.5:7b" in rendered
        assert "Hello" in rendered


def test_responsive_banner_and_tables() -> None:
    from io import StringIO

    from rich.console import Console

    from rabbuni_cli.ollama_client import ModelInfo
    from rabbuni_cli.tools import build_default_tools
    from rabbuni_cli.ui import TerminalUI, build_rich_theme

    cfg = Config(theme="ocean", model="qwen2.5-coder:14b-instruct")
    rt = build_rich_theme(cfg.get_theme())

    for width in (40, 62, 96):
        buf = StringIO()
        ui = TerminalUI(cfg, console=Console(file=buf, width=width, theme=rt))
        ui.print_banner(ollama_online=True, ollama_version="0.31.2", model_count=1, memory_loaded=True)
        ui.print_help_table()
        ui.print_models_table([ModelInfo(name="qwen2.5-coder:14b-instruct", size_bytes=9_000_000_000, source="disk")], "qwen2.5-coder:14b-instruct")
        ui.print_tools_table(build_default_tools(), set())
        ui.print_status_table([("Model", "qwen2.5-coder:14b-instruct"), ("Theme", "ocean")])
        output = buf.getvalue()
        assert "RABBUNI CLI" in output
        assert "16,384" in output
        assert "qwen2.5-coder:14b-instruct" in output
        assert "…" not in output or "Folder" in output
        if width < 58:
            assert ui.is_mobile is True
            assert "██████╗" in output
        elif width < 80:
            assert ui.is_mobile is False
            assert ui.is_compact is True
            assert "██████╗" in output
        else:
            assert ui.is_compact is False
            assert "██████╗" in output


def test_toolbar_never_wraps_and_escapes_html() -> None:
    from prompt_toolkit.formatted_text import to_plain_text

    from rabbuni_cli.cli import _format_toolbar_html

    for cols in (38, 50, 60, 75, 80, 100, 120):
        html_obj = _format_toolbar_html(
            cols=cols,
            provider="openai_compat",
            model="qwen2.5-coder:14b-instruct-very-long",
            mode="ask",
            turns=3,
            est_tokens=1200,
            num_ctx=16384,
            theme_name="ocean",
            cwd_name="R&D <Projects> Very Long Folder Name",
        )
        plain = to_plain_text(html_obj)
        assert "\n" not in plain
        assert len(plain) <= cols
        assert "ask" in plain


def test_prompt_session_kwargs_match_installed_prompt_toolkit() -> None:
    import inspect

    from prompt_toolkit import PromptSession

    init_params = inspect.signature(PromptSession.__init__).parameters
    prompt_params = inspect.signature(PromptSession.prompt).parameters
    for kw in (
        "history",
        "completer",
        "complete_while_typing",
        "complete_in_thread",
        "reserve_space_for_menu",
        "erase_when_done",
        "key_bindings",
    ):
        assert kw in init_params, f"{kw} missing from PromptSession.__init__"
    for kw in ("style", "bottom_toolbar", "placeholder", "multiline"):
        assert kw in prompt_params, f"{kw} missing from PromptSession.prompt"


def test_user_message_box_renders_cleanly() -> None:
    from io import StringIO

    from rich.console import Console

    from rabbuni_cli.ui import TerminalUI, build_rich_theme

    cfg = Config(theme="ocean")
    for width in (38, 62, 96):
        buf = StringIO()
        ui = TerminalUI(cfg, console=Console(file=buf, width=width, theme=build_rich_theme(cfg.get_theme())))
        ui.print_user_message("Explain Python decorators with a short example")
        out = buf.getvalue()
        assert "● you" in out
        assert "Explain Python decorators" in out
        assert all(len(line) <= width for line in out.splitlines())


def test_unified_turn_card_contains_prompt_and_answer() -> None:
    from io import StringIO

    from rich.console import Console

    from rabbuni_cli.ui import TerminalUI, build_rich_theme

    cfg = Config(theme="rose", model="qwen2.5:7b")
    for width in (38, 62, 96):
        buf = StringIO()
        ui = TerminalUI(cfg, console=Console(file=buf, width=width, theme=build_rich_theme(cfg.get_theme())))
        ui.console.print(
            ui.render_turn_card(
                user_prompt="hi",
                assistant_content="Hello! How can I assist you today?",
                streaming=False,
                tok_per_sec=10.1,
                elapsed=16.6,
            )
        )
        out = buf.getvalue()
        assert "● you" in out
        assert "hi" in out
        assert "✦ rabbuni" in out
        assert "Hello! How can I assist you today?" in out
        assert "10.1 tok/s" in out
        assert all(len(line) <= width for line in out.splitlines())


def test_bottom_toolbar_style_has_no_reverse_video() -> None:
    from rabbuni_cli.cli import _build_pt_style

    for theme_name in THEMES:
        style = _build_pt_style(Config(theme=theme_name))
        for cls_name in ("bottom-toolbar", "bottom-toolbar.text", "toolbar-bar", "toolbar-accent", "toolbar-sep"):
            attrs = style.get_attrs_for_style_str(f"class:{cls_name}")
            assert attrs.reverse is not True, f"{cls_name} had reverse=True on theme {theme_name}"
            assert attrs.bgcolor and attrs.bgcolor != "default", f"{cls_name} missing dark bgcolor on {theme_name}"
