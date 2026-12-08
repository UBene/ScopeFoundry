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

[Icons]
Name: "{autodesktop}\QUAN2M"; Filename: "{app}\launch_QUAN2M.bat"; WorkingDir: "{app}"
Name: "{autodesktop}\QUAN2M 2"; Filename: "{app}\launch_QUAN2M_2.bat"; WorkingDir: "{app}"
Name: "{autodesktop}\QST"; Filename: "{app}\launch_qst.bat"; WorkingDir: "{app}"
Name: "{autodesktop}\Structured Light"; Filename: "{app}\launch_structured_light.bat"; WorkingDir: "{app}"
Name: "{group}\QUAN2M"; Filename: "{app}\launch_QUAN2M.bat"; WorkingDir: "{app}"
Name: "{group}\QUAN2M 2"; Filename: "{app}\launch_QUAN2M_2.bat"; WorkingDir: "{app}"
Name: "{group}\QST"; Filename: "{app}\launch_qst.bat"; WorkingDir: "{app}"
Name: "{group}\Structured Light"; Filename: "{app}\launch_structured_light.bat"; WorkingDir: "{app}"

[Run]
Filename: "{app}\ScopeFoundry\uv_installers\install_windows.bat"; \
  Description: "Set up Python dependencies and initialize ScopeFoundry"; \
  Flags: postinstall shellexec skipifsilent
