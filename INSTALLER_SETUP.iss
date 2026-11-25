#define MyAppName "YouTube AI Studio"
#ifndef MyAppVersion
  #define MyAppVersion "0.0.0"
#endif
#define MyAppPublisher "YouTube AI Studio"
[Setup]
AppId={{D1B2F43D-5E87-49E2-9A73-5E3B2F0A9019}
AppName={#MyAppName}
AppVersion={#MyAppVersion}
AppPublisher={#MyAppPublisher}
DefaultDirName={localappdata}\Programs\YouTube AI Studio
DefaultGroupName={#MyAppName}
OutputDir=installer_output
OutputBaseFilename=YouTubeAIStudio_Setup_v{#MyAppVersion}
Compression=lzma2
SolidCompression=yes
WizardStyle=modern
SetupLogging=yes
CloseApplications=yes
RestartApplications=no
VersionInfoVersion={#MyAppVersion}
VersionInfoCompany={#MyAppPublisher}
VersionInfoProductName={#MyAppName}
PrivilegesRequired=lowest
ArchitecturesAllowed=x64
ArchitecturesInstallIn64BitMode=x64
UninstallDisplayIcon={app}\YouTubeAIStudio.exe
[Tasks]
Name: "desktopicon"; Description: "Create a desktop shortcut"; GroupDescription: "Additional shortcuts:"; Flags: checkedonce
[Files]
Source: "dist\YouTubeAIStudio\*"; DestDir: "{app}"; Flags: recursesubdirs ignoreversion
[Icons]
Name: "{autoprograms}\YouTube AI Studio"; Filename: "{app}\YouTubeAIStudio.exe"
Name: "{autodesktop}\YouTube AI Studio"; Filename: "{app}\YouTubeAIStudio.exe"; Tasks: desktopicon
[Run]
Filename: "{app}\YouTubeAIStudio.exe"; Description: "Launch YouTube AI Studio"; Flags: nowait postinstall skipifsilent
