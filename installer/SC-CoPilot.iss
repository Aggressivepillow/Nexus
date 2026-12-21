#define AppVersion "0.9.11"
[Setup]
AppId=SC-CoPilot-AI
AppName=Nexus
AppVersion={#AppVersion}
AppPublisher=Nexus contributors (unofficial Star Citizen fan project)
AppPublisherURL=https://github.com/Aggressivepillow/Nexus
AppSupportURL=https://github.com/Aggressivepillow/Nexus/issues
AppUpdatesURL=https://github.com/Aggressivepillow/Nexus/releases
VersionInfoVersion={#AppVersion}
VersionInfoDescription=Nexus setup
; Shown before install (CIG Developer Terms section 4: what it does, limits, data use, support and privacy contact).
InfoBeforeFile=INSTALL-NOTICE.txt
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
Source: "INSTALL-NOTICE.txt"; DestDir: "{app}\licenses"; Flags: ignoreversion
Source: "..\LICENSE"; DestDir: "{app}\licenses"; DestName: "NEXUS-LICENSE.txt"; Flags: ignoreversion
Source: "..\dist\licenses\THIRD-PARTY-NOTICES.txt"; DestDir: "{app}\licenses"; Flags: ignoreversion
Source: "..\third_party\starcitizen-sdk-5.0.4\LICENSE"; DestDir: "{app}\licenses\starcitizen-sdk"; Flags: ignoreversion
Source: "..\third_party\starcitizen-sdk-5.0.4\NOTICE"; DestDir: "{app}\licenses\starcitizen-sdk"; Flags: ignoreversion
[Icons]
Name: "{group}\Nexus"; Filename: "{app}\Nexus.exe"; WorkingDir: "{app}"
Name: "{group}\Licences and notices"; Filename: "{app}\licenses"
Name: "{group}\Uninstall"; Filename: "{uninstallexe}"
[Run]
Filename: "{app}\Nexus.exe"; Description: "Launch Nexus"; Flags: nowait postinstall skipifsilent
