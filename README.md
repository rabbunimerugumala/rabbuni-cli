<div align="center">

<img src="assets/icon.png" alt="Rabbuni CLI Icon" width="140" />

# Rabbuni CLI

**A sleek, personal, terminal-first AI coding agent powered by local [Ollama](https://ollama.com).**

Built by **Rabbuni Merugumala** — zero cloud fees, 100% private, rich Markdown/code/tables right in your terminal.

`rabbuni` · `rcli` · `qwen2.5:7b` · Windows / macOS / Linux

</div>

---

## Features

| Feature | What you get |
|---|---|
| **Claude-CLI-style Terminal UI** | Geometric logo banner, rounded panels, live streaming Markdown, syntax-highlighted code blocks, aligned tables, spinners, and bottom status toolbar. |
| **4 Built-in Color Themes** | `ocean` (default cyan/violet), `emerald`, `amber`, and `rose` — switch live with `/theme <name>`. |
| **Local Ollama Integration** | Auto-detects installed Ollama binary & models (even offline via disk manifest scan), sets `num_ctx` cleanly, displays tokens/sec speed, and supports `/start` to launch `ollama serve`. |
| **Native Tool-Calling Loop** | Autonomous multi-step loop with loop protection (`max_steps`), tool-call cards, reasoning/thinking panel support, and automatic chat-only fallback for non-tool models. |
| **Safe Editing with Diffs** | Colorized unified diffs before `write_file` / `edit_file`, plus `[y] yes · [a] always (session) · [N] no` approval prompts (or `/mode auto`). |
| **8 Local Agent Tools** | `list_dir`, `read_file`, `search_files`, `write_file`, `edit_file`, `run_command`, `save_memory`, `system_info`. |
| **Personal Memory & Sessions** | Persistent `~/.rabbuni/MEMORY.md` injected into every prompt + `/save`, `/load`, `/sessions`. |
| **@file Mentions & Pipes** | Attach files inline with `@path/to/file`, run one-shot prompts, or pipe stdin directly. |
| **Custom Brand Icon** | Includes high-res `assets/icon.png` and multi-size Windows `assets/icon.ico` (16–256px). |

---

## Quick Start

### 1. Make sure Ollama is running
```powershell
ollama serve
ollama list
```
Recommended local tool-calling model (already detected if installed):
```powershell
ollama pull qwen2.5:7b
```

### 2. Install `rabbuni-cli` globally (editable)
```powershell
cd C:\Users\rabbu\rabbuni-cli
pip install --no-build-isolation -e .
```

### 3. Run diagnostics
```powershell
rabbuni doctor
```

### 4. Launch your terminal agent
```powershell
rabbuni          # or short alias: rcli
```

---

## Usage Modes

```powershell
# Interactive REPL (with history, autocomplete, toolbar)
rabbuni

# One-shot command
rabbuni "compare Python lists vs tuples in a table with code examples"

# Pipe input from another command
Get-Content app.py | rabbuni "review this code for bugs"

# Override model, theme, or auto-approve mode
rabbuni --model qwen2.5:7b --theme emerald --auto "inspect this project"

# Diagnostics, models, and config
rabbuni doctor
rabbuni models
rabbuni config show
rabbuni config set theme ocean
rabbuni config set num_ctx 32768
```

---

## Slash Commands

| Command | Description |
|---|---|
| `/help` | Show commands & keyboard shortcuts table |
| `/models` | List installed Ollama models (live API + local disk scan) |
| `/model <name>` | Switch the active Ollama model |
| `/start` | Start the local Ollama server in the background |
| `/tools` | View all tools & current approval rules |
| `/mode <ask\|auto>` | Toggle approval prompts vs auto-approve |
| `/theme <name>` | Switch color theme (`ocean`, `emerald`, `amber`, `rose`) |
| `/memory` | View, add (`/memory add <text>`), or clear (`MEMORY.md`) |
| `/save [name]` | Save the current conversation session |
| `/load <name>` | Load a saved session |
| `/sessions` | List saved sessions |
| `/status` | Show model, context estimate, speed, and system info |
| `/copy` | Copy the last assistant response to clipboard |
| `/clear` | Reset conversation history |
| `/exit` | Quit Rabbuni CLI |

---

## Project Structure

```text
rabbuni-cli/
├── assets/
│   ├── icon.png             # Brand icon (1024x1024 PNG)
│   └── icon.ico             # Windows multi-size icon (16–256px)
├── src/rabbuni_cli/
│   ├── config.py            # Config persistence & 4 color themes
│   ├── ollama_client.py     # Resilient httpx streaming client + disk fallback
│   ├── tools.py             # 8 safe local tools + diff preview
│   ├── memory.py            # MEMORY.md & session save/load
│   ├── agent.py             # Streaming tool-calling agent loop + @file mentions
│   ├── ui.py                # Rich terminal UI (banner, Markdown, code, tables, diffs)
│   └── cli.py               # Entry point, prompt_toolkit REPL, slash commands
├── tests/                   # pytest unit & mocked integration tests
├── pyproject.toml
├── LICENSE
└── README.md
```

---

## Running Tests

```powershell
pytest
```

## Storage Locations

All personal config, history, sessions, and memory live safely under `~/.rabbuni/` (override with `RABBUNI_HOME` env var):
- `~/.rabbuni/config.json`
- `~/.rabbuni/MEMORY.md`
- `~/.rabbuni/history`
- `~/.rabbuni/sessions/*.json`

---

## License

MIT License — Copyright (c) 2026 **Rabbuni Merugumala**
