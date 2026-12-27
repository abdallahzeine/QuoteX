# build_exe.ps1 - Build the distributable QuoteX folder.
#
# Produces dist/QuoteX/ (or -OutDir) containing:
#   QuoteX.exe          (launcher, console - live log terminal)
#   _internal/          (bundled Python runtime, libs, frontend, static)
#
# On first launch QuoteX.exe creates db.sqlite3, media/, and .env beside itself.
# User-owned files in the output folder (db.sqlite3, media/, .env, QuoteX.log)
# are never modified or deleted.
#
# Usage:
#   .\build_exe.ps1                     # incremental build (rebuilds only what changed)
#   .\build_exe.ps1 -Clean              # full clean rebuild (clears caches + work dir)
#   .\build_exe.ps1 -OutDir C:\tmp\app  # publish to a custom output folder

#Requires -Version 5.1
[CmdletBinding()]
param(
  [switch]$Clean,
  [string]$OutDir = ''
)

$ErrorActionPreference = 'Stop'
$root = $PSScriptRoot
Set-Location -LiteralPath $root

$utf8NoBom = New-Object System.Text.UTF8Encoding($false)
$stampSchemaVersion = 1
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
  throw "uv is required to build QuoteX, but 'uv' was not found on PATH. Install uv (https://docs.astral.sh/uv/getting-started/installation/) and re-run .\build_exe.ps1."
}

$buildRoot = Join-Path $root '.quotex-build'
$buildVenv = Join-Path $buildRoot 'venv'
$py = Join-Path $buildVenv 'Scripts\python.exe'
$workRoot = Join-Path $buildRoot 'work'
$stagingRoot = Join-Path $buildRoot 'dist'
$venvStampPath = Join-Path $buildRoot 'venv.stamp'
$feStampPath = Join-Path $buildRoot 'frontend.stamp'
$staticStampPath = Join-Path $buildRoot 'static.stamp'
$buildStatePath = Join-Path $buildRoot 'build.state'
$reqBuildIn = Join-Path $buildRoot 'requirements-build.in'
$reqBuildLock = Join-Path $buildRoot 'requirements-build.lock'

if ([string]::IsNullOrWhiteSpace($OutDir)) {
  $out = Join-Path $root 'dist\QuoteX'
} else {
  $out = [System.IO.Path]::GetFullPath($OutDir)
}

$outExe = Join-Path $out 'QuoteX.exe'
$outInternal = Join-Path $out '_internal'
$outFrontend = Join-Path $outInternal 'frontend_dist'
$outStatic = Join-Path $outInternal 'staticfiles'
$outStampPath = Join-Path $outInternal '.quotex-build-stamp.json'

# --- 1. Hash real inputs ---
$reqPath = Join-Path $root 'req.txt'
$venvHash = Get-ContentDigest -FilePaths @($reqPath) -Tokens @("python=$pythonVersion", "pyinstaller=$pyInstallerSpec")

$feDir = Join-Path $root 'frontend'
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

# --- 2. Inspect stamps and decide what to rebuild ---
$buildState = Read-TrimmedText $buildStatePath
$lastBuildFailed = ($buildState -ne '' -and $buildState -ne 'ok')
$outStamp = Read-JsonSafe $outStampPath
$outStampValid = (
  $null -ne $outStamp -and
  $outStamp.schema_version -eq $stampSchemaVersion -and
  $outStamp.status -eq 'ok'
)
$outHealthy = (
  $outStampValid -and
  (Test-Path -LiteralPath $outExe -PathType Leaf) -and
  (Test-Path -LiteralPath $outInternal -PathType Container) -and
  (Test-Path -LiteralPath (Join-Path $outFrontend 'index.html') -PathType Leaf) -and
  (Test-Path -LiteralPath $outStatic -PathType Container)
)

$forceFull = $Clean.IsPresent -or $lastBuildFailed -or (-not $outHealthy)

if (
  (-not $forceFull) -and
  ($outStamp.venv_hash -eq $venvHash) -and
  ($outStamp.python_hash -eq $pythonHash) -and
  ($outStamp.frontend_hash -eq $frontendHash)
) {
  Step 'Nothing changed since the last build — skipping rebuild'
  Write-Host ("   Output: {0}" -f $out)
  return
}

if (Get-Process -Name 'QuoteX' -ErrorAction SilentlyContinue) {
  throw 'QuoteX.exe is running. Close it before building so the runtime files are not locked.'
}

New-Item -ItemType Directory -Path $buildRoot -Force | Out-Null

# Mark build in progress before mutating anything; only set back to 'ok' after
# the final output publish succeeds.
Write-Utf8File $buildStatePath 'in_progress'

$cleanPyInstaller = $Clean.IsPresent -or $lastBuildFailed
if ($cleanPyInstaller) {
  if ($Clean) {
    Step 'Clean rebuild requested — clearing PyInstaller cache and stamps'
  } else {
    Step 'Previous build did not finish cleanly — forcing full rebuild'
  }
  Remove-Item $workRoot, $stagingRoot, $feStampPath, $staticStampPath -Recurse -Force -ErrorAction SilentlyContinue
  if ($Clean) {
    Remove-Item $venvStampPath -Force -ErrorAction SilentlyContinue
  }
}

$needPython = $forceFull -or ($outStamp.python_hash -ne $pythonHash) -or ($outStamp.venv_hash -ne $venvHash)
$venvStamp = Read-TrimmedText $venvStampPath
$needVenv = $Clean.IsPresent -or (-not (Test-Path -LiteralPath $py -PathType Leaf)) -or ($venvStamp -ne $venvHash)

$feStamp = Read-TrimmedText $feStampPath
$frontendDist = Join-Path $feDir 'dist'
$needFrontendBuild = (
  $cleanPyInstaller -or
  (-not (Test-Path -LiteralPath (Join-Path $frontendDist 'index.html') -PathType Leaf)) -or
  ($feStamp -ne $frontendHash)
)
$needFrontendPublish = $needPython -or ($outStamp.frontend_hash -ne $frontendHash)

$staticStamp = Read-TrimmedText $staticStampPath
$staticDir = Join-Path $root 'staticfiles'
$needStatic = $needPython -and (
  $cleanPyInstaller -or
  (-not (Test-Path -LiteralPath (Join-Path $staticDir 'admin\css\base.css') -PathType Leaf)) -or
  ($staticStamp -ne $staticHash)
)

# --- 3. Isolated uv build environment (only when Python build is needed) ---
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

# --- 4. Frontend build ---
if ($needFrontendBuild) {
  Step 'Building frontend (npm run build)'
  Push-Location $feDir
  try {
    if (-not (Test-Path -LiteralPath (Join-Path $feDir 'node_modules'))) {
      npm install
      if ($LASTEXITCODE -ne 0) { throw 'npm install failed' }
    }
    npm run build
    if ($LASTEXITCODE -ne 0) { throw 'frontend build failed' }
  } finally {
    Pop-Location
  }
  Write-Utf8File $feStampPath $frontendHash
} else {
  Write-Host '   (reusing unchanged frontend/dist)'
}

# --- 5. Fast path: frontend-only update (skip collectstatic + PyInstaller) ---
if (-not $needPython -and $needFrontendPublish) {
  Step 'Frontend-only change detected — updating _internal/frontend_dist (skipping PyInstaller)'
  Swap-DirectoryAtomic $frontendDist $outFrontend

  $stampObj = [ordered]@{
    schema_version = $stampSchemaVersion
    status         = 'ok'
    venv_hash      = $venvHash
    python_hash    = $pythonHash
    frontend_hash  = $frontendHash
    built_at_utc   = [DateTime]::UtcNow.ToString('o')
  }
  Write-Utf8File $outStampPath ($stampObj | ConvertTo-Json -Depth 4)
  Write-Utf8File $buildStatePath 'ok'

  Write-Host ''
  Step 'Frontend-only publish complete'
  Write-Host ("   Output: {0}" -f $out)
  return
}

# --- 6. Collect static (admin + DRF) ---
if ($needStatic) {
  Step 'Collecting static files (collectstatic)'
  & $py manage.py collectstatic --noinput --clear
  if ($LASTEXITCODE -ne 0) { throw 'collectstatic failed' }
  Write-Utf8File $staticStampPath $staticHash
} else {
  Write-Host '   (reusing unchanged staticfiles/)'
}

# --- 7. PyInstaller (one-directory mode with persistent work cache) ---
Step 'Building executable with PyInstaller (one-directory mode)'
$env:DISTUTILS_USE_SDK = 'true'

$pyiArgs = @(
  'QuoteX.spec', '--noconfirm',
  '--distpath', $stagingRoot,
  '--workpath', $workRoot
)
if ($cleanPyInstaller) {
  $pyiArgs += '--clean'
}
& $py -m PyInstaller @pyiArgs
if ($LASTEXITCODE -ne 0) { throw 'PyInstaller build failed' }

$staged = Join-Path $stagingRoot 'QuoteX'
$stagedExe = Join-Path $staged 'QuoteX.exe'
$stagedInternal = Join-Path $staged '_internal'
if (-not (Test-Path -LiteralPath $stagedExe -PathType Leaf) -or -not (Test-Path -LiteralPath $stagedInternal -PathType Container)) {
  throw "PyInstaller output not found: $staged"
}

# --- 8. Atomic publish (never touches db.sqlite3, media/, .env, QuoteX.log) ---
Step "Publishing to $out"
New-Item -ItemType Directory -Path $out -Force | Out-Null

Swap-DirectoryAtomic $stagedInternal $outInternal
Swap-FileAtomic $stagedExe $outExe

$stampObj = [ordered]@{
  schema_version = $stampSchemaVersion
  status         = 'ok'
  venv_hash      = $venvHash
  python_hash    = $pythonHash
  frontend_hash  = $frontendHash
  built_at_utc   = [DateTime]::UtcNow.ToString('o')
}
Write-Utf8File $outStampPath ($stampObj | ConvertTo-Json -Depth 4)
Write-Utf8File $buildStatePath 'ok'

# --- 9. Summary ---
Write-Host ''
Step 'Build complete'
Write-Host ("   Output: {0}" -f $out)
Write-Host "   Run:    $out\QuoteX.exe   (first launch creates the database)"
Write-Host "   Logs:   $out\QuoteX.log"
Write-Host "   Admin:  $out\QuoteX.exe manage createsuperuser"
