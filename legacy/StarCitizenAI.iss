; Inno Setup script for Star Citizen AI
; Compile with Inno Setup to create a real installer EXE

[Setup]
AppName=Star Citizen AI Co-Pilot
AppVersion=1.0
DefaultDirName={autopf}\StarCitizenAI
DefaultGroupName=Star Citizen AI
OutputBaseFilename=StarCitizenAI-Setup
Compression=lzma
SolidCompression=yes
WizardStyle=modern

[Files]
; Copy everything needed
Source: "dist\StarCitizenAI.exe"; DestDir: "{app}"; Flags: ignoreversion
Source: "*.py"; DestDir: "{app}"; Flags: ignoreversion
Source: "sc_absolute_complete_kb.json"; DestDir: "{app}"; Flags: ignoreversion
Source: "sc_ai_config.json"; DestDir: "{app}"; Flags: ignoreversion skipifsourcedoesntexist
Source: "*.md"; DestDir: "{app}"; Flags: ignoreversion

[Icons]
Name: "{group}\Star Citizen AI"; Filename: "{app}\StarCitizenAI.exe"
Name: "{autodesktop}\Star Citizen AI"; Filename: "{app}\StarCitizenAI.exe"; Tasks: desktopicon

[Tasks]
Name: "desktopicon"; Description: "Create a desktop shortcut"; GroupDescription: "Additional icons:"

[Run]
Filename: "{app}\StarCitizenAI.exe"; Description: "Launch Star Citizen AI"; Flags: nowait postinstall skipifsilent
