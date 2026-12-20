"""Tests for daily time-aware greeting, wishes, date/time formatting, and Bible verses."""

from datetime import datetime
from io import StringIO

from rich.console import Console

from rabbuni_cli.config import Config
from rabbuni_cli.daily import DAILY_VERSES, format_datetime_line, get_daily_verse, get_time_greeting
from rabbuni_cli.ui import TerminalUI, build_rich_theme


def test_time_aware_greetings() -> None:
    h, w = get_time_greeting("Rabbuni Merugumala", datetime(2026, 12, 19, 8, 15))
    assert h == "Good Morning, Rabbuni!" and "morning" in w.lower()

    h, w = get_time_greeting("Rabbuni", datetime(2026, 12, 19, 14, 0))
    assert h == "Good Afternoon, Rabbuni!"

    h, w = get_time_greeting("Rabbuni", datetime(2026, 12, 19, 19, 30))
    assert h == "Good Evening, Rabbuni!"

    h, w = get_time_greeting("Rabbuni", datetime(2026, 12, 19, 23, 50))
    assert h == "Good Night, Rabbuni!"


def test_daily_verses_and_datetime() -> None:
    assert len(DAILY_VERSES) >= 30
    refs = [v.reference for v in DAILY_VERSES]
    assert len(refs) == len(set(refs))

    v1 = get_daily_verse(datetime(2026, 12, 19, 9, 0))
    v2 = get_daily_verse(datetime(2026, 12, 20, 9, 0))
    assert v1 != v2
    assert v1 == get_daily_verse(datetime(2026, 12, 19, 22, 0))

    dt_line = format_datetime_line(datetime(2026, 12, 19, 9, 5))
    assert "Saturday" in dt_line and "2026" in dt_line


def test_daily_greeting_renders_on_mobile_and_desktop() -> None:
    cfg = Config(owner_name="Rabbuni Merugumala", theme="rose")
    for width in (42, 88):
        buf = StringIO()
        ui = TerminalUI(cfg, console=Console(file=buf, width=width, theme=build_rich_theme(cfg.get_theme())))
        ui.print_daily_greeting(now=datetime(2026, 12, 19, 8, 30))
        out = buf.getvalue()
        assert "Good Morning, Rabbuni!" in out
        assert "December 19, 2026" in out
        assert "—" in out
        assert all(len(line) <= width for line in out.splitlines())


def test_greeting_defaults_separate_from_chat() -> None:
    cfg = Config()
    assert cfg.show_daily_greeting is False
