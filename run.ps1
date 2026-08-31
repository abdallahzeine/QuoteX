# run.ps1 - Opens two separate PowerShell terminals for backend and frontend.
# Usage:  .\run.ps1

$ErrorActionPreference = 'Stop'

# Project root = directory this script lives in
$root = $PSScriptRoot

$backendDir  = Join-Path $root ''
$frontendDir = Join-Path $root 'frontend'
$venvActivate = Join-Path $root '.venv\Scripts\Activate.ps1'

# --- Backend terminal (Django) ---
$backendCmd = "Set-Location -LiteralPath '$backendDir'; if (Test-Path '$venvActivate') { . '$venvActivate' }; python manage.py runserver"
Start-Process powershell -ArgumentList '-NoExit', '-Command', $backendCmd

# --- Frontend terminal (Vite) ---
$frontendCmd = "Set-Location -LiteralPath '$frontendDir'; npm run dev"
Start-Process powershell -ArgumentList '-NoExit', '-Command', $frontendCmd

Write-Host "Opened backend  -> http://127.0.0.1:8000"
Write-Host "Opened frontend -> http://127.0.0.1:5173"
