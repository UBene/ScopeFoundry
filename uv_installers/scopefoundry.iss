#define AppName "ScopeFoundry"
#ifndef AppVersion
#define AppVersion "2.4.1a0"
#endif

[Setup]
AppName={#AppName}
AppVersion={#AppVersion}
AppPublisher=trovatello-lab
DefaultDirName={localappdata}\Programs\{#AppName}
DefaultGroupName={#AppName}
OutputDir=..\dist
OutputBaseFilename=ScopeFoundry-Setup-{#AppVersion}
Compression=lzma2
SolidCompression=yes
PrivilegesRequired=lowest

[Languages]
Name: "english"; MessagesFile: "compiler:Default.isl"

[Tasks]
Name: "vscode"; Description: "Install Visual Studio Code (optional)"

[Files]
Source: "install_windows.bat"; DestDir: "{tmp}"; Flags: deleteafterinstall

[Run]
Filename: "{tmp}\install_windows.bat"; \
  Parameters: "{#AppVersion} {code:GetInstallVSCode}"; \
  Description: "Install uv and Python prerequisites and launch ScopeFoundry Tools"; \
  Flags: postinstall shellexec skipifsilent

[Code]
function GetInstallVSCode(Default: String): String;
begin
  if WizardIsTaskSelected('vscode') then
    Result := '/InstallVSCode'
  else
    Result := '';
end;
