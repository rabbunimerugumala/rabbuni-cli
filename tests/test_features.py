"""Tests for v1.0.0 advanced features: RABBUNI.md, skills, plan, web_search, sub-agent, compaction, and UX helpers."""

from io import StringIO
from pathlib import Path
from typing import Any, Dict, Iterator, List, Optional

from rich.console import Console

from rabbuni_cli.agent import RabbuniAgent
from rabbuni_cli.config import Config
from rabbuni_cli.memory import (
    create_skill_template,
    find_project_rules_path,
    init_project_rules,
    list_skills,
    load_project_rules,
    load_skill,
)
from rabbuni_cli.ollama_client import OllamaError, StreamChunk
from rabbuni_cli.tools import parse_web_search_html
from rabbuni_cli.ui import TerminalUI, build_rich_theme, extract_last_code_block


class _ScriptedClient:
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
        self.calls.append({"model": model, "messages": messages, "tools": tools})
        item = self.responses.pop(0)
        if isinstance(item, Exception):
            raise item
        yield from item


def _quiet_ui(cfg: Optional[Config] = None) -> tuple[TerminalUI, StringIO]:
    c = cfg or Config()
    buf = StringIO()
    return TerminalUI(c, console=Console(file=buf, width=88, theme=build_rich_theme(c.get_theme()))), buf


def test_project_rules_init_and_discovery(tmp_path: Path, monkeypatch) -> None:
    (tmp_path / "pyproject.toml").write_text("[project]\nname='demo'\n", encoding="utf-8")
    (tmp_path / ".git").mkdir()
    sub = tmp_path / "src" / "pkg"
    sub.mkdir(parents=True)

    rules_path, created = init_project_rules(tmp_path)
    assert created is True
    assert rules_path.name == "RABBUNI.md"

    # Calling again does not overwrite
    _, created_again = init_project_rules(tmp_path)
    assert created_again is False

    # Discovery walks up from nested directory to project root
    found = find_project_rules_path(sub)
    assert found == rules_path
    content, loaded_path = load_project_rules(sub)
    assert loaded_path == rules_path
    assert "Python" in content

    # Agent auto-injects RABBUNI.md into system prompt
    monkeypatch.chdir(sub)
    ui, _ = _quiet_ui()
    agent = RabbuniAgent(config=Config(), client=_ScriptedClient([]), ui=ui)
    sys_msg = agent.build_system_message()["content"]
    assert "Project Rules (RABBUNI.md)" in sys_msg


def test_skills_create_list_load_and_session(tmp_path: Path) -> None:
    created = create_skill_template("Git Review", "Check diffs carefully.", skills_dir=tmp_path)
    assert created.exists()
    skills = list_skills(tmp_path)
    assert len(skills) == 1
    assert skills[0]["name"] == "git-review"
    text = load_skill("git-review", skills_dir=tmp_path)
    assert "Check diffs carefully." in text


def test_parse_web_search_html() -> None:
    sample_html = """
    <html><body>
      <div class="result">
        <a class="result__a" href="//duckduckgo.com/l/?uddg=https%3A%2F%2Fexample.com%2Fdocs">Example Docs</a>
        <a class="result__snippet">Fast &amp; clear documentation guide.</a>
      </div>
      <div class="result">
        <a class="result__a" href="https://python.org">Python Official</a>
        <div class="result__snippet">Official Python site.</div>
      </div>
    </body></html>
    """
    results = parse_web_search_html(sample_html, max_results=5)
    assert len(results) == 2
    assert results[0]["title"] == "Example Docs"
    assert results[0]["url"] == "https://example.com/docs"
    assert "Fast & clear" in results[0]["snippet"]
    assert results[1]["url"] == "https://python.org"


def test_update_plan_and_delegate_subagent(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.chdir(tmp_path)
    (tmp_path / "info.txt").write_text("Project alpha", encoding="utf-8")

    # Parent calls update_plan, then delegate_task (sub-agent reads & answers), then final reply
    fake = _ScriptedClient(
        [
            [StreamChunk(content="Sub-agent found: Project alpha.", done=True)],
        ]
    )
    ui, buf = _quiet_ui()
    agent = RabbuniAgent(config=Config(), client=fake, ui=ui)

    assert "update_plan" in agent.tools
    assert "delegate_task" in agent.tools
    assert "web_search" in agent.tools
    assert "load_skill" in agent.tools
    assert len(agent.tools) == 18

    plan_res = agent.tools["update_plan"].func(
        steps=[
            {"title": "Inspect repo", "status": "done"},
            {"title": "Summarize findings", "status": "in_progress"},
        ]
    )
    assert "2 steps" in plan_res
    assert "1/2 done" in buf.getvalue()

    sub_res = agent.run_subtask("Inspect folder and summarize")
    assert "Project alpha" in sub_res
    # Main chat stays completely clean
    assert agent.messages == []
    # Sub-agent only received read-only tools (no run_command / write_file / edit_file)
    sub_tool_names = {t["function"]["name"] for t in fake.calls[0]["tools"]}
    assert "read_file" in sub_tool_names
    assert "run_command" not in sub_tool_names
    assert "write_file" not in sub_tool_names


def test_context_compaction_model_and_fallback() -> None:
    long_msgs = []
    for i in range(6):
        long_msgs.append({"role": "user", "content": f"Question {i}: " + ("detail " * 40)})
        long_msgs.append({"role": "assistant", "content": f"Answer {i}: " + ("explanation " * 40)})

    # Model-assisted compaction
    ui, _ = _quiet_ui()
    agent = RabbuniAgent(
        config=Config(),
        client=_ScriptedClient([[StreamChunk(content="- Key decision: use Python.", done=True)]]),
        ui=ui,
    )
    agent.messages = list(long_msgs)
    before, after, used_model = agent.compact_context(keep_recent=4)
    assert used_model is True
    assert after < before
    assert "Key decision: use Python." in agent.messages[0]["content"]

    # Deterministic offline fallback when model fails
    agent_fb = RabbuniAgent(
        config=Config(),
        client=_ScriptedClient([OllamaError("offline")]),
        ui=ui,
    )
    agent_fb.messages = list(long_msgs)
    before_fb, after_fb, used_fb = agent_fb.compact_context(keep_recent=4)
    assert used_fb is False
    assert after_fb < before_fb
    assert "Compacted Conversation Summary" in agent_fb.messages[0]["content"]


def test_extract_last_code_block_and_custom_text_color() -> None:
    md = (
        "Here is step 1:\n```bash\necho first\n```\n"
        "And step 2:\n```python\ndef add(a, b):\n    return a + b\n```\n"
    )
    assert extract_last_code_block(md) == "def add(a, b):\n    return a + b"
    assert extract_last_code_block("no code here") == ""

    cfg = Config(theme="ocean", text_color="#A7F3D0")
    assert cfg.get_theme().text == "#A7F3D0"
    rt = build_rich_theme(cfg.get_theme())
    assert str(rt.styles["markdown.text"]) == "#a7f3d0" or "#a7f3d0" in str(rt.styles["markdown.text"]).lower()
