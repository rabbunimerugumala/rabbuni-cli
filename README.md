<div align="center">

<img src="assets/icon.png" alt="Rabbuni CLI Icon" width="144" />

# Rabbuni CLI

**A sleek, personal, terminal-first local coding assistant powered by [Ollama](https://ollama.com).**

Zero cloud fees · 100% private · Rich Markdown, syntax-highlighted code, formatted tables, live diffs & local tools — right inside your terminal.

[![Version](https://img.shields.io/badge/version-1.1.0-22D3EE?style=flat-square)](CHANGELOG.md)
[![Python](https://img.shields.io/badge/python-3.10%2B-34D399?style=flat-square)](https://www.python.org/)
[![Ollama](https://img.shields.io/badge/engine-Ollama-818CF8?style=flat-square)](https://ollama.com)
[![Platform](https://img.shields.io/badge/platform-Windows%20%7C%20macOS%20%7C%20Linux-64748B?style=flat-square)](#install-on-any-system)
[![License: MIT](https://img.shields.io/badge/license-MIT-FBBF24?style=flat-square)](LICENSE)

Created by **Rabbuni Merugumala** · Commands: `rabbuni` / `rcli`

</div>

---

## Why Rabbuni CLI?

| Feature | What you get |
|---|---|
| **Rich Terminal UI** | Geometric logo banner, rounded panels, live streaming Markdown, syntax-highlighted code blocks, aligned tables, spinners, and bottom status toolbar. |
| **4 Built-in Color Themes** | `ocean` (default cyan/violet), `emerald`, `amber`, and `rose` — switch live with `/theme <name>`. |
| **Local Ollama Engine** | Auto-detects installed Ollama binary & models (even offline via disk manifest scan), sets `num_ctx`, shows `tok/s` speed, and includes `/start` to launch `ollama serve`. |
| **Interactive Setup Wizard** | Anyone can run `rabbuni setup` to configure their own name, model, Ollama URL, theme, context size, and approval mode in 10 seconds. |
| **Safe Editing with Diffs** | Colorized unified diffs before `write_file` / `edit_file`, plus `[y] yes · [a] always (session) · [N] no` prompts (or `/mode auto`). |
| **8 Local Agent Tools** | `list_dir`, `read_file`, `search_files`, `write_file`, `edit_file`, `run_command`, `save_memory`, `system_info`. |
| **Power Workflow Commands** | `/export` to Markdown, `/undo`, `/retry`, `/diff`, `/save`, `/load`, `/sessions`, `/copy`, `/memory`. |
| **@file Mentions & Pipes** | Attach files inline with `@path/to/file`, run one-shot commands, or pipe stdin from CMD/PowerShell/Bash. |
| **Cross-Platform Installers** | One-command setup scripts for Windows (`install.ps1` + Desktop shortcut icon) and macOS/Linux (`install.sh`). |

---

## Install on Any System

Anyone can install and personalize **Rabbuni CLI** on their own computer in under 2 minutes.

### Prerequisites
1. **Python 3.10+** — [python.org/downloads](https://www.python.org/downloads/)
2. **Ollama** — [ollama.com/download](https://ollama.com/download)
3. Pull at least one local model (see the [hardware guide](#recommended-models-by-hardware) below):
   ```bash
   ollama pull qwen2.5:7b
   ```

### Option A — Windows (One-Command Installer + Optional Desktop Icon)
```powershell
git clone https://github.com/rabbunimerugumala/rabbuni-cli.git
cd rabbuni-cli
.\install.ps1 -CreateShortcut
```
*(Omit `-CreateShortcut` if you don't want the Desktop shortcut with the custom `Rabbuni CLI` icon.)*

### Option B — macOS / Linux (One-Command Installer)
```bash
git clone https://github.com/rabbunimerugumala/rabbuni-cli.git
cd rabbuni-cli
chmod +x install.sh
./install.sh
```
*(Automatically prefers `uv` or `pipx` when installed, otherwise falls back to `pip --user`.)*

### Option C — Manual Install (Any OS)
```bash
git clone https://github.com/rabbunimerugumala/rabbuni-cli.git
cd rabbuni-cli
pip install --no-build-isolation -e .
```

### Option D — Run First-Time Setup (Personalize for Your Own Machine)
```bash
rabbuni setup
rabbuni doctor
```
Each user gets their **own** isolated profile under `~/.rabbuni/` (name, model, theme, memory, history, and saved sessions). Nothing is shared or sent to any cloud server.

---

## How to Run It

### Windows Command Prompt (`cmd`)
```cmd
rabbuni doctor                                         :: check Ollama & setup
rabbuni                                                :: launch interactive terminal (or: rcli)
rabbuni "explain decorators with a table and code"     :: one-shot prompt
type app.py | rabbuni "find bugs in this code"         :: pipe a file in
rabbuni "summarize @README.md"                         :: attach a file inline
```

### Windows PowerShell
```powershell
rabbuni
Get-Content app.py | rabbuni "review this file"
rabbuni --model qwen2.5:7b --theme emerald --auto "inspect this project"
```

### macOS / Linux (Bash / Zsh)
```bash
rabbuni
cat app.py | rabbuni "review this file"
rabbuni --model qwen2.5:7b --theme amber "explain this repository"
```

### CLI Subcommands & Flags

| Command | Purpose |
|---|---|
| `rabbuni` / `rcli` | Start the interactive terminal session |
| `rabbuni "<prompt>"` | Run a single prompt and exit |
| `rabbuni setup` | Interactive first-time setup wizard (name, URL, model, theme, mode, ctx) |
| `rabbuni doctor` | Full system diagnostics (Python, Ollama, models, config, memory, icon) |
| `rabbuni models` | List installed Ollama models (live API + disk manifest scan) |
| `rabbuni config show` | Display all current settings and config file path |
| `rabbuni config set <key> <value>` | Update any setting (`model`, `theme`, `mode`, `num_ctx`, `temperature`, `owner_name`, `ollama_url`) |
| `rabbuni --model <name>` / `-m` | Temporarily override the model for one run |
| `rabbuni --theme <name>` | Temporarily override theme (`ocean`, `emerald`, `amber`, `rose`) |
| `rabbuni --ctx <tokens>` | Temporarily override context window size |
| `rabbuni --auto` | Auto-approve edits and shell commands for this run |
| `rabbuni --no-stream` | Print completed Markdown blocks instead of live streaming |
| `rabbuni --version` / `-v` | Show installed version |

---

## Recommended Models by Hardware

Pick a model that supports Ollama native tool calling and fits comfortably in RAM / VRAM:

| Your System RAM / VRAM | Suggested Command | Notes |
|---|---|---|
| **8 GB RAM** | `ollama pull qwen2.5:7b` | Great balance of speed & tool calling (default) |
| **16 GB RAM** | `ollama pull qwen2.5-coder:14b` | Strong coding & multi-file reasoning |
| **32+ GB RAM / High VRAM** | `ollama pull qwen2.5-coder:32b` | Top-tier local engineering performance |

> **Auto-fallback:** If you choose a model without native tool calling, Rabbuni CLI automatically switches that model to chat-only mode instead of crashing.

---

## Slash Commands (Inside Chat)

| Command | Description |
|---|---|
| `/help` | Show commands & keyboard shortcuts table |
| `/models` | List installed Ollama models (live API + disk scan) |
| `/model <name>` | Switch active Ollama model (persisted as default) |
| `/start` | Launch local `ollama serve` in the background |
| `/tools` | Show all 8 tools and approval state |
| `/mode <ask\|auto>` | Toggle approval prompts vs auto-approve |
| `/theme <name>` | Switch color theme (`ocean`, `emerald`, `amber`, `rose`) |
| `/memory [add <text>\|clear]` | View, append, or clear personal `~/.rabbuni/MEMORY.md` |
| `/save [name]` | Save the current conversation session |
| `/load <name>` | Resume a saved session |
| `/sessions` | List saved sessions |
| `/export [file.md]` | Export conversation to a formatted Markdown file |
| `/undo` | Remove the last user turn and reply |
| `/retry` | Re-run your last prompt (great after switching models) |
| `/diff` | Show `git status` and `git diff --stat` |
| `/setup` | Re-run the interactive setup wizard anytime |
| `/status` | Show model, context estimate, speed, and system info |
| `/copy` | Copy the last assistant response to clipboard |
| `/clear` | Clear conversation messages |
| `/exit` | Quit Rabbuni CLI (also `Ctrl+D` or `quit`) |

**Shortcuts:** `Esc + Enter` inserts a newline · `Tab` autocompletes `/commands` and `@files`.

---

## How to Customize Everything

All personal data lives under `~/.rabbuni/` (override with the `RABBUNI_HOME` environment variable):

| File | Purpose |
|---|---|
| `~/.rabbuni/config.json` | Name, model, Ollama URL, `num_ctx`, `temperature`, `max_steps`, theme, mode, custom `system_prompt` |
| `~/.rabbuni/MEMORY.md` | Durable facts/preferences injected into every prompt |
| `~/.rabbuni/history` | Persistent terminal input history |
| `~/.rabbuni/sessions/*.json` | Saved conversations |

To use a **remote Ollama server** (e.g., a GPU desktop on your network):
```bash
rabbuni config set ollama_url http://YOUR-GPU-PC-IP:11434
```

---

## Troubleshooting & FAQ

| Issue | Solution |
|---|---|
| `'rabbuni' is not recognized` | Close and reopen CMD/PowerShell, or run `python -m rabbuni_cli`. Ensure Python's `Scripts/` directory is on your `PATH`. |
| `Ollama server is offline` | Type `/start` inside `rabbuni`, or run `ollama serve` in another terminal window. |
| `No Ollama models found` | Pull a model with `ollama pull qwen2.5:7b` and verify via `rabbuni models`. |
| Slow responses or cut-off memory | Try a smaller model or adjust context size: `rabbuni config set num_ctx 8192`. |
| How do I update to the latest version? | Inside the cloned folder run `git pull` (editable install updates automatically!). |
| How do I uninstall? | Run `pip uninstall rabbuni-cli` and optionally delete `~/.rabbuni/`. |

---

## Project Structure

```text
rabbuni-cli/
├── .github/workflows/ci.yml   # Automated tests (Ubuntu & Windows, Python 3.10–3.12)
├── assets/
│   ├── icon.png               # High-res brand icon (1024×1024 PNG)
│   └── icon.ico               # Multi-size Windows icon (16–256px)
├── src/rabbuni_cli/
│   ├── config.py              # Config, dynamic user prompt & 4 color themes
│   ├── ollama_client.py       # Resilient httpx client + disk scan + /start launcher
│   ├── tools.py               # 8 safe local tools + diff preview
│   ├── memory.py              # MEMORY.md & session persistence
│   ├── agent.py               # Tool-calling loop, streaming, @file, /undo, /export
│   ├── ui.py                  # Rich banner, Markdown, code blocks, tables & diffs
│   └── cli.py                 # Entry point, setup wizard, REPL & slash commands
├── tests/                     # pytest unit & mocked integration tests
├── install.ps1                # Windows one-command installer (+ shortcut option)
├── install.sh                 # macOS / Linux one-command installer
├── CHANGELOG.md
├── CONTRIBUTING.md
├── LICENSE
├── pyproject.toml
└── README.md
```

---

## Running Tests

```bash
pip install -e ".[dev]"
pytest -v
```

Contributions are welcome — see [CONTRIBUTING.md](CONTRIBUTING.md).

---

## License

MIT License — Copyright (c) 2026 **Rabbuni Merugumala**
