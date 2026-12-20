; Inno Setup script — compile on Windows after PyInstaller:
;   ISCC packaging\installer.iss   ->  packaging\Output\VelocityDM-Setup.exe
#define AppName "Velocity Download Manager"
#define AppVersion "4.3.2"
#define AppPublisher "Shohan Khan"
#define AppExe "VelocityDM.exe"

[Setup]
AppId={{8F3A2C41-7B6D-4E2A-9C51-VELOCITYDM01}
AppName={#AppName}
AppVersion={#AppVersion}
AppPublisher={#AppPublisher}
AppPublisherURL=mailto:helloiamshohan@gmail.com
DefaultDirName={autopf}\VelocityDM
DefaultGroupName={#AppName}
DisableProgramGroupPage=yes
OutputDir=Output
OutputBaseFilename=VelocityDM-Setup
SetupIconFile=..\assets\icon.ico
Compression=lzma2
SolidCompression=yes
WizardStyle=modern
ArchitecturesInstallIn64BitMode=x64compatible
ArchitecturesAllowed=x64compatible
VersionInfoVersion=4.3.2.0
VersionInfoCompany=Shohan Khan
VersionInfoDescription=Velocity Download Manager Setup
VersionInfoCopyright=Copyright (c) 2026 Shohan Khan

[Tasks]
Name: "desktopicon"; Description: "Create a desktop shortcut"; GroupDescription: "Additional shortcuts:"
Name: "startupicon"; Description: "Start VelocityDM with Windows"; GroupDescription: "Additional shortcuts:"; Flags: unchecked

[Files]
Source: "..\dist\VelocityDM\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{group}\{#AppName}"; Filename: "{app}\{#AppExe}"
Name: "{autodesktop}\{#AppName}"; Filename: "{app}\{#AppExe}"; Tasks: desktopicon
Name: "{userstartup}\{#AppName}"; Filename: "{app}\{#AppExe}"; Tasks: startupicon

[Run]
Filename: "{app}\{#AppExe}"; Description: "Launch {#AppName}"; Flags: nowait postinstall skipifsilent

[Registry]
; Native Messaging Host registration (browser integration)
Root: HKCU; Subkey: "Software\Google\Chrome\NativeMessagingHosts\com.velocitydm.host"; ValueType: string; ValueData: "{app}\browser-extension\native-host\com.velocitydm.host.json"; Flags: uninsdeletekey
Root: HKCU; Subkey: "Software\Microsoft\Edge\NativeMessagingHosts\com.velocitydm.host"; ValueType: string; ValueData: "{app}\browser-extension\native-host\com.velocitydm.host.json"; Flags: uninsdeletekey
Root: HKCU; Subkey: "Software\BraveSoftware\Brave-Browser\NativeMessagingHosts\com.velocitydm.host"; ValueType: string; ValueData: "{app}\browser-extension\native-host\com.velocitydm.host.json"; Flags: uninsdeletekey
Root: HKCU; Subkey: "Software\Mozilla\NativeMessagingHosts\com.velocitydm.host"; ValueType: string; ValueData: "{app}\browser-extension\native-host\com.velocitydm.host.firefox.json"; Flags: uninsdeletekey

[Code]
function BrowserInstalled(const AppPath: string): Boolean;
begin
  Result := RegKeyExists(HKLM, 'SOFTWARE\Microsoft\Windows\CurrentVersion\App Paths\' + AppPath)
         or RegKeyExists(HKCU, 'SOFTWARE\Microsoft\Windows\CurrentVersion\App Paths\' + AppPath);
end;

procedure CurStepChanged(CurStep: TSetupStep);
var
  Report: string;
  AppPath: string;
begin
  if CurStep = ssPostInstall then
  begin
    { Host manifest must contain the real absolute path; a hardcoded
      Program Files path breaks per-user installs ("host not found"). }
    AppPath := ExpandConstant('{app}');
    StringChangeEx(AppPath, '\', '\\', True);
    SaveStringToFile(ExpandConstant('{app}\browser-extension\native-host\com.velocitydm.host.json'),
      '{' + #13#10 +
      '  "name": "com.velocitydm.host",' + #13#10 +
      '  "description": "Velocity Download Manager native messaging host",' + #13#10 +
      '  "path": "' + AppPath + '\\VelocityDM-NativeHost.exe",' + #13#10 +
      '  "type": "stdio",' + #13#10 +
      '  "allowed_origins": ["chrome-extension://pgmkhpbgfkknnoljdlclepeoepkcblfp/"]' + #13#10 +
      '}', False);
    SaveStringToFile(ExpandConstant('{app}\browser-extension\native-host\com.velocitydm.host.firefox.json'),
      '{' + #13#10 +
      '  "name": "com.velocitydm.host",' + #13#10 +
      '  "description": "Velocity Download Manager native messaging host",' + #13#10 +
      '  "path": "' + AppPath + '\\VelocityDM-NativeHost.exe",' + #13#10 +
      '  "type": "stdio",' + #13#10 +
      '  "allowed_extensions": ["velocitydm@velocitydm.local"]' + #13#10 +
      '}', False);
    Report := 'VelocityDM browser integration report' + #13#10;
    if BrowserInstalled('chrome.exe') then Report := Report + 'Google Chrome: detected, native host registered' + #13#10;
    if BrowserInstalled('msedge.exe') then Report := Report + 'Microsoft Edge: detected, native host registered' + #13#10;
    if BrowserInstalled('brave.exe') then Report := Report + 'Brave: detected, native host registered' + #13#10;
    if BrowserInstalled('firefox.exe') then Report := Report + 'Mozilla Firefox: detected, native host registered' + #13#10;
    Report := Report + 'Extension installation confirmation required in each browser (browser security step cannot be bypassed).';
    SaveStringToFile(ExpandConstant('{app}\browser-integration-report.txt'), Report, False);
    if not WizardSilent then
      MsgBox(Report, mbInformation, MB_OK);
  end;
end;
