# Build Sai for Windows (run on Windows, PowerShell)
# Produces dist\Sai.exe (single file, no Python needed to run)
$ErrorActionPreference = "Stop"
Set-Location (Split-Path $PSScriptRoot -Parent)

if (-not (Test-Path ".venv")) { python -m venv .venv }
.\.venv\Scripts\python -m pip install --upgrade pip
.\.venv\Scripts\python -m pip install -r requirements.txt pyinstaller

.\.venv\Scripts\pyinstaller --noconfirm --onefile --windowed `
  --name "Sai" `
  --paths src `
  src\sai_agent\__main__.py

Write-Host "`nBuilt: dist\Sai.exe"
Write-Host "First run: open it, click LLM Settings, paste your free LLM API base URL + model + key."
