; Inno Setup script — compile on Windows after PyInstaller:
;   ISCC packaging\installer.iss   ->  packaging\Output\VelocityDM-Setup.exe
#define AppName "Velocity Download Manager"
#define AppVersion "3.0.0"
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
VersionInfoVersion=3.0.0.0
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
