# build_exe.ps1 - Build the distributable QuoteX folder (Plan 4, Phase C).
#
# Produces dist/QuoteX/ containing:
#   QuoteX.exe          (single file, windowed - runs in the background;
#                        bundles Python runtime, libs, frontend, static)
#
# On first launch QuoteX.exe creates db.sqlite3, media/, and .env beside itself.
#
# Usage:  .\build_exe.ps1
#         .\build_exe.ps1 -SkipFrontend   # reuse an existing frontend build
#         .\build_exe.ps1 -DebugConsole   # keep a console window (for debugging)

#Requires -Version 5.1
[CmdletBinding()]
param(
  [switch]$SkipFrontend,
  [switch]$SkipCollectStatic,
  [switch]$DebugConsole
)

$ErrorActionPreference = 'Stop'
$root = $PSScriptRoot
Set-Location -LiteralPath $root

function Step($msg) { Write-Host "==> $msg" -ForegroundColor Cyan }

# --- 1. Virtual environment + dependencies ---
Step 'Verifying Python environment'
$py = Join-Path $root '.venv\Scripts\python.exe'
if (-not (Test-Path $py)) {
  $py = 'python'
}
& $py -c "import waitress, PyInstaller; print('build deps OK')" | Out-Null
if ($LASTEXITCODE -ne 0) {
  Write-Error "Missing build dependencies. Run: .venv\Scripts\pip install waitress pyinstaller cryptography pillow pymupdf langchain-openai"
}

# --- 2. Frontend build ---
if (-not $SkipFrontend) {
  Step 'Building frontend (npm run build)'
  Push-Location (Join-Path $root 'frontend')
  try {
    if (Test-Path (Join-Path $root 'frontend\node_modules')) {
      npm run build
    } else {
      npm install
      npm run build
    }
    if ($LASTEXITCODE -ne 0) { throw 'frontend build failed' }
  }
  finally { Pop-Location }
} else {
  Write-Host '   (skipped frontend build)'
}

# --- 3. Collect static (admin + DRF + frontend bundles) ---
if (-not $SkipCollectStatic) {
  Step 'Collecting static files (collectstatic)'
  & $py manage.py collectstatic --noinput
  if ($LASTEXITCODE -ne 0) { throw 'collectstatic failed' }
} else {
  Write-Host '   (skipped collectstatic)'
}

# --- 4. PyInstaller ---
# Build into a staging folder first. Never let PyInstaller touch the live
# dist/QuoteX while user-owned db.sqlite3, media/, .env, or QuoteX.log are
# beside the executable. Only the executable is published into the release
# folder below.
Step 'Building executable with PyInstaller (one-file mode)'
if (Get-Process -Name 'QuoteX' -ErrorAction SilentlyContinue) {
  throw 'QuoteX.exe is running. Close it before building so the runtime files are not locked.'
}

$env:DISTUTILS_USE_SDK = 'true'  # noqa: quiet some build noise
$stagingRoot = Join-Path $root '.quotex-build-dist'
$workRoot = Join-Path $root '.quotex-build-work'
$out = Join-Path $root 'dist\QuoteX'
Remove-Item $stagingRoot, $workRoot -Recurse -Force -ErrorAction SilentlyContinue

$args = @(
  'QuoteX.spec', '--noconfirm', '--clean',
  '--distpath', $stagingRoot,
  '--workpath', $workRoot
)
if ($DebugConsole) {
  # Console variant: live log terminal; closing it stops the app.
  $env:QUOTEX_CONSOLE = '1'
  Write-Host '   (building console variant)'
} else {
  Remove-Item Env:QUOTEX_CONSOLE -ErrorAction SilentlyContinue
}
& $py -m PyInstaller @args
if ($LASTEXITCODE -ne 0) { throw 'PyInstaller build failed' }

$staged = Join-Path $stagingRoot 'QuoteX.exe'
if (-not (Test-Path $staged)) {
  throw "PyInstaller output not found: $staged"
}
New-Item -ItemType Directory -Path $out -Force | Out-Null
Copy-Item $staged $out -Force
# Leftover runtime folder from an older one-directory build.
$runtime = Join-Path $out '_internal'
if (Test-Path $runtime) {
  Remove-Item $runtime -Recurse -Force
}
Remove-Item $stagingRoot, $workRoot -Recurse -Force -ErrorAction SilentlyContinue

# --- 5. Summary ---
Write-Host ''
Step "Build complete"
Write-Host ("   Output: {0}" -f $out)
Write-Host "   Run:    $out\QuoteX.exe   (first launch creates the database)"
Write-Host "   Logs:   $out\QuoteX.log"
Write-Host "   Admin:  $out\QuoteX.exe manage createsuperuser"
