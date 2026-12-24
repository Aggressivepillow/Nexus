#define AppVersion "0.9.34"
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
SetupIconFile=nexus.ico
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
; An update that Nexus started itself (self_update.py) opens Nexus again.
Filename: "{app}\Nexus.exe"; Flags: nowait; Check: FromNexus
[Code]
var
  Finished: Boolean;

function FromNexus: Boolean;
begin
  Result := ExpandConstant('{param:NEXUSUPDATE|0}') = '1';
end;

{ Windows does not let a running program be opened for writing, so this tells whether Nexus has really ended. }
function IsFree(const Name: String): Boolean;
var
  Stream: TFileStream;
begin
  Result := True;
  if FileExists(Name) then
    try
      Stream := TFileStream.Create(Name, fmOpenReadWrite or fmShareExclusive);
      Stream.Free;
    except
      Result := False;
    end;
end;

{ Nothing is replaced while Nexus still runs: after a minute the update gives up and the old version stays whole. }
function PrepareToInstall(var NeedsRestart: Boolean): String;
var
  I: Integer;
begin
  Result := '';
  if not FromNexus then Exit;
  for I := 1 to 120 do
  begin
    if IsFree(ExpandConstant('{app}\Nexus.exe')) then Exit;
    Sleep(500);
  end;
  Result := 'Nexus is still running, so the update was not installed.';
end;

procedure CurStepChanged(CurStep: TSetupStep);
begin
  if CurStep = ssPostInstall then Finished := True;
end;

{ An update that stopped early opens the version that is there. Nexus then says that the update did not finish. }
procedure DeinitializeSetup;
var
  Code: Integer;
begin
  if FromNexus and not Finished then
    try
      if IsFree(ExpandConstant('{app}\Nexus.exe')) then
        Exec(ExpandConstant('{app}\Nexus.exe'), '', ExpandConstant('{app}'), SW_SHOWNORMAL, ewNoWait, Code);
    except
    end;
end;
