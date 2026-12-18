@echo off
setlocal

powershell.exe -NoProfile -ExecutionPolicy Bypass -Command ^
"$ErrorActionPreference = 'Stop'; ^
$version = $args[0]; ^
$installVSCode = $args[1] -eq '/InstallVSCode'; ^
$uvLocations = @(
  (Join-Path $env:USERPROFILE '.local\bin\uv.exe'),
  (Join-Path $env:LOCALAPPDATA 'Microsoft\WinGet\Links\uv.exe'),
  (Join-Path $env:LOCALAPPDATA 'uv\bin\uv.exe')
); ^
foreach ($uvLocation in $uvLocations) { ^
  if (Test-Path $uvLocation) { $env:Path = \"$(Split-Path $uvLocation);$env:Path\" } ^
}; ^
$uvCommand = Get-Command uv.exe -ErrorAction SilentlyContinue; ^
if (-not $uvCommand) { ^
  Write-Host 'Installing uv...'; ^
  Invoke-RestMethod 'https://astral.sh/uv/install.ps1' | Invoke-Expression; ^
  foreach ($uvLocation in $uvLocations) { ^
    if (Test-Path $uvLocation) { $env:Path = \"$(Split-Path $uvLocation);$env:Path\" } ^
  }; ^
  $uvCommand = Get-Command uv.exe -ErrorAction SilentlyContinue ^
}; ^
if (-not $uvCommand) { throw 'uv installation completed, but uv.exe was not found on PATH.' }; ^
Write-Host 'Ensuring Python 3.14 is available...'; ^
& $uvCommand.Source python install 3.14; ^
if ($LASTEXITCODE -ne 0) { throw 'Could not install Python 3.14 with uv.' }; ^
if ($installVSCode) { ^
  $codeCommand = Get-Command code.cmd -ErrorAction SilentlyContinue; ^
  if (-not $codeCommand) { ^
    Write-Host 'Installing Visual Studio Code...'; ^
    $winget = Get-Command winget.exe -ErrorAction SilentlyContinue; ^
    if ($winget) { ^
      & $winget.Source install --exact --id Microsoft.VisualStudioCode --source winget --scope user --accept-package-agreements --accept-source-agreements; ^
      if ($LASTEXITCODE -ne 0) { throw 'Visual Studio Code installation failed.' } ^
    } else { ^
      $installer = Join-Path $env:TEMP 'ScopeFoundry-VSCode-UserSetup.exe'; ^
      Invoke-WebRequest 'https://update.code.visualstudio.com/latest/win32-x64-user/stable' -OutFile $installer; ^
      & $installer /VERYSILENT /MERGETASKS='!runcode,!desktopicon'; ^
      if ($LASTEXITCODE -ne 0) { throw 'Visual Studio Code installation failed.' } ^
    } ^
  } ^
}; ^
Write-Host 'Launching ScopeFoundry Tools...'; ^
& $uvCommand.Source run --python 3.14 --with \"ScopeFoundry==$version\" python -m ScopeFoundry tools; ^
if ($LASTEXITCODE -ne 0) { throw 'ScopeFoundry Tools failed to start.' }" ^
 "%~1" "%~2"

if errorlevel 1 (
    echo Windows ScopeFoundry workflow failed.
    pause
    exit /b 1
)

pause
