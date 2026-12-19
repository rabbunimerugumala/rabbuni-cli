# Contributing to Rabbuni CLI

Thank you for helping improve **Rabbuni CLI**!

## Development Setup

```bash
git clone https://github.com/rabbunimerugumala/rabbuni-cli.git
cd rabbuni-cli
python -m pip install -e ".[dev]"
```

## Running Tests

```bash
pytest -v
```

## Code Guidelines

- Keep modules focused and readable (`config.py`, `ollama_client.py`, `api_client.py`, `tools.py`, `memory.py`, `agent.py`, `ui.py`, `cli.py`).
- Add unit tests under `tests/` for new tools, providers, config options, or slash commands.
- Never log, commit, or print unmasked API keys in tests, output, or docs.
- Make sure both **Windows** (PowerShell/CMD) and **POSIX** (macOS/Linux) work cleanly.
- Avoid introducing heavy dependencies when Python stdlib or existing deps (`httpx`, `rich`, `prompt-toolkit`, `pydantic`) suffice.
- Test `rabbuni doctor` and `pytest -v` before opening a pull request.

## Submitting Changes

1. Fork the repository and create a feature branch.
2. Commit clear, focused changes.
3. Open a Pull Request describing what changed and how you tested it.
