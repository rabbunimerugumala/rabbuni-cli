# Changelog

All notable changes to **Rabbuni CLI** are documented in this file.

## [1.1.0] — 2026-12-19

### Added
- Interactive onboarding wizard: `rabbuni setup` (and `/setup` inside chat) so any user can personalize their own name, Ollama URL, default model, color theme, approval mode, and context window.
- Automatic local OS username detection for new installs instead of a hardcoded display name.
- New power slash commands:
  - `/export [file.md]` — export conversations cleanly as Markdown documents.
  - `/undo` — remove the last user/assistant turn.
  - `/retry` — re-run the last prompt (handy right after `/model <name>`).
  - `/diff` — inspect `git status` and `git diff --stat` inside the terminal.
- Cross-platform one-command installers: `install.ps1` (Windows + optional Desktop shortcut using `assets/icon.ico`) and `install.sh` (macOS / Linux via `uv`, `pipx`, or `pip`).
- GitHub Actions CI matrix testing Python 3.10, 3.11, and 3.12 on Ubuntu and Windows.
- `CONTRIBUTING.md`, `CHANGELOG.md`, and complete multi-user install/troubleshooting guide in `README.md`.

### Changed
- Banner now displays the active user's configured `owner_name`.
- `rabbuni config set owner_name <name>` supported directly from the CLI.

## [1.0.0] — 2026-12-19

### Added
- Initial release of **Rabbuni CLI** (`rabbuni` and `rcli`).
- Rich terminal UI with geometric emblem, rounded panels, live streaming Markdown, syntax-highlighted code blocks, aligned tables, diffs, and 4 themes (`ocean`, `emerald`, `amber`, `rose`).
- Resilient `httpx` Ollama client with streaming, offline disk manifest scan, and `/start` launcher.
- 8 safe local tools with diff preview and `[y/a/n]` approval prompts.
- Persistent `~/.rabbuni/MEMORY.md`, session save/load, `@file` inline attachments, stdin pipes, and one-shot mode.
- Custom brand icons (`assets/icon.png` and multi-size `assets/icon.ico`).
- Unit and mocked integration tests with `pytest`.
