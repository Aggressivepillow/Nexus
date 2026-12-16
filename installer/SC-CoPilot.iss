#define AppVersion "0.8.1"
[Setup]
AppId=SC-CoPilot-AI
AppName=Krypt_Stalker
AppVersion={#AppVersion}
DefaultDirName={localappdata}\Programs\SC-CoPilot
DefaultGroupName=Star Citizen Co-Pilot
PrivilegesRequired=lowest
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
OutputDir=..\dist\installer
OutputBaseFilename=Krypt_Stalker-Setup-{#AppVersion}
Compression=lzma2
SolidCompression=yes
WizardStyle=modern
UninstallDisplayIcon={app}\Krypt_Stalker.exe
[InstallDelete]
Type: files; Name: "{app}\SC-CoPilot.exe"
Type: files; Name: "{group}\Star Citizen Co-Pilot.lnk"
[Files]
Source: "..\dist\Krypt_Stalker\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs
[Icons]
Name: "{group}\Krypt_Stalker"; Filename: "{app}\Krypt_Stalker.exe"; WorkingDir: "{app}"
Name: "{group}\Uninstall"; Filename: "{uninstallexe}"
[Run]
Filename: "{app}\Krypt_Stalker.exe"; Description: "Launch Krypt_Stalker"; Flags: nowait postinstall skipifsilent
