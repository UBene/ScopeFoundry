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
$defaultFolder = (Get-Location).Path; ^
$projectFolder = Read-Host \"Project Folder [$defaultFolder]\"; ^
if (-not $projectFolder) { $projectFolder = $defaultFolder }; ^
$workflow = (Read-Host 'Workflow (create/update)').Trim().ToLowerInvariant(); ^
if ($workflow -eq 'create') { ^
  New-Item -ItemType Directory -Force -Path $projectFolder | Out-Null; ^
  & $uvCommand.Source run --with ScopeFoundry python -m ScopeFoundry create-project --project-folder $projectFolder --python 3.14; ^
  if ($LASTEXITCODE -ne 0) { throw 'Project creation failed' } ^
} elseif ($workflow -eq 'update') { ^
  & $uvCommand.Source run --with ScopeFoundry python -m ScopeFoundry update-project --project-folder $projectFolder; ^
  if ($LASTEXITCODE -ne 0) { throw 'Project update failed' } ^
} else { throw 'Workflow must be create or update' }"

if errorlevel 1 (
    echo Windows ScopeFoundry workflow failed.
    pause
    exit /b 1
)

pause
