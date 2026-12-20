"""Configuration, color themes, and local storage paths for Rabbuni CLI."""

from __future__ import annotations

import getpass
import json
import os
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Dict


APP_DIR_NAME = ".rabbuni"


def get_app_dir() -> Path:
    """Return the persistent user config directory (~/.rabbuni)."""
    override = os.environ.get("RABBUNI_HOME")
    base = Path(override).expanduser() if override else Path.home() / APP_DIR_NAME
    base.mkdir(parents=True, exist_ok=True)
    return base


def get_sessions_dir() -> Path:
    """Return directory holding saved conversation sessions."""
    path = get_app_dir() / "sessions"
    path.mkdir(parents=True, exist_ok=True)
    return path


def get_config_path() -> Path:
    return get_app_dir() / "config.json"


def get_history_path() -> Path:
    return get_app_dir() / "history"


def get_memory_path() -> Path:
    return get_app_dir() / "MEMORY.md"


def get_skills_dir() -> Path:
    """Return directory holding reusable on-demand Markdown skills (~/.rabbuni/skills)."""
    path = get_app_dir() / "skills"
    path.mkdir(parents=True, exist_ok=True)
    return path


@dataclass(frozen=True)
class Theme:
    """Dark-mode-first terminal UI color palette."""

    name: str
    primary: str      # main brand accent
    secondary: str    # complementary accent
    success: str      # ok / ready / diff add
    warning: str      # caution / ask
    error: str        # fail / diff remove
    muted: str        # captions / hints / placeholders
    border: str       # subtle panel & rule borders
    text: str         # comfortable soft foreground for dark mode
    code_theme: str   # dark pygments theme for code blocks
    toolbar_bg: str   # dark surface bg for bars, menus & inline code
    toolbar_fg: str   # foreground on dark surface bg
    menu_active_bg: str  # highlighted autocomplete row bg


THEMES: Dict[str, Theme] = {
    "ocean": Theme(
        name="ocean",
        primary="#22D3EE",
        secondary="#818CF8",
        success="#34D399",
        warning="#FBBF24",
        error="#FB7185",
        muted="#94A3B8",
        border="#475569",
        text="#E2E8F0",
        code_theme="one-dark",
        toolbar_bg="#0F172A",
        toolbar_fg="#CBD5E1",
        menu_active_bg="#1E293B",
    ),
    "emerald": Theme(
        name="emerald",
        primary="#34D399",
        secondary="#38BDF8",
        success="#4ADE80",
        warning="#FACC15",
        error="#F87171",
        muted="#94A3B8",
        border="#2D5A52",
        text="#ECFDF5",
        code_theme="github-dark",
        toolbar_bg="#06281E",
        toolbar_fg="#D1FAE5",
        menu_active_bg="#0F3D2E",
    ),
    "amber": Theme(
        name="amber",
        primary="#FBBF24",
        secondary="#FB923C",
        success="#4ADE80",
        warning="#F59E0B",
        error="#FB7185",
        muted="#A8A29E",
        border="#6B5D52",
        text="#FEF3C7",
        code_theme="monokai",
        toolbar_bg="#1C1917",
        toolbar_fg="#FDE68A",
        menu_active_bg="#292524",
    ),
    "rose": Theme(
        name="rose",
        primary="#FB7185",
        secondary="#C084FC",
        success="#34D399",
        warning="#FBBF24",
        error="#F43F5E",
        muted="#94A3B8",
        border="#6D4C73",
        text="#FFE4E6",
        code_theme="dracula",
        toolbar_bg="#1E1426",
        toolbar_fg="#FECDD3",
        menu_active_bg="#31203D",
    ),
}


def detect_default_user_name() -> str:
    """Detect a friendly default display name for whoever installs the CLI."""
    try:
        user = getpass.getuser().strip()
        if user:
            return user
    except Exception:  # noqa: BLE001
        pass
    return "Developer"


PROVIDER_PRESETS: Dict[str, Dict[str, str]] = {
    "ollama": {
        "label": "Local Ollama (offline, free)",
        "base_url": "http://localhost:11434",
        "env_var": "",
        "default_model": "qwen2.5:7b",
    },
    "google": {
        "label": "Google AI Studio (API key)",
        "base_url": "https://generativelanguage.googleapis.com/v1beta/openai",
        "env_var": "GEMINI_API_KEY",
        "default_model": "gemini-2.5-flash",
    },
    "openai_compat": {
        "label": "Custom OpenAI-compatible API (Groq, OpenRouter, LM Studio, etc.)",
        "base_url": "",
        "env_var": "OPENAI_API_KEY",
        "default_model": "gpt-4o-mini",
    },
}


def mask_secret(secret: str) -> str:
    """Mask an API key for safe terminal display."""
    cleaned = secret.strip()
    if not cleaned:
        return "(not set)"
    if len(cleaned) <= 8:
        return "••••"
    return f"{cleaned[:4]}••••{cleaned[-4:]}"


def build_system_prompt(user_name: str) -> str:
    """Generate the default system prompt tailored to the current user."""
    name = (user_name or "Developer").strip()
    return f"""You are Rabbuni CLI, a fast, terminal-first engineering assistant configured for {name}.
You run directly inside the user's terminal and can connect to local Ollama or a configured API endpoint.

Guidelines:
- Give clear, accurate, direct answers formatted cleanly in Markdown.
- Use fenced code blocks with language tags (```python, ```powershell, ```bash, etc.) for code.
- Use clean Markdown tables when comparing options, summarizing data, or listing items.
- Use your tools proactively whenever inspecting files, searching code, checking system info, or executing requested actions.
- Never fabricate file contents or command output — call a tool first.
- Keep shell commands safe and matched to the user's operating system.
- When editing files, prefer `edit_file` for targeted changes and `write_file` for new files or full rewrites.
- Be concise, helpful, and practical.
"""


DEFAULT_SYSTEM_PROMPT = build_system_prompt("Developer")


@dataclass
class Config:
    """User configuration persisted to ~/.rabbuni/config.json."""

    provider: str = "ollama"  # "ollama", "google", or "openai_compat"
    ollama_url: str = "http://localhost:11434"
    api_base_url: str = ""
    api_key: str = ""
    model: str = "qwen2.5:7b"
    temperature: float = 0.2
    num_ctx: int = 16384
    max_steps: int = 12
    theme: str = "ocean"
    text_color: str = ""  # Optional custom output text color override (e.g. "cyan", "#A7F3D0")
    mode: str = "ask"  # "ask" (confirm risky tools) or "auto"
    show_thinking: bool = True
    show_daily_greeting: bool = False  # Separate from chat; auto-start runs `rabbuni greeting --wait`
    owner_name: str = field(default_factory=detect_default_user_name)
    system_prompt: str = ""
    timeout_seconds: float = 180.0
    extra_options: Dict[str, object] = field(default_factory=dict)

    def is_remote_api(self) -> bool:
        return self.provider in ("google", "openai_compat")

    def effective_api_url(self) -> str:
        if self.api_base_url.strip():
            return self.api_base_url.strip().rstrip("/")
        preset = PROVIDER_PRESETS.get(self.provider, {})
        return preset.get("base_url", "").rstrip("/")

    def effective_api_key(self) -> str:
        env_generic = os.environ.get("RABBUNI_API_KEY", "").strip()
        if env_generic:
            return env_generic
        env_name = PROVIDER_PRESETS.get(self.provider, {}).get("env_var", "")
        if env_name:
            env_val = os.environ.get(env_name, "").strip()
            if env_val:
                return env_val
        return self.api_key.strip()

    def api_key_source(self) -> str:
        if os.environ.get("RABBUNI_API_KEY", "").strip():
            return "env: RABBUNI_API_KEY"
        env_name = PROVIDER_PRESETS.get(self.provider, {}).get("env_var", "")
        if env_name and os.environ.get(env_name, "").strip():
            return f"env: {env_name}"
        if self.api_key.strip():
            return "config.json"
        return "not set"

    def masked_api_key(self) -> str:
        return mask_secret(self.effective_api_key())

    def effective_system_prompt(self) -> str:
        return self.system_prompt.strip() or build_system_prompt(self.owner_name)

    def get_theme(self) -> Theme:
        base = THEMES.get(self.theme, THEMES["ocean"])
        custom = self.text_color.strip()
        if not custom:
            return base
        return Theme(
            name=base.name,
            primary=base.primary,
            secondary=base.secondary,
            success=base.success,
            warning=base.warning,
            error=base.error,
            muted=base.muted,
            border=base.border,
            text=custom,
            code_theme=base.code_theme,
            toolbar_bg=base.toolbar_bg,
            toolbar_fg=base.toolbar_fg,
            menu_active_bg=base.menu_active_bg,
        )

    def save(self, path: Path | None = None) -> Path:
        target = path or get_config_path()
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(json.dumps(asdict(self), indent=2), encoding="utf-8")
        return target

    @classmethod
    def load(cls, path: Path | None = None) -> "Config":
        target = path or get_config_path()
        if not target.exists():
            cfg = cls()
            cfg.save(target)
            return cfg
        try:
            raw = json.loads(target.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            return cls()
        known_fields = set(cls.__dataclass_fields__.keys())
        filtered = {k: v for k, v in raw.items() if k in known_fields}
        if filtered.get("theme") not in THEMES:
            filtered["theme"] = "ocean"
        if filtered.get("mode") not in ("ask", "auto"):
            filtered["mode"] = "ask"
        if filtered.get("provider") not in PROVIDER_PRESETS:
            filtered["provider"] = "ollama"
        return cls(**filtered)
