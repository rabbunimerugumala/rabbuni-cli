"""Core tool-calling agent loop powered by Ollama with live Rich streaming."""

from __future__ import annotations

import json
import re
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Set, Tuple

from rich.live import Live
from rich.spinner import Spinner
from rich.text import Text

from .config import Config
from .memory import load_memory, load_project_rules, load_skill
from .ollama_client import OllamaClient, OllamaError
from .tools import (
    ToolSpec,
    approval_key,
    build_default_tools,
    format_plan_summary,
    preview_tool_diff,
    summarize_result,
)
from .ui import TerminalUI, pick_thinking_phrase

FILE_MENTION_RE = re.compile(r"(?<![\w/\\])@([A-Za-z0-9_.\-/\\]+)")
MAX_MENTION_BYTES = 32_000


@dataclass
class AgentStats:
    """Cumulative session statistics."""

    turns: int = 0
    tool_calls: int = 0
    last_eval_tokens: int = 0
    last_tok_per_sec: float = 0.0
    last_elapsed: float = 0.0
    total_eval_tokens: int = 0
    last_response: str = ""
    last_user_prompt: str = ""
    always_allowed: Set[str] = field(default_factory=set)


def expand_file_mentions(prompt: str, cwd: Optional[Path] = None) -> Tuple[str, List[str]]:
    """Expand `@relative/path` mentions by appending file contents safely."""
    base = cwd or Path.cwd()
    attached: List[str] = []
    blocks: List[str] = []

    for match in FILE_MENTION_RE.finditer(prompt):
        raw = match.group(1).rstrip(".,;:!?)")
        candidate = Path(raw).expanduser()
        target = candidate if candidate.is_absolute() else (base / candidate)
        if not target.exists() or not target.is_file():
            continue
        if str(raw) in attached:
            continue
        try:
            content = target.read_text(encoding="utf-8", errors="replace")
        except OSError:
            continue
        if len(content.encode("utf-8")) > MAX_MENTION_BYTES:
            content = content[:MAX_MENTION_BYTES] + "\n... [truncated]"
        ext = target.suffix.lstrip(".") or "text"
        blocks.append(f"\n\n### Attached file: `{raw}`\n```{ext}\n{content}\n```")
        attached.append(raw)

    if not blocks:
        return prompt, []
    return prompt + "".join(blocks), attached


def estimate_tokens(messages: List[Dict[str, Any]]) -> int:
    """Fast rough token estimator (~4 chars per token)."""
    total_chars = 0
    for msg in messages:
        total_chars += len(str(msg.get("content") or ""))
        if msg.get("tool_calls"):
            total_chars += len(json.dumps(msg["tool_calls"]))
    return max(1, total_chars // 4)


class RabbuniAgent:
    """Stateful local CLI agent combining Ollama tool-calling + Rich live streaming."""

    def __init__(
        self,
        config: Config,
        client: Optional[OllamaClient] = None,
        ui: Optional[TerminalUI] = None,
        tools: Optional[Dict[str, ToolSpec]] = None,
        approval_callback: Optional[Callable[[str, str], str]] = None,
    ):
        self.config = config
        self.client = client or OllamaClient(base_url=config.ollama_url, timeout=config.timeout_seconds)
        self.ui = ui or TerminalUI(config)
        self.tools = tools if tools is not None else build_default_tools()
        self.approval_callback = approval_callback or self.ui.ask_approval
        self.messages: List[Dict[str, Any]] = []
        self.plan: List[Dict[str, str]] = []
        self.active_skills: List[str] = []
        self.stats = AgentStats()
        self._tool_support_disabled_for: Set[str] = set()
        if tools is None:
            self._register_agent_tools()

    def _register_agent_tools(self) -> None:
        """Attach stateful tools bound to this agent (update_plan & delegate_task)."""
        self.tools["update_plan"] = ToolSpec(
            name="update_plan",
            description="Show or update a live step-by-step task checklist in the user's terminal.",
            category="workflow",
            requires_approval=False,
            func=self._tool_update_plan,
            parameters={
                "type": "object",
                "properties": {
                    "steps": {
                        "type": "array",
                        "description": "Ordered list of {title, status} items.",
                        "items": {
                            "type": "object",
                            "properties": {
                                "title": {"type": "string"},
                                "status": {
                                    "type": "string",
                                    "enum": ["pending", "in_progress", "done", "failed"],
                                },
                            },
                            "required": ["title", "status"],
                        },
                    }
                },
                "required": ["steps"],
            },
        )
        self.tools["delegate_task"] = ToolSpec(
            name="delegate_task",
            description=(
                "Run an isolated read-only helper sub-agent on a focused subtask "
                "(research, code inspection, or summarization) without cluttering the main chat."
            ),
            category="workflow",
            requires_approval=False,
            func=self.run_subtask,
            parameters={
                "type": "object",
                "properties": {
                    "task": {
                        "type": "string",
                        "description": "Clear instructions for the helper sub-agent.",
                    }
                },
                "required": ["task"],
            },
        )

    def _tool_update_plan(self, steps: List[Dict[str, str]]) -> str:
        valid = {"pending", "in_progress", "done", "failed"}
        normalized: List[Dict[str, str]] = []
        for item in steps or []:
            if not isinstance(item, dict):
                continue
            title = str(item.get("title") or "").strip()
            status = str(item.get("status") or "pending").strip().lower()
            if status not in valid:
                status = "pending"
            if title:
                normalized.append({"title": title, "status": status})
        self.plan = normalized
        self.ui.print_plan(self.plan)
        return format_plan_summary(self.plan)

    def run_subtask(self, task: str) -> str:
        """Delegate a read-only subtask to an isolated helper agent with fresh context."""
        cleaned_task = str(task or "").strip()
        if not cleaned_task:
            return "Error: Sub-agent task cannot be empty."
        readonly_names = {
            "list_dir",
            "read_file",
            "search_files",
            "system_info",
            "get_system_health",
            "list_processes",
            "fetch_url",
            "web_search",
            "load_skill",
        }
        sub_tools = {k: v for k, v in self.tools.items() if k in readonly_names}
        sub_cfg = Config(
            provider=self.config.provider,
            ollama_url=self.config.ollama_url,
            api_base_url=self.config.api_base_url,
            api_key=self.config.api_key,
            model=self.config.model,
            temperature=self.config.temperature,
            num_ctx=self.config.num_ctx,
            max_steps=min(6, self.config.max_steps),
            theme=self.config.theme,
            text_color=self.config.text_color,
            mode="auto",
            show_thinking=False,
            owner_name=self.config.owner_name,
            system_prompt=(
                "You are a focused read-only helper sub-agent inside Rabbuni CLI. "
                "Investigate the requested task concisely and return only the key findings."
            ),
            timeout_seconds=self.config.timeout_seconds,
        )
        # Silence noisy nested UI banners by using a quiet StringIO console
        from io import StringIO

        from rich.console import Console

        quiet_ui = TerminalUI(sub_cfg, console=Console(file=StringIO(), width=100))
        helper = RabbuniAgent(config=sub_cfg, client=self.client, ui=quiet_ui, tools=sub_tools)
        try:
            result = helper.run_turn(cleaned_task, live_stream=False)
            return result.strip() or "(sub-agent returned no text)"
        except OllamaError as exc:
            return f"Error running sub-agent: {exc}"

    def load_skill_into_session(self, name: str) -> str:
        """Load a named skill's instructions into the active session context."""
        content = load_skill(name)
        self.messages.append(
            {
                "role": "user",
                "content": f"[Active Skill: {name}]\nFollow these specialized instructions for upcoming tasks:\n\n{content}",
            }
        )
        self.messages.append(
            {
                "role": "assistant",
                "content": f"Loaded skill `{name}` and ready to apply its instructions.",
            }
        )
        if name not in self.active_skills:
            self.active_skills.append(name)
        return content

    def compact_context(self, keep_recent: int = 4) -> Tuple[int, int, bool]:
        """Summarize older turns to shrink context usage while preserving recent messages."""
        before = estimate_tokens(self.messages)
        if len(self.messages) <= keep_recent + 2:
            return before, before, False

        older = self.messages[:-keep_recent]
        recent = self.messages[-keep_recent:]
        transcript_lines = []
        for msg in older:
            role = msg.get("role", "user")
            content = str(msg.get("content") or "").strip()
            if content:
                transcript_lines.append(f"{role.upper()}: {content[:500]}")
        transcript = "\n".join(transcript_lines)[-12_000:]

        summary_text = ""
        used_model = False
        try:
            chunks = self.client.chat_stream(
                model=self.config.model,
                messages=[
                    {
                        "role": "system",
                        "content": (
                            "Summarize the key facts, decisions, file paths, and open tasks from this "
                            "conversation in concise bullet points. Preserve technical details."
                        ),
                    },
                    {"role": "user", "content": transcript},
                ],
                tools=None,
                options=self._build_options(),
            )
            parts = [c.content for c in chunks if c.content]
            summary_text = "".join(parts).strip()
            used_model = bool(summary_text)
        except OllamaError:
            summary_text = ""

        if not summary_text:
            # Deterministic fallback when model is offline or fails
            user_points = [
                f"- User asked: {str(m.get('content') or '').strip()[:140]}"
                for m in older
                if m.get("role") == "user"
            ]
            summary_text = "\n".join(user_points[-10:]) or "Previous turns compacted."

        self.messages = [
            {
                "role": "user",
                "content": f"[Compacted Conversation Summary]\n{summary_text}",
            },
            {
                "role": "assistant",
                "content": "Understood — I have the compacted summary and will continue from here.",
            },
            *recent,
        ]
        after = estimate_tokens(self.messages)
        return before, after, used_model

    def build_system_message(self) -> Dict[str, str]:
        parts = [self.config.effective_system_prompt()]
        parts.append(f"\nCurrent working directory: {Path.cwd()}")
        rules, rules_path = load_project_rules()
        if rules and rules_path is not None:
            parts.append(f"\nProject Rules ({rules_path.name}):\n{rules}")
        memory = load_memory()
        if memory:
            parts.append(f"\nPersonal Memory (~/.rabbuni/MEMORY.md):\n{memory}")
        return {"role": "system", "content": "\n".join(parts)}

    def reset(self) -> None:
        self.messages.clear()
        self.plan.clear()
        self.active_skills.clear()
        self.stats.turns = 0
        self.stats.last_response = ""
        self.stats.last_user_prompt = ""

    def undo_last_turn(self) -> bool:
        """Remove the most recent user turn and any subsequent assistant/tool messages."""
        last_user_idx = None
        for idx in range(len(self.messages) - 1, -1, -1):
            if self.messages[idx].get("role") == "user":
                last_user_idx = idx
                break
        if last_user_idx is None:
            return False
        del self.messages[last_user_idx:]
        self.stats.turns = sum(1 for m in self.messages if m.get("role") == "user")
        self.stats.last_response = ""
        return True

    def export_markdown(self, output_path: Path) -> Path:
        """Export the current conversation cleanly as a Markdown document."""
        output_path.parent.mkdir(parents=True, exist_ok=True)
        lines = [
            "# Rabbuni CLI Conversation Export",
            "",
            f"- **User:** {self.config.owner_name}",
            f"- **Model:** `{self.config.model}`",
            f"- **Turns:** {self.stats.turns}",
            f"- **Working directory:** `{Path.cwd()}`",
            "",
            "---",
            "",
        ]
        for msg in self.messages:
            role = msg.get("role")
            content = str(msg.get("content") or "").strip()
            if role == "user":
                lines.extend(["## You", "", content or "_(empty)_", ""])
            elif role == "assistant":
                if content:
                    lines.extend(["## Rabbuni CLI", "", content, ""])
                for call in msg.get("tool_calls") or []:
                    fn = call.get("function") or {}
                    lines.append(f"> Tool call: `{fn.get('name', 'unknown')}({fn.get('arguments', {})})`")
                if msg.get("tool_calls"):
                    lines.append("")
            elif role == "tool":
                lines.extend(["<details><summary>Tool output</summary>", "", "```text", content[:4000], "```", "", "</details>", ""])
        output_path.write_text("\n".join(lines), encoding="utf-8")
        return output_path

    def load_messages(self, messages: List[Dict[str, Any]]) -> None:
        self.messages = [m for m in messages if m.get("role") != "system"]
        self.stats.turns = sum(1 for m in self.messages if m.get("role") == "user")

    def _trim_messages_if_needed(self) -> None:
        """Keep conversation safely within ~75% of configured num_ctx."""
        budget = int(self.config.num_ctx * 0.75)
        while len(self.messages) > 6 and estimate_tokens(self.messages) > budget:
            # Drop oldest user/assistant pair (or single oldest message)
            self.messages.pop(0)

    def _build_options(self) -> Dict[str, Any]:
        opts: Dict[str, Any] = {
            "temperature": self.config.temperature,
            "num_ctx": self.config.num_ctx,
        }
        opts.update(self.config.extra_options)
        return opts

    def run_turn(self, user_input: str, *, live_stream: bool = True) -> str:
        """Run one complete user turn, executing any requested tools in a loop."""
        expanded, attached = expand_file_mentions(user_input)
        if attached:
            self.ui.print_info(f"Attached: [bold]{', '.join(attached)}[/bold]")

        self.messages.append({"role": "user", "content": expanded})
        self.stats.turns += 1
        self.stats.last_user_prompt = user_input
        self._trim_messages_if_needed()

        start_time = time.monotonic()
        final_text = ""
        last_tok_speed = 0.0
        steps_used = 0
        saw_tool_calls = False
        tool_schemas = [spec.to_ollama_schema() for spec in self.tools.values()]

        for step in range(1, self.config.max_steps + 1):
            steps_used = step
            payload_messages = [self.build_system_message(), *self.messages]
            use_tools = self.config.model not in self._tool_support_disabled_for

            try:
                content, thinking, tool_calls, tok_speed, eval_tokens = self._stream_once(
                    payload_messages=payload_messages,
                    tools=tool_schemas if use_tools else None,
                    live_stream=live_stream,
                    user_prompt=user_input if not saw_tool_calls else "",
                    start_time=start_time,
                )
            except OllamaError as exc:
                err_lower = str(exc).lower()
                if use_tools and ("does not support tools" in err_lower or "tool" in err_lower and "support" in err_lower):
                    self._tool_support_disabled_for.add(self.config.model)
                    self.ui.print_warning(
                        f"Model [bold]{self.config.model}[/bold] does not support native tool calling — "
                        "continuing in chat-only mode."
                    )
                    content, thinking, tool_calls, tok_speed, eval_tokens = self._stream_once(
                        payload_messages=payload_messages,
                        tools=None,
                        live_stream=live_stream,
                        user_prompt=user_input if not saw_tool_calls else "",
                        start_time=start_time,
                    )
                else:
                    raise

            last_tok_speed = tok_speed or last_tok_speed
            self.stats.last_eval_tokens = eval_tokens
            self.stats.total_eval_tokens += eval_tokens

            assistant_msg: Dict[str, Any] = {"role": "assistant", "content": content}
            if tool_calls:
                assistant_msg["tool_calls"] = tool_calls
            self.messages.append(assistant_msg)

            if thinking and self.config.show_thinking:
                self.ui.print_thinking(thinking)

            if not tool_calls:
                final_text = content
                break

            if not saw_tool_calls:
                saw_tool_calls = True
                self.ui.print_user_message(user_input)

            # Execute each requested tool call and append results for next loop iteration
            for call in tool_calls:
                fn = call.get("function") or {}
                tool_name = str(fn.get("name") or "")
                raw_args = fn.get("arguments") or {}
                if isinstance(raw_args, str):
                    try:
                        args = json.loads(raw_args)
                    except json.JSONDecodeError:
                        args = {}
                else:
                    args = dict(raw_args)

                result_text = self._execute_tool_with_ui(tool_name, args)
                tool_msg: Dict[str, Any] = {"role": "tool", "content": result_text}
                if call.get("id"):
                    tool_msg["tool_call_id"] = str(call["id"])
                self.messages.append(tool_msg)
                self.stats.tool_calls += 1

            # Brief separator before the next model step
            self.ui.console.print()
        else:
            warning = f"Reached max tool-calling steps ({self.config.max_steps}). Stopping safely."
            self.ui.print_warning(warning)
            final_text = final_text or warning

        elapsed = time.monotonic() - start_time
        self.stats.last_elapsed = elapsed
        self.stats.last_tok_per_sec = last_tok_speed
        self.stats.last_response = final_text
        if saw_tool_calls:
            self.ui.print_assistant_footer(
                tok_per_sec=last_tok_speed,
                elapsed=elapsed,
                steps=steps_used,
            )
        else:
            self.ui.console.print()
        return final_text

    def _stream_once(
        self,
        *,
        payload_messages: List[Dict[str, Any]],
        tools: Optional[List[Dict[str, Any]]],
        live_stream: bool,
        user_prompt: str = "",
        start_time: Optional[float] = None,
    ) -> Tuple[str, str, List[Dict[str, Any]], float, int]:
        content_parts: List[str] = []
        thinking_parts: List[str] = []
        tool_calls: List[Dict[str, Any]] = []
        tok_speed = 0.0
        eval_tokens = 0
        header_shown = False
        t_start = start_time if start_time is not None else time.monotonic()

        stream = self.client.chat_stream(
            model=self.config.model,
            messages=payload_messages,
            tools=tools,
            options=self._build_options(),
        )

        if not live_stream:
            for chunk in stream:
                if chunk.thinking:
                    thinking_parts.append(chunk.thinking)
                if chunk.content:
                    content_parts.append(chunk.content)
                if chunk.tool_calls:
                    tool_calls.extend(chunk.tool_calls)
                if chunk.done:
                    tok_speed = chunk.tokens_per_second
                    eval_tokens = chunk.eval_count
            full_text = "".join(content_parts)
            if full_text:
                elapsed = time.monotonic() - t_start
                if user_prompt:
                    self.ui.console.print(
                        self.ui.render_turn_card(
                            user_prompt=user_prompt,
                            assistant_content=full_text,
                            streaming=False,
                            tok_per_sec=tok_speed,
                            elapsed=elapsed,
                        )
                    )
                else:
                    self.ui.console.print(self.ui.render_response_panel(full_text, streaming=False))
            return full_text, "".join(thinking_parts), tool_calls, tok_speed, eval_tokens

        t = self.ui.theme
        interval = 2.2

        class _RotatingThinking:
            def __init__(self, initial: str, *, italic: bool = False):
                self.phrase = initial
                self.italic = italic
                self.last_swap = time.monotonic()
                self.spinner = Spinner(
                    "dots",
                    text=Text(""),
                    style=t.secondary if italic else t.primary,
                )

            def set_italic(self, italic: bool) -> None:
                self.italic = italic
                self.spinner.style = t.secondary if italic else t.primary

            def __rich_console__(self, console, options):
                now = time.monotonic()
                if now - self.last_swap >= interval:
                    self.phrase = pick_thinking_phrase(exclude=self.phrase)
                    self.last_swap = now
                suffix = "" if (console.width or 80) < 52 else f" ({model_name})"
                text_style = f"italic {t.muted}" if self.italic else t.muted
                self.spinner.text = Text(f" {self.phrase}{suffix}", style=text_style)
                yield self.spinner

        model_name = self.config.model
        thinking_view = _RotatingThinking(pick_thinking_phrase())

        initial_renderable: Any = (
            self.ui.render_turn_card(
                user_prompt=user_prompt,
                thinking_renderable=thinking_view,
                streaming=True,
            )
            if user_prompt
            else thinking_view
        )

        with Live(
            initial_renderable,
            console=self.ui.console,
            refresh_per_second=12,
            transient=True,
            vertical_overflow="ellipsis",
        ) as live:
            for chunk in stream:
                if chunk.thinking:
                    thinking_parts.append(chunk.thinking)
                    if not header_shown:
                        thinking_view.set_italic(True)
                if chunk.content:
                    content_parts.append(chunk.content)
                    header_shown = True
                    joined = "".join(content_parts)
                    if user_prompt:
                        live.update(
                            self.ui.render_turn_card(
                                user_prompt=user_prompt,
                                assistant_content=joined,
                                streaming=True,
                            )
                        )
                    else:
                        live.update(self.ui.render_response_panel(joined, streaming=True))
                if chunk.tool_calls:
                    tool_calls.extend(chunk.tool_calls)
                if chunk.done:
                    tok_speed = chunk.tokens_per_second
                    eval_tokens = chunk.eval_count

        # Print the final full card exactly once after Live cleanly erases its temporary buffer.
        full_text = "".join(content_parts)
        if header_shown and full_text:
            elapsed = time.monotonic() - t_start
            if user_prompt:
                self.ui.console.print(
                    self.ui.render_turn_card(
                        user_prompt=user_prompt,
                        assistant_content=full_text,
                        streaming=False,
                        tok_per_sec=tok_speed,
                        elapsed=elapsed,
                    )
                )
            else:
                self.ui.console.print(self.ui.render_response_panel(full_text, streaming=False))

        return full_text, "".join(thinking_parts), tool_calls, tok_speed, eval_tokens

    def _execute_tool_with_ui(self, name: str, args: Dict[str, Any]) -> str:
        spec = self.tools.get(name)
        if spec is None:
            self.ui.print_tool_start(name, args)
            msg = f"Error: Unknown tool '{name}'. Available tools: {', '.join(self.tools)}"
            self.ui.print_tool_result(msg, ok=False)
            return msg

        self.ui.print_tool_start(name, args)

        if name in ("write_file", "edit_file"):
            diff = preview_tool_diff(name, args)
            if diff:
                self.ui.print_tool_diff(diff)

        if spec.requires_approval and self.config.mode != "auto":
            key = approval_key(name, args)
            if key not in self.stats.always_allowed:
                summary = args.get("command") or args.get("path") or ""
                choice = self.approval_callback(name, str(summary)[:60])
                if choice == "a":
                    self.stats.always_allowed.add(key)
                elif choice != "y":
                    msg = "Action cancelled by user."
                    self.ui.print_tool_result(msg, ok=False)
                    return msg

        t0 = time.monotonic()
        try:
            result = spec.func(**args)
            ok = not result.startswith("Error:")
        except TypeError as exc:
            result = f"Error: Invalid arguments for '{name}': {exc}"
            ok = False
        except Exception as exc:  # noqa: BLE001
            result = f"Error running '{name}': {exc}"
            ok = False
        elapsed_ms = (time.monotonic() - t0) * 1000.0
        self.ui.print_tool_result(summarize_result(result, elapsed_ms), ok=ok)
        return result
