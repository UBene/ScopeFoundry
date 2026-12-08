@echo off
setlocal

set "ScopeFoundryInstallerDir=%~dp0"
set "ScopeFoundryInstallerDir=%ScopeFoundryInstallerDir:~0,-1%"

powershell.exe -NoProfile -ExecutionPolicy Bypass -Command ^
"$ErrorActionPreference = 'Stop'; ^
$ScriptDir = $env:ScopeFoundryInstallerDir; ^
$uvBin = Join-Path $env:USERPROFILE '.local\bin'; ^
$env:Path = \"$uvBin;$env:Path\"; ^
function Find-CodeCli { ^
  $code = Get-Command code -ErrorAction SilentlyContinue; ^
  if ($code) { return $code.Source }; ^
  $candidates = @((Join-Path $env:LOCALAPPDATA 'Programs\Microsoft VS Code\bin\code.cmd'), (Join-Path ${env:ProgramFiles} 'Microsoft VS Code\bin\code.cmd')); ^
  return $candidates | Where-Object { Test-Path $_ } | Select-Object -First 1 ^
}; ^
$uvCommand = Get-Command uv -ErrorAction SilentlyContinue; ^
if (-not $uvCommand) { ^
  Write-Host 'Installing uv...'; ^
  Invoke-RestMethod 'https://astral.sh/uv/install.ps1' | Invoke-Expression; ^
  $env:Path = \"$uvBin;$env:Path\"; ^
  $uvCommand = Get-Command uv -ErrorAction SilentlyContinue ^
}; ^
if (-not $uvCommand) { throw 'uv installation completed, but uv.exe was not found.' }; ^
$uvPath = $uvCommand.Source; ^
Push-Location $ScriptDir; ^
try { ^
  if (-not (Test-Path (Join-Path $ScriptDir 'pyproject.toml'))) { ^
    Write-Host 'Initializing project with Python 3.14...'; ^
    & $uvPath init --python 3.14 --no-package; ^
    if ($LASTEXITCODE -ne 0) { throw \"uv init failed with exit code $LASTEXITCODE.\" } ^
  }; ^
  Write-Host 'Adding ScopeFoundry...'; ^
  & $uvPath add PyQt6; ^
  if ($LASTEXITCODE -ne 0) { throw \"uv add PyQt6 failed with exit code $LASTEXITCODE.\" }; ^
  & $uvPath add ScopeFoundry; ^
  if ($LASTEXITCODE -ne 0) { throw \"uv add ScopeFoundry failed with exit code $LASTEXITCODE.\" }; ^
  Write-Host 'Initializing ScopeFoundry...'; ^
  & $uvPath run python -m ScopeFoundry init; ^
  if ($LASTEXITCODE -ne 0) { throw \"ScopeFoundry initialization failed with exit code $LASTEXITCODE.\" }; ^
  Write-Host 'Synchronizing ScopeFoundry Skills...'; ^
  & $uvPath run python -m ScopeFoundry update-skills; ^
  if ($LASTEXITCODE -ne 0) { throw \"ScopeFoundry Skill synchronization failed with exit code $LASTEXITCODE.\" }; ^
  Remove-Item -LiteralPath 'README.md' -Force -ErrorAction SilentlyContinue; ^
  Remove-Item -LiteralPath 'src' -Recurse -Force -ErrorAction SilentlyContinue ^
} finally { Pop-Location }; ^
$codeCli = Find-CodeCli; ^
if (-not $codeCli) { ^
  $choice = $Host.UI.PromptForChoice('Visual Studio Code', 'Visual Studio Code is not installed. Install it now? (Recommended)', @([System.Management.Automation.Host.ChoiceDescription]::new('&Install','Install Visual Studio Code'), [System.Management.Automation.Host.ChoiceDescription]::new('&Cancel','Skip Visual Studio Code')), 0); ^
  if ($choice -eq 0) { ^
    if (-not (Get-Command winget -ErrorAction SilentlyContinue)) { throw 'winget was not found. Install Visual Studio Code manually from https://code.visualstudio.com/' }; ^
    winget install --id Microsoft.VisualStudioCode -e --scope user --accept-package-agreements --accept-source-agreements; ^
    if ($LASTEXITCODE -ne 0) { throw \"Visual Studio Code installation failed with exit code $LASTEXITCODE.\" }; ^
    $env:Path = [Environment]::GetEnvironmentVariable('Path','Machine') + ';' + [Environment]::GetEnvironmentVariable('Path','User'); ^
    $codeCli = Find-CodeCli ^
  } ^
}; ^
if ($codeCli) { Start-Process -FilePath $codeCli -ArgumentList \"`\"$ScriptDir`\"\" -WindowStyle Hidden }; ^
$fancyApp = Join-Path $ScriptDir 'fancy_app.py'; ^
if (Test-Path $fancyApp) { Start-Process powershell.exe -ArgumentList '-NoExit','-NoProfile','-ExecutionPolicy','Bypass','-Command',\"Set-Location -LiteralPath '$ScriptDir'; & '$uvPath' run python fancy_app.py\" }"

if errorlevel 1 (
    echo Windows installation failed.
    pause
    exit /b 1
)

pause
