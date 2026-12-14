#define AppName "ScopeFoundry"
#ifndef AppVersion
#define AppVersion "2.4.1"
#endif

[Setup]
AppName={#AppName}
AppVersion={#AppVersion}
AppPublisher=trovatello-lab
DefaultDirName={autopf}\{#AppName}
DefaultGroupName={#AppName}
UninstallDisplayIcon={app}\ScopeFoundry\uv_installers\install_windows.bat
OutputDir=..\dist
OutputBaseFilename=ScopeFoundry-Setup-{#AppVersion}
Compression=lzma2
SolidCompression=yes
PrivilegesRequired=lowest

[Languages]
Name: "english"; MessagesFile: "compiler:Default.isl"

[Files]
Source: "staging\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs sortfilesbyname

[Run]
Filename: "{app}\ScopeFoundry\uv_installers\install_windows.bat"; \
  Description: "Launch the ScopeFoundry create or update Project workflow"; \
  Flags: postinstall shellexec skipifsilent
