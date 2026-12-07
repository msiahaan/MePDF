; Inno Setup 6 Script for MePDF (Windows x64 Installer)

#define MyAppName "MePDF"
#define MyAppVersion "1.0.1"
#define MyAppPublisher "msiahaan"
#define MyAppURL "https://github.com/msiahaan/MePDF"
#define MyAppExeName "MePDF.exe"

[Setup]
AppId={{8F6E7A92-4C1D-4B28-9E15-3A8D91B20E47}
AppName={#MyAppName}
AppVersion={#MyAppVersion}
AppVerName={#MyAppName} {#MyAppVersion}
AppPublisher={#MyAppPublisher}
AppPublisherURL={#MyAppURL}
AppSupportURL={#MyAppURL}
AppUpdatesURL={#MyAppURL}/releases
DefaultDirName={autopf}\{#MyAppName}
DefaultGroupName={#MyAppName}
AllowNoIcons=yes
LicenseFile=..\..\LICENSE
OutputDir=..\..\dist\installers
OutputBaseFilename=MePDF-Setup-{#MyAppVersion}-win64
SetupIconFile=..\..\assets\mepdf.ico
UninstallDisplayIcon={app}\{#MyAppExeName}
Compression=lzma2/fast
SolidCompression=yes
WizardStyle=modern
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
PrivilegesRequired=lowest
PrivilegesRequiredOverridesAllowed=dialog
ChangesAssociations=yes
CloseApplications=yes
CloseApplicationsFilter=*.exe,*.dll
RestartApplications=no

[Languages]
Name: "english"; MessagesFile: "compiler:Default.isl"

[Tasks]
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"; GroupDescription: "{cm:AdditionalIcons}"
Name: "associatepdf"; Description: "Register {#MyAppName} in 'Open with' menu for .pdf files"; GroupDescription: "File Associations:"

[InstallDelete]
; Ensure no stale PyInstaller runtime binaries remain if upgrading over an existing folder
Type: filesandordirs; Name: "{app}\_internal"

[Files]
Source: "..\..\dist\MePDF\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{group}\{#MyAppName}"; Filename: "{app}\{#MyAppExeName}"
Name: "{group}\{cm:UninstallProgram,{#MyAppName}}"; Filename: "{uninstallexe}"
Name: "{autodesktop}\{#MyAppName}"; Filename: "{app}\{#MyAppExeName}"; Tasks: desktopicon

[Registry]
; Register MePDF ProgID for optional .pdf "Open with" integration
Root: HKA; Subkey: "Software\Classes\MePDF.Document"; ValueType: string; ValueName: ""; ValueData: "PDF Document"; Flags: uninsdeletekey; Tasks: associatepdf
Root: HKA; Subkey: "Software\Classes\MePDF.Document\DefaultIcon"; ValueType: string; ValueName: ""; ValueData: "{app}\{#MyAppExeName},0"; Tasks: associatepdf
Root: HKA; Subkey: "Software\Classes\MePDF.Document\shell\open\command"; ValueType: string; ValueName: ""; ValueData: """{app}\{#MyAppExeName}"" ""%1"""; Tasks: associatepdf
Root: HKA; Subkey: "Software\Classes\.pdf\OpenWithProgids"; ValueType: string; ValueName: "MePDF.Document"; ValueData: ""; Flags: uninsdeletevalue; Tasks: associatepdf

[Run]
Filename: "{app}\{#MyAppExeName}"; Description: "{cm:LaunchProgram,{#StringChange(MyAppName, '&', '&&')}}"; Flags: nowait postinstall skipifsilent

[Code]
const
  AppUninstallSubKey = 'Software\Microsoft\Windows\CurrentVersion\Uninstall\{8F6E7A92-4C1D-4B28-9E15-3A8D91B20E47}_is1';

function GetUninstallInfo(RootKey: Integer; var UninstallExe, InstalledVer, InstallDir: String): Boolean;
var
  RawCmd: String;
begin
  UninstallExe := '';
  InstalledVer := '';
  InstallDir := '';
  Result := False;

  if RegQueryStringValue(RootKey, AppUninstallSubKey, 'UninstallString', RawCmd) then
  begin
    UninstallExe := RemoveQuotes(Trim(RawCmd));
    RegQueryStringValue(RootKey, AppUninstallSubKey, 'DisplayVersion', InstalledVer);
    RegQueryStringValue(RootKey, AppUninstallSubKey, 'InstallLocation', InstallDir);
    Result := (UninstallExe <> '') and FileExists(UninstallExe);
  end;
end;

function WaitForUninstallCompletion(RootKey: Integer; const UninstallExe: String; TimeoutMs: Integer): Boolean;
var
  Elapsed: Integer;
begin
  { Inno Setup's unins000.exe copies itself to %TEMP% and spawns a child process;
    wait until both the old uninstaller binary and uninstall registry key are gone. }
  Elapsed := 0;
  while (Elapsed < TimeoutMs) and (FileExists(UninstallExe) or RegKeyExists(RootKey, AppUninstallSubKey)) do
  begin
    Sleep(250);
    Elapsed := Elapsed + 250;
  end;
  Result := (not FileExists(UninstallExe)) and (not RegKeyExists(RootKey, AppUninstallSubKey));
end;

function UninstallExistingInstall(RootKey: Integer; const ScopeLabel: String; var ErrorMsg: String): Boolean;
var
  UninstallExe, InstalledVer, InstallDir, Params: String;
  ResultCode: Integer;
  Launched: Boolean;
begin
  Result := True;
  ErrorMsg := '';

  if not GetUninstallInfo(RootKey, UninstallExe, InstalledVer, InstallDir) then
    Exit;

  Params := '/VERYSILENT /NORESTART /SUPPRESSMSGBOXES';

  if (RootKey = HKLM) and (not IsAdmin) then
    Launched := ShellExec('runas', UninstallExe, Params, '', SW_HIDE, ewWaitUntilTerminated, ResultCode)
  else
    Launched := Exec(UninstallExe, Params, '', SW_HIDE, ewWaitUntilTerminated, ResultCode);

  if (not Launched) or (ResultCode <> 0) then
  begin
    ErrorMsg :=
      'Could not cleanly remove the previous ' + ScopeLabel + ' installation of {#MyAppName}' +
      ' (version ' + InstalledVer + ', exit code ' + IntToStr(ResultCode) + ').' + #13#10 +
      'Please close any running {#MyAppName} windows or uninstall the previous version manually, then retry.';
    Result := False;
    Exit;
  end;

  WaitForUninstallCompletion(RootKey, UninstallExe, 15000);

  { Clean up any leftover PyInstaller runtime directory or executable inside the old install path;
    user signatures (%USERPROFILE%\.mepdf) and settings (HKCU\Software\MePDF) are preserved. }
  if (InstallDir <> '') and DirExists(InstallDir) then
  begin
    DelTree(AddBackslash(InstallDir) + '_internal', True, True, True);
    DeleteFile(AddBackslash(InstallDir) + '{#MyAppExeName}');
    RemoveDir(InstallDir);
  end;
end;

function UpdateReadyMemo(
  Space, NewLine, MemoUserInfoInfo, MemoDirInfo, MemoTypeInfo,
  MemoComponentsInfo, MemoGroupInfo, MemoTasksInfo: String
): String;
var
  S, UninstallExe, InstalledVer, InstallDir: String;
  UpgradeLines: String;
begin
  S := '';
  UpgradeLines := '';

  if GetUninstallInfo(HKCU, UninstallExe, InstalledVer, InstallDir) then
  begin
    if InstalledVer = '' then InstalledVer := 'previous';
    UpgradeLines := UpgradeLines + Space + 'Existing per-user installation (v' + InstalledVer +
      ') will be cleanly removed before installing v{#MyAppVersion}.' + NewLine;
  end;
  if GetUninstallInfo(HKLM, UninstallExe, InstalledVer, InstallDir) then
  begin
    if InstalledVer = '' then InstalledVer := 'previous';
    UpgradeLines := UpgradeLines + Space + 'Existing all-users installation (v' + InstalledVer +
      ') will be cleanly removed before installing v{#MyAppVersion}.' + NewLine;
  end;

  if UpgradeLines <> '' then
    S := S + 'Clean Upgrade:' + NewLine + UpgradeLines + NewLine;
  if MemoUserInfoInfo <> '' then
    S := S + MemoUserInfoInfo + NewLine + NewLine;
  if MemoDirInfo <> '' then
    S := S + MemoDirInfo + NewLine + NewLine;
  if MemoTypeInfo <> '' then
    S := S + MemoTypeInfo + NewLine + NewLine;
  if MemoComponentsInfo <> '' then
    S := S + MemoComponentsInfo + NewLine + NewLine;
  if MemoGroupInfo <> '' then
    S := S + MemoGroupInfo + NewLine + NewLine;
  if MemoTasksInfo <> '' then
    S := S + MemoTasksInfo + NewLine + NewLine;

  Result := TrimRight(S);
end;

function PrepareToInstall(var NeedsRestart: Boolean): String;
var
  ErrorMsg: String;
begin
  Result := '';

  if not UninstallExistingInstall(HKCU, 'per-user', ErrorMsg) then
  begin
    Result := ErrorMsg;
    Exit;
  end;

  if not UninstallExistingInstall(HKLM, 'all-users', ErrorMsg) then
  begin
    Result := ErrorMsg;
    Exit;
  end;
end;
