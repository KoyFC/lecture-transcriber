; Inno Setup script. Build: ISCC /DAppVersion=0.2.0 packaging\windows\installer.iss
; Installs for the current user only, so it needs no administrator rights.

#ifndef AppVersion
  #define AppVersion "0.0.0"
#endif

[Setup]
AppName=Lecture Transcriber
AppVersion={#AppVersion}
AppPublisher=KoyFC
DefaultDirName={autopf}\Lecture Transcriber
DefaultGroupName=Lecture Transcriber
PrivilegesRequired=lowest
OutputDir=..\..\dist
OutputBaseFilename=lecture-transcriber-{#AppVersion}-windows-setup
Compression=lzma2
SolidCompression=yes
WizardStyle=modern
UninstallDisplayIcon={app}\main.exe

[Files]
Source: "..\..\packages\app\dist\Lecture Transcriber.dist\*"; DestDir: "{app}"; Flags: recursesubdirs ignoreversion

[Icons]
Name: "{group}\Lecture Transcriber"; Filename: "{app}\main.exe"
Name: "{autodesktop}\Lecture Transcriber"; Filename: "{app}\main.exe"; Tasks: desktopicon

[Tasks]
Name: "desktopicon"; Description: "Create a desktop shortcut"; Flags: unchecked

[Run]
Filename: "{app}\main.exe"; Description: "Start Lecture Transcriber"; Flags: nowait postinstall skipifsilent
