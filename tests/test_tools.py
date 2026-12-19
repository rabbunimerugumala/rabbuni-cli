"""Tests for local agent tools and diff previews."""

from pathlib import Path

from rabbuni_cli.tools import (
    approval_key,
    build_default_tools,
    make_diff,
    preview_tool_diff,
    summarize_result,
    tool_edit_file,
    tool_fetch_url,
    tool_get_system_health,
    tool_list_dir,
    tool_manage_file,
    tool_read_file,
    tool_search_files,
    tool_system_info,
    tool_write_file,
)


def test_file_tools_end_to_end(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.chdir(tmp_path)

    res = tool_write_file("hello.py", "def greet():\n    return 'hi'\n")
    assert "Created" in res

    listing = tool_list_dir(".")
    assert "hello.py" in listing

    read_back = tool_read_file("hello.py", start_line=1, end_line=10)
    assert "def greet():" in read_back

    diff = preview_tool_diff("edit_file", {"path": "hello.py", "target": "'hi'", "replacement": "'hello'"})
    assert "-    return 'hi'" in diff
    assert "+    return 'hello'" in diff

    edit_res = tool_edit_file("hello.py", "'hi'", "'hello'")
    assert "Edited" in edit_res

    missing = tool_edit_file("hello.py", "DOES_NOT_EXIST", "x")
    assert missing.startswith("Error:")

    search_res = tool_search_files("hello", ".")
    assert "hello.py" in search_res


def test_tool_registry_and_helpers() -> None:
    tools = build_default_tools()
    assert {
        "list_dir",
        "read_file",
        "write_file",
        "edit_file",
        "search_files",
        "manage_file",
        "run_command",
        "open_app_or_url",
        "clipboard",
        "list_processes",
        "get_system_health",
        "fetch_url",
        "save_memory",
        "system_info",
    } <= set(tools)
    schema = tools["read_file"].to_ollama_schema()
    assert schema["type"] == "function"
    assert schema["function"]["name"] == "read_file"

    assert approval_key("run_command", {"command": "git status"}) == "run_command:git"
    assert approval_key("manage_file", {"action": "delete", "path": "x"}) == "manage_file:delete"
    assert approval_key("clipboard", {"action": "write", "text": "hi"}) == "clipboard:write"
    assert approval_key("write_file", {"path": "a.py"}) == "write_file"
    assert "OS:" in tool_system_info()
    health = tool_get_system_health()
    assert "Disk" in health and "Hostname:" in health
    assert "ms)" in summarize_result("Line 1\nLine 2", 12.4)
    assert make_diff("a\n", "a\n", "f.txt") == ""
    assert tool_fetch_url("ftp://example.com").startswith("Error:")


def test_manage_file_mkdir_copy_move_delete(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.chdir(tmp_path)
    assert "Created directory" in tool_manage_file("mkdir", "docs")
    tool_write_file("docs/a.txt", "hello")
    assert "Copied" in tool_manage_file("copy", "docs/a.txt", "docs/b.txt")
    assert (tmp_path / "docs" / "b.txt").exists()
    assert "Moved" in tool_manage_file("move", "docs/b.txt", "docs/c.txt")
    assert (tmp_path / "docs" / "c.txt").exists()
    assert "Deleted file" in tool_manage_file("delete", "docs/c.txt")
    assert not (tmp_path / "docs" / "c.txt").exists()
    assert tool_manage_file("invalid", "docs/a.txt").startswith("Error:")
