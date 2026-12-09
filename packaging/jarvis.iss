; Inno Setup script for J.A.R.V.I.S. Build with packaging\build.ps1 (it fills in the version).
; Ships only the program: the app, the packed engine and the start-up sounds. No user data,
; no .env, no models or voice files (the first-run Setup page downloads those, with OK).
#ifndef AppVersion
  #define AppVersion "0.0.0"
#endif
#ifndef Stage
  #define Stage "D:\JARVIS Build\stage"
#endif

[Setup]
AppId={{6E4A8C1B-3F2D-4B7E-9A51-2C0D8E7F4A90}
AppName=J.A.R.V.I.S.
AppVersion={#AppVersion}
AppVerName=J.A.R.V.I.S. {#AppVersion}
AppPublisher=XotiicTech
AppPublisherURL=https://xotiictech.net
DefaultDirName={autopf}\JARVIS
DefaultGroupName=J.A.R.V.I.S.
DisableProgramGroupPage=yes
OutputDir=D:\JARVIS Build\release
OutputBaseFilename=JARVIS-Setup-{#AppVersion}
SetupIconFile=jarvis.ico
UninstallDisplayIcon={app}\JARVIS.exe
Compression=lzma2/ultra64
SolidCompression=yes
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
PrivilegesRequired=admin
WizardStyle=modern
CloseApplications=force
InfoBeforeFile=INSTALL_NOTES.txt

[Tasks]
Name: "desktopicon"; Description: "Desktop shortcut"; GroupDescription: "Shortcuts:"
Name: "startup"; Description: "Start JARVIS when Windows starts"; GroupDescription: "Shortcuts:"; Flags: unchecked

[Files]
Source: "{#Stage}\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{group}\J.A.R.V.I.S."; Filename: "{app}\JARVIS.exe"
Name: "{group}\Uninstall J.A.R.V.I.S."; Filename: "{uninstallexe}"
Name: "{autodesktop}\J.A.R.V.I.S."; Filename: "{app}\JARVIS.exe"; Tasks: desktopicon
Name: "{userstartup}\J.A.R.V.I.S."; Filename: "{app}\JARVIS.exe"; Tasks: startup

[Run]
Filename: "{app}\JARVIS.exe"; Description: "Start J.A.R.V.I.S. now"; Flags: nowait postinstall skipifsilent runasoriginaluser

; Uninstalling removes the program only. Chats, memory and settings (D:\JARVIS Files\App or
; %LOCALAPPDATA%\JARVIS) are kept, so a reinstall picks up where you left off.
