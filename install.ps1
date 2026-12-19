# Rabbuni CLI — Windows One-Command Installer
# Usage (PowerShell): .\install.ps1
# Optional:           .\install.ps1 -CreateShortcut

param(
    [switch]$CreateShortcut
)

$ErrorActionPreference = "Stop"
$RepoRoot = Split-Path -Parent $MyInvocation.MyCommand.Path

Write-Host ""
Write-Host "  Rabbuni CLI Installer (Windows)" -ForegroundColor Cyan
Write-Host "  -------------------------------" -ForegroundColor DarkGray

# 1. Check Python
if (-not (Get-Command python -ErrorAction SilentlyContinue)) {
    Write-Host "  [!] Python 3.10+ is required. Install from https://www.python.org/downloads/" -ForegroundColor Red
    exit 1
}
$pyVer = python --version
Write-Host "  [ok] Found $pyVer" -ForegroundColor Green

# 2. Check Ollama (warn only — install can continue)
if (Get-Command ollama -ErrorAction SilentlyContinue) {
    $ollamaVer = ollama --version 2>&1 | Select-Object -First 1
    Write-Host "  [ok] Found Ollama ($ollamaVer)" -ForegroundColor Green
} else {
    Write-Host "  [!] Ollama not found. Install from https://ollama.com/download" -ForegroundColor Yellow
}

# 3. Install package in editable mode
Write-Host "  [..] Installing rabbuni-cli..." -ForegroundColor Cyan
python -m pip install --upgrade --no-build-isolation -e "$RepoRoot"
if ($LASTEXITCODE -ne 0) {
    Write-Host "  [!] Installation failed." -ForegroundColor Red
    exit 1
}
Write-Host "  [ok] Installed commands: rabbuni, rcli" -ForegroundColor Green

# 4. Optional Desktop shortcut with custom icon
if ($CreateShortcut) {
    $desktop = [Environment]::GetFolderPath("Desktop")
    $shortcutPath = Join-Path $desktop "Rabbuni CLI.lnk"
    $iconPath = Join-Path $RepoRoot "assets\icon.ico"
    $wsh = New-Object -ComObject WScript.Shell
    $shortcut = $wsh.CreateShortcut($shortcutPath)
    $shortcut.TargetPath = "cmd.exe"
    $shortcut.Arguments = "/k rabbuni"
    $shortcut.WorkingDirectory = [Environment]::GetFolderPath("UserProfile")
    if (Test-Path $iconPath) {
        $shortcut.IconLocation = $iconPath
    }
    $shortcut.Description = "Rabbuni CLI — Local terminal coding assistant powered by Ollama"
    $shortcut.Save()
    Write-Host "  [ok] Created Desktop shortcut: $shortcutPath" -ForegroundColor Green
}

# 5. Diagnostics
Write-Host ""
rabbuni doctor
Write-Host ""
Write-Host "  Next steps:" -ForegroundColor Cyan
Write-Host "    1. Personalize your profile:  rabbuni setup" -ForegroundColor White
Write-Host "    2. Launch in any terminal:    rabbuni   (or: rcli)" -ForegroundColor White
Write-Host ""
