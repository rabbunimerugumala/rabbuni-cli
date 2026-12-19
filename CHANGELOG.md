# Changelog

All notable changes to **Rabbuni CLI** are documented in this file.

## [1.0.0] — 2026-12-19

### Added
- **Clean borderless responsive terminal UI** (`rabbuni` and `rcli`) with gradient `> R _ ✦` emblem matching `assets/icon.png`, live streaming Markdown, syntax-highlighted code blocks, aligned tables, diffs, rotating witty thinking loader, and 4 dark-mode themes (`ocean`, `emerald`, `amber`, `rose`).
- **Full responsive layouts** tested across mobile/Termux (`< 52` cols), split-pane (`52–75` cols), and desktop (`≥ 76` cols) with single-line XML-safe bottom status toolbar.
- **Multi-backend support** (zero extra dependencies — pure `httpx`):
  - **`ollama`** — Local Ollama (default, free & offline, disk manifest scan, and `/start` launcher).
  - **`google`** — Google AI Studio OpenAI-compatible endpoint (`https://generativelanguage.googleapis.com/v1beta/openai`).
  - **`openai_compat`** — Any custom OpenAI-compatible provider (Groq, OpenRouter, LM Studio, vLLM, etc.).
- Secure API key handling: hidden `getpass` input (`/key` & `rabbuni setup`), masked display (`AIza••••1234`), and env-var precedence (`RABBUNI_API_KEY` → provider env var → `~/.rabbuni/config.json`).
- **18 local, web & workflow tools** with diff previews and per-action `[y/a/n]` approval:
  - Files: `list_dir`, `read_file`, `search_files`, `write_file`, `edit_file`, `manage_file` (`mkdir`/`copy`/`move`/`rename`/`delete`).
  - Laptop & shell: `run_command`, `open_app_or_url`, `clipboard`, `list_processes`, `get_system_health`, `system_info`.
  - Web: `web_search` (zero API key), `fetch_url`.
  - Memory, skills & workflow: `save_memory`, `load_skill`, `update_plan`, `delegate_task` (isolated read-only helper sub-agent).
- **Per-project rules (`RABBUNI.md`)** auto-loaded into every prompt + `/init` generator.
- **On-demand skills** under `~/.rabbuni/skills/` (`/skills`, `/skill <name>`, `/skill new <name>`).
- **Smart context compaction** (`/compact`) with model summarization and offline fallback.
- **Power UX commands:** `/provider`, `/url`, `/key`, `/plan`, `/textcolor`, `/copy [code]`, `/export [file.md]`, `/undo`, `/retry`, `/diff`, `/update`, `/save`, `/load`, `/sessions`, `/memory`, `/status`, `/setup`.
- Cross-platform installers (`install.ps1` with optional Desktop shortcut using `assets/icon.ico`, and `install.sh`).
- GitHub Actions CI (`ci.yml`) and standalone Windows `rabbuni.exe` builder (`release-exe.yml`).
- Custom brand icons (`assets/icon.png` and multi-size `assets/icon.ico`).
- Comprehensive `pytest` test suite.
