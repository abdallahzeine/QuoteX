# build_desktop.ps1 - Build the QuoteX Windows desktop installer.
#
# Produces:
#   dist\installer\QuoteX-Setup-<version>.exe
#
# Incremental build pipeline:
#   1. Isolated Python 3.12 build venv (.quotex-build\venv) via uv
#   2. React frontend build (frontend\dist) — skipped if frontend inputs unchanged
#   3. Django collectstatic + PyInstaller backend (.quotex-build\backend\) — skipped
#      if Python inputs unchanged (frontend-only updates swap _internal\frontend_dist)
#   4. Tauri 2 Rust shell (desktop\) — compiled ONLY when Rust inputs change;
#      frontend-only / Python-only changes skip Cargo and run `tauri bundle`
#   5. Per-user NSIS installer published to dist\installer\QuoteX-Setup-<version>.exe
#
# Usage:
#   .\build_desktop.ps1          # incremental build (rebuilds only what changed)
#   .\build_desktop.ps1 -Clean   # full clean rebuild (clears caches, stamps, Rust release)

#Requires -Version 5.1
[CmdletBinding()]
param(
  [switch]$Clean
)

$ErrorActionPreference = 'Stop'
$root = $PSScriptRoot
Set-Location -LiteralPath $root

$utf8NoBom = New-Object System.Text.UTF8Encoding($false)
$stampSchemaVersion = 2
$pythonVersion = '3.12'
$pyInstallerSpec = 'pyinstaller==6.22.0'

function Step($msg) { Write-Host "==> $msg" -ForegroundColor Cyan }

function Write-Utf8File([string]$Path, [string]$Text) {
  $dir = [System.IO.Path]::GetDirectoryName($Path)
  if ($dir -and -not (Test-Path -LiteralPath $dir)) {
    New-Item -ItemType Directory -Path $dir -Force | Out-Null
  }
  [System.IO.File]::WriteAllText($Path, $Text, $utf8NoBom)
}

function Read-JsonSafe([string]$Path) {
  if (-not (Test-Path -LiteralPath $Path)) { return $null }
  try {
    return (Get-Content -LiteralPath $Path -Raw -Encoding UTF8 | ConvertFrom-Json)
  } catch {
    return $null
  }
}

function Read-TrimmedText([string]$Path) {
  if (-not (Test-Path -LiteralPath $Path)) { return '' }
  try {
    return ([System.IO.File]::ReadAllText($Path, $utf8NoBom)).Trim()
  } catch {
    return ''
  }
}

function Read-CargoVersion([string]$CargoTomlPath) {
  if (-not (Test-Path -LiteralPath $CargoTomlPath -PathType Leaf)) {
    throw "Cargo.toml not found at $CargoTomlPath"
  }
  $inPackage = $false
  foreach ($line in [System.IO.File]::ReadAllLines($CargoTomlPath)) {
    $trimmed = $line.Trim()
    if ($trimmed -match '^\[(.+)\]$') {
      $inPackage = ($Matches[1].Trim() -eq 'package')
      continue
    }
    if ($inPackage -and $trimmed -match '^version\s*=\s*"([^"]+)"') {
      return $Matches[1].Trim()
    }
  }
  throw "Could not find [package] version in $CargoTomlPath"
}

function Get-TreeFiles {
  param(
    [string]$Directory,
    [string[]]$SkipDirs = @(),
    [string[]]$SkipExts = @()
  )
  $result = New-Object System.Collections.Generic.List[string]
  if (-not (Test-Path -LiteralPath $Directory)) { return $result }

  $skipDirSet = New-Object 'System.Collections.Generic.HashSet[string]' ([System.StringComparer]::OrdinalIgnoreCase)
  foreach ($d in $SkipDirs) { [void]$skipDirSet.Add($d) }
  $skipExtSet = New-Object 'System.Collections.Generic.HashSet[string]' ([System.StringComparer]::OrdinalIgnoreCase)
  foreach ($e in $SkipExts) { [void]$skipExtSet.Add($e) }

  $stack = New-Object System.Collections.Generic.Stack[string]
  $stack.Push($Directory)
  while ($stack.Count -gt 0) {
    $current = $stack.Pop()
    foreach ($sub in [System.IO.Directory]::EnumerateDirectories($current)) {
      $name = [System.IO.Path]::GetFileName($sub)
      if (-not $skipDirSet.Contains($name)) {
        $stack.Push($sub)
      }
    }
    foreach ($file in [System.IO.Directory]::EnumerateFiles($current)) {
      $ext = [System.IO.Path]::GetExtension($file)
      if (-not $skipExtSet.Contains($ext)) {
        $result.Add($file)
      }
    }
  }
  return $result
}

function Get-ContentDigest {
  param(
    [string[]]$FilePaths = @(),
    [string[]]$Tokens = @()
  )
  $sha = [System.Security.Cryptography.SHA256]::Create()
  try {
    $utf8 = [System.Text.Encoding]::UTF8
    $nul = [byte[]]@(0)

    foreach ($tok in $Tokens) {
      $bytes = $utf8.GetBytes("T:$tok")
      [void]$sha.TransformBlock($bytes, 0, $bytes.Length, $null, 0)
      [void]$sha.TransformBlock($nul, 0, 1, $null, 0)
    }

    $seen = New-Object 'System.Collections.Generic.HashSet[string]' ([System.StringComparer]::OrdinalIgnoreCase)
    $unique = New-Object System.Collections.Generic.List[string]
    foreach ($p in $FilePaths) {
      if ($p -and (Test-Path -LiteralPath $p -PathType Leaf) -and $seen.Add($p)) {
        $unique.Add($p)
      }
    }
    $sorted = $unique | Sort-Object { $_.ToLowerInvariant() }

    foreach ($full in $sorted) {
      $rel = $full
      if ($full.StartsWith($root, [System.StringComparison]::OrdinalIgnoreCase)) {
        $rel = $full.Substring($root.Length).TrimStart('\', '/')
      }
      $rel = $rel.Replace('\', '/')
      $hdr = $utf8.GetBytes("F:$rel")
      [void]$sha.TransformBlock($hdr, 0, $hdr.Length, $null, 0)
      [void]$sha.TransformBlock($nul, 0, 1, $null, 0)

      $content = [System.IO.File]::ReadAllBytes($full)
      if ($content.Length -gt 0) {
        [void]$sha.TransformBlock($content, 0, $content.Length, $null, 0)
      }
      [void]$sha.TransformBlock($nul, 0, 1, $null, 0)
    }

    [void]$sha.TransformFinalBlock([byte[]]@(), 0, 0)
    return ([System.BitConverter]::ToString($sha.Hash) -replace '-', '').ToLowerInvariant()
  } finally {
    $sha.Dispose()
  }
}

function Copy-DirectoryFast([string]$Source, [string]$Destination) {
  if (Test-Path -LiteralPath $Destination) {
    Remove-Item -LiteralPath $Destination -Recurse -Force
  }
  New-Item -ItemType Directory -Path $Destination -Force | Out-Null
  & robocopy $Source $Destination /E /NFL /NDL /NJH /NJS /NC /NS /NP /R:2 /W:1 | Out-Null
  $rc = $LASTEXITCODE
  $global:LASTEXITCODE = 0
  if ($rc -ge 8) {
    throw "Failed to copy '$Source' to '$Destination' (robocopy exit code $rc)."
  }
}

function Swap-DirectoryAtomic([string]$StagedSource, [string]$LiveTarget) {
  $parent = [System.IO.Path]::GetDirectoryName($LiveTarget)
  $leaf = [System.IO.Path]::GetFileName($LiveTarget)
  $newDir = Join-Path $parent "$leaf.new"
  $oldDir = Join-Path $parent "$leaf.old"

  if (Test-Path -LiteralPath $newDir) { Remove-Item -LiteralPath $newDir -Recurse -Force }
  if (Test-Path -LiteralPath $oldDir) { Remove-Item -LiteralPath $oldDir -Recurse -Force }

  Copy-DirectoryFast $StagedSource $newDir

  $movedOld = $false
  try {
    if (Test-Path -LiteralPath $LiveTarget) {
      [System.IO.Directory]::Move($LiveTarget, $oldDir)
      $movedOld = $true
    }
    [System.IO.Directory]::Move($newDir, $LiveTarget)
  } catch {
    if ($movedOld -and (Test-Path -LiteralPath $oldDir) -and -not (Test-Path -LiteralPath $LiveTarget)) {
      try { [System.IO.Directory]::Move($oldDir, $LiveTarget) } catch {}
    }
    throw
  }

  if (Test-Path -LiteralPath $oldDir) {
    Remove-Item -LiteralPath $oldDir -Recurse -Force -ErrorAction SilentlyContinue
  }
}

function Swap-FileAtomic([string]$StagedFile, [string]$LiveFile) {
  $dir = [System.IO.Path]::GetDirectoryName($LiveFile)
  if ($dir -and -not (Test-Path -LiteralPath $dir)) {
    New-Item -ItemType Directory -Path $dir -Force | Out-Null
  }
  $newFile = "$LiveFile.new"
  $oldFile = "$LiveFile.old"

  if (Test-Path -LiteralPath $newFile) { Remove-Item -LiteralPath $newFile -Force }
  if (Test-Path -LiteralPath $oldFile) { Remove-Item -LiteralPath $oldFile -Force }

  [System.IO.File]::Copy($StagedFile, $newFile, $true)

  $movedOld = $false
  try {
    if (Test-Path -LiteralPath $LiveFile) {
      [System.IO.File]::Move($LiveFile, $oldFile)
      $movedOld = $true
    }
    [System.IO.File]::Move($newFile, $LiveFile)
  } catch {
    if ($movedOld -and (Test-Path -LiteralPath $oldFile) -and -not (Test-Path -LiteralPath $LiveFile)) {
      try { [System.IO.File]::Move($oldFile, $LiveFile) } catch {}
    }
    throw
  }

  if (Test-Path -LiteralPath $oldFile) {
    Remove-Item -LiteralPath $oldFile -Force -ErrorAction SilentlyContinue
  }
}

# --- 0. Prerequisites and paths ---
if (-not (Get-Command 'uv' -ErrorAction SilentlyContinue)) {
  throw "uv is required to build QuoteX, but 'uv' was not found on PATH."
}
if (-not (Get-Command 'cargo' -ErrorAction SilentlyContinue)) {
  throw "Rust/cargo is required to build QuoteX, but 'cargo' was not found on PATH."
}

$desktopDir = Join-Path $root 'desktop'
$cargoTomlPath = Join-Path $desktopDir 'Cargo.toml'
$version = Read-CargoVersion $cargoTomlPath

$buildRoot = Join-Path $root '.quotex-build'
$buildVenv = Join-Path $buildRoot 'venv'
$py = Join-Path $buildVenv 'Scripts\python.exe'
$workRoot = Join-Path $buildRoot 'work'
$stagingRoot = Join-Path $buildRoot 'dist'
$backendDir = Join-Path $buildRoot 'backend'
$backendExe = Join-Path $backendDir 'QuoteXBackend.exe'
$backendInternal = Join-Path $backendDir '_internal'
$backendFrontend = Join-Path $backendInternal 'frontend_dist'
$backendStatic = Join-Path $backendInternal 'staticfiles'
$backendStampPath = Join-Path $buildRoot 'backend.stamp.json'
$installerStampPath = Join-Path $buildRoot 'installer.stamp.json'

$venvStampPath = Join-Path $buildRoot 'venv.stamp'
$feStampPath = Join-Path $buildRoot 'frontend.stamp'
$staticStampPath = Join-Path $buildRoot 'static.stamp'
$rustStampPath = Join-Path $buildRoot 'rust.stamp'
$buildStatePath = Join-Path $buildRoot 'build.state'
$reqBuildIn = Join-Path $buildRoot 'requirements-build.in'
$reqBuildLock = Join-Path $buildRoot 'requirements-build.lock'

$feDir = Join-Path $root 'frontend'
$frontendDist = Join-Path $feDir 'dist'
$tauriCmd = Join-Path $feDir 'node_modules\.bin\tauri.cmd'
$rustReleaseExe = Join-Path $desktopDir 'target\release\QuoteX.exe'
$nsisBundleDir = Join-Path $desktopDir 'target\release\bundle\nsis'

$installerOutDir = Join-Path $root 'dist\installer'
$installerOutExe = Join-Path $installerOutDir "QuoteX-Setup-$version.exe"

# --- 1. Hash real inputs ---
$reqPath = Join-Path $root 'req.txt'
$venvHash = Get-ContentDigest -FilePaths @($reqPath) -Tokens @("python=$pythonVersion", "pyinstaller=$pyInstallerSpec")

$feFiles = New-Object System.Collections.Generic.List[string]
foreach ($f in (Get-TreeFiles -Directory (Join-Path $feDir 'src'))) { $feFiles.Add($f) }
foreach ($f in (Get-TreeFiles -Directory (Join-Path $feDir 'public'))) { $feFiles.Add($f) }
foreach ($name in @('index.html', 'package.json', 'package-lock.json')) {
  $p = Join-Path $feDir $name
  if (Test-Path -LiteralPath $p -PathType Leaf) { $feFiles.Add($p) }
}
foreach ($pattern in @('vite.config.*', 'tsconfig*.json', '.env*')) {
  foreach ($item in (Get-ChildItem -LiteralPath $feDir -Filter $pattern -File -ErrorAction SilentlyContinue)) {
    $feFiles.Add($item.FullName)
  }
}
$frontendHash = Get-ContentDigest -FilePaths $feFiles.ToArray()

$staticFiles = New-Object System.Collections.Generic.List[string]
$settingsPath = Join-Path $root 'main\settings.py'
if (Test-Path -LiteralPath $settingsPath -PathType Leaf) { $staticFiles.Add($settingsPath) }
foreach ($dir in @((Join-Path $root 'backend\static'), (Join-Path $root 'main\static'), (Join-Path $root 'static'))) {
  foreach ($f in (Get-TreeFiles -Directory $dir)) { $staticFiles.Add($f) }
}
$staticHash = Get-ContentDigest -FilePaths $staticFiles.ToArray() -Tokens @("venv=$venvHash")

$pyFiles = New-Object System.Collections.Generic.List[string]
foreach ($dir in @((Join-Path $root 'backend'), (Join-Path $root 'main'))) {
  foreach ($f in (Get-TreeFiles -Directory $dir -SkipDirs @('__pycache__', '.pytest_cache') -SkipExts @('.pyc', '.pyo', '.tmp', '.bak'))) {
    $pyFiles.Add($f)
  }
}
foreach ($name in @('launcher.py', 'manage.py', 'QuoteX.spec', 'req.txt')) {
  $p = Join-Path $root $name
  if (Test-Path -LiteralPath $p -PathType Leaf) { $pyFiles.Add($p) }
}
$pythonHash = Get-ContentDigest -FilePaths $pyFiles.ToArray() -Tokens @("venv=$venvHash", "static=$staticHash")

$rustFiles = New-Object System.Collections.Generic.List[string]
foreach ($dir in @(
  (Join-Path $desktopDir 'src'),
  (Join-Path $desktopDir 'ui'),
  (Join-Path $desktopDir 'capabilities'),
  (Join-Path $desktopDir 'icons')
)) {
  foreach ($f in (Get-TreeFiles -Directory $dir)) { $rustFiles.Add($f) }
}
foreach ($name in @('Cargo.toml', 'Cargo.lock', 'build.rs', 'tauri.conf.json', 'rust-toolchain.toml')) {
  $p = Join-Path $desktopDir $name
  if (Test-Path -LiteralPath $p -PathType Leaf) { $rustFiles.Add($p) }
}
$rustHash = Get-ContentDigest -FilePaths $rustFiles.ToArray() -Tokens @("version=$version")

$nsisFiles = New-Object System.Collections.Generic.List[string]
foreach ($f in (Get-TreeFiles -Directory (Join-Path $desktopDir 'nsis'))) { $nsisFiles.Add($f) }
foreach ($name in @('tauri.conf.json', 'icons\icon.ico')) {
  $p = Join-Path $desktopDir $name
  if (Test-Path -LiteralPath $p -PathType Leaf) { $nsisFiles.Add($p) }
}
$nsisHash = Get-ContentDigest -FilePaths $nsisFiles.ToArray() -Tokens @("version=$version")

# --- 2. Inspect stamps and decide what to rebuild ---
$buildState = Read-TrimmedText $buildStatePath
$lastBuildFailed = ($buildState -ne '' -and $buildState -ne 'ok')

$installerStamp = Read-JsonSafe $installerStampPath
$installerStampValid = (
  $null -ne $installerStamp -and
  $installerStamp.schema_version -eq $stampSchemaVersion -and
  $installerStamp.status -eq 'ok' -and
  $installerStamp.version -eq $version -and
  (Test-Path -LiteralPath $installerOutExe -PathType Leaf)
)

$backendStamp = Read-JsonSafe $backendStampPath
$backendHealthy = (
  $null -ne $backendStamp -and
  $backendStamp.schema_version -eq $stampSchemaVersion -and
  $backendStamp.status -eq 'ok' -and
  (Test-Path -LiteralPath $backendExe -PathType Leaf) -and
  (Test-Path -LiteralPath $backendInternal -PathType Container) -and
  (Test-Path -LiteralPath (Join-Path $backendFrontend 'index.html') -PathType Leaf) -and
  (Test-Path -LiteralPath $backendStatic -PathType Container)
)

$forceFull = $Clean.IsPresent -or $lastBuildFailed

if (
  (-not $forceFull) -and
  $installerStampValid -and
  $backendHealthy -and
  ($installerStamp.venv_hash -eq $venvHash) -and
  ($installerStamp.python_hash -eq $pythonHash) -and
  ($installerStamp.frontend_hash -eq $frontendHash) -and
  ($installerStamp.rust_hash -eq $rustHash) -and
  ($installerStamp.nsis_hash -eq $nsisHash)
) {
  Step "Nothing changed since the last build (v$version) — skipping rebuild"
  Write-Host ("   Installer: {0}" -f $installerOutExe)
  return
}

New-Item -ItemType Directory -Path $buildRoot -Force | Out-Null
Write-Utf8File $buildStatePath 'in_progress'

$cleanCaches = $Clean.IsPresent -or $lastBuildFailed
if ($cleanCaches) {
  if ($Clean) {
    Step 'Clean rebuild requested — clearing PyInstaller, Rust release, and build stamps'
  } else {
    Step 'Previous build did not finish cleanly — forcing full rebuild'
  }
  Remove-Item $workRoot, $stagingRoot, $backendDir, $backendStampPath, $installerStampPath, $feStampPath, $staticStampPath, $rustStampPath -Recurse -Force -ErrorAction SilentlyContinue
  if ($Clean) {
    Remove-Item $venvStampPath -Force -ErrorAction SilentlyContinue
    $rustReleaseDir = Join-Path $desktopDir 'target\release'
    if (Test-Path -LiteralPath $rustReleaseDir) {
      Remove-Item -LiteralPath $rustReleaseDir -Recurse -Force
    }
  }
  $backendHealthy = $false
}

$needPython = (-not $backendHealthy) -or ($backendStamp.python_hash -ne $pythonHash) -or ($backendStamp.venv_hash -ne $venvHash)
$venvStamp = Read-TrimmedText $venvStampPath
$needVenv = $Clean.IsPresent -or (-not (Test-Path -LiteralPath $py -PathType Leaf)) -or ($venvStamp -ne $venvHash)

$feStamp = Read-TrimmedText $feStampPath
$needFrontendBuild = (
  $cleanCaches -or
  (-not (Test-Path -LiteralPath (Join-Path $frontendDist 'index.html') -PathType Leaf)) -or
  ($feStamp -ne $frontendHash)
)
$needFrontendStage = $needPython -or (-not $backendHealthy) -or ($backendStamp.frontend_hash -ne $frontendHash)

$staticStamp = Read-TrimmedText $staticStampPath
$staticDir = Join-Path $root 'staticfiles'
$needStatic = $needPython -and (
  $cleanCaches -or
  (-not (Test-Path -LiteralPath (Join-Path $staticDir 'admin\css\base.css') -PathType Leaf)) -or
  ($staticStamp -ne $staticHash)
)

$rustStamp = Read-TrimmedText $rustStampPath
$needRustBuild = (
  $cleanCaches -or
  (-not (Test-Path -LiteralPath $rustReleaseExe -PathType Leaf)) -or
  ($rustStamp -ne $rustHash)
)

# --- 3. Ensure frontend node_modules (provides Vite + Tauri CLI) ---
if (-not (Test-Path -LiteralPath $tauriCmd -PathType Leaf)) {
  Step 'Installing frontend dependencies (including Tauri CLI)'
  Push-Location $feDir
  try {
    npm install
    if ($LASTEXITCODE -ne 0) { throw 'npm install failed' }
  } finally {
    Pop-Location
  }
}

# --- 4. Isolated uv Python build environment (only when Python build is needed) ---
if ($needPython) {
  if ($needVenv) {
    Step "Syncing isolated build environment (.quotex-build/venv, Python $pythonVersion)"
    if (-not (Test-Path -LiteralPath $py -PathType Leaf)) {
      & uv venv $buildVenv --python $pythonVersion --clear
      if ($LASTEXITCODE -ne 0) { throw 'uv venv creation failed' }
    } else {
      $pyVerOut = (& $py -c "import sys; print(f'{sys.version_info.major}.{sys.version_info.minor}')" 2>$null)
      if ($LASTEXITCODE -ne 0 -or $pyVerOut.Trim() -ne $pythonVersion) {
        & uv venv $buildVenv --python $pythonVersion --clear
        if ($LASTEXITCODE -ne 0) { throw 'uv venv recreation failed' }
      }
    }

    $reqInContent = "-r ../req.txt`n$pyInstallerSpec`n"
    Write-Utf8File $reqBuildIn $reqInContent
    & uv pip compile $reqBuildIn --python $py --output-file $reqBuildLock --quiet
    if ($LASTEXITCODE -ne 0) { throw 'uv pip compile failed' }

    & uv pip sync $reqBuildLock --python $py --quiet
    if ($LASTEXITCODE -ne 0) { throw 'uv pip sync failed' }

    Write-Utf8File $venvStampPath $venvHash
  } else {
    Write-Host '   (reusing synced .quotex-build/venv)'
  }
}

# --- 5. Frontend build ---
if ($needFrontendBuild) {
  Step 'Building frontend (npm run build)'
  Push-Location $feDir
  try {
    npm run build
    if ($LASTEXITCODE -ne 0) { throw 'frontend build failed' }
  } finally {
    Pop-Location
  }
  Write-Utf8File $feStampPath $frontendHash
} else {
  Write-Host '   (reusing unchanged frontend/dist)'
}

# --- 6. Backend staging (.quotex-build/backend/) ---
if (-not $needPython -and $needFrontendStage) {
  Step 'Frontend-only backend update — swapping _internal/frontend_dist (skipping PyInstaller)'
  Swap-DirectoryAtomic $frontendDist $backendFrontend
  $backendStampObj = [ordered]@{
    schema_version = $stampSchemaVersion
    status         = 'ok'
    venv_hash      = $venvHash
    python_hash    = $pythonHash
    frontend_hash  = $frontendHash
    built_at_utc   = [DateTime]::UtcNow.ToString('o')
  }
  Write-Utf8File $backendStampPath ($backendStampObj | ConvertTo-Json -Depth 4)
} elseif ($needPython) {
  if ($needStatic) {
    Step 'Collecting static files (collectstatic)'
    & $py manage.py collectstatic --noinput --clear
    if ($LASTEXITCODE -ne 0) { throw 'collectstatic failed' }
    Write-Utf8File $staticStampPath $staticHash
  } else {
    Write-Host '   (reusing unchanged staticfiles/)'
  }

  Step 'Building Python backend with PyInstaller (one-directory mode)'
  $env:DISTUTILS_USE_SDK = 'true'
  $pyiArgs = @(
    'QuoteX.spec', '--noconfirm',
    '--distpath', $stagingRoot,
    '--workpath', $workRoot
  )
  if ($cleanCaches) {
    $pyiArgs += '--clean'
  }
  & $py -m PyInstaller @pyiArgs
  if ($LASTEXITCODE -ne 0) { throw 'PyInstaller build failed' }

  $stagedBackend = Join-Path $stagingRoot 'backend'
  if (-not (Test-Path -LiteralPath (Join-Path $stagedBackend 'QuoteXBackend.exe') -PathType Leaf)) {
    throw "PyInstaller output not found: $stagedBackend"
  }

  Swap-DirectoryAtomic $stagedBackend $backendDir

  $backendStampObj = [ordered]@{
    schema_version = $stampSchemaVersion
    status         = 'ok'
    venv_hash      = $venvHash
    python_hash    = $pythonHash
    frontend_hash  = $frontendHash
    built_at_utc   = [DateTime]::UtcNow.ToString('o')
  }
  Write-Utf8File $backendStampPath ($backendStampObj | ConvertTo-Json -Depth 4)
} else {
  Write-Host '   (reusing unchanged .quotex-build/backend/)'
}

# --- 7. Tauri 2 Rust shell + NSIS installer ---
# Clear previous NSIS outputs so we always pick up the freshly built installer.
if (Test-Path -LiteralPath $nsisBundleDir) {
  Get-ChildItem -LiteralPath $nsisBundleDir -Filter '*-setup.exe' -File -ErrorAction SilentlyContinue | Remove-Item -Force
}

Push-Location $desktopDir
try {
  if ($needRustBuild) {
    Step "Building Tauri 2 desktop shell and NSIS installer (v$version)"
    & $tauriCmd build --bundles nsis --ci
    if ($LASTEXITCODE -ne 0) { throw 'tauri build failed' }
    Write-Utf8File $rustStampPath $rustHash
  } else {
    Step "Packaging NSIS installer (v$version, reusing unchanged Rust shell)"
    & $tauriCmd bundle --bundles nsis --ci
    if ($LASTEXITCODE -ne 0) { throw 'tauri bundle failed' }
  }
} finally {
  Pop-Location
}

$producedInstaller = Get-ChildItem -LiteralPath $nsisBundleDir -Filter '*-setup.exe' -File -ErrorAction SilentlyContinue |
  Sort-Object LastWriteTimeUtc -Descending |
  Select-Object -First 1

if (-not $producedInstaller) {
  throw "NSIS installer was not generated under $nsisBundleDir"
}

# --- 8. Publish installer to dist\installer\QuoteX-Setup-<version>.exe ---
Step "Publishing installer to $installerOutExe"
Swap-FileAtomic $producedInstaller.FullName $installerOutExe

$installerStampObj = [ordered]@{
  schema_version = $stampSchemaVersion
  status         = 'ok'
  version        = $version
  venv_hash      = $venvHash
  python_hash    = $pythonHash
  frontend_hash  = $frontendHash
  rust_hash      = $rustHash
  nsis_hash      = $nsisHash
  built_at_utc   = [DateTime]::UtcNow.ToString('o')
}
Write-Utf8File $installerStampPath ($installerStampObj | ConvertTo-Json -Depth 4)
Write-Utf8File $buildStatePath 'ok'

$sizeMb = [Math]::Round((Get-Item -LiteralPath $installerOutExe).Length / 1MB, 2)
Write-Host ''
Step 'Build complete'
Write-Host ("   Version:   {0}" -f $version)
Write-Host ("   Installer: {0} ({1} MB)" -f $installerOutExe, $sizeMb)
