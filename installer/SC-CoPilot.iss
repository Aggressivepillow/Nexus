#define AppVersion "0.8.5"
[Setup]
AppId=SC-CoPilot-AI
AppName=Nexus
AppVersion={#AppVersion}
DefaultDirName={localappdata}\Programs\SC-CoPilot
DefaultGroupName=Star Citizen Co-Pilot
PrivilegesRequired=lowest
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
OutputDir=..\dist\installer
OutputBaseFilename=Nexus-Setup-{#AppVersion}
Compression=lzma2
SolidCompression=yes
WizardStyle=modern
UninstallDisplayIcon={app}\Nexus.exe
[InstallDelete]
Type: files; Name: "{app}\SC-CoPilot.exe"
Type: files; Name: "{app}\Krypt_Stalker.exe"
Type: files; Name: "{group}\Krypt_Stalker.lnk"
Type: files; Name: "{group}\Star Citizen Co-Pilot.lnk"
[Files]
Source: "..\dist\Nexus\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs
[Icons]
Name: "{group}\Nexus"; Filename: "{app}\Nexus.exe"; WorkingDir: "{app}"
Name: "{group}\Uninstall"; Filename: "{uninstallexe}"
[Run]
Filename: "{app}\Nexus.exe"; Description: "Launch Nexus"; Flags: nowait postinstall skipifsilent
