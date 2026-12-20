#requires -Version 5.1
<#
.SYNOPSIS
  Build the Grid Control frontend when needed, serve it from 127.0.0.1 (or -BindAddress 0.0.0.0 for LAN), and open it.

.DESCRIPTION
  The backend reuses the repository's .venv Python and the existing quadcortex SDK.
  Static files come from web/dist. The server defaults to loopback. Use Disconnect
  or stop the server with Ctrl+C to release USB. Closing a tab keeps the session open.
#>
param(
  [int]$Port = 8765,
  [string]$BindAddress = '127.0.0.1',
  [switch]$NoOpen,
  [switch]$Rebuild
)

$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $MyInvocation.MyCommand.Path
Set-Location -LiteralPath $root

$python = Join-Path $root '.venv\Scripts\python.exe'
if (-not (Test-Path -LiteralPath $python)) {
  $pythonCommand = Get-Command python -ErrorAction SilentlyContinue
  if (-not $pythonCommand) {
    throw 'Python was not found. Create .venv and install quadcortex-usb first (see README).'
  }
  $python = $pythonCommand.Source
}

$webDir = Join-Path $root 'web'
$distIndex = Join-Path $webDir 'dist\index.html'
$webNodeModules = Join-Path $webDir 'node_modules'

function Get-LatestSourceWriteTime {
  $paths = @(
    (Join-Path $webDir 'src'),
    (Join-Path $webDir 'public'),
    (Join-Path $webDir 'index.html'),
    (Join-Path $webDir 'package.json'),
    (Join-Path $webDir 'vite.config.ts'),
    (Join-Path $webDir 'tsconfig.json'),
    (Join-Path $webDir 'tsconfig.app.json'),
    (Join-Path $webDir 'tsconfig.node.json')
  )
  $latest = [datetime]::MinValue
  foreach ($path in $paths) {
    if (-not (Test-Path -LiteralPath $path)) { continue }
    $item = Get-Item -LiteralPath $path
    if ($item.PSIsContainer) {
      $newest = Get-ChildItem -LiteralPath $path -Recurse -File |
        Sort-Object LastWriteTimeUtc -Descending | Select-Object -First 1
      if ($newest -and $newest.LastWriteTimeUtc -gt $latest) { $latest = $newest.LastWriteTimeUtc }
    } elseif ($item.LastWriteTimeUtc -gt $latest) {
      $latest = $item.LastWriteTimeUtc
    }
  }
  return $latest
}

$needBuild = $Rebuild -or -not (Test-Path -LiteralPath $distIndex)
if (-not $needBuild) {
  $builtAt = (Get-Item -LiteralPath $distIndex).LastWriteTimeUtc
  if ((Get-LatestSourceWriteTime) -gt $builtAt) {
    $needBuild = $true
    Write-Host 'Frontend sources are newer than web/dist; rebuilding...'
  }
}

if ($needBuild) {
  if (-not (Test-Path -LiteralPath $webDir)) {
    throw "Frontend directory not found: $webDir"
  }

  $fallbackNode = $null
  $fallbackPnpm = $null
  $pnpmCommand = Get-Command pnpm.cmd -ErrorAction SilentlyContinue
  $pnpmExe = Get-Command pnpm.exe -ErrorAction SilentlyContinue
  $npmCommand = Get-Command npm.cmd -ErrorAction SilentlyContinue

  # This workstation keeps Node and pnpm inside the Codex runtime without adding
  # them to PATH. Use that runtime as a fallback when no system Node tool is visible.
  if (-not $pnpmCommand -and -not $pnpmExe -and -not $npmCommand) {
    $runtime = Join-Path $env:USERPROFILE '.cache\codex-runtimes\codex-primary-runtime\dependencies\node'
    $candidateNode = Join-Path $runtime 'bin\node.exe'
    $candidatePnpm = Join-Path $runtime 'node_modules\pnpm\bin\pnpm.cjs'
    if ((Test-Path -LiteralPath $candidateNode) -and (Test-Path -LiteralPath $candidatePnpm)) {
      $fallbackNode = $candidateNode
      $fallbackPnpm = $candidatePnpm
      $env:Path = (Join-Path $runtime 'bin') + ';' + $env:Path
    }
  }

  if (-not $pnpmCommand -and -not $pnpmExe -and -not $npmCommand -and -not $fallbackNode) {
    throw 'Node.js 22.12+ with pnpm or npm is required to build the frontend (see README).'
  }

  Push-Location -LiteralPath $webDir
  try {
    if (-not (Test-Path -LiteralPath $webNodeModules)) {
      Write-Host 'Installing frontend dependencies...'
      if ($fallbackNode) {
        & $fallbackNode $fallbackPnpm install --frozen-lockfile
      } elseif ($pnpmExe) {
        & $pnpmExe.Source install --frozen-lockfile
      } elseif ($pnpmCommand) {
        & $pnpmCommand.Source install --frozen-lockfile
      } else {
        & $npmCommand.Source install --no-audit --no-fund
      }
      if ($LASTEXITCODE -ne 0) { throw "Frontend dependency install failed (exit code $LASTEXITCODE)." }
    }

    Write-Host 'Building frontend static assets...'
    if ($fallbackNode) {
      & $fallbackNode $fallbackPnpm run build
    } elseif ($pnpmExe) {
      & $pnpmExe.Source run build
    } elseif ($pnpmCommand) {
      & $pnpmCommand.Source run build
    } else {
      & $npmCommand.Source run build
    }
    if ($LASTEXITCODE -ne 0) { throw "Frontend build failed (exit code $LASTEXITCODE)." }
  } finally {
    Pop-Location
  }
}

if (-not (Test-Path -LiteralPath $distIndex)) {
  throw "Frontend static assets are missing: $distIndex"
}

$serverArgs = @('-m', 'web.backend.server', '--port', "$Port", '--host', $BindAddress)
if (-not $NoOpen) { $serverArgs += '--open' }
Write-Host 'Starting Grid Control local server...'
& $python @serverArgs
exit $LASTEXITCODE
