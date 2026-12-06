#ifndef AppVersion
  #define AppVersion "0.1.0"
#endif
#ifndef SourceDir
  #error SourceDir must point to a clean portable build
#endif
#ifndef OutputDir
  #error OutputDir must be provided
#endif

[Setup]
AppId={{B1E4F83B-3200-4F85-9EE5-405D8A609F2F}
AppName=UltimateTranscriber
AppVersion={#AppVersion}
DefaultDirName={localappdata}\Programs\UltimateTranscriber
DefaultGroupName=UltimateTranscriber
PrivilegesRequired=lowest
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
OutputDir={#OutputDir}
OutputBaseFilename=UltimateTranscriber-Setup-{#AppVersion}
Compression=lzma2
SolidCompression=yes
WizardStyle=modern
UninstallDisplayIcon={app}\UltimateTranscriber.exe
SetupLogging=yes
CloseApplications=yes

[Files]
Source: "{#SourceDir}\*"; DestDir: "{app}"; Excludes: "PORTABLE.txt,data\*,.runtimes\*,outputs\*,installed.flag"; Flags: ignoreversion recursesubdirs createallsubdirs
Source: "installed.flag"; DestDir: "{app}"; Flags: ignoreversion

[Icons]
Name: "{group}\UltimateTranscriber"; Filename: "{app}\UltimateTranscriber.exe"
Name: "{autodesktop}\UltimateTranscriber"; Filename: "{app}\UltimateTranscriber.exe"; Tasks: desktopicon

[Tasks]
Name: "desktopicon"; Description: "Create a desktop shortcut"; Flags: unchecked

[Run]
Filename: "{sys}\WindowsPowerShell\v1.0\powershell.exe"; Parameters: "-NoProfile -NonInteractive -ExecutionPolicy Bypass -WindowStyle Hidden -File ""{app}\_internal\ultimate\launch-from-shell.ps1"" ""{app}\UltimateTranscriber.exe"""; Description: "Start UltimateTranscriber"; Flags: postinstall nowait skipifsilent runhidden

[Code]
function PrepareToInstall(var NeedsRestart: Boolean): String;
var AppPath, DataPath: String;
begin
  Result := '';
  AppPath := AddBackslash(ExpandConstant('{app}'));
  DataPath := AddBackslash(ExpandConstant('{localappdata}\UltimateTranscriber'));
  if CompareText(Copy(AppPath, 1, Length(DataPath)), DataPath) = 0 then
    Result := 'Choose an installation folder outside the UltimateTranscriber user data folder.'
  else if FileExists(AppPath + 'UltimateTranscriber.exe') and not FileExists(AppPath + 'installed.flag') then
    Result := 'This folder contains a portable copy. Choose another folder to preserve its data.';
end;
