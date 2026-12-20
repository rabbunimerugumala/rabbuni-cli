"""Rich terminal UI for Rabbuni CLI — clean layout, live Markdown, code, tables, and diffs."""

from __future__ import annotations

import random
import shutil
import subprocess
from pathlib import Path
from typing import Any, Dict, List, Optional

from rich import box
from rich.align import Align
from rich.console import Console, Group
from rich.markdown import Markdown
from rich.panel import Panel
from rich.rule import Rule
from rich.table import Table
from rich.text import Text
from rich.theme import Theme as RichTheme

from . import __app_name__, __owner__, __version__
from .config import Config, Theme
from .daily import BibleVerse, format_datetime_line, get_daily_verse, get_time_greeting
from .ollama_client import ModelInfo

# Iconic Unicode block emblem mirroring assets/icon.png (> R _ + ✦)
LOGO_MARK = [
    "              ✦  ",
    " ██╗  ██████╗    ",
    "  ╚██╗██╔══██╗   ",
    "   ██║██████╔╝   ",
    "  ╔██╝██╔══██╗   ",
    " ██╔╝ ██║  ██║ ▄▄",
]

# Witty rotating loading phrases shown while waiting for the first response token
THINKING_PHRASES: List[str] = [
    "Teaching electrons to think…",
    "Bribing the CPU with extra cache…",
    "Reading the docs you skipped…",
    "Summoning clever code from RAM…",
    "Untangling nested loops…",
    "Negotiating with semicolons…",
    "Consulting the rubber duck…",
    "Pretending this is instant…",
    "Polishing pixels & brackets…",
    "Asking the coffee nicely…",
    "Turning caffeine into syntax…",
    "Shaking loose a brilliant idea…",
    "Warming up the terminal hamsters…",
    "Double-checking zero bugs (probably)…",
    "Poking the model with a stick…",
    "Sorting zeros from ones…",
    "Whispering sweet prompts to silicon…",
    "Loading wisdom… (no ads)",
    "Cooking up clean code…",
    "Herding stray parentheses…",
]


def pick_thinking_phrase(exclude: Optional[str] = None) -> str:
    """Return a funny loading phrase, avoiding immediate repeats."""
    pool = [p for p in THINKING_PHRASES if p != exclude] or THINKING_PHRASES
    return random.choice(pool)


class AnimatedThinkingLoader:
    """Smooth theme-colored spinner + shimmering phrase + bouncing gradient bar + live timer."""

    _FRAMES = ("⠋", "⠙", "⠹", "⠸", "⠼", "⠴", "⠦", "⠧", "⠇", "⠏")

    def __init__(
        self,
        theme: Theme,
        *,
        model_label: str = "",
        initial_phrase: Optional[str] = None,
        interval: float = 2.2,
    ) -> None:
        import time

        self._time = time
        self.theme = theme
        self.model_label = model_label
        self.phrase = initial_phrase or pick_thinking_phrase()
        self.interval = interval
        self.reasoning = False
        self.started_at = time.monotonic()
        self.last_swap = self.started_at

    def set_reasoning(self, active: bool) -> None:
        self.reasoning = active

    def render_frame(self, width: int, now: Optional[float] = None) -> Text:
        t = self.theme
        ts = now if now is not None else self._time.monotonic()
        elapsed = max(0.0, ts - self.started_at)

        if ts - self.last_swap >= self.interval:
            self.phrase = pick_thinking_phrase(exclude=self.phrase)
            self.last_swap = ts

        frame_idx = int(elapsed * 10) % len(self._FRAMES)
        spinner_colors = (t.primary, t.secondary, t.success)
        spinner_color = spinner_colors[(frame_idx // 3) % len(spinner_colors)]
        spinner_char = self._FRAMES[frame_idx]

        # Line 1: colorful spinner + traveling shimmer over the funny phrase + live elapsed timer
        line1 = Text()
        line1.append(f"{spinner_char} ", style=f"bold {spinner_color}")

        phrase = self.phrase
        plen = max(1, len(phrase))
        wave_pos = (elapsed * 16.0) % (plen + 10) - 5
        for idx, ch in enumerate(phrase):
            dist = abs(idx - wave_pos)
            if dist < 1.5:
                style = f"bold {t.primary}"
            elif dist < 3.2:
                style = f"bold {t.secondary}"
            elif dist < 5.0:
                style = t.success if self.reasoning else t.text
            else:
                style = f"italic {t.muted}" if self.reasoning else t.muted
            line1.append(ch, style=style)

        line1.append(f"  {elapsed:.1f}s", style=f"bold {t.success}")

        # Line 2: bouncing gradient progress bar + state badge
        is_narrow = width < 52
        bar_len = 16 if is_narrow else min(28, max(18, width // 3))
        travel = max(1, bar_len - 6)
        cycle = (elapsed * 14.0) % (travel * 2)
        head = int(cycle if cycle <= travel else (travel * 2 - cycle))

        line2 = Text()
        for pos in range(bar_len):
            rel = pos - head
            if 0 <= rel <= 5:
                if rel in (2, 3):
                    line2.append("━", style=f"bold {t.primary}")
                elif rel in (1, 4):
                    line2.append("━", style=f"bold {t.secondary}")
                else:
                    line2.append("╸", style=f"bold {t.success}")
            else:
                line2.append("─", style=t.border)

        if is_narrow:
            short_stage = "reasoning…" if self.reasoning else "thinking…"
            line2.append(f"  {short_stage}", style=t.muted)
        else:
            stage = "reasoning…" if self.reasoning else "waiting for response…"
            extra = f"  {self.model_label} · {stage}" if self.model_label else f"  {stage}"
            line2.append(extra, style=t.muted)

        return Text.assemble(line1, "\n", line2)

    def __rich_console__(self, console, options):
        yield self.render_frame(console.width or 80)


def build_rich_theme(t: Theme) -> RichTheme:
    """Build a dark-mode Rich theme so answers, headings, code, and tables follow the active palette."""
    return RichTheme(
        {
            "markdown.text": t.text,
            "markdown.paragraph": t.text,
            "markdown.h1": f"bold {t.primary}",
            "markdown.h2": f"bold {t.secondary}",
            "markdown.h3": f"bold {t.success}",
            "markdown.h4": f"bold {t.text}",
            "markdown.strong": f"bold {t.text}",
            "markdown.em": f"italic {t.toolbar_fg}",
            "markdown.code": f"bold {t.primary} on {t.toolbar_bg}",
            "markdown.code_block": t.text,
            "markdown.item.bullet": f"bold {t.primary}",
            "markdown.item.number": f"bold {t.secondary}",
            "markdown.link": f"underline {t.secondary}",
            "markdown.link_url": t.muted,
            "markdown.block_quote": f"italic {t.muted}",
            "markdown.hr": t.border,
            "table.header": f"bold {t.secondary}",
            "table.border": t.border,
        }
    )


def create_console(theme: Optional[Theme] = None) -> Console:
    if theme is None:
        return Console(highlight=False, soft_wrap=False)
    return Console(highlight=False, soft_wrap=False, theme=build_rich_theme(theme))


class TerminalUI:
    """High-craft dark-mode terminal renderer supporting live themes, Markdown, code, and tables."""

    def __init__(self, config: Config, console: Optional[Console] = None):
        self.config = config
        self.console = console or create_console(config.get_theme())

    def apply_theme(self) -> None:
        """Refresh the console's active Rich theme immediately after /theme switch."""
        if not hasattr(self.console, "file") or self.console.file is None:
            self.console = create_console(self.config.get_theme())
            return
        try:
            self.console.push_theme(build_rich_theme(self.config.get_theme()))
        except Exception:  # noqa: BLE001
            pass

    @property
    def theme(self) -> Theme:
        return self.config.get_theme()

    def build_logo(self) -> Text:
        """Render the > R _ ✦ emblem with a smooth theme gradient matching icon.png."""
        t = self.theme
        row_colors = [t.success, t.primary, t.primary, t.secondary, t.secondary, t.primary]
        text = Text()
        for idx, line in enumerate(LOGO_MARK):
            if idx:
                text.append("\n")
            if "✦" in line:
                left, right = line.split("✦", 1)
                text.append(left)
                text.append("✦", style=f"bold {t.success}")
                text.append(right)
            elif "▄▄" in line:
                left, right = line.split("▄▄", 1)
                text.append(left[:6], style=f"bold {t.primary}")
                text.append(left[6:], style=f"bold {t.secondary}")
                text.append("▄▄", style=f"bold {t.success}")
                text.append(right)
            else:
                text.append(line[:6], style=f"bold {t.primary}")
                text.append(line[6:], style=f"bold {row_colors[idx]}")
        return text

    def _live_width(self) -> int:
        """Read explicit Console width (for tests) or real live terminal width on every render."""
        explicit = getattr(self.console, "_width", None)
        if explicit is not None:
            return int(explicit)
        return shutil.get_terminal_size((self.console.width or 80, 24)).columns

    @property
    def is_mobile(self) -> bool:
        """True on narrow terminals (Termux, mobile SSH, narrow Windows Terminal panes)."""
        return self._live_width() < 58

    @property
    def is_compact(self) -> bool:
        """True on medium-narrow terminals where side-by-side panels wrap awkwardly."""
        return self._live_width() < 80

    def build_mini_logo(self) -> Text:
        """Sleek centered emblem for mobile / Termux screens."""
        t = self.theme
        return Text.assemble(
            ("╭── ", t.border),
            ("❯", f"bold {t.primary}"),
            ("R", f"bold {t.secondary}"),
            ("_", f"bold {t.success}"),
            ("  ", ""),
            ("✦", f"bold {t.success}"),
            (" ──╮", t.border),
        )

    def _build_title_line(self, *, compact: bool = False) -> Text:
        """Consistent branded title line showing full app name, version, and active user."""
        t = self.theme
        line = Text()
        line.append(f"{__app_name__.upper()}", style=f"bold {t.primary}")
        line.append(f"  v{__version__}", style=f"bold {t.secondary}")
        if compact:
            line.append(f"\nfor {self.config.owner_name}", style=t.muted)
        else:
            line.append(f"  ·  for {self.config.owner_name}", style=t.muted)
        return line

    def _build_banner_meta(
        self,
        *,
        provider_label: str,
        provider_line: str,
        mode_color: str,
        mem_label: str,
        cwd_str: str,
        pad_cols: int = 2,
        include_ctx: bool = True,
    ) -> Table:
        """Full, non-truncated metadata table shared across all screen widths."""
        t = self.theme
        meta = Table.grid(padding=(0, pad_cols))
        meta.add_column(style=f"bold {t.muted}", no_wrap=True)
        meta.add_column(overflow="fold")
        ctx_text = f"  [dim](ctx {self.config.num_ctx:,})[/dim]" if include_ctx else ""
        meta.add_row(
            "Model",
            Text.from_markup(f"[bold {t.secondary}]{self.config.model}[/]{ctx_text}"),
        )
        meta.add_row(provider_label, Text.from_markup(provider_line))
        meta.add_row(
            "Mode",
            Text.from_markup(
                f"[{mode_color}]{self.config.mode}[/]  [dim]·  theme:[/dim] [{t.primary}]{t.name}[/]  [dim]·  memory: {mem_label}[/dim]"
            ),
        )
        meta.add_row("Folder", Text(cwd_str, style=t.text))
        return meta

    def print_banner(
        self,
        *,
        ollama_online: bool,
        ollama_version: Optional[str],
        model_count: int,
        memory_loaded: bool,
    ) -> None:
        t = self.theme
        width = self._live_width()
        status_dot = f"[{t.success}]● online[/]" if ollama_online else f"[{t.warning}]○ offline[/]"
        ver_suffix = f" [dim]v{ollama_version}[/dim]" if ollama_version else ""
        mem_label = f"[{t.success}]loaded[/]" if memory_loaded else f"[{t.muted}]empty[/]"
        mode_color = t.warning if self.config.mode == "auto" else t.success

        cwd_str = str(Path.cwd())
        home_str = str(Path.home())
        if cwd_str.startswith(home_str):
            cwd_str = "~" + cwd_str[len(home_str):]

        if self.config.is_remote_api():
            provider_line = (
                f"[{t.success}]● key ready[/]  [dim]{self.config.provider} API[/dim]"
                if ollama_online
                else f"[{t.warning}]○ key missing (/key)[/]  [dim]{self.config.provider} API[/dim]"
            )
            provider_label = "Provider"
        else:
            count_word = "1 local model" if model_count == 1 else f"{model_count} local models"
            provider_line = f"{status_dot}{ver_suffix}  [dim]({count_word})[/dim]"
            provider_label = "Ollama"

        # ── Mobile / narrow layout (< 58 cols): BIG > R _ ✦ logo + resize-proof rules ──
        if self.is_mobile:
            rule_w = max(18, width - 1)
            meta = self._build_banner_meta(
                provider_label=provider_label,
                provider_line=provider_line,
                mode_color=mode_color,
                mem_label=mem_label,
                cwd_str=cwd_str,
                pad_cols=1,
                include_ctx=True,
            )
            title_line1 = Text()
            title_line1.append(f"{__app_name__.upper()}", style=f"bold {t.primary}")
            title_line1.append(f"  v{__version__}", style=f"bold {t.secondary}")
            title_line2 = Text(f"for {self.config.owner_name}", style=t.muted)

            hint = Text()
            hint.append("/help", style=f"bold {t.primary}")
            hint.append(" · ", style=t.muted)
            hint.append("@file", style=f"bold {t.primary}")
            hint.append(" · ", style=t.muted)
            hint.append("/theme", style=f"bold {t.primary}")
            hint.append(" · ", style=t.muted)
            hint.append("/provider", style=f"bold {t.primary}")
            hint.append(" · ", style=t.muted)
            hint.append("/exit", style=f"bold {t.primary}")

            self.console.print()
            self.console.print(Text("─" * rule_w, style=t.primary), no_wrap=True, overflow="crop")
            self.console.print(Align.center(self.build_logo()))
            self.console.print()
            self.console.print(Align.center(title_line1))
            self.console.print(Align.center(title_line2))
            self.console.print(Text("─" * rule_w, style=t.border), no_wrap=True, overflow="crop")
            self.console.print(meta)
            self.console.print(Text("─" * rule_w, style=t.border), no_wrap=True, overflow="crop")
            self.console.print(Align.center(hint))
            self.console.print(Text("─" * rule_w, style=t.primary), no_wrap=True, overflow="crop")
            if not ollama_online:
                if self.config.is_remote_api():
                    self.print_warning(
                        f"API key is missing for [bold]{self.config.provider}[/bold]. "
                        "Type [bold]/key[/bold] to enter it securely or run [bold]rabbuni setup[/bold]."
                    )
                else:
                    self.print_warning(
                        "Ollama server is offline. Type [bold]/start[/bold] or run [bold]ollama serve[/bold]."
                    )
            self.console.print()
            return

        # ── Compact / split-pane layout (58–79 cols): centered logo, resize-proof rules ──
        if self.is_compact:
            rule_w = max(24, width - 1)
            meta = self._build_banner_meta(
                provider_label=provider_label,
                provider_line=provider_line,
                mode_color=mode_color,
                mem_label=mem_label,
                cwd_str=cwd_str,
                pad_cols=2,
                include_ctx=True,
            )
            hint = Text(justify="center")
            hint.append("Tips: ", style=f"bold {t.muted}")
            hint.append("/help", style=f"bold {t.primary}")
            hint.append(" commands · ", style=t.muted)
            hint.append("@file", style=f"bold {t.primary}")
            hint.append(" attach · ", style=t.muted)
            hint.append("/theme", style=f"bold {t.primary}")
            hint.append(" colors · ", style=t.muted)
            hint.append("/exit", style=f"bold {t.primary}")
            hint.append(" quit", style=t.muted)

            self.console.print()
            self.console.print(Text("─" * rule_w, style=t.primary), no_wrap=True, overflow="crop")
            self.console.print(Align.center(self.build_logo()))
            self.console.print()
            self.console.print(Align.center(self._build_title_line(compact=False)))
            self.console.print(Text("─" * rule_w, style=t.border), no_wrap=True, overflow="crop")
            self.console.print(meta)
            self.console.print()
            self.console.print(hint)
            self.console.print(Text("─" * rule_w, style=t.primary), no_wrap=True, overflow="crop")
            if not ollama_online:
                if self.config.is_remote_api():
                    self.print_warning(
                        f"API key is missing for [bold]{self.config.provider}[/bold]. "
                        "Type [bold]/key[/bold] to enter it securely or run [bold]rabbuni setup[/bold]."
                    )
                else:
                    self.print_warning(
                        "Ollama server is not running right now. Type [bold]/start[/bold] to launch it "
                        "or run [bold]ollama serve[/bold] in another terminal."
                    )
            self.console.print()
            return

        # ── Wide desktop layout (>= 80 cols): full-width side-by-side banner ──
        meta = self._build_banner_meta(
            provider_label=provider_label,
            provider_line=provider_line,
            mode_color=mode_color,
            mem_label=mem_label,
            cwd_str=cwd_str,
            pad_cols=2,
            include_ctx=True,
        )
        hint = Text.assemble(
            ("\nTips: ", f"bold {t.muted}"),
            ("/help", f"bold {t.primary}"),
            (" commands · ", t.muted),
            ("@file", f"bold {t.primary}"),
            (" attach · ", t.muted),
            ("Esc+Enter", f"bold {t.primary}"),
            (" newline · ", t.muted),
            ("/theme", f"bold {t.primary}"),
            (" colors · ", t.muted),
            ("/exit", f"bold {t.primary}"),
            (" quit", t.muted),
        )

        divider_len = max(36, min(60, width - 30))
        header_group = Group(
            self._build_title_line(compact=False),
            Text("─" * divider_len, style=t.border),
        )
        right_col = Group(header_group, meta, hint)

        grid = Table.grid(padding=(0, 3), expand=True)
        grid.add_column(justify="left", vertical="middle", no_wrap=True)
        grid.add_column(justify="left", ratio=1)
        grid.add_row(self.build_logo(), right_col)

        panel = Panel(
            grid,
            border_style=t.border,
            box=box.ROUNDED,
            padding=(1, 2),
        )
        self.console.print()
        self.console.print(panel)
        if not ollama_online:
            if self.config.is_remote_api():
                self.print_warning(
                    f"API key is missing for [bold]{self.config.provider}[/bold]. "
                    "Type [bold]/key[/bold] to enter it securely or run [bold]rabbuni setup[/bold]."
                )
            else:
                self.print_warning(
                    "Ollama server is not running right now. Type [bold]/start[/bold] to launch it "
                    "or run [bold]ollama serve[/bold] in another terminal."
                )
        self.console.print()

    def render_markdown(self, content: str) -> Markdown:
        return Markdown(content, code_theme=self.theme.code_theme, hyperlinks=True)

    def render_response_panel(self, content: str, *, streaming: bool = False) -> Panel:
        """Render an assistant answer inside a sleek rounded card matching the active theme."""
        t = self.theme
        status = f" [{t.muted}]· streaming…[/]" if streaming else ""
        title = f"[bold {t.primary}]✦[/] [bold {t.secondary}]rabbuni[/]{status}"
        subtitle = (
            f"[{t.muted}]{self.config.model}[/]"
            if self.is_mobile
            else f"[{t.muted}]{self.config.provider}:{self.config.model}[/]"
        )
        return Panel(
            self.render_markdown(content),
            title=title,
            title_align="left",
            subtitle=subtitle,
            subtitle_align="right",
            border_style=t.primary if streaming else t.border,
            box=box.ROUNDED,
            padding=(0, 1) if self.is_mobile else (1, 2),
        )

    def render_turn_card(
        self,
        *,
        user_prompt: str,
        assistant_content: str = "",
        thinking_renderable: Any = None,
        streaming: bool = False,
        tok_per_sec: float = 0.0,
        elapsed: float = 0.0,
        steps: int = 1,
    ) -> Panel:
        """Render a unified Q&A card with BOTH the full prompt and full answer inside one box."""
        t = self.theme
        body_parts: List[Any] = [Text(user_prompt.strip(), style=t.text)]
        body_parts.append(Rule(style=t.border, characters="─"))

        header = Text()
        header.append("✦ ", style=f"bold {t.primary}")
        header.append("rabbuni", style=f"bold {t.secondary}")
        if streaming:
            header.append("  · streaming…", style=f"italic {t.primary}")
        body_parts.append(header)

        if assistant_content.strip():
            body_parts.append(Text(""))
            body_parts.append(self.render_markdown(assistant_content))
        elif thinking_renderable is not None:
            body_parts.append(Text(""))
            body_parts.append(thinking_renderable)

        model_tag = self.config.model if self.is_mobile else f"{self.config.provider}:{self.config.model}"
        sub_parts: List[str] = [model_tag]
        if tok_per_sec > 0:
            sub_parts.append(f"{tok_per_sec:.1f} tok/s")
        if elapsed > 0:
            sub_parts.append(f"{elapsed:.1f}s")
        if steps > 1:
            sub_parts.append(f"{steps} steps")
        subtitle = f"[{t.muted}]{' · '.join(sub_parts)}[/]"

        if self.is_mobile:
            rule_w = max(16, self._live_width() - 1)
            lines: List[Any] = [
                Text.assemble(("╭─ ", t.border), ("● you", f"bold {t.primary}")),
                Text(f"│ {user_prompt.strip()}", style=t.text),
                Text("─" * rule_w, style=t.border),
                header,
            ]
            if assistant_content.strip():
                lines.append(self.render_markdown(assistant_content))
            elif thinking_renderable is not None:
                lines.append(thinking_renderable)
            lines.append(Text.assemble(("╰─ ", t.border), (" · ".join(sub_parts), t.muted)))
            return Group(*lines)

        return Panel(
            Group(*body_parts),
            title=f"[bold {t.primary}]● you[/]",
            title_align="left",
            subtitle=subtitle,
            subtitle_align="right",
            border_style=t.primary if streaming else t.secondary,
            box=box.ROUNDED,
            padding=(0, 2),
        )

    def print_prompt_rule(self) -> None:
        """Draw a subtle themed divider matching the current terminal width."""
        t = self.theme
        cols = max(10, self._live_width() - 1)
        self.console.print(Text("─" * cols, style=t.border), no_wrap=True, overflow="crop")

    def erase_last_lines(self, count: int = 1) -> None:
        """Erase the last N printed lines cleanly on VT100-capable terminals (removes temp rule)."""
        if count <= 0:
            return
        file = getattr(self.console, "file", None)
        if file is None or not getattr(file, "isatty", lambda: False)():
            return
        try:
            file.write("\x1b[1A\x1b[2K" * count)
            file.flush()
        except OSError:
            pass

    def print_user_message(self, content: str) -> None:
        """Render the submitted question in a crisp rounded box linked visually to its answer."""
        t = self.theme
        cleaned = content.strip()
        if not cleaned:
            return
        panel = Panel(
            Text(cleaned, style=t.text),
            title=f"[bold {t.primary}]● you[/]",
            title_align="left",
            border_style=t.primary,
            box=box.ROUNDED,
            padding=(0, 1),
        )
        self.console.print(panel)
        self.console.print()

    def print_assistant_header(self) -> None:
        t = self.theme
        self.console.print(
            Text.assemble(
                ("✦ ", f"bold {t.primary}"),
                ("rabbuni", f"bold {t.secondary}"),
            )
        )

    def print_assistant_footer(self, *, tok_per_sec: float, elapsed: float, steps: int) -> None:
        t = self.theme
        parts = [self.config.model]
        if tok_per_sec > 0:
            parts.append(f"{tok_per_sec:.1f} tok/s")
        parts.append(f"{elapsed:.1f}s")
        if steps > 1:
            parts.append(f"{steps} steps")
        self.console.print(f"[{t.muted}]  {' · '.join(parts)}[/]")
        self.console.print()

    def print_thinking(self, thinking: str) -> None:
        t = self.theme
        cleaned = thinking.strip()
        if not cleaned:
            return
        if len(cleaned) > 1200:
            cleaned = cleaned[:1200] + "\n... (thinking truncated)"
        self.console.print(
            Panel(
                Text(cleaned, style=f"italic {t.muted}"),
                title=f"[{t.muted}]reasoning[/]",
                title_align="left",
                border_style=t.border,
                box=box.ROUNDED,
                padding=(0, 1),
            )
        )

    def print_tool_start(self, name: str, args: Dict[str, Any]) -> None:
        t = self.theme
        formatted_args = ", ".join(f"{k}={_short_val(v)}" for k, v in args.items())
        line = Text()
        line.append("  ╭─ ", style=t.border)
        line.append("▸ ", style=f"bold {t.primary}")
        line.append(name, style=f"bold {t.secondary}")
        if formatted_args:
            line.append(f"  {formatted_args}", style=t.muted)
        self.console.print(line)

    def print_tool_diff(self, diff_text: str) -> None:
        t = self.theme
        if not diff_text:
            return
        styled = Text()
        for idx, line in enumerate(diff_text.splitlines()):
            if idx:
                styled.append("\n")
            if line.startswith("+++") or line.startswith("---"):
                styled.append(line, style=f"bold {t.muted}")
            elif line.startswith("@@"):
                styled.append(line, style=f"bold {t.primary}")
            elif line.startswith("+"):
                styled.append(line, style=t.success)
            elif line.startswith("-"):
                styled.append(line, style=t.error)
            else:
                styled.append(line, style=t.muted)
        self.console.print(
            Panel(
                styled,
                title=f"[{t.warning}]proposed diff[/]",
                title_align="left",
                border_style=t.border,
                box=box.ROUNDED,
                padding=(0, 1),
            )
        )

    def print_tool_result(self, summary: str, ok: bool = True) -> None:
        t = self.theme
        icon = "✓" if ok else "✗"
        color = t.success if ok else t.error
        line = Text()
        line.append("  ╰─ ", style=t.border)
        line.append(f"{icon} ", style=f"bold {color}")
        line.append(summary, style=t.muted if ok else t.error)
        self.console.print(line)

    def print_info(self, message: str) -> None:
        t = self.theme
        self.console.print(f"[{t.primary}]ℹ[/] {message}")

    def print_success(self, message: str) -> None:
        t = self.theme
        self.console.print(f"[{t.success}]✓[/] {message}")

    def print_warning(self, message: str) -> None:
        t = self.theme
        self.console.print(f"[{t.warning}]⚠[/] {message}")

    def print_error(self, message: str) -> None:
        t = self.theme
        self.console.print(
            Panel(
                Text(message, style=t.error),
                title=f"[bold {t.error}]error[/]",
                title_align="left",
                border_style=t.error,
                box=box.ROUNDED,
                padding=(0, 1),
            )
        )

    def print_daily_greeting(
        self,
        *,
        verse: Optional[BibleVerse] = None,
        randomize: bool = False,
        now=None,
    ) -> None:
        """Render a warm time-aware greeting, live date/time, wish, and daily Bible verse."""
        t = self.theme
        headline, wish = get_time_greeting(self.config.owner_name, now=now)
        dt_line = format_datetime_line(now=now)
        chosen = verse or get_daily_verse(now=now, randomize=randomize)

        body = Text()
        body.append(dt_line, style=t.muted)
        body.append(f"\n\n{wish}", style=t.text)
        body.append(f'\n\n"{chosen.text}"', style=f"italic {t.toolbar_fg}")
        body.append(f"\n— {chosen.reference}", style=f"bold {t.secondary}")

        if self.is_mobile:
            rule_w = max(18, self._live_width() - 1)
            header = Text.assemble(("✦ ", f"bold {t.success}"), (headline, f"bold {t.primary}"))
            self.console.print(header)
            self.console.print(body)
            self.console.print(Text("─" * rule_w, style=t.border), no_wrap=True, overflow="crop")
            self.console.print()
            return

        self.console.print(
            Panel(
                body,
                title=f"[bold {t.success}]✦[/] [bold {t.primary}]{headline}[/]",
                title_align="left",
                border_style=t.border,
                box=box.ROUNDED,
                padding=(0, 2),
            )
        )
        self.console.print()

    def print_help_table(self) -> None:
        t = self.theme
        rows = [
            ("/help", "Show this commands & shortcuts table"),
            ("/models", "List available models (local Ollama or active API)"),
            ("/model <name>", "Switch the active model"),
            ("/provider [name]", "Switch backend: ollama | google | openai_compat"),
            ("/url [base_url]", "View or set custom API base URL live"),
            ("/key [clear]", "Set, view (masked), or clear your API key securely"),
            ("/start", "Start the local Ollama server if it is offline"),
            ("/tools", "Show all agent tools and approval rules"),
            ("/plan", "Show the current live task checklist"),
            ("/skills", "List reusable on-demand Markdown skills"),
            ("/skill <name|new <n>>", "Load a skill or create a new template"),
            ("/init", "Create starter RABBUNI.md project rules here"),
            ("/compact", "Summarize older turns to free context space"),
            ("/mode <ask|auto>", "Toggle confirmation prompts (ask or auto-approve)"),
            ("/theme <name>", "Switch color theme: ocean, emerald, amber, rose"),
            ("/textcolor <color|reset>", "Customize output body text color"),
            ("/banner", "Redraw startup banner to fit resized terminal"),
            ("/verse [random]", "Show today's daily Bible verse (or a random one)"),
            ("/greeting <on|off>", "Toggle the startup greeting & daily verse"),
            ("/memory [add <text>|clear]", "View, add to, or clear personal MEMORY.md"),
            ("/save [name]", "Save the current conversation session"),
            ("/load <name>", "Load a previously saved session"),
            ("/sessions", "List saved conversation sessions"),
            ("/export [file.md]", "Export the current conversation to Markdown"),
            ("/undo", "Remove the last turn from conversation history"),
            ("/retry", "Re-run your last prompt (great after /model switch)"),
            ("/diff", "Show git status and diff summary for current repo"),
            ("/update", "Pull the latest Rabbuni CLI updates from GitHub"),
            ("/setup", "Run the interactive setup wizard"),
            ("/status", "Show session stats, model, context, and system info"),
            ("/copy [code]", "Copy the last response (or only last code block)"),
            ("/clear", "Clear current conversation messages"),
            ("/exit", "Exit Rabbuni CLI (also Ctrl+D or 'quit')"),
            ("@path/to/file", "Attach a file's contents directly inside your prompt"),
            ("Esc + Enter", "Insert a new line for multi-line prompts"),
        ]
        if self.is_mobile:
            lines = Text()
            for idx, (cmd, desc) in enumerate(rows):
                if idx:
                    lines.append("\n")
                lines.append(cmd, style=f"bold {t.primary}")
                lines.append(f"\n  {desc}", style=t.muted)
            self.console.print(
                Panel(lines, title=f"[bold {t.primary}]Commands[/]", border_style=t.border, box=box.ROUNDED, padding=(0, 1))
            )
            self.console.print()
            return

        table = Table(
            title=f"[bold {t.primary}]Commands & Shortcuts[/]",
            box=box.ROUNDED,
            border_style=t.border,
            header_style=f"bold {t.secondary}",
            show_edge=True,
            pad_edge=True,
        )
        table.add_column("Command", style=f"bold {t.primary}", no_wrap=not self.is_compact)
        table.add_column("Description", style=t.text, overflow="fold")
        for cmd, desc in rows:
            table.add_row(cmd, desc)
        self.console.print(table)
        self.console.print()

    def print_models_table(self, models: List[ModelInfo], active_model: str) -> None:
        t = self.theme
        if not models:
            self.print_warning("No Ollama models found. Install one with: [bold]ollama pull qwen2.5:7b[/bold]")
            return

        if self.is_mobile:
            lines = Text()
            for idx, m in enumerate(models):
                if idx:
                    lines.append("\n")
                mark = "● " if m.name == active_model else "· "
                mark_color = t.success if m.name == active_model else t.muted
                lines.append(mark, style=f"bold {mark_color}")
                lines.append(m.name, style=f"bold {t.primary}")
                lines.append(f" ({m.size_human} · {m.source})", style=t.muted)
            self.console.print(
                Panel(lines, title=f"[bold {t.primary}]Models[/]", border_style=t.border, box=box.ROUNDED, padding=(0, 1))
            )
            self.console.print()
            return

        table = Table(
            title=f"[bold {t.primary}]Installed Ollama Models[/]",
            box=box.ROUNDED,
            border_style=t.border,
            header_style=f"bold {t.secondary}",
        )
        table.add_column("Active", justify="center", width=6)
        table.add_column("Model", style=f"bold {t.primary}")
        table.add_column("Size", justify="right")
        if not self.is_compact:
            table.add_column("Params", justify="right")
            table.add_column("Quant")
            table.add_column("Family")
        table.add_column("Source", style=t.muted)

        for m in models:
            marker = f"[{t.success}]●[/]" if m.name == active_model else f"[{t.muted}]·[/]"
            if self.is_compact:
                table.add_row(marker, m.name, m.size_human, m.source)
            else:
                table.add_row(
                    marker,
                    m.name,
                    m.size_human,
                    m.parameter_size or "—",
                    m.quantization or "—",
                    m.family or "—",
                    m.source,
                )
        self.console.print(table)
        self.console.print()

    def print_tools_table(self, tools: Dict[str, Any], always_allowed: set[str]) -> None:
        t = self.theme
        if self.is_mobile:
            lines = Text()
            for idx, spec in enumerate(tools.values()):
                if idx:
                    lines.append("\n")
                is_auto = self.config.mode == "auto" or not spec.requires_approval
                badge = "auto" if is_auto else "ask"
                lines.append(spec.name, style=f"bold {t.primary}")
                lines.append(f" [{badge}]", style=t.success if is_auto else t.warning)
                lines.append(f"\n  {spec.description}", style=t.muted)
            self.console.print(
                Panel(lines, title=f"[bold {t.primary}]Tools[/]", border_style=t.border, box=box.ROUNDED, padding=(0, 1))
            )
            self.console.print()
            return

        table = Table(
            title=f"[bold {t.primary}]Available Agent Tools[/]",
            box=box.ROUNDED,
            border_style=t.border,
            header_style=f"bold {t.secondary}",
        )
        table.add_column("Tool", style=f"bold {t.primary}", no_wrap=not self.is_compact)
        if not self.is_compact:
            table.add_column("Category", style=t.muted)
        table.add_column("Approval")
        table.add_column("Description", overflow="fold")

        for spec in tools.values():
            if self.config.mode == "auto" or not spec.requires_approval:
                appr = f"[{t.success}]auto[/]"
            elif any(k == spec.name or k.startswith(f"{spec.name}:") for k in always_allowed):
                appr = f"[{t.success}]allowed (session)[/]"
            else:
                appr = f"[{t.warning}]ask[/]"
            if self.is_compact:
                table.add_row(spec.name, appr, spec.description)
            else:
                table.add_row(spec.name, spec.category, appr, spec.description)
        self.console.print(table)
        self.console.print()

    def print_sessions_table(self, sessions: List[Dict[str, Any]]) -> None:
        t = self.theme
        if not sessions:
            self.print_info("No saved sessions yet. Use [bold]/save my-session[/bold] to save one.")
            return
        if self.is_mobile:
            lines = Text()
            for idx, s in enumerate(sessions):
                if idx:
                    lines.append("\n")
                lines.append(s["name"], style=f"bold {t.primary}")
                lines.append(f" ({s['turns']}t · {s['model'] or '—'})", style=t.muted)
            self.console.print(
                Panel(lines, title=f"[bold {t.primary}]Sessions[/]", border_style=t.border, box=box.ROUNDED, padding=(0, 1))
            )
            self.console.print()
            return

        table = Table(
            title=f"[bold {t.primary}]Saved Sessions[/]",
            box=box.ROUNDED,
            border_style=t.border,
            header_style=f"bold {t.secondary}",
        )
        table.add_column("Name", style=f"bold {t.primary}")
        table.add_column("Model")
        table.add_column("Turns", justify="right")
        if not self.is_compact:
            table.add_column("Saved At", style=t.muted)
        for s in sessions:
            if self.is_compact:
                table.add_row(s["name"], s["model"] or "—", str(s["turns"]))
            else:
                table.add_row(s["name"], s["model"] or "—", str(s["turns"]), s["saved_at"] or "—")
        self.console.print(table)
        self.console.print()

    def print_status_table(self, rows: List[tuple[str, str]], title: str = "Session Status") -> None:
        t = self.theme
        if self.is_mobile:
            lines = Text()
            for idx, (key, val) in enumerate(rows):
                if idx:
                    lines.append("\n")
                lines.append(f"{key}: ", style=f"bold {t.secondary}")
                lines.append_text(Text.from_markup(val))
            self.console.print(
                Panel(lines, title=f"[bold {t.primary}]{title}[/]", border_style=t.border, box=box.ROUNDED, padding=(0, 1))
            )
            self.console.print()
            return

        table = Table(
            title=f"[bold {t.primary}]{title}[/]",
            box=box.ROUNDED,
            border_style=t.border,
            header_style=f"bold {t.secondary}",
        )
        table.add_column("Setting", style=f"bold {t.secondary}", no_wrap=True)
        table.add_column("Value", overflow="fold")
        for key, val in rows:
            table.add_row(key, val)
        self.console.print(table)
        self.console.print()

    def print_plan(self, steps: List[Dict[str, str]]) -> None:
        """Render a live colored task checklist inside the terminal."""
        t = self.theme
        if not steps:
            self.print_info("No active plan right now.")
            return
        glyphs = {
            "done": ("✓", t.success),
            "in_progress": ("▸", t.primary),
            "pending": ("○", t.muted),
            "failed": ("✗", t.error),
        }
        lines = Text()
        for idx, item in enumerate(steps):
            if idx:
                lines.append("\n")
            status = str(item.get("status") or "pending").lower()
            title = str(item.get("title") or "").strip()
            icon, color = glyphs.get(status, ("○", t.muted))
            lines.append(f" {icon} ", style=f"bold {color}")
            style = t.text if status == "in_progress" else (t.muted if status == "done" else t.toolbar_fg)
            lines.append(title, style=f"bold {style}" if status == "in_progress" else style)
        done_count = sum(1 for s in steps if str(s.get("status") or "").lower() == "done")
        self.console.print(
            Panel(
                lines,
                title=f"[bold {t.primary}]Plan[/] [dim]({done_count}/{len(steps)} done)[/dim]",
                title_align="left",
                border_style=t.border,
                box=box.ROUNDED,
                padding=(0, 1),
            )
        )

    def print_skills_table(self, skills: List[Dict[str, str]]) -> None:
        t = self.theme
        if not skills:
            self.print_info("No skills found. Create one with: [bold]/skill new <name>[/bold]")
            return
        if self.is_mobile:
            lines = Text()
            for idx, s in enumerate(skills):
                if idx:
                    lines.append("\n")
                lines.append(s["name"], style=f"bold {t.primary}")
                if s.get("summary"):
                    lines.append(f"\n  {s['summary']}", style=t.muted)
            self.console.print(
                Panel(lines, title=f"[bold {t.primary}]Skills[/]", border_style=t.border, box=box.ROUNDED, padding=(0, 1))
            )
            self.console.print()
            return

        table = Table(
            title=f"[bold {t.primary}]Installed Skills[/]",
            box=box.ROUNDED,
            border_style=t.border,
            header_style=f"bold {t.secondary}",
        )
        table.add_column("Skill", style=f"bold {t.primary}", no_wrap=True)
        table.add_column("Summary", style=t.text, overflow="fold")
        for s in skills:
            table.add_row(s["name"], s.get("summary") or "—")
        self.console.print(table)
        self.console.print()

    def ask_approval(self, tool_name: str, summary: str) -> str:
        """Ask user: 'y' allow once, 'a' always allow for session, 'n' deny."""
        t = self.theme
        prompt = Text()
        prompt.append("  Allow ", style=t.warning)
        prompt.append(tool_name, style=f"bold {t.secondary}")
        if summary:
            prompt.append(f" ({summary})", style=t.muted)
        prompt.append("? ", style=t.warning)
        prompt.append("[y]", style=f"bold {t.success}")
        prompt.append(" yes  ", style=t.muted)
        prompt.append("[a]", style=f"bold {t.primary}")
        prompt.append(" always (session)  ", style=t.muted)
        prompt.append("[N]", style=f"bold {t.error}")
        prompt.append(" no: ", style=t.muted)
        self.console.print(prompt, end="")
        try:
            answer = input().strip().lower()
        except (EOFError, KeyboardInterrupt):
            self.console.print()
            return "n"
        if answer in ("y", "yes"):
            return "y"
        if answer in ("a", "always"):
            return "a"
        return "n"


def copy_to_clipboard(text: str) -> bool:
    """Copy text to the system clipboard using native OS utilities."""
    if not text:
        return False
    try:
        if shutil.which("powershell"):
            proc = subprocess.run(
                ["powershell", "-NoProfile", "-Command", "Set-Clipboard -Value ([Console]::In.ReadToEnd())"],
                input=text,
                text=True,
                encoding="utf-8",
                capture_output=True,
                timeout=5,
            )
            return proc.returncode == 0
        if shutil.which("pbcopy"):
            subprocess.run(["pbcopy"], input=text, text=True, check=True, timeout=5)
            return True
        if shutil.which("xclip"):
            subprocess.run(["xclip", "-selection", "clipboard"], input=text, text=True, check=True, timeout=5)
            return True
    except (OSError, subprocess.SubprocessError):
        return False
    return False


def extract_last_code_block(markdown_text: str) -> str:
    """Return the contents of the last fenced Markdown code block, or empty string."""
    import re

    if not markdown_text:
        return ""
    matches = re.findall(r"```[^\n`]*\r?\n(.*?)```", markdown_text, flags=re.DOTALL)
    return matches[-1].rstrip() if matches else ""


def _short_val(value: Any, limit: int = 56) -> str:
    text = repr(value) if not isinstance(value, str) else f'"{value}"'
    text = text.replace("\n", "\\n")
    if len(text) > limit:
        return text[: limit - 3] + "..."
    return text
