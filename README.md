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
| **Rich Terminal UI** | Geometric logo banner, rounded panels, live streaming Markdown, syntax-highlighted code blocks, aligned tables, spinners, and bottom status toolbar. |
| **4 Built-in Color Themes** | `ocean` (default cyan/violet), `emerald`, `amber`, and `rose` — switch live with `/theme <name>`. |
| **Local Ollama Integration** | Auto-detects installed Ollama binary & models (even offline via disk manifest scan), sets `num_ctx` cleanly, displays tokens/sec speed, and supports `/start` to launch `ollama serve`. |
| **Native Tool-Calling Loop** | Autonomous multi-step loop with loop protection (`max_steps`), tool-call cards, reasoning/thinking panel support, and automatic chat-only fallback for non-tool models. |
| **Safe Editing with Diffs** | Colorized unified diffs before `write_file` / `edit_file`, plus `[y] yes · [a] always (session) · [N] no` approval prompts (or `/mode auto`). |
| **8 Local Agent Tools** | `list_dir`, `read_file`, `search_files`, `write_file`, `edit_file`, `run_command`, `save_memory`, `system_info`. |
| **Personal Memory & Sessions** | Persistent `~/.rabbuni/MEMORY.md` injected into every prompt + `/save`, `/load`, `/sessions`. |
| **@file Mentions & Pipes** | Attach files inline with `@path/to/file`, run one-shot prompts, or pipe stdin directly. |
| **Custom Brand Icon** | Includes high-res `assets/icon.png` and multi-size Windows `assets/icon.ico` (16–256px). |

---

## Who This Is For

**Rabbuni CLI** is built for **Rabbuni Merugumala** (and any developer who wants a fast, private, terminal-only coding assistant running 100% locally on Ollama with no cloud subscriptions or API keys).

---

## How to Run It

### Step 1 — Start Ollama
Make sure [Ollama](https://ollama.com) is installed and running:
```powershell
ollama serve
ollama list
```
If you don't have a model pulled yet:
```powershell
ollama pull qwen2.5:7b
```
> Tip: You can also launch `rabbuni` first and type **`/start`** inside the terminal to start `ollama serve` in the background.

### Step 2 — Install `rabbuni-cli`
Clone the repo and install it globally as an editable package so `rabbuni` and `rcli` work from **any** folder:
```powershell
git clone https://github.com/rabbunimerugumala/rabbuni-cli.git
cd rabbuni-cli
pip install --no-build-isolation -e .
```

### Step 3 — Verify your setup
```powershell
rabbuni doctor
```
This checks Python, the Ollama binary, whether the server is online, installed models, config/memory paths, and icon assets.

### Step 4 — Launch & use
```powershell
# Interactive terminal session (history, autocomplete, live bottom toolbar)
rabbuni              # or short alias: rcli

# One-shot question or task
rabbuni "compare Python lists vs tuples in a table with code examples"

# Pipe any file or command output directly into it
Get-Content app.py | rabbuni "review this code for bugs"

# Attach files inline using @path
rabbuni "explain @src/rabbuni_cli/agent.py"

# Run with one-time overrides
rabbuni --model qwen2.5:7b --theme emerald --auto "inspect this project"
```

---

## How to Change Models & Customize Everything

You can switch the Ollama model, colors, approval mode, context size, or personal instructions at any time:

| What you want to change | Command / Location |
|---|---|
| **Pull a new local model** | `ollama pull <model-name>` (e.g., `ollama pull qwen2.5-coder:7b` or `ollama pull llama3.1:8b`) |
| **List available models** | `rabbuni models` or `/models` inside chat |
| **Switch model inside chat** | `/model <model-name>` (saves automatically as your default) |
| **Switch model for one run** | `rabbuni --model <model-name> "your prompt"` |
| **Switch model via CLI config** | `rabbuni config set model <model-name>` |
| **Change context window** | `rabbuni config set num_ctx 32768` |
| **Change temperature** | `rabbuni config set temperature 0.2` |
| **Change color theme** | `/theme ocean` \| `/theme emerald` \| `/theme amber` \| `/theme rose` |
| **Change tool approval mode** | `/mode ask` (confirm risky actions) or `/mode auto` |
| **Edit your personal memory** | `/memory add I prefer Python 3.12` or edit `~/.rabbuni/MEMORY.md` |
| **Edit full config / system prompt** | Edit `~/.rabbuni/config.json` (run `rabbuni config show` to see all values) |
| **Change Ollama server URL** | `rabbuni config set ollama_url http://localhost:11434` |

> **Auto-fallback note:** If you select a model that doesn't support native tool calling, Rabbuni CLI automatically switches that model to chat-only mode so it still works cleanly without crashing.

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
