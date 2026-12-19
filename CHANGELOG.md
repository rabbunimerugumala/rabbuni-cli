# Changelog

All notable changes to **Rabbuni CLI** are documented in this file.

## [1.2.0] — 2026-12-19

### Added
- **Multi-provider API support** via new `api_client.py` (zero extra dependencies — pure `httpx` SSE streaming):
  - **`ollama`** — Local Ollama (default, free & offline).
  - **`google`** — Google AI Studio OpenAI-compatible endpoint (`https://generativelanguage.googleapis.com/v1beta/openai`).
  - **`openai_compat`** — Any custom OpenAI-compatible provider (Groq, OpenRouter, LM Studio, vLLM, etc.).
- Chunked SSE streaming tool-call accumulation and automatic `tool_call_id` mapping for full multi-step tool calling across API providers.
- Secure API key handling:
  - Hidden terminal input (`getpass`) in `rabbuni setup` and `/key`.
  - Masked key display everywhere (`AIza••••1234`) across `rabbuni doctor`, `rabbuni config show`, and `/status`.
  - Environment variable precedence: `RABBUNI_API_KEY` → provider env var (`GEMINI_API_KEY` / `OPENAI_API_KEY`) → `~/.rabbuni/config.json`.
- New slash commands: `/provider [name]` and `/key [clear]`.
- New CLI flag: `--provider <ollama|google|openai_compat>`.
- New config keys: `provider`, `api_base_url`, `api_key`.
- Friendly error messages for `401`/`403`, `404`, and `429` API responses.
- New tests in `tests/test_api_client.py` covering secret masking, env var precedence, message conversion, SSE tool-call streaming, and API error handling.

### Changed
- `rabbuni setup` wizard now lets users choose between local Ollama and third-party API providers.
- Updated `README.md` and `CONTRIBUTING.md` with complete API key & low-RAM laptop setup guides.

## [1.1.0] — 2026-12-19

### Added
- Interactive onboarding wizard: `rabbuni setup` (and `/setup` inside chat).
- Automatic local OS username detection for new installs.
- New power slash commands: `/export [file.md]`, `/undo`, `/retry`, `/diff`.
- Cross-platform installers: `install.ps1` (with optional Desktop shortcut using `assets/icon.ico`) and `install.sh`.
- GitHub Actions CI matrix (Python 3.10–3.12 on Ubuntu & Windows).
- `CONTRIBUTING.md`, `CHANGELOG.md`, and complete multi-user install/troubleshooting guide in `README.md`.

## [1.0.0] — 2026-12-19

### Added
- Initial release of **Rabbuni CLI** (`rabbuni` and `rcli`).
- Rich terminal UI with geometric emblem, rounded panels, live streaming Markdown, syntax-highlighted code blocks, aligned tables, diffs, and 4 themes (`ocean`, `emerald`, `amber`, `rose`).
- Resilient `httpx` Ollama client with streaming, offline disk manifest scan, and `/start` launcher.
- 8 safe local tools with diff preview and `[y/a/n]` approval prompts.
- Persistent `~/.rabbuni/MEMORY.md`, session save/load, `@file` inline attachments, stdin pipes, and one-shot mode.
- Custom brand icons (`assets/icon.png` and multi-size `assets/icon.ico`).
- Unit and mocked integration tests with `pytest`.
