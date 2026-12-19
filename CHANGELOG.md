# Changelog

All notable changes to **Rabbuni CLI** are documented in this file.

## [1.0.0] — 2026-12-19

### Added
- **Rich terminal UI** (`rabbuni` and `rcli`) with geometric emblem, rounded panels, live streaming Markdown, syntax-highlighted code blocks, aligned tables, diffs, and 4 themes (`ocean`, `emerald`, `amber`, `rose`).
- **Multi-backend support** (zero extra dependencies — pure `httpx`):
  - **`ollama`** — Local Ollama (default, free & offline, disk manifest scan, and `/start` launcher).
  - **`google`** — Google AI Studio OpenAI-compatible endpoint (`https://generativelanguage.googleapis.com/v1beta/openai`).
  - **`openai_compat`** — Any custom OpenAI-compatible provider (Groq, OpenRouter, LM Studio, vLLM, etc.).
- Chunked SSE streaming tool-call accumulation and automatic `tool_call_id` mapping across all providers.
- Secure API key handling: hidden `getpass` input (`/key` & `rabbuni setup`), masked display (`AIza••••1234`), and env-var precedence (`RABBUNI_API_KEY` → provider env var → `~/.rabbuni/config.json`).
- Interactive onboarding wizard (`rabbuni setup` / `/setup`) with automatic local OS username detection.
- 8 safe local tools with diff preview and `[y/a/n]` approval prompts (`list_dir`, `read_file`, `search_files`, `write_file`, `edit_file`, `run_command`, `save_memory`, `system_info`).
- Power workflow commands: `/provider`, `/key`, `/export [file.md]`, `/undo`, `/retry`, `/diff`, `/save`, `/load`, `/sessions`, `/copy`, `/memory`, `/status`.
- Persistent `~/.rabbuni/MEMORY.md`, `@file` inline attachments, stdin pipes, one-shot mode, and `--provider` flag.
- Cross-platform installers: `install.ps1` (with optional Desktop shortcut using `assets/icon.ico`) and `install.sh`.
- GitHub Actions CI matrix (Python 3.10–3.12 on Ubuntu & Windows).
- Custom brand icons (`assets/icon.png` and multi-size `assets/icon.ico`).
- Unit and mocked integration tests with `pytest`.
- Friendly error messages for `401`/`403`, `404`, and `429` API responses.
