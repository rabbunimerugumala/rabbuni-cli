"""Persistent personal memory (MEMORY.md) and conversation session storage."""

from __future__ import annotations

import json
import re
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional

from .config import get_memory_path, get_sessions_dir, get_skills_dir


def load_memory(path: Optional[Path] = None) -> str:
    target = path or get_memory_path()
    if not target.exists():
        return ""
    try:
        return target.read_text(encoding="utf-8").strip()
    except OSError:
        return ""


def append_memory(note: str, path: Optional[Path] = None) -> Path:
    target = path or get_memory_path()
    target.parent.mkdir(parents=True, exist_ok=True)
    timestamp = datetime.now().strftime("%Y-%m-%d %H:%M")
    line = f"- [{timestamp}] {note.strip()}\n"
    if not target.exists():
        header = "# Rabbuni CLI — Personal Memory\n\n"
        target.write_text(header + line, encoding="utf-8")
    else:
        with target.open("a", encoding="utf-8") as fh:
            fh.write(line)
    return target


def clear_memory(path: Optional[Path] = None) -> Path:
    target = path or get_memory_path()
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text("# Rabbuni CLI — Personal Memory\n\n", encoding="utf-8")
    return target


def _safe_session_name(name: str) -> str:
    cleaned = re.sub(r"[^a-zA-Z0-9._-]+", "-", name.strip()).strip("-.")
    return cleaned or datetime.now().strftime("session-%Y%m%d-%H%M%S")


def save_session(
    messages: List[Dict[str, Any]],
    *,
    name: Optional[str] = None,
    model: str = "",
    sessions_dir: Optional[Path] = None,
) -> Path:
    directory = sessions_dir or get_sessions_dir()
    directory.mkdir(parents=True, exist_ok=True)
    safe_name = _safe_session_name(name or datetime.now().strftime("session-%Y%m%d-%H%M%S"))
    target = directory / f"{safe_name}.json"
    payload = {
        "name": safe_name,
        "model": model,
        "saved_at": datetime.now().isoformat(timespec="seconds"),
        "messages": messages,
    }
    target.write_text(json.dumps(payload, indent=2), encoding="utf-8")
    return target


def load_session(name: str, sessions_dir: Optional[Path] = None) -> Dict[str, Any]:
    directory = sessions_dir or get_sessions_dir()
    safe_name = _safe_session_name(name)
    target = directory / f"{safe_name}.json"
    if not target.exists():
        raise FileNotFoundError(f"Session '{safe_name}' not found.")
    return json.loads(target.read_text(encoding="utf-8"))


def list_sessions(sessions_dir: Optional[Path] = None) -> List[Dict[str, Any]]:
    directory = sessions_dir or get_sessions_dir()
    if not directory.exists():
        return []
    items: List[Dict[str, Any]] = []
    for file in sorted(directory.glob("*.json"), key=lambda p: p.stat().st_mtime, reverse=True):
        try:
            data = json.loads(file.read_text(encoding="utf-8"))
            items.append(
                {
                    "name": data.get("name", file.stem),
                    "model": data.get("model", ""),
                    "saved_at": data.get("saved_at", ""),
                    "turns": sum(1 for m in data.get("messages", []) if m.get("role") == "user"),
                    "messages": len(data.get("messages", [])),
                }
            )
        except (OSError, json.JSONDecodeError):
            continue
    return items


def delete_session(name: str, sessions_dir: Optional[Path] = None) -> bool:
    directory = sessions_dir or get_sessions_dir()
    safe_name = _safe_session_name(name)
    target = directory / f"{safe_name}.json"
    if target.exists():
        target.unlink()
        return True
    return False


# ── Per-project rules (RABBUNI.md) ───────────────────────────────────────────

PROJECT_RULES_FILENAME = "RABBUNI.md"


def find_project_rules_path(cwd: Optional[Path] = None) -> Optional[Path]:
    """Walk up from cwd looking for RABBUNI.md (stops at git root or filesystem root)."""
    current = (cwd or Path.cwd()).resolve()
    while True:
        candidate = current / PROJECT_RULES_FILENAME
        if candidate.is_file():
            return candidate
        if (current / ".git").exists() or current.parent == current:
            return None
        current = current.parent


def load_project_rules(cwd: Optional[Path] = None) -> tuple[str, Optional[Path]]:
    """Return (content, path) for the active project's RABBUNI.md, if present."""
    path = find_project_rules_path(cwd)
    if path is None:
        return "", None
    try:
        return path.read_text(encoding="utf-8", errors="replace").strip(), path
    except OSError:
        return "", None


def init_project_rules(cwd: Optional[Path] = None, *, overwrite: bool = False) -> tuple[Path, bool]:
    """Create a starter RABBUNI.md tailored to detected files in cwd. Return (path, created)."""
    root = (cwd or Path.cwd()).resolve()
    target = root / PROJECT_RULES_FILENAME
    if target.exists() and not overwrite:
        return target, False

    hints: List[str] = []
    if (root / "pyproject.toml").exists() or (root / "requirements.txt").exists():
        hints.append("- Stack: Python (run tests with `pytest`)")
    if (root / "package.json").exists():
        hints.append("- Stack: Node.js / TypeScript (check `package.json` scripts)")
    if (root / "Cargo.toml").exists():
        hints.append("- Stack: Rust (`cargo test` / `cargo build`)")
    if (root / "go.mod").exists():
        hints.append("- Stack: Go (`go test ./...`)")
    if not hints:
        hints.append("- Stack: (add language, framework, and key commands here)")

    content = (
        f"# Project Rules — {root.name}\n\n"
        "Rabbuni CLI automatically loads this file whenever you work in this project.\n\n"
        "## Overview\n"
        + "\n".join(hints)
        + "\n\n"
        "## Conventions\n"
        "- Keep changes focused and well-tested.\n"
        "- Follow existing code style and naming patterns.\n"
        "- Explain major edits clearly before applying them.\n"
    )
    target.write_text(content, encoding="utf-8")
    return target, True


# ── On-demand skills (~/.rabbuni/skills/<name>.md) ───────────────────────────

def _safe_skill_name(name: str) -> str:
    cleaned = re.sub(r"[^a-zA-Z0-9._-]+", "-", name.strip().lower()).strip("-.")
    return cleaned[:-3] if cleaned.endswith(".md") else cleaned


def list_skills(skills_dir: Optional[Path] = None) -> List[Dict[str, str]]:
    """List available Markdown skill files and their first-line summaries."""
    directory = skills_dir or get_skills_dir()
    if not directory.exists():
        return []
    items: List[Dict[str, str]] = []
    for file in sorted(directory.glob("*.md")):
        summary = ""
        try:
            for line in file.read_text(encoding="utf-8", errors="replace").splitlines():
                stripped = line.strip().lstrip("#").strip()
                if stripped:
                    summary = stripped[:80]
                    break
        except OSError:
            pass
        items.append({"name": file.stem, "path": str(file), "summary": summary})
    return items


def load_skill(name: str, skills_dir: Optional[Path] = None) -> str:
    """Load the full Markdown instructions for a named skill."""
    directory = skills_dir or get_skills_dir()
    safe = _safe_skill_name(name)
    if not safe:
        raise ValueError("Skill name cannot be empty.")
    target = directory / f"{safe}.md"
    if not target.exists():
        raise FileNotFoundError(f"Skill '{safe}' not found in {directory}.")
    return target.read_text(encoding="utf-8", errors="replace").strip()


def create_skill_template(name: str, description: str = "", skills_dir: Optional[Path] = None) -> Path:
    """Create a starter Markdown skill file under ~/.rabbuni/skills/."""
    directory = skills_dir or get_skills_dir()
    directory.mkdir(parents=True, exist_ok=True)
    safe = _safe_skill_name(name)
    if not safe:
        raise ValueError("Skill name cannot be empty.")
    target = directory / f"{safe}.md"
    desc = description.strip() or f"Specialized instructions for {safe} tasks."
    body = (
        f"# {safe}\n\n"
        f"{desc}\n\n"
        "## Steps\n"
        "1. Inspect the relevant files or inputs first.\n"
        "2. Follow best practices and keep output concise.\n"
        "3. Verify the result before finishing.\n"
    )
    target.write_text(body, encoding="utf-8")
    return target
