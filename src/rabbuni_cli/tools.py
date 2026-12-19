"""Local tool registry and safe tool implementations for Rabbuni CLI."""

from __future__ import annotations

import difflib
import os
import platform
import re
import shutil
import socket
import subprocess
import sys
import webbrowser
from dataclasses import dataclass
from datetime import datetime
from html.parser import HTMLParser
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional

from urllib.parse import parse_qs, unquote, urlparse

import httpx

from .memory import append_memory, list_skills, load_skill

MAX_OUTPUT_CHARS = 18_000
IGNORED_DIRS = {
    ".git",
    "node_modules",
    "__pycache__",
    ".venv",
    "venv",
    ".pytest_cache",
    "dist",
    "build",
    ".next",
    ".mypy_cache",
    ".ruff_cache",
}


@dataclass
class ToolSpec:
    """Definition of a callable tool exposed to Ollama."""

    name: str
    description: str
    parameters: Dict[str, Any]
    func: Callable[..., str]
    requires_approval: bool = False
    category: str = "general"

    def to_ollama_schema(self) -> Dict[str, Any]:
        return {
            "type": "function",
            "function": {
                "name": self.name,
                "description": self.description,
                "parameters": self.parameters,
            },
        }


def _truncate(text: str, limit: int = MAX_OUTPUT_CHARS) -> str:
    if len(text) <= limit:
        return text
    extra = len(text) - limit
    return f"{text[:limit]}\n\n... [truncated {extra} characters]"


def _resolve_path(raw_path: str, cwd: Optional[Path] = None) -> Path:
    base = cwd or Path.cwd()
    path = Path(raw_path).expanduser()
    return path if path.is_absolute() else (base / path).resolve()


def make_diff(old_text: str, new_text: str, filename: str) -> str:
    """Generate a compact unified diff for preview before applying edits."""
    lines = list(
        difflib.unified_diff(
            old_text.splitlines(keepends=False),
            new_text.splitlines(keepends=False),
            fromfile=f"a/{filename}",
            tofile=f"b/{filename}",
            lineterm="",
            n=3,
        )
    )
    if not lines:
        return ""
    if len(lines) > 120:
        return "\n".join(lines[:120]) + f"\n... ({len(lines) - 120} more diff lines)"
    return "\n".join(lines)


def tool_list_dir(path: str = ".", max_entries: int = 120) -> str:
    target = _resolve_path(path)
    if not target.exists():
        return f"Error: Directory not found: {target}"
    if not target.is_dir():
        return f"Error: Not a directory: {target}"

    entries: List[str] = []
    for item in sorted(target.iterdir(), key=lambda p: (not p.is_dir(), p.name.lower())):
        if len(entries) >= max_entries:
            entries.append(f"... (stopped at {max_entries} entries)")
            break
        suffix = "/" if item.is_dir() else f"  ({item.stat().st_size:,} B)"
        entries.append(f"{item.name}{suffix}")
    header = f"Directory: {target} ({len(entries)} shown)\n"
    return header + ("\n".join(entries) if entries else "(empty)")


def tool_read_file(path: str, start_line: int = 1, end_line: int = 300) -> str:
    target = _resolve_path(path)
    if not target.exists():
        return f"Error: File not found: {target}"
    if target.is_dir():
        return f"Error: Path is a directory, use list_dir instead: {target}"
    try:
        text = target.read_text(encoding="utf-8", errors="replace")
    except OSError as exc:
        return f"Error reading {target}: {exc}"

    lines = text.splitlines()
    total = len(lines)
    if total == 0:
        return f"{target} (empty file)"

    start = max(1, int(start_line))
    end = min(total, int(end_line))
    if start > total:
        return f"Error: start_line {start} exceeds file length ({total} lines)."

    numbered = [f"{idx:4d} | {lines[idx - 1]}" for idx in range(start, end + 1)]
    header = f"File: {target} (lines {start}-{end} of {total})\n"
    return _truncate(header + "\n".join(numbered))


def tool_write_file(path: str, content: str) -> str:
    target = _resolve_path(path)
    try:
        target.parent.mkdir(parents=True, exist_ok=True)
        existed = target.exists()
        target.write_text(content, encoding="utf-8")
        line_count = len(content.splitlines())
        action = "Updated" if existed else "Created"
        return f"{action} {target} ({line_count} lines, {len(content.encode('utf-8')):,} bytes)."
    except OSError as exc:
        return f"Error writing {target}: {exc}"


def tool_edit_file(path: str, target: str, replacement: str) -> str:
    file_path = _resolve_path(path)
    if not file_path.exists():
        return f"Error: File not found: {file_path}"
    try:
        original = file_path.read_text(encoding="utf-8")
    except OSError as exc:
        return f"Error reading {file_path}: {exc}"

    count = original.count(target)
    if count == 0:
        return f"Error: Target text not found in {file_path}. Read the file first and match exact text."
    if count > 1:
        return (
            f"Error: Target text appeared {count} times in {file_path}. "
            "Include more surrounding lines to make it unique."
        )

    updated = original.replace(target, replacement, 1)
    try:
        file_path.write_text(updated, encoding="utf-8")
    except OSError as exc:
        return f"Error writing {file_path}: {exc}"
    return f"Edited {file_path} (1 occurrence replaced)."


def tool_search_files(
    query: str,
    path: str = ".",
    glob: str = "*",
    max_matches: int = 80,
) -> str:
    root = _resolve_path(path)
    if not root.exists():
        return f"Error: Path not found: {root}"

    try:
        pattern = re.compile(query, re.IGNORECASE)
    except re.error:
        pattern = re.compile(re.escape(query), re.IGNORECASE)

    matches: List[str] = []
    files_scanned = 0

    for current_dir, dirnames, filenames in os.walk(root):
        dirnames[:] = [d for d in dirnames if d not in IGNORED_DIRS]
        for filename in filenames:
            file_path = Path(current_dir) / filename
            if glob != "*" and not file_path.match(glob):
                continue
            files_scanned += 1
            try:
                if file_path.stat().st_size > 1_000_000:
                    continue
                content = file_path.read_text(encoding="utf-8", errors="ignore")
            except OSError:
                continue
            for idx, line in enumerate(content.splitlines(), start=1):
                if pattern.search(line):
                    try:
                        rel = file_path.relative_to(root)
                    except ValueError:
                        rel = file_path
                    matches.append(f"{rel}:{idx}: {line.strip()[:160]}")
                    if len(matches) >= max_matches:
                        header = f"Search '{query}' in {root} (showing first {max_matches} matches):\n"
                        return _truncate(header + "\n".join(matches))

    if not matches:
        return f"No matches for '{query}' across {files_scanned} files in {root}."
    header = f"Search '{query}' in {root} ({len(matches)} matches across {files_scanned} files):\n"
    return _truncate(header + "\n".join(matches))


def tool_run_command(command: str, timeout: int = 60) -> str:
    timeout = max(5, min(int(timeout), 300))
    try:
        if os.name == "nt":
            proc = subprocess.run(
                ["powershell", "-NoProfile", "-Command", command],
                capture_output=True,
                text=True,
                timeout=timeout,
                encoding="utf-8",
                errors="replace",
            )
        else:
            proc = subprocess.run(
                ["bash", "-lc", command],
                capture_output=True,
                text=True,
                timeout=timeout,
                encoding="utf-8",
                errors="replace",
            )
    except subprocess.TimeoutExpired:
        return f"Error: Command timed out after {timeout}s."
    except OSError as exc:
        return f"Error executing command: {exc}"

    parts = [f"Exit code: {proc.returncode}"]
    if proc.stdout.strip():
        parts.append(f"STDOUT:\n{proc.stdout.rstrip()}")
    if proc.stderr.strip():
        parts.append(f"STDERR:\n{proc.stderr.rstrip()}")
    if len(parts) == 1:
        parts.append("(no output)")
    return _truncate("\n\n".join(parts))


def tool_save_memory(note: str) -> str:
    if not note.strip():
        return "Error: Memory note cannot be empty."
    path = append_memory(note)
    return f"Saved to personal memory ({path})."


def tool_system_info() -> str:
    return (
        f"OS: {platform.system()} {platform.release()} ({platform.machine()})\n"
        f"Python: {sys.version.split()[0]}\n"
        f"Working directory: {Path.cwd()}\n"
        f"Home directory: {Path.home()}\n"
        f"Local time: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}"
    )


def tool_manage_file(action: str, path: str, destination: str = "") -> str:
    """Create folder, copy, move/rename, or delete a file or directory."""
    act = action.strip().lower()
    src = _resolve_path(path)

    if act == "mkdir":
        try:
            src.mkdir(parents=True, exist_ok=True)
            return f"Created directory {src}."
        except OSError as exc:
            return f"Error creating directory {src}: {exc}"

    if not src.exists():
        return f"Error: Path not found: {src}"

    if act == "delete":
        try:
            if src.is_dir():
                shutil.rmtree(src)
                return f"Deleted directory {src}."
            src.unlink()
            return f"Deleted file {src}."
        except OSError as exc:
            return f"Error deleting {src}: {exc}"

    if act in ("copy", "move", "rename"):
        if not destination.strip():
            return f"Error: 'destination' is required for '{act}'."
        dst = _resolve_path(destination)
        try:
            dst.parent.mkdir(parents=True, exist_ok=True)
            if act == "copy":
                if src.is_dir():
                    shutil.copytree(src, dst, dirs_exist_ok=True)
                else:
                    shutil.copy2(src, dst)
                return f"Copied {src} -> {dst}."
            shutil.move(str(src), str(dst))
            return f"Moved {src} -> {dst}."
        except OSError as exc:
            return f"Error during '{act}': {exc}"

    return "Error: Unsupported action. Use one of: mkdir, copy, move, rename, delete."


def tool_open_app_or_url(target: str) -> str:
    """Open a website URL, file/folder, or desktop application on the user's machine."""
    raw = target.strip()
    if not raw:
        return "Error: Target cannot be empty."

    if raw.startswith(("http://", "https://")):
        ok = webbrowser.open(raw)
        return f"Opened URL {raw}." if ok else f"Error: Could not open URL {raw}."

    candidate = Path(raw).expanduser()
    resolved = candidate if candidate.is_absolute() else (Path.cwd() / candidate)
    try:
        if resolved.exists():
            if os.name == "nt":
                os.startfile(str(resolved))  # type: ignore[attr-defined]
            elif platform.system() == "Darwin":
                subprocess.Popen(["open", str(resolved)])
            else:
                subprocess.Popen(["xdg-open", str(resolved)])
            return f"Opened {resolved}."

        if os.name == "nt":
            subprocess.Popen(
                ["cmd", "/c", "start", "", raw],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
            )
        elif platform.system() == "Darwin":
            subprocess.Popen(["open", "-a", raw])
        else:
            subprocess.Popen([raw], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        return f"Launched '{raw}'."
    except OSError as exc:
        return f"Error launching '{raw}': {exc}"


def tool_clipboard(action: str = "read", text: str = "") -> str:
    """Read from or write to the operating system clipboard."""
    act = action.strip().lower()
    try:
        if act == "read":
            if shutil.which("powershell"):
                proc = subprocess.run(
                    ["powershell", "-NoProfile", "-Command", "Get-Clipboard"],
                    capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=5,
                )
                return _truncate(proc.stdout.rstrip() or "(clipboard is empty)")
            if shutil.which("pbpaste"):
                proc = subprocess.run(["pbpaste"], capture_output=True, text=True, timeout=5)
                return _truncate(proc.stdout or "(clipboard is empty)")
            if shutil.which("xclip"):
                proc = subprocess.run(
                    ["xclip", "-selection", "clipboard", "-o"], capture_output=True, text=True, timeout=5
                )
                return _truncate(proc.stdout or "(clipboard is empty)")
            return "Error: No clipboard utility found."

        if act == "write":
            if shutil.which("powershell"):
                proc = subprocess.run(
                    ["powershell", "-NoProfile", "-Command", "Set-Clipboard -Value ([Console]::In.ReadToEnd())"],
                    input=text, text=True, encoding="utf-8", capture_output=True, timeout=5,
                )
                return f"Copied {len(text)} chars to clipboard." if proc.returncode == 0 else "Error writing clipboard."
            if shutil.which("pbcopy"):
                subprocess.run(["pbcopy"], input=text, text=True, check=True, timeout=5)
                return f"Copied {len(text)} chars to clipboard."
            if shutil.which("xclip"):
                subprocess.run(["xclip", "-selection", "clipboard"], input=text, text=True, check=True, timeout=5)
                return f"Copied {len(text)} chars to clipboard."
            return "Error: No clipboard utility found."
    except (OSError, subprocess.SubprocessError) as exc:
        return f"Error accessing clipboard: {exc}"

    return "Error: action must be 'read' or 'write'."


def tool_list_processes(limit: int = 15) -> str:
    """List top running processes sorted by memory usage."""
    count = max(1, min(int(limit), 50))
    try:
        if os.name == "nt":
            cmd = (
                f"Get-Process | Sort-Object WorkingSet64 -Descending | Select-Object -First {count} "
                "Id,ProcessName,@{Name='RAM_MB';Expression={[math]::Round($_.WorkingSet64/1MB,1)}} "
                "| Format-Table -AutoSize | Out-String -Width 120"
            )
            proc = subprocess.run(
                ["powershell", "-NoProfile", "-Command", cmd],
                capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=10,
            )
        else:
            proc = subprocess.run(
                ["ps", "-eo", "pid,comm,%mem,%cpu", "--sort=-%mem"],
                capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=10,
            )
        out = proc.stdout.strip()
        if not out:
            return f"Error: {proc.stderr.strip() or 'No process data returned.'}"
        lines = out.splitlines()
        return _truncate("\n".join(lines[: count + 3]))
    except (OSError, subprocess.SubprocessError) as exc:
        return f"Error listing processes: {exc}"


def tool_get_system_health() -> str:
    """Report disk usage, hostname, local IP, CPU count, and OS summary."""
    cwd_anchor = Path.cwd().anchor or str(Path.cwd())
    disk = shutil.disk_usage(cwd_anchor)
    total_gb = disk.total / (1024 ** 3)
    used_gb = disk.used / (1024 ** 3)
    free_gb = disk.free / (1024 ** 3)
    pct_used = (disk.used / disk.total * 100) if disk.total else 0.0

    hostname = socket.gethostname()
    try:
        local_ip = socket.gethostbyname(hostname)
    except OSError:
        local_ip = "unknown"

    lines = [
        f"Hostname: {hostname}",
        f"Local IP: {local_ip}",
        f"OS: {platform.system()} {platform.release()} ({platform.machine()})",
        f"CPU cores: {os.cpu_count() or 'unknown'}",
        f"Disk ({cwd_anchor}): {used_gb:.1f} / {total_gb:.1f} GB used ({pct_used:.1f}%), {free_gb:.1f} GB free",
        f"Working directory: {Path.cwd()}",
        f"Local time: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}",
    ]
    return "\n".join(lines)


class _TextExtractor(HTMLParser):
    """Minimal HTML-to-text converter using Python stdlib only."""

    _SKIP_TAGS = {"script", "style", "noscript", "svg"}

    def __init__(self) -> None:
        super().__init__()
        self._skip_depth = 0
        self.parts: List[str] = []

    def handle_starttag(self, tag: str, attrs) -> None:  # noqa: ARG002
        if tag.lower() in self._SKIP_TAGS:
            self._skip_depth += 1

    def handle_endtag(self, tag: str) -> None:
        if tag.lower() in self._SKIP_TAGS and self._skip_depth > 0:
            self._skip_depth -= 1
        elif tag.lower() in {"p", "br", "div", "li", "h1", "h2", "h3", "tr"}:
            self.parts.append("\n")

    def handle_data(self, data: str) -> None:
        if self._skip_depth == 0:
            cleaned = data.strip()
            if cleaned:
                self.parts.append(cleaned + " ")


def tool_fetch_url(url: str) -> str:
    """Fetch readable text from an http/https URL (docs, GitHub READMEs, web pages)."""
    target = url.strip()
    if not target.startswith(("http://", "https://")):
        return "Error: URL must start with http:// or https://"
    try:
        with httpx.Client(timeout=12.0, follow_redirects=True, headers={"User-Agent": "RabbuniCLI/1.0"}) as client:
            resp = client.get(target)
            resp.raise_for_status()
            ctype = resp.headers.get("content-type", "").lower()
            body = resp.text
    except httpx.HTTPError as exc:
        return f"Error fetching {target}: {exc}"

    if "html" in ctype:
        parser = _TextExtractor()
        parser.feed(body)
        text = re.sub(r"\n{3,}", "\n\n", "".join(parser.parts)).strip()
    else:
        text = body.strip()
    return _truncate(f"URL: {target}\n\n{text}")


class _SearchResultParser(HTMLParser):
    """Parse DuckDuckGo HTML search results with Python stdlib only."""

    def __init__(self) -> None:
        super().__init__()
        self.results: List[Dict[str, str]] = []
        self._in_title = False
        self._in_snippet = False
        self._cur_title: List[str] = []
        self._cur_snippet: List[str] = []
        self._cur_url = ""

    def handle_starttag(self, tag: str, attrs) -> None:
        attr = dict(attrs)
        cls = attr.get("class", "")
        if tag == "a" and "result__a" in cls:
            self._in_title = True
            self._cur_title = []
            self._cur_url = _unwrap_ddg_url(attr.get("href", ""))
        elif tag in ("a", "div", "span") and "result__snippet" in cls:
            self._in_snippet = True
            self._cur_snippet = []

    def handle_endtag(self, tag: str) -> None:
        if tag == "a" and self._in_title:
            self._in_title = False
            title = "".join(self._cur_title).strip()
            if title and self._cur_url:
                self.results.append({"title": title, "url": self._cur_url, "snippet": ""})
        elif self._in_snippet and tag in ("a", "div", "span"):
            self._in_snippet = False
            snippet = " ".join("".join(self._cur_snippet).split())
            if self.results and not self.results[-1]["snippet"]:
                self.results[-1]["snippet"] = snippet

    def handle_data(self, data: str) -> None:
        if self._in_title:
            self._cur_title.append(data)
        elif self._in_snippet:
            self._cur_snippet.append(data)


def _unwrap_ddg_url(href: str) -> str:
    if not href:
        return ""
    if href.startswith("//"):
        href = "https:" + href
    parsed = urlparse(href)
    if "duckduckgo.com" in parsed.netloc and parsed.path.startswith("/l/"):
        qs = parse_qs(parsed.query)
        if qs.get("uddg"):
            return unquote(qs["uddg"][0])
    return href


def parse_web_search_html(html_text: str, max_results: int = 5) -> List[Dict[str, str]]:
    """Extract clean title/url/snippet records from DuckDuckGo HTML markup."""
    parser = _SearchResultParser()
    parser.feed(html_text)
    limit = max(1, min(int(max_results), 10))
    return parser.results[:limit]


def tool_web_search(query: str, max_results: int = 5) -> str:
    """Search the web via DuckDuckGo HTML endpoint (zero API key required)."""
    q = query.strip()
    if not q:
        return "Error: Search query cannot be empty."
    try:
        with httpx.Client(
            timeout=12.0,
            follow_redirects=True,
            headers={"User-Agent": "Mozilla/5.0 (compatible; RabbuniCLI/1.0)"},
        ) as client:
            resp = client.get("https://html.duckduckgo.com/html/", params={"q": q})
            resp.raise_for_status()
            results = parse_web_search_html(resp.text, max_results=max_results)
    except httpx.HTTPError as exc:
        return f"Error searching web for '{q}': {exc}"

    if not results:
        return f"No web results found for '{q}'."
    lines = [f"Web search results for '{q}':"]
    for idx, item in enumerate(results, start=1):
        lines.append(f"\n{idx}. {item['title']}\n   URL: {item['url']}")
        if item.get("snippet"):
            lines.append(f"   {item['snippet']}")
    return _truncate("\n".join(lines))


def tool_load_skill(name: str) -> str:
    """Load an on-demand Markdown skill from ~/.rabbuni/skills/."""
    try:
        content = load_skill(name)
        return f"Loaded skill '{name}':\n\n{content}"
    except (ValueError, FileNotFoundError) as exc:
        available = [s["name"] for s in list_skills()]
        hint = f" Available: {', '.join(available)}" if available else " No skills installed yet."
        return f"Error: {exc}{hint}"


def format_plan_summary(steps: List[Dict[str, str]]) -> str:
    valid = {"pending", "in_progress", "done", "failed"}
    cleaned = []
    for item in steps:
        if not isinstance(item, dict):
            continue
        title = str(item.get("title") or "").strip()
        status = str(item.get("status") or "pending").strip().lower()
        if status not in valid:
            status = "pending"
        if title:
            cleaned.append(f"[{status}] {title}")
    return f"Plan updated ({len(cleaned)} steps): " + "; ".join(cleaned[:4]) if cleaned else "Plan cleared."


def build_default_tools() -> Dict[str, ToolSpec]:
    """Return the default registry of local tools available to the agent."""
    specs = [
        ToolSpec(
            name="list_dir",
            description="List files and subdirectories in a folder.",
            category="filesystem",
            requires_approval=False,
            func=tool_list_dir,
            parameters={
                "type": "object",
                "properties": {
                    "path": {
                        "type": "string",
                        "description": "Directory path (relative or absolute). Defaults to '.'",
                    },
                    "max_entries": {
                        "type": "integer",
                        "description": "Maximum entries to list (default 120).",
                    },
                },
                "required": [],
            },
        ),
        ToolSpec(
            name="read_file",
            description="Read lines from a text file with line numbers.",
            category="filesystem",
            requires_approval=False,
            func=tool_read_file,
            parameters={
                "type": "object",
                "properties": {
                    "path": {"type": "string", "description": "Path to the file."},
                    "start_line": {
                        "type": "integer",
                        "description": "1-based start line (default 1).",
                    },
                    "end_line": {
                        "type": "integer",
                        "description": "1-based inclusive end line (default 300).",
                    },
                },
                "required": ["path"],
            },
        ),
        ToolSpec(
            name="search_files",
            description="Search for text or regex patterns across files in a directory.",
            category="filesystem",
            requires_approval=False,
            func=tool_search_files,
            parameters={
                "type": "object",
                "properties": {
                    "query": {"type": "string", "description": "Text or regex pattern to find."},
                    "path": {"type": "string", "description": "Root folder (default '.')."},
                    "glob": {
                        "type": "string",
                        "description": "Optional filename pattern, e.g. '*.py'.",
                    },
                },
                "required": ["query"],
            },
        ),
        ToolSpec(
            name="write_file",
            description="Create a new file or overwrite an existing file with full content.",
            category="filesystem",
            requires_approval=True,
            func=tool_write_file,
            parameters={
                "type": "object",
                "properties": {
                    "path": {"type": "string", "description": "Target file path."},
                    "content": {"type": "string", "description": "Complete file contents."},
                },
                "required": ["path", "content"],
            },
        ),
        ToolSpec(
            name="edit_file",
            description="Replace a unique exact text snippet inside an existing file.",
            category="filesystem",
            requires_approval=True,
            func=tool_edit_file,
            parameters={
                "type": "object",
                "properties": {
                    "path": {"type": "string", "description": "Path to existing file."},
                    "target": {
                        "type": "string",
                        "description": "Exact existing text to replace (must match uniquely).",
                    },
                    "replacement": {
                        "type": "string",
                        "description": "New text to replace the target with.",
                    },
                },
                "required": ["path", "target", "replacement"],
            },
        ),
        ToolSpec(
            name="run_command",
            description="Run a shell command (PowerShell on Windows, bash on macOS/Linux) and return output.",
            category="shell",
            requires_approval=True,
            func=tool_run_command,
            parameters={
                "type": "object",
                "properties": {
                    "command": {"type": "string", "description": "Command string to execute."},
                    "timeout": {
                        "type": "integer",
                        "description": "Timeout in seconds (default 60, max 300).",
                    },
                },
                "required": ["command"],
            },
        ),
        ToolSpec(
            name="save_memory",
            description="Save a durable personal preference, fact, or reminder to ~/.rabbuni/MEMORY.md.",
            category="memory",
            requires_approval=False,
            func=tool_save_memory,
            parameters={
                "type": "object",
                "properties": {
                    "note": {"type": "string", "description": "Concise fact or preference to remember."},
                },
                "required": ["note"],
            },
        ),
        ToolSpec(
            name="system_info",
            description="Get OS, Python version, working directory, and local time.",
            category="system",
            requires_approval=False,
            func=tool_system_info,
            parameters={"type": "object", "properties": {}, "required": []},
        ),
        ToolSpec(
            name="manage_file",
            description="Create a folder, copy, move/rename, or delete a file or directory.",
            category="filesystem",
            requires_approval=True,
            func=tool_manage_file,
            parameters={
                "type": "object",
                "properties": {
                    "action": {
                        "type": "string",
                        "description": "One of: mkdir, copy, move, rename, delete.",
                    },
                    "path": {"type": "string", "description": "Source file or folder path."},
                    "destination": {
                        "type": "string",
                        "description": "Target path for copy, move, or rename.",
                    },
                },
                "required": ["action", "path"],
            },
        ),
        ToolSpec(
            name="open_app_or_url",
            description="Open a website URL, local file/folder, or desktop app on the laptop.",
            category="automation",
            requires_approval=True,
            func=tool_open_app_or_url,
            parameters={
                "type": "object",
                "properties": {
                    "target": {
                        "type": "string",
                        "description": "URL (https://...), file/folder path, or app name (e.g. notepad, calc, code).",
                    },
                },
                "required": ["target"],
            },
        ),
        ToolSpec(
            name="clipboard",
            description="Read from or write text to the operating system clipboard.",
            category="automation",
            requires_approval=True,
            func=tool_clipboard,
            parameters={
                "type": "object",
                "properties": {
                    "action": {"type": "string", "description": "'read' or 'write'."},
                    "text": {"type": "string", "description": "Text to copy when action is 'write'."},
                },
                "required": ["action"],
            },
        ),
        ToolSpec(
            name="list_processes",
            description="List top running apps/processes sorted by RAM usage.",
            category="system",
            requires_approval=False,
            func=tool_list_processes,
            parameters={
                "type": "object",
                "properties": {
                    "limit": {"type": "integer", "description": "Number of processes to show (default 15)."},
                },
                "required": [],
            },
        ),
        ToolSpec(
            name="get_system_health",
            description="Check disk free/used space, CPU core count, hostname, local IP, and OS health.",
            category="system",
            requires_approval=False,
            func=tool_get_system_health,
            parameters={"type": "object", "properties": {}, "required": []},
        ),
        ToolSpec(
            name="fetch_url",
            description="Fetch readable text from an http/https webpage, documentation page, or GitHub URL.",
            category="web",
            requires_approval=False,
            func=tool_fetch_url,
            parameters={
                "type": "object",
                "properties": {
                    "url": {"type": "string", "description": "Full http:// or https:// URL."},
                },
                "required": ["url"],
            },
        ),
        ToolSpec(
            name="web_search",
            description="Search the live web and return titles, URLs, and snippets (no API key needed).",
            category="web",
            requires_approval=False,
            func=tool_web_search,
            parameters={
                "type": "object",
                "properties": {
                    "query": {"type": "string", "description": "Search query text."},
                    "max_results": {
                        "type": "integer",
                        "description": "Maximum results to return (default 5, max 10).",
                    },
                },
                "required": ["query"],
            },
        ),
        ToolSpec(
            name="load_skill",
            description="Load specialized on-demand instructions from ~/.rabbuni/skills/<name>.md.",
            category="memory",
            requires_approval=False,
            func=tool_load_skill,
            parameters={
                "type": "object",
                "properties": {
                    "name": {"type": "string", "description": "Skill name (without .md extension)."},
                },
                "required": ["name"],
            },
        ),
    ]
    return {spec.name: spec for spec in specs}


def preview_tool_diff(name: str, args: Dict[str, Any]) -> str:
    """Build a unified diff preview for write_file / edit_file before approval."""
    path_str = str(args.get("path", ""))
    if not path_str:
        return ""
    file_path = _resolve_path(path_str)
    if name == "write_file":
        new_content = str(args.get("content", ""))
        old_content = file_path.read_text(encoding="utf-8", errors="replace") if file_path.exists() else ""
        return make_diff(old_content, new_content, path_str)
    if name == "edit_file" and file_path.exists():
        old_content = file_path.read_text(encoding="utf-8", errors="replace")
        target = str(args.get("target", ""))
        replacement = str(args.get("replacement", ""))
        if target and old_content.count(target) == 1:
            return make_diff(old_content, old_content.replace(target, replacement, 1), path_str)
    return ""


def approval_key(name: str, args: Dict[str, Any]) -> str:
    """Key used for 'always allow for this session' approvals."""
    if name == "run_command":
        cmd = str(args.get("command", "")).strip()
        first = cmd.split()[0] if cmd.split() else ""
        return f"run_command:{first}"
    if name == "manage_file":
        act = str(args.get("action", "")).strip().lower()
        return f"manage_file:{act}"
    if name == "clipboard":
        act = str(args.get("action", "")).strip().lower()
        return f"clipboard:{act}"
    return name


def summarize_result(result: str, elapsed_ms: float) -> str:
    """Compact one-line summary for tool result cards."""
    first = result.strip().splitlines()[0] if result.strip() else "done"
    if len(first) > 90:
        first = first[:87] + "..."
    return f"{first}  ({elapsed_ms:.0f}ms)"
