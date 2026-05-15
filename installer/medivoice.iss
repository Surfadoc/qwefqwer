; MediVoice — Inno Setup installer script (Windows 11)
;
; Prereqs:
;   * Run scripts\build.bat first so dist\MediVoice\ exists
;   * Install Inno Setup 6.x  (https://jrsoftware.org/isinfo.php)
;   * Compile from the repo root:
;       "%ProgramFiles(x86)%\Inno Setup 6\ISCC.exe" installer\medivoice.iss
;
; Output: installer\Output\MediVoiceSetup-x.y.z.exe

#define MyAppName "MediVoice"
#define MyAppVersion "0.1.0"
#define MyAppPublisher "MediVoice contributors"
#define MyAppURL "https://github.com/surfadoc/qwefqwer"
#define MyAppExeName "MediVoice.exe"

[Setup]
AppId={{B6F0E7E0-7C7A-4B6E-9DF8-7C9F0D3E0001}
AppName={#MyAppName}
AppVersion={#MyAppVersion}
AppPublisher={#MyAppPublisher}
AppPublisherURL={#MyAppURL}
DefaultDirName={autopf}\{#MyAppName}
DefaultGroupName={#MyAppName}
DisableProgramGroupPage=yes
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
OutputDir=Output
OutputBaseFilename=MediVoiceSetup-{#MyAppVersion}
Compression=lzma2/ultra64
SolidCompression=yes
WizardStyle=modern
PrivilegesRequired=lowest
PrivilegesRequiredOverridesAllowed=dialog
UninstallDisplayIcon={app}\{#MyAppExeName}
MinVersion=10.0.22000        ; Windows 11 only — KEYEVENTF_UNICODE / WinRT bits
SetupIconFile=..\medivoice\resources\icon.ico

[Languages]
Name: "english"; MessagesFile: "compiler:Default.isl"

[Tasks]
Name: "desktopicon"; Description: "Create a desktop shortcut"; GroupDescription: "Additional shortcuts:"; Flags: unchecked
Name: "startup";     Description: "Launch MediVoice when I sign in to Windows"; GroupDescription: "Startup:"; Flags: unchecked

[Files]
; Everything PyInstaller produced.
Source: "..\dist\MediVoice\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{group}\{#MyAppName}";    Filename: "{app}\{#MyAppExeName}"
Name: "{group}\Uninstall {#MyAppName}"; Filename: "{uninstallexe}"
Name: "{commondesktop}\{#MyAppName}"; Filename: "{app}\{#MyAppExeName}"; Tasks: desktopicon
Name: "{userstartup}\{#MyAppName}";   Filename: "{app}\{#MyAppExeName}"; Tasks: startup

[Run]
Filename: "{app}\{#MyAppExeName}"; Description: "Launch {#MyAppName}"; Flags: nowait postinstall skipifsilent

[UninstallDelete]
; Settings + models live in %APPDATA% — leave them on uninstall unless asked.
; Add a `Type: filesandordirs; Name: "{userappdata}\MediVoice"` line to wipe them.
