#define AppVersion "0.8.0"
[Setup]
AppId=SC-CoPilot-AI
AppName=Star Citizen Co-Pilot AI
AppVersion={#AppVersion}
DefaultDirName={localappdata}\Programs\SC-CoPilot
DefaultGroupName=Star Citizen Co-Pilot
PrivilegesRequired=lowest
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
OutputDir=..\dist\installer
OutputBaseFilename=SC-CoPilot-Setup-{#AppVersion}
Compression=lzma2
SolidCompression=yes
WizardStyle=modern
UninstallDisplayIcon={app}\SC-CoPilot.exe
[Files]
Source: "..\dist\SC-CoPilot\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs
[Icons]
Name: "{group}\Star Citizen Co-Pilot"; Filename: "{app}\SC-CoPilot.exe"; WorkingDir: "{app}"
Name: "{group}\Uninstall"; Filename: "{uninstallexe}"
[Run]
Filename: "{app}\SC-CoPilot.exe"; Description: "Launch Star Citizen Co-Pilot"; Flags: nowait postinstall skipifsilent
