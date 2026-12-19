"""Tests for local agent tools and diff previews."""

from pathlib import Path

from rabbuni_cli.tools import (
    approval_key,
    build_default_tools,
    make_diff,
    preview_tool_diff,
    summarize_result,
    tool_edit_file,
    tool_list_dir,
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
    assert {"list_dir", "read_file", "write_file", "edit_file", "search_files", "run_command", "save_memory", "system_info"} <= set(tools)
    schema = tools["read_file"].to_ollama_schema()
    assert schema["type"] == "function"
    assert schema["function"]["name"] == "read_file"

    assert approval_key("run_command", {"command": "git status"}) == "run_command:git"
    assert approval_key("write_file", {"path": "a.py"}) == "write_file"
    assert "OS:" in tool_system_info()
    assert "ms)" in summarize_result("Line 1\nLine 2", 12.4)
    assert make_diff("a\n", "a\n", "f.txt") == ""
