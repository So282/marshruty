# Local development server (SQLite + in-process cache, no Docker needed).
#
# Usage:
#   pwsh ./dev.ps1            # install-free start (uses .pylibs if present)
#   pwsh ./dev.ps1 -Seed      # seed demo content first
#
# Requires the dependencies from requirements.txt to be installed:
#   python -m pip install -r requirements.txt

param(
  [switch]$Seed,
  [switch]$Reload,
  [int]$Port = 8000
)

$ErrorActionPreference = "Stop"
Set-Location $PSScriptRoot

$env:ENVIRONMENT = "dev"
$env:CONFIGURE_LOGGING = "false"
if (-not $env:DATABASE_URL) { $env:DATABASE_URL = "sqlite+aiosqlite:///./data/marshruty.db" }
if (-not $env:REDIS_URL) { $env:REDIS_URL = "memory://" }

# Use a local package directory when the project was installed with --target.
$libs = Join-Path $PSScriptRoot ".pylibs"
if (Test-Path $libs) {
  $env:PYTHONPATH = (@($libs, $env:PYTHONPATH) | Where-Object { $_ }) -join ";"
}

if ($Seed) {
  python -m app.seed --reset
}

$args = @("-m", "uvicorn", "app.main:app", "--host", "127.0.0.1", "--port", "$Port")
if ($Reload) { $args += "--reload" }
python @args
