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
#ifndef Arch
  #define Arch "x64"
#endif
#ifndef IconFile
  #define IconFile "..\icons\iris-transcode.ico"
#endif

[Setup]
; Own AppId: the legacy edition installs side by side with the x64 edition instead of replacing it.
AppId={{7B3E9C41-5A2D-4F86-9E1B-C04D2A6F8E37}
AppName=Iris Transcode Legacy
AppVersion={#AppVersion}
AppVerName=Iris Transcode Legacy {#AppVersion} ({#Arch})
AppPublisher=Iris Transcode contributors
AppPublisherURL=https://github.com/giutr909/Iris-Transcode
DefaultDirName={autopf}\Iris Transcode Legacy
DefaultGroupName=Iris Transcode Legacy
DisableProgramGroupPage=yes
; Per-user install by default (no admin needed); the user may choose "all users".
PrivilegesRequired=lowest
PrivilegesRequiredOverridesAllowed=dialog
#if Arch == "x64"
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
#endif
; Windows 8.1 (6.3) or newer — needs the Universal C Runtime (KB2999226), installed by Windows Update.
MinVersion=6.3
OutputDir={#OutputDir}
OutputBaseFilename=IrisTranscode-{#AppVersion}-windows-legacy-{#Arch}-setup
SetupIconFile={#IconFile}
UninstallDisplayIcon={app}\IrisTranscode.exe
Compression=lzma2/max
SolidCompression=yes
WizardStyle=modern
LicenseFile={#SourceDir}\LICENSE.txt

[Languages]
Name: "brazilianportuguese"; MessagesFile: "compiler:Languages\BrazilianPortuguese.isl"
Name: "english"; MessagesFile: "compiler:Default.isl"

[Tasks]
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"; GroupDescription: "{cm:AdditionalIcons}"

[Files]
Source: "{#SourceDir}\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{autoprograms}\Iris Transcode Legacy"; Filename: "{app}\IrisTranscode.exe"
Name: "{autodesktop}\Iris Transcode Legacy"; Filename: "{app}\IrisTranscode.exe"; Tasks: desktopicon

[Run]
Filename: "{app}\IrisTranscode.exe"; Description: "{cm:LaunchProgram,Iris Transcode Legacy}"; Flags: nowait postinstall skipifsilent

[Code]
// The app used to be called "OpenDL": remove that installation (old name, same files) before installing.
const
  OldAppKey = 'Software\Microsoft\Windows\CurrentVersion\Uninstall\{6B2E7C1A-4F0D-4E8B-9A3C-0D7E5F1B2A64}_is1';

function OldUninstaller(): String;
begin
  Result := '';
  if not RegQueryStringValue(HKCU, OldAppKey, 'UninstallString', Result) then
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
