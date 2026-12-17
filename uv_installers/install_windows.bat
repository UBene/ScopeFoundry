@echo off
setlocal

powershell.exe -NoProfile -ExecutionPolicy Bypass -Command ^
"$ErrorActionPreference = 'Stop'; ^
$uvBin = Join-Path $env:USERPROFILE '.local\bin'; ^
$env:Path = \"$uvBin;$env:Path\"; ^
$uvCommand = Get-Command uv -ErrorAction SilentlyContinue; ^
if (-not $uvCommand) { ^
  Write-Host 'Installing uv...'; ^
  Invoke-RestMethod 'https://astral.sh/uv/install.ps1' | Invoke-Expression; ^
  $env:Path = \"$uvBin;$env:Path\"; ^
  $uvCommand = Get-Command uv -ErrorAction SilentlyContinue ^
}; ^
if (-not $uvCommand) { throw 'uv installation completed, but uv.exe was not found.' }; ^
& $uvCommand.Source run --with ScopeFoundry python -m ScopeFoundry tools; ^
if ($LASTEXITCODE -ne 0) { throw 'ScopeFoundry Tools failed to start' }"

if errorlevel 1 (
    echo Windows ScopeFoundry workflow failed.
    pause
    exit /b 1
)

pause
