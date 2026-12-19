"""Persistent personal memory (MEMORY.md) and conversation session storage."""

from __future__ import annotations

import json
import re
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional

from .config import get_memory_path, get_sessions_dir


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
