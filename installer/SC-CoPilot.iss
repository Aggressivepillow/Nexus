#define AppVersion "0.9.46"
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
; The folders were called SC-CoPilot / "Star Citizen Co-Pilot" up to 0.9.37. AppId stays, so this is still an upgrade. See InstallDir.
DefaultDirName={code:InstallDir}
UsePreviousAppDir=no
DefaultGroupName=Nexus
UsePreviousGroup=no
PrivilegesRequired=lowest
; On by default since Inno Setup 6.7 and passed on to the Nexus that Setup starts, which then could not follow the link at the old data
; folder name (Windows error 448). It guards installers that run as administrator; this one never does.
RedirectionGuard=no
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
  Previous: String;   { where the version being replaced is installed, '' for a first installation }

function OldDir: String;
begin
  Result := ExpandConstant('{localappdata}\Programs\SC-CoPilot');
end;

function InitializeSetup: Boolean;
begin
  if not RegQueryStringValue(HKCU, 'Software\Microsoft\Windows\CurrentVersion\Uninstall\SC-CoPilot-AI_is1', 'Inno Setup: App Path', Previous) then
    Previous := '';
  Result := True;
end;

{ A folder the player chose is kept; the old default moves to Programs\Nexus. }
function InstallDir(Param: String): String;
begin
  if (Previous = '') or (CompareText(RemoveBackslashUnlessRoot(Previous), OldDir) = 0) then
    Result := ExpandConstant('{localappdata}\Programs\Nexus')
  else
    Result := Previous;
end;

function Moving: Boolean;
begin
  Result := (CompareText(RemoveBackslashUnlessRoot(Previous), OldDir) = 0) and
    (CompareText(RemoveBackslashUnlessRoot(ExpandConstant('{app}')), OldDir) <> 0);
end;

{ The Nexus.exe that is running, if any: in the old folder while it is being moved. }
function CurrentExe: String;
begin
  if Moving and FileExists(OldDir + '\Nexus.exe') then
    Result := OldDir + '\Nexus.exe'
  else
    Result := ExpandConstant('{app}\Nexus.exe');
end;

function FromNexus: Boolean;
begin
  Result := ExpandConstant('{param:NEXUSUPDATE|0}') = '1';
end;

{ An update started inside Nexus names the folder Nexus runs from (/DIR=, self_update.py), which outranks InstallDir. Every installed
  Nexus does that, so the old default folder is swapped for the new one here. }
procedure InitializeWizard;
begin
  if FromNexus and (CompareText(RemoveBackslashUnlessRoot(Previous), OldDir) = 0) and
     (CompareText(RemoveBackslashUnlessRoot(WizardForm.DirEdit.Text), OldDir) = 0) then
    WizardForm.DirEdit.Text := InstallDir('');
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
  if not FromNexus then
  begin
    { Setup only notices a running Nexus in the folder it writes to, so the old folder is checked here. }
    if Moving and not IsFree(CurrentExe) then
      Result := 'Nexus is still running. Close it (also from the icon by the clock), then run setup again.';
    Exit;
  end;
  for I := 1 to 120 do
  begin
    if IsFree(CurrentExe) then Exit;
    Sleep(500);
  end;
  Result := 'Nexus is still running, so the update was not installed.';
end;

{ Shortcuts the player made or pinned still point into the old folder. }
procedure Repoint(const Folder: String);
var
  Found: TFindRec;
  Shell, Link: Variant;
  Target: String;
begin
  if not FindFirst(Folder + '\*.lnk', Found) then Exit;
  try
    repeat
      try
        Shell := CreateOleObject('WScript.Shell');
        Link := Shell.CreateShortcut(Folder + '\' + Found.Name);
        Target := Link.TargetPath;
        if (CompareText(Target, OldDir + '\Nexus.exe') = 0) or (CompareText(Target, OldDir + '\SC-CoPilot.exe') = 0) then
        begin
          Link.TargetPath := ExpandConstant('{app}\Nexus.exe');
          Link.WorkingDirectory := ExpandConstant('{app}');
          Link.IconLocation := ExpandConstant('{app}\Nexus.exe') + ',0';
          Link.Save;
        end;
      except
        { A shortcut that can't be changed stays as it is. }
      end;
    until not FindNext(Found);
  finally
    FindClose(Found);
  end;
end;

{ Only what Setup itself put there is removed. A folder holding anything else stays. }
procedure RemoveOldProgram;
var
  Pinned: String;
begin
  Pinned := ExpandConstant('{userappdata}\Microsoft\Internet Explorer\Quick Launch');
  Repoint(ExpandConstant('{userdesktop}'));
  Repoint(ExpandConstant('{userstartup}'));
  Repoint(Pinned);
  Repoint(Pinned + '\User Pinned\TaskBar');
  Repoint(Pinned + '\User Pinned\StartMenu');
  DelTree(OldDir + '\_internal', True, True, True);
  DelTree(OldDir + '\licenses', True, True, True);
  DeleteFile(OldDir + '\Nexus.exe');
  DeleteFile(OldDir + '\SC-CoPilot.exe');
  DeleteFile(OldDir + '\Krypt_Stalker.exe');
  DeleteFile(OldDir + '\unins000.exe');
  DeleteFile(OldDir + '\unins000.dat');
  DeleteFile(OldDir + '\unins000.msg');
  RemoveDir(OldDir);
end;

procedure RemoveOldGroup;
var
  Group: String;
begin
  Group := ExpandConstant('{userprograms}\Star Citizen Co-Pilot');
  DeleteFile(Group + '\Nexus.lnk');
  DeleteFile(Group + '\Star Citizen Co-Pilot.lnk');
  DeleteFile(Group + '\Krypt_Stalker.lnk');
  DeleteFile(Group + '\Licences and notices.lnk');
  DeleteFile(Group + '\Uninstall.lnk');
  RemoveDir(Group);
end;

procedure CurStepChanged(CurStep: TSetupStep);
begin
  if CurStep = ssPostInstall then
  begin
    Finished := True;
    if Moving then RemoveOldProgram;
    if Previous <> '' then RemoveOldGroup;
  end;
end;

{ An update that stopped early opens the version that is there. Nexus then says that the update did not finish. }
procedure DeinitializeSetup;
var
  Code: Integer;
begin
  if FromNexus and not Finished then
    try
      if IsFree(CurrentExe) then
        Exec(CurrentExe, '', ExtractFileDir(CurrentExe), SW_SHOWNORMAL, ewNoWait, Code);
    except
    end;
end;
