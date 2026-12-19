"""Tests for MEMORY.md and session persistence."""

from pathlib import Path

import pytest

from rabbuni_cli.memory import (
    append_memory,
    clear_memory,
    delete_session,
    list_sessions,
    load_memory,
    load_session,
    save_session,
)


def test_memory_append_load_clear(tmp_path: Path) -> None:
    mem_path = tmp_path / "MEMORY.md"
    assert load_memory(mem_path) == ""

    append_memory("Prefers Python 3.12", path=mem_path)
    append_memory("Uses Windows PowerShell", path=mem_path)
    content = load_memory(mem_path)
    assert "Prefers Python 3.12" in content
    assert "Uses Windows PowerShell" in content

    clear_memory(mem_path)
    assert "Prefers Python 3.12" not in load_memory(mem_path)


def test_session_save_list_load_delete(tmp_path: Path) -> None:
    msgs = [
        {"role": "user", "content": "hi"},
        {"role": "assistant", "content": "hello"},
    ]
    saved = save_session(msgs, name="Demo Session!", model="qwen2.5:7b", sessions_dir=tmp_path)
    assert saved.exists()

    sessions = list_sessions(tmp_path)
    assert len(sessions) == 1
    assert sessions[0]["name"] == "Demo-Session"
    assert sessions[0]["turns"] == 1

    loaded = load_session("Demo Session!", sessions_dir=tmp_path)
    assert loaded["messages"] == msgs
    assert loaded["model"] == "qwen2.5:7b"

    assert delete_session("Demo Session!", sessions_dir=tmp_path) is True
    with pytest.raises(FileNotFoundError):
        load_session("Demo Session!", sessions_dir=tmp_path)
