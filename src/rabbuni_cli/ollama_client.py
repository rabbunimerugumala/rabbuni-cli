"""Lightweight, resilient Ollama REST API client using httpx."""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, Iterator, List, Optional

import httpx


@dataclass
class ModelInfo:
    """Metadata describing an installed Ollama model."""

    name: str
    size_bytes: int = 0
    parameter_size: str = ""
    quantization: str = ""
    family: str = ""
    source: str = "api"  # "api" or "disk"

    @property
    def size_human(self) -> str:
        if self.size_bytes <= 0:
            return "—"
        gb = self.size_bytes / (1024 ** 3)
        if gb >= 1.0:
            return f"{gb:.1f} GB"
        mb = self.size_bytes / (1024 ** 2)
        return f"{mb:.0f} MB"


@dataclass
class StreamChunk:
    """A single parsed chunk emitted during streaming /api/chat."""

    content: str = ""
    thinking: str = ""
    tool_calls: List[Dict[str, Any]] = field(default_factory=list)
    done: bool = False
    prompt_eval_count: int = 0
    eval_count: int = 0
    eval_duration_ns: int = 0
    total_duration_ns: int = 0

    @property
    def tokens_per_second(self) -> float:
        if self.eval_count > 0 and self.eval_duration_ns > 0:
            return self.eval_count / (self.eval_duration_ns / 1e9)
        return 0.0


class OllamaError(RuntimeError):
    """Raised when Ollama returns an error or cannot be reached."""


def find_ollama_binary() -> Optional[str]:
    """Locate the installed Ollama executable on PATH or common Windows locations."""
    found = shutil.which("ollama")
    if found:
        return found
    candidates = [
        Path.home() / "AppData" / "Local" / "Programs" / "Ollama" / "ollama.exe",
        Path("/usr/local/bin/ollama"),
        Path("/opt/homebrew/bin/ollama"),
    ]
    for path in candidates:
        if path.exists():
            return str(path)
    return None


def scan_disk_models() -> List[ModelInfo]:
    """Scan local Ollama manifests folder so models are visible even when offline."""
    models_root = Path(os.environ.get("OLLAMA_MODELS", Path.home() / ".ollama" / "models"))
    manifests_dir = models_root / "manifests" / "registry.ollama.ai" / "library"
    if not manifests_dir.exists():
        # Fallback: walk any registry under manifests/
        alt_root = models_root / "manifests"
        if not alt_root.exists():
            return []
        found: List[ModelInfo] = []
        for file in sorted(alt_root.rglob("*")):
            if not file.is_file():
                continue
            rel = file.relative_to(alt_root).parts
            if len(rel) >= 3:
                name = f"{rel[-2]}:{rel[-1]}"
                size = _manifest_size(file)
                found.append(ModelInfo(name=name, size_bytes=size, source="disk"))
        return found

    results: List[ModelInfo] = []
    for model_dir in sorted(manifests_dir.iterdir()):
        if not model_dir.is_dir():
            continue
        for tag_file in sorted(model_dir.iterdir()):
            if not tag_file.is_file():
                continue
            size = _manifest_size(tag_file)
            results.append(
                ModelInfo(
                    name=f"{model_dir.name}:{tag_file.name}",
                    size_bytes=size,
                    source="disk",
                )
            )
    return results


def _manifest_size(manifest_path: Path) -> int:
    try:
        data = json.loads(manifest_path.read_text(encoding="utf-8"))
        total = int(data.get("config", {}).get("size", 0))
        for layer in data.get("layers", []):
            total += int(layer.get("size", 0))
        return total
    except (OSError, json.JSONDecodeError, ValueError, TypeError):
        return 0


class OllamaClient:
    """Synchronous streaming client for Ollama's native REST API."""

    def __init__(self, base_url: str = "http://localhost:11434", timeout: float = 180.0):
        self.base_url = base_url.rstrip("/")
        self.timeout = timeout

    def is_running(self, timeout: float = 1.5) -> bool:
        try:
            with httpx.Client(timeout=timeout) as client:
                resp = client.get(f"{self.base_url}/api/tags")
                return resp.status_code == 200
        except httpx.HTTPError:
            return False

    def get_version(self) -> Optional[str]:
        try:
            with httpx.Client(timeout=2.0) as client:
                resp = client.get(f"{self.base_url}/api/version")
                if resp.status_code == 200:
                    return str(resp.json().get("version", ""))
        except (httpx.HTTPError, ValueError):
            pass
        return None

    def list_models(self, include_disk_fallback: bool = True) -> List[ModelInfo]:
        try:
            with httpx.Client(timeout=5.0) as client:
                resp = client.get(f"{self.base_url}/api/tags")
                resp.raise_for_status()
                payload = resp.json()
        except (httpx.HTTPError, ValueError):
            return scan_disk_models() if include_disk_fallback else []

        models: List[ModelInfo] = []
        for item in payload.get("models", []):
            details = item.get("details") or {}
            models.append(
                ModelInfo(
                    name=item.get("name", ""),
                    size_bytes=int(item.get("size") or 0),
                    parameter_size=str(details.get("parameter_size") or ""),
                    quantization=str(details.get("quantization_level") or ""),
                    family=str(details.get("family") or ""),
                    source="api",
                )
            )
        return models

    def start_server(self, wait_seconds: float = 12.0) -> bool:
        """Start `ollama serve` in the background if not already running."""
        if self.is_running():
            return True
        binary = find_ollama_binary()
        if not binary:
            return False

        kwargs: Dict[str, Any] = {
            "stdout": subprocess.DEVNULL,
            "stderr": subprocess.DEVNULL,
            "stdin": subprocess.DEVNULL,
        }
        if os.name == "nt":
            creationflags = (
                getattr(subprocess, "DETACHED_PROCESS", 0)
                | getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0)
                | getattr(subprocess, "CREATE_NO_WINDOW", 0)
            )
            kwargs["creationflags"] = creationflags
        else:
            kwargs["start_new_session"] = True

        try:
            subprocess.Popen([binary, "serve"], **kwargs)
        except OSError:
            return False

        deadline = time.monotonic() + wait_seconds
        while time.monotonic() < deadline:
            if self.is_running(timeout=1.0):
                return True
            time.sleep(0.5)
        return False

    def chat_stream(
        self,
        *,
        model: str,
        messages: List[Dict[str, Any]],
        tools: Optional[List[Dict[str, Any]]] = None,
        options: Optional[Dict[str, Any]] = None,
    ) -> Iterator[StreamChunk]:
        """Stream chat responses from Ollama /api/chat."""
        payload: Dict[str, Any] = {
            "model": model,
            "messages": messages,
            "stream": True,
        }
        if tools:
            payload["tools"] = tools
        if options:
            payload["options"] = options

        timeout_cfg = httpx.Timeout(connect=10.0, read=self.timeout, write=30.0, pool=10.0)
        try:
            with httpx.Client(timeout=timeout_cfg) as client:
                with client.stream("POST", f"{self.base_url}/api/chat", json=payload) as resp:
                    if resp.status_code >= 400:
                        body = resp.read().decode("utf-8", errors="replace")
                        msg = _extract_error_message(body) or f"HTTP {resp.status_code}"
                        raise OllamaError(msg)

                    for line in resp.iter_lines():
                        if not line:
                            continue
                        try:
                            data = json.loads(line)
                        except json.JSONDecodeError:
                            continue
                        if data.get("error"):
                            raise OllamaError(str(data["error"]))
                        message = data.get("message") or {}
                        yield StreamChunk(
                            content=message.get("content") or "",
                            thinking=message.get("thinking") or "",
                            tool_calls=message.get("tool_calls") or [],
                            done=bool(data.get("done")),
                            prompt_eval_count=int(data.get("prompt_eval_count") or 0),
                            eval_count=int(data.get("eval_count") or 0),
                            eval_duration_ns=int(data.get("eval_duration") or 0),
                            total_duration_ns=int(data.get("total_duration") or 0),
                        )
        except httpx.ConnectError as exc:
            raise OllamaError(
                f"Cannot reach Ollama at {self.base_url}. Run `ollama serve` or `/start`."
            ) from exc
        except httpx.TimeoutException as exc:
            raise OllamaError(
                f"Ollama request timed out after {self.timeout:.0f}s."
            ) from exc
        except httpx.HTTPError as exc:
            raise OllamaError(f"Ollama HTTP error: {exc}") from exc


def _extract_error_message(body: str) -> str:
    try:
        data = json.loads(body)
        if isinstance(data, dict) and data.get("error"):
            return str(data["error"])
    except json.JSONDecodeError:
        pass
    return body.strip()
