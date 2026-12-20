<div align="center">

<img src="https://raw.githubusercontent.com/rabbunimerugumala/rabbuni-cli/main/assets/icon.png" alt="Rabbuni CLI Icon" width="144" />

# Rabbuni CLI

**A sleek, personal, terminal-first coding assistant powered by local [Ollama](https://ollama.com) — with optional API key support for Google AI Studio & any OpenAI-compatible provider.**

Run 100% locally on your own machine, **or** plug in your own API key on a low-RAM laptop — rich Markdown, syntax-highlighted code, formatted tables, live diffs & local tools right inside your terminal.

[![Version](https://img.shields.io/badge/version-1.0.0-22D3EE?style=flat-square)](CHANGELOG.md)
[![Python](https://img.shields.io/badge/python-3.10%2B-34D399?style=flat-square)](https://www.python.org/)
[![Backends](https://img.shields.io/badge/backends-Ollama%20%7C%20Google%20AI%20Studio%20%7C%20API-818CF8?style=flat-square)](#choose-your-backend-local-or-api-key)
[![Platform](https://img.shields.io/badge/platform-Windows%20%7C%20macOS%20%7C%20Linux-64748B?style=flat-square)](#install-on-any-system)
[![License: MIT](https://img.shields.io/badge/license-MIT-FBBF24?style=flat-square)](LICENSE)

Created by **Rabbuni Merugumala** · Commands: `rabbuni` / `rcli`

</div>

---

## Why Rabbuni CLI?

| Feature | What you get |
|---|---|
| **Rich Responsive Terminal UI** | Adapts automatically to **mobile/Termux**, split-pane, and wide desktop screens — logo banner, live Markdown, code blocks, tables, and dark-mode prompt. |
| **Multi-Backend Support** | **Local Ollama** (default, free & offline), **Google AI Studio** (API key), or **any OpenAI-compatible endpoint** (Groq, OpenRouter, LM Studio, vLLM, etc.). |
| **Low-RAM Laptop Friendly** | No GPU required when using an API key — run the full CLI on any basic laptop! |
| **Masked & Env-Var Keys** | API keys use hidden input (`/key`), are always masked in display (`AIza••••1234`), and support `RABBUNI_API_KEY`, `GEMINI_API_KEY`, or `OPENAI_API_KEY`. |
| **4 Dark-Mode Color Themes** | `ocean` (default), `emerald`, `amber`, and `rose` — themes answers, headings, inline code, code blocks, tables, prompt input, and autocomplete menu live with `/theme <name>`. |
| **Interactive Setup Wizard** | Anyone can run `rabbuni setup` to configure their name, backend provider, API key (if used), model, theme, context size, and approval mode in 15 seconds. |
| **Safe Editing with Diffs** | Colorized unified diffs before `write_file` / `edit_file`, plus `[y] yes · [a] always (session) · [N] no` prompts (or `/mode auto`). |
| **18 Local, Web & Workflow Tools** | Files (`list_dir`, `read_file`, `write_file`, `edit_file`, `search_files`, `manage_file`), laptop control (`run_command`, `open_app_or_url`, `clipboard`, `list_processes`, `get_system_health`, `system_info`), web (`web_search`, `fetch_url`), memory & skills (`save_memory`, `load_skill`), and workflow (`update_plan`, `delegate_task`). |
| **Project Rules (`RABBUNI.md`)** | Run `/init` inside any project to create `RABBUNI.md` — automatically loaded whenever you work in that folder (alongside global `MEMORY.md`). |
| **On-Demand Skills & Compaction** | Store reusable `.md` workflows under `~/.rabbuni/skills/` (`/skills`, `/skill <name>`), and run `/compact` to summarize long chats and free context space. |
| **Standalone Windows `.exe` Workflow** | Includes `.github/workflows/release-exe.yml` to build a zero-Python `rabbuni.exe` using PyInstaller via GitHub Actions. |
| **Power Workflow Commands** | `/provider`, `/key`, `/export` to Markdown, `/undo`, `/retry`, `/diff`, `/save`, `/load`, `/sessions`, `/copy`, `/memory`. |
| **@file Mentions & Pipes** | Attach files inline with `@path/to/file`, run one-shot commands, or pipe stdin from CMD/PowerShell/Bash. |
| **Cross-Platform Installers** | One-command setup scripts for Windows (`install.ps1` + Desktop shortcut icon) and macOS/Linux (`install.sh`). |

---

## Install on Any System

Anyone can install and personalize **Rabbuni CLI** on their own computer in under 2 minutes.

### Prerequisites
- **Python 3.10+** — [python.org/downloads](https://www.python.org/downloads/)
- **Pick ONE backend:**
  - **Local (no API key needed):** [Ollama](https://ollama.com/download) + `ollama pull qwen2.5:7b`
  - **API key (no Ollama/GPU needed):** Get a key from [Google AI Studio](https://aistudio.google.com/) or any OpenAI-compatible provider.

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

### Personalize for Your Own Machine
```bash
rabbuni setup
rabbuni doctor
```
Each user gets their **own** isolated profile under `~/.rabbuni/` (name, provider, masked key config, model, theme, memory, history, and saved sessions).

---

## Choose Your Backend (Local or API Key)

### 1. Local Ollama (Default — 100% Free & Offline)
```bash
ollama serve
ollama pull qwen2.5:7b
rabbuni config set provider ollama
rabbuni config set model qwen2.5:7b
```

### 2. Google AI Studio (API Key — Great for Low-RAM Laptops!)
No local model download or GPU needed.

**Fastest way — right inside `rabbuni` chat (3 commands):**
```text
/provider google
/key
/status
```
- `/provider google` switches the backend to Google AI Studio (`https://generativelanguage.googleapis.com/v1beta/openai`) and sets the default model to `gemini-2.5-flash`.
- `/key` prompts you to paste your API key with **hidden input** (nothing echoes on screen) and saves it to `~/.rabbuni/config.json`.
- `/status` confirms it's ready and shows your **masked** key (`AIza••••1234`).
- Optional: run `/models` to list available models and `/model <name>` to switch models.

**Or use a temporary environment variable (nothing saved on disk):**
```cmd
:: Windows CMD
set GEMINI_API_KEY=YOUR_GOOGLE_AI_STUDIO_KEY
rabbuni --provider google -m gemini-2.5-flash
```
```powershell
# Windows PowerShell
$env:GEMINI_API_KEY = "YOUR_GOOGLE_AI_STUDIO_KEY"
rabbuni --provider google -m gemini-2.5-flash
```
```bash
# macOS / Linux
export GEMINI_API_KEY="YOUR_GOOGLE_AI_STUDIO_KEY"
rabbuni --provider google -m gemini-2.5-flash
```

> **Note:** Key lookup order is `RABBUNI_API_KEY` → provider env var (`GEMINI_API_KEY` or `OPENAI_API_KEY`) → `~/.rabbuni/config.json`. Keys are **always masked** (`AIza••••1234`) in `doctor`, `config show`, and `/status`.

### 3. Any Custom OpenAI-Compatible API (Groq, OpenRouter, LM Studio, vLLM, etc.)

**Option A — right inside `rabbuni` chat using the wizard:**
```text
/setup
```
1. Choose **`3` (`openai_compat`)**
2. Enter the provider's **API base URL** (e.g., `https://api.groq.com/openai/v1` or `https://openrouter.ai/api/v1`)
3. Paste your **API key** (hidden input)
4. Pick or type the **model name**

**Option B — set from terminal, then enter your key inside chat:**
```bash
rabbuni config set provider openai_compat
rabbuni config set api_base_url https://YOUR-PROVIDER-ENDPOINT/v1
rabbuni config set model YOUR_MODEL_NAME
rabbuni          # then run /key to enter your key securely
```

### 4. Quick Switching Inside Chat (Anytime)
```text
/provider ollama      # switch back to local Ollama anytime
/provider google      # switch back to Google AI Studio
/models               # list models from the active backend
/model <name>         # change the active model
/key                  # view masked key or enter a new one (hidden input)
/key clear            # delete saved API key from config.json
/retry                # re-run your last prompt using the new provider/model
/status               # confirm active provider, URL, and masked key
```

### 5. Local Network Ollama (Strong PC → Weaker Laptop)
Keep Ollama running on your main PC and point a second laptop on the same Wi-Fi to it:
```bash
rabbuni config set provider ollama
rabbuni config set ollama_url http://YOUR-MAIN-PC-IP:11434
```

---

## How to Run It

### Windows Command Prompt (`cmd`)
```cmd
rabbuni doctor                                         :: check provider, models & setup
rabbuni                                                :: launch interactive terminal (or: rcli)
rabbuni "explain decorators with a table and code"     :: one-shot prompt
type app.py | rabbuni "find bugs in this code"         :: pipe a file in
rabbuni "summarize @README.md"                         :: attach a file inline
rabbuni --provider google -m gemini-2.5-flash "hello"  :: quick API override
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
| `rabbuni setup` | Interactive setup wizard (name, provider, URL, hidden API key, model, theme, mode) |
| `rabbuni doctor` | Full system diagnostics (Python, Ollama, API endpoint, masked key, models, icon) |
| `rabbuni greeting [--wait\|random]` | Standalone Daily Greeting window (separate from chat) — shows time-aware wish, live date/time & Bible verse |
| `rabbuni autostart <on\|off\|status>` | Automatically open ONLY the clean Daily Greeting on laptop sign-in (press Enter to close, `n` for another verse, `r` to launch chat) |
| `rabbuni models` | List available models (local Ollama or active API endpoint) |
| `rabbuni config show` | Display all current settings (API key is always masked) |
| `rabbuni config set <key> <value>` | Update `provider`, `model`, `api_base_url`, `api_key`, `ollama_url`, `theme`, `mode`, `num_ctx`, `temperature`, `owner_name` |
| `rabbuni --provider <name>` | Override backend (`ollama`, `google`, `openai_compat`) for one run |
| `rabbuni --model <name>` / `-m` | Temporarily override the model for one run |
| `rabbuni --theme <name>` | Temporarily override theme (`ocean`, `emerald`, `amber`, `rose`) |
| `rabbuni --ctx <tokens>` | Temporarily override Ollama context window size |
| `rabbuni --auto` | Auto-approve edits and shell commands for this run |
| `rabbuni --no-stream` | Print completed Markdown blocks instead of live streaming |
| `rabbuni --version` / `-v` | Show installed version |

---

## Dark-Mode Themes & Output Text Colors

Every response card (`✦ rabbuni`), prompt input line, divider rule, bottom status bar, and autocomplete dropdown menu is styled for comfortable dark-mode reading. Switch live anytime inside chat with **`/theme <name>`** (or `rabbuni --theme <name>`).

| Output Part | `ocean` (default) | `emerald` | `amber` | `rose` |
|---|---|---|---|---|
| **Normal paragraph text** | `#E2E8F0` (soft cool white) | `#ECFDF5` (soft mint white) | `#FEF3C7` (warm cream) | `#FFE4E6` (soft blush) |
| **Headings (`#`, `##`, `###`)** | `#22D3EE` / `#818CF8` / `#34D399` | `#34D399` / `#38BDF8` / `#4ADE80` | `#FBBF24` / `#FB923C` / `#4ADE80` | `#FB7185` / `#C084FC` / `#34D399` |
| **Inline `` `code` ``** | `#22D3EE` on `#0F172A` | `#34D399` on `#06281E` | `#FBBF24` on `#1C1917` | `#FB7185` on `#1E1426` |
| **Code blocks** | `one-dark` | `github-dark` | `monokai` | `dracula` |
| **Table headers** | `#818CF8` (indigo) | `#38BDF8` (sky) | `#FB923C` (orange) | `#C084FC` (purple) |
| **Bullets / numbers** | `#22D3EE` / `#818CF8` | `#34D399` / `#38BDF8` | `#FBBF24` / `#FB923C` | `#FB7185` / `#C084FC` |
| **Prompt & popup bg** | `#0F172A` (active `#1E293B`) | `#06281E` (active `#0F3D2E`) | `#1C1917` (active `#292524`) | `#1E1426` (active `#31203D`) |

- **Answer cards:** Borders highlight in the active theme accent while streaming and settle into a subtle dark border when finished.
- **Prompt input:** Features a subtle top divider, soft eye-friendly typed text, muted placeholder hint, and a matching dark-mode autocomplete menu.
- **Responsive at any screen width (mobile / Termux / split pane / desktop):**
  - **Mobile (`< 52` cols):** Mini logo emblem (`╭─ R >_ ✦ ─╮`), stacked key/value banner, card-style `/help`, `/models`, `/tools`, `/sessions`, and `/status`, compact prompt (`r❯ `), and trimmed toolbar.
  - **Split-pane (`52–75` cols):** Stacked full logo + metadata panel and slimmed table columns.
  - **Desktop (`≥ 76` cols):** Side-by-side logo banner, spacious answer cards, and full multi-column tables.

---

## Recommended Local Models (Ollama Mode)

| Your System RAM / VRAM | Suggested Command | Notes |
|---|---|---|
| **8 GB RAM** | `ollama pull qwen2.5:7b` | Great balance of speed & tool calling (default) |
| **16 GB RAM** | `ollama pull qwen2.5-coder:14b` | Strong coding & multi-file reasoning |
| **32+ GB RAM / High VRAM** | `ollama pull qwen2.5-coder:32b` | Top-tier local engineering performance |
| **Low RAM / No GPU** | Use **`google`** or **`openai_compat`** | Zero local model RAM usage via API key |

> **Auto-fallback:** If a model doesn't support native tool calling, Rabbuni CLI automatically falls back to chat-only mode instead of crashing.

---

## Slash Commands (Inside Chat)

| Command | Description |
|---|---|
| `/help` | Show commands & keyboard shortcuts table |
| `/models` | List available models (local Ollama or active API) |
| `/model <name>` | Switch active model (persisted as default) |
| `/provider [name]` | View or switch backend (`ollama`, `google`, `openai_compat`) |
| `/url [base_url]` | View or set custom OpenAI-compatible API base URL live |
| `/key [clear]` | View (masked), enter (hidden input), or clear your API key |
| `/start` | Launch local `ollama serve` in the background |
| `/tools` | Show all 18 tools and approval state |
| `/plan` | View the current live task checklist |
| `/skills` | List reusable on-demand skills under `~/.rabbuni/skills/` |
| `/skill <name\|new <n>>` | Load a skill into chat or create a starter template |
| `/init` | Create starter `RABBUNI.md` project rules in the current folder |
| `/compact` | Summarize older chat turns to free context window space |
| `/mode <ask\|auto>` | Toggle approval prompts vs auto-approve |
| `/theme <name>` | Switch color theme (`ocean`, `emerald`, `amber`, `rose`) |
| `/textcolor <color\|reset>` | Customize output body text color independently from the theme |
| `/memory [add <text>\|clear]` | View, append, or clear personal `~/.rabbuni/MEMORY.md` |
| `/save [name]` | Save the current conversation session |
| `/load <name>` | Resume a saved session |
| `/sessions` | List saved sessions |
| `/export [file.md]` | Export conversation to a formatted Markdown file |
| `/undo` | Remove the last user turn and reply |
| `/retry` | Re-run your last prompt (great after switching models/providers) |
| `/diff` | Show `git status` and `git diff --stat` |
| `/update` | Pull the latest updates from GitHub (`git pull --ff-only`) |
| `/setup` | Re-run the interactive setup wizard anytime |
| `/banner` | Redraw the startup banner to fit a resized terminal |
| `/verse [random]` | Show today's daily Bible verse (or a random one) |
| `/greeting <on\|off>` | Toggle the daily greeting, date/time, wish & Bible verse |
| `/status` | Show provider, model, masked key, rules, skills, context & system info |
| `/copy [code]` | Copy the last response (or *only* the last fenced code block) |
| `/clear` | Clear conversation messages |
| `/exit` | Quit Rabbuni CLI (also `Ctrl+D` or `quit`) |

**Shortcuts:** `Esc + Enter` inserts a newline · `Tab` autocompletes `/commands` and `@files`.

---

## Data Storage & Security

All personal data lives strictly on **your own machine** under `~/.rabbuni/` (override with `RABBUNI_HOME`):

| File | Purpose |
|---|---|
| `~/.rabbuni/config.json` | Name, provider, URL, optional API key, model, `num_ctx`, theme, mode, custom `system_prompt` |
| `~/.rabbuni/MEMORY.md` | Durable facts/preferences injected into every prompt |
| `~/.rabbuni/history` | Persistent terminal input history |
| `~/.rabbuni/sessions/*.json` | Saved conversations (never include API keys) |

- Prefer environment variables (`GEMINI_API_KEY`, `RABBUNI_API_KEY`, `OPENAI_API_KEY`) if you don't want any key stored on disk.
- Run `/key clear` or `rabbuni config set api_key clear` to remove a saved key immediately.

---

## Troubleshooting & FAQ

| Issue | Solution |
|---|---|
| `'rabbuni' is not recognized` | Close and reopen CMD/PowerShell, or run `python -m rabbuni_cli`. Ensure Python's `Scripts/` directory is on your `PATH`. |
| `Ollama server is offline` | Type `/start` inside `rabbuni`, run `ollama serve`, or switch to an API key via `/provider google` + `/key`. |
| `Authentication failed (401/403)` | Verify your key with `/key` or `GEMINI_API_KEY` / `RABBUNI_API_KEY`. |
| `Rate limit reached (429)` | Wait a moment, switch to another model with `/model`, or switch to local Ollama (`/provider ollama`). |
| `No Ollama models found` | Pull a model with `ollama pull qwen2.5:7b` and verify via `rabbuni models`. |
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
│   ├── config.py              # Config, provider presets, masked keys & 4 color themes
│   ├── ollama_client.py       # Resilient httpx Ollama client + disk scan + /start
│   ├── api_client.py          # SSE streaming client for Google AI Studio & OpenAI-compat APIs
│   ├── tools.py               # 18 local file, laptop, web search, skill & automation tools
│   ├── memory.py              # MEMORY.md & session persistence
│   ├── agent.py               # Multi-provider tool-calling loop, @file, /undo, /export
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
