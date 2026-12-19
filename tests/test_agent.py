"""Tests for RabbuniAgent tool-calling loop, @file mentions, and fallbacks."""

from io import StringIO
from pathlib import Path
from typing import Any, Dict, Iterator, List, Optional

from rich.console import Console

from rabbuni_cli.agent import RabbuniAgent, estimate_tokens, expand_file_mentions
from rabbuni_cli.config import Config
from rabbuni_cli.ollama_client import OllamaError, StreamChunk
from rabbuni_cli.ui import TerminalUI


class FakeOllamaClient:
    """Scripted mock Ollama client returning predefined chunk sequences."""

    def __init__(self, responses: List[List[StreamChunk] | Exception]):
        self.responses = list(responses)
        self.calls: List[Dict[str, Any]] = []

    def chat_stream(
        self,
        *,
        model: str,
        messages: List[Dict[str, Any]],
        tools: Optional[List[Dict[str, Any]]] = None,
        options: Optional[Dict[str, Any]] = None,
    ) -> Iterator[StreamChunk]:
        self.calls.append({"model": model, "messages": messages, "tools": tools, "options": options})
        item = self.responses.pop(0)
        if isinstance(item, Exception):
            raise item
        yield from item


def _make_ui() -> tuple[TerminalUI, StringIO]:
    buf = StringIO()
    console = Console(file=buf, force_terminal=False, width=100)
    return TerminalUI(Config(), console=console), buf


def test_expand_file_mentions(tmp_path: Path) -> None:
    sample = tmp_path / "sample.py"
    sample.write_text("print('ok')\n", encoding="utf-8")
    expanded, attached = expand_file_mentions("Explain @sample.py please", cwd=tmp_path)
    assert attached == ["sample.py"]
    assert "print('ok')" in expanded


def test_agent_executes_tool_then_replies(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.chdir(tmp_path)
    (tmp_path / "note.txt").write_text("Secret token 42\n", encoding="utf-8")

    fake = FakeOllamaClient(
        [
            [
                StreamChunk(
                    tool_calls=[{"function": {"name": "read_file", "arguments": {"path": "note.txt"}}}],
                    done=True,
                    eval_count=10,
                    eval_duration_ns=500_000_000,
                )
            ],
            [
                StreamChunk(content="The file says **Secret token 42**.", done=False),
                StreamChunk(content="", done=True, eval_count=12, eval_duration_ns=300_000_000),
            ],
        ]
    )
    cfg = Config(model="qwen2.5:7b")
    ui, buf = _make_ui()
    agent = RabbuniAgent(config=cfg, client=fake, ui=ui)

    answer = agent.run_turn("What is in note.txt?", live_stream=False)
    assert "Secret token 42" in answer
    assert len(fake.calls) == 2
    assert agent.stats.tool_calls == 1
    assert "read_file" in buf.getvalue()


def test_agent_falls_back_when_model_lacks_tools() -> None:
    fake = FakeOllamaClient(
        [
            OllamaError("model does not support tools"),
            [StreamChunk(content="Hello without tools!", done=True, eval_count=4, eval_duration_ns=200_000_000)],
        ]
    )
    ui, _ = _make_ui()
    agent = RabbuniAgent(config=Config(model="legacy-chat"), client=fake, ui=ui)

    answer = agent.run_turn("Hi", live_stream=False)
    assert answer == "Hello without tools!"
    assert fake.calls[1]["tools"] is None


def test_agent_respects_user_denial_for_shell_tool() -> None:
    fake = FakeOllamaClient(
        [
            [
                StreamChunk(
                    tool_calls=[{"function": {"name": "run_command", "arguments": {"command": "echo hi"}}}],
                    done=True,
                )
            ],
            [StreamChunk(content="Okay, I skipped that command.", done=True)],
        ]
    )
    ui, _ = _make_ui()
    agent = RabbuniAgent(
        config=Config(mode="ask"),
        client=fake,
        ui=ui,
        approval_callback=lambda name, summary: "n",
    )
    answer = agent.run_turn("run echo", live_stream=False)
    assert "skipped" in answer
    assert any("cancelled by user" in str(m.get("content", "")).lower() for m in agent.messages)
    assert estimate_tokens(agent.messages) > 0


def test_agent_undo_export_and_dynamic_owner(tmp_path: Path) -> None:
    fake = FakeOllamaClient(
        [
            [StreamChunk(content="First **answer**.", done=True)],
        ]
    )
    cfg = Config(owner_name="Alex Rivera", model="qwen2.5:7b")
    ui, _ = _make_ui()
    agent = RabbuniAgent(config=cfg, client=fake, ui=ui)

    sys_msg = agent.build_system_message()
    assert "Alex Rivera" in sys_msg["content"]

    agent.run_turn("Hello!", live_stream=False)
    assert agent.stats.turns == 1
    assert agent.stats.last_user_prompt == "Hello!"

    out_md = agent.export_markdown(tmp_path / "chat.md")
    text = out_md.read_text(encoding="utf-8")
    assert "Alex Rivera" in text
    assert "First **answer**." in text

    assert agent.undo_last_turn() is True
    assert agent.stats.turns == 0
    assert agent.undo_last_turn() is False


def test_agent_live_stream_prints_single_response_panel() -> None:
    fake = FakeOllamaClient(
        [
            [
                StreamChunk(content="Hello ", done=False),
                StreamChunk(content="world!", done=False),
                StreamChunk(content="", done=True, eval_count=6, eval_duration_ns=200_000_000),
            ]
        ]
    )
    ui, buf = _make_ui()
    agent = RabbuniAgent(config=Config(model="qwen2.5:7b"), client=fake, ui=ui)

    answer = agent.run_turn("Hi", live_stream=True)
    rendered = buf.getvalue()
    assert answer == "Hello world!"
    assert rendered.count("✦ rabbuni") == 1
    assert rendered.count("Hello world!") == 1


def test_thinking_phrases_are_unique_and_non_repeating() -> None:
    from rabbuni_cli.ui import THINKING_PHRASES, pick_thinking_phrase

    assert len(THINKING_PHRASES) >= 10
    assert len(THINKING_PHRASES) == len(set(THINKING_PHRASES))
    assert all(len(p) <= 44 for p in THINKING_PHRASES)
    first = pick_thinking_phrase()
    second = pick_thinking_phrase(exclude=first)
    assert first != second


def test_animated_thinking_loader_renders_bar_timer_and_rotates() -> None:
    from rabbuni_cli.ui import AnimatedThinkingLoader

    cfg = Config(theme="rose")
    loader = AnimatedThinkingLoader(
        cfg.get_theme(),
        model_label="ollama:qwen2.5:7b",
        initial_phrase="Teaching electrons to think…",
        interval=2.0,
    )
    frame1 = loader.render_frame(width=80, now=loader.started_at + 0.5).plain
    assert "Teaching electrons to think…" in frame1
    assert "0.5s" in frame1
    assert "━" in frame1
    assert "waiting for response…" in frame1

    loader.set_reasoning(True)
    frame2 = loader.render_frame(width=40, now=loader.started_at + 2.6).plain
    assert "2.6s" in frame2
    assert "reasoning…" in frame2
    assert "Teaching electrons to think…" not in frame2
    assert "ollama:qwen2.5:7b" not in frame2
