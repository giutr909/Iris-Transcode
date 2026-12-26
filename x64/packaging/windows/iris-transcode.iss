; Inno Setup script for Iris Transcode — invoked by scripts/build.py:
;   ISCC /DAppVersion=0.1.0 /DSourceDir=dist\IrisTranscode /DOutputDir=release /DIconFile=packaging\icons\iris-transcode.ico iris-transcode.iss

#ifndef AppVersion
  #define AppVersion "0.0.0"
#endif
#ifndef SourceDir
  #define SourceDir "..\..\dist\IrisTranscode"
#endif
#ifndef OutputDir
  #define OutputDir "..\..\release"
#endif
#ifndef IconFile
  #define IconFile "..\icons\iris-transcode.ico"
#endif

[Setup]
AppId={{286D62BE-D132-4C61-A065-81D12F3E1951}
AppName=Iris Transcode
AppVersion={#AppVersion}
AppVerName=Iris Transcode {#AppVersion}
AppPublisher=Iris Transcode contributors
AppPublisherURL=https://github.com/giutr909/Iris-Transcode
DefaultDirName={autopf}\Iris Transcode
DefaultGroupName=Iris Transcode
DisableProgramGroupPage=yes
; Per-user install by default (no admin needed); the user may choose "all users".
PrivilegesRequired=lowest
PrivilegesRequiredOverridesAllowed=dialog
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
MinVersion=10.0
OutputDir={#OutputDir}
OutputBaseFilename=IrisTranscode-{#AppVersion}-windows-x64-setup
SetupIconFile={#IconFile}
UninstallDisplayIcon={app}\iris-transcode.ico
ChangesAssociations=yes
Compression=lzma2/max
SolidCompression=yes
WizardStyle=modern
LicenseFile={#SourceDir}\LICENSE.txt

[Languages]
Name: "brazilianportuguese"; MessagesFile: "compiler:Languages\BrazilianPortuguese.isl"
Name: "english"; MessagesFile: "compiler:Default.isl"

[Tasks]
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"; GroupDescription: "{cm:AdditionalIcons}"

[InstallDelete]
; Upgrades: clear program files a previous version shipped but this one no longer does (Deno, unused Qt DLLs...).
; _internal is fully reinstalled below; user settings live in %APPDATA%, never here.
Type: filesandordirs; Name: "{app}\_internal"
Type: files; Name: "{app}\bin\deno.exe"

[Files]
Source: "{#SourceDir}\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs
Source: "{#IconFile}"; DestDir: "{app}"; DestName: "iris-transcode.ico"; Flags: ignoreversion

[Icons]
Name: "{autoprograms}\Iris Transcode"; Filename: "{app}\IrisTranscode.exe"; IconFilename: "{app}\iris-transcode.ico"
Name: "{autodesktop}\Iris Transcode"; Filename: "{app}\IrisTranscode.exe"; IconFilename: "{app}\iris-transcode.ico"; Tasks: desktopicon

[Run]
Filename: "{app}\IrisTranscode.exe"; Description: "{cm:LaunchProgram,Iris Transcode}"; Flags: nowait postinstall skipifsilent

[Code]
// The app used to be called "OpenDL": remove that installation (old name, same files) before installing.
const
  OldAppKey = 'Software\Microsoft\Windows\CurrentVersion\Uninstall\{6B2E7C1A-4F0D-4E8B-9A3C-0D7E5F1B2A64}_is1';

function OldUninstaller(): String;
begin
  Result := '';
  if IsAdminInstallMode then
    RegQueryStringValue(HKLM, OldAppKey, 'UninstallString', Result)
  else if not RegQueryStringValue(HKCU, OldAppKey, 'UninstallString', Result) then
    RegQueryStringValue(HKLM, OldAppKey, 'UninstallString', Result);
end;

procedure CurStepChanged(CurStep: TSetupStep);
var
  Cmd: String;
  Code: Integer;
begin
  if CurStep = ssInstall then
  begin
    Cmd := RemoveQuotes(OldUninstaller());
    if (Cmd <> '') and FileExists(Cmd) then
      Exec(Cmd, '/VERYSILENT /SUPPRESSMSGBOXES /NORESTART', '', SW_HIDE, ewWaitUntilTerminated, Code);
  end;
end;
