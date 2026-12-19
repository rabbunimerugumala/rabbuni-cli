#!/usr/bin/env bash
# Rabbuni CLI — macOS / Linux One-Command Installer
# Usage: chmod +x install.sh && ./install.sh

set -euo pipefail

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

echo ""
echo "  Rabbuni CLI Installer (macOS / Linux)"
echo "  -------------------------------------"

# 1. Check Python 3
if ! command -v python3 >/dev/null 2>&1; then
  echo "  [!] Python 3.10+ is required. Install python3 first."
  exit 1
fi
echo "  [ok] Found $(python3 --version)"

# 2. Check Ollama (warn only)
if command -v ollama >/dev/null 2>&1; then
  echo "  [ok] Found Ollama ($(ollama --version 2>&1 | head -n1))"
else
  echo "  [!] Ollama not found. Install from https://ollama.com/download"
fi

# 3. Prefer pipx or uv when available, otherwise pip
if command -v uv >/dev/null 2>&1; then
  echo "  [..] Installing via uv tool..."
  uv tool install --editable --force "$REPO_ROOT"
elif command -v pipx >/dev/null 2>&1; then
  echo "  [..] Installing via pipx..."
  pipx install --editable --force "$REPO_ROOT"
else
  echo "  [..] Installing via pip..."
  python3 -m pip install --user --no-build-isolation -e "$REPO_ROOT"
fi

echo "  [ok] Installed commands: rabbuni, rcli"
echo ""
rabbuni doctor || true
echo ""
echo "  Next steps:"
echo "    1. Personalize your profile:  rabbuni setup"
echo "    2. Launch in any terminal:    rabbuni   (or: rcli)"
echo ""
