; VafaSoft Image Optimizer Pro - Inno Setup 7 Script

#define MyAppName "VafaSoft Image Optimizer Pro"
#define MyAppVersion "2.5.0"
#define MyAppPublisher "VafaSoft"
#define MyAppURL "https://vafasoft.ir"
#define MyAppExeName "VafaSoft_Image_Optimizer_Pro.exe"
#define BuildSourceDir "..\dist\nuitka_standalone\main.dist"

[Setup]
AppId={{8F4C7B2A-9D1E-4A3B-B5C6-2E7F8A1D9C04}
AppName={#MyAppName}
AppVersion={#MyAppVersion}
AppVerName={#MyAppName} {#MyAppVersion}
AppPublisher={#MyAppPublisher}
AppPublisherURL={#MyAppURL}
AppSupportURL={#MyAppURL}
AppUpdatesURL={#MyAppURL}
DefaultDirName={autopf}\{#MyAppName}
DefaultGroupName={#MyAppName}
DisableProgramGroupPage=yes
; Do NOT show "Install for all users / current user" dialog:
PrivilegesRequired=admin
; Always ask user to choose Persian or English at startup:
ShowLanguageDialog=yes
LanguageDetectionMethod=none
OutputDir=Output
OutputBaseFilename=VafaSoft_Image_Optimizer_Pro_Setup_v{#MyAppVersion}
SetupIconFile=..\VafaSoft_Image_Optimizer\assets\app_icon.ico
UninstallDisplayIcon={app}\{#MyAppExeName}
Compression=lzma2/ultra64
SolidCompression=yes
WizardStyle=modern
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible

[Languages]
Name: "english"; MessagesFile: "compiler:Default.isl"; InfoBeforeFile: "InfoBefore_en.rtf"
Name: "persian"; MessagesFile: "Persian.isl"; InfoBeforeFile: "InfoBefore_fa.rtf"

[Messages]
english.WelcomeLabel2=This will install [name/ver] on your computer.%n%nWebsite: https://VafaSoft.ir%nPhone: 0913 277 2836%n%nIt is recommended that you close all other applications before continuing.

[CustomMessages]
english.CreateDesktopIcon=Create a desktop shortcut
english.AdditionalIcons=Additional shortcuts:
persian.CreateDesktopIcon=ایجاد میانبر روی دسکتاپ
persian.AdditionalIcons=میانبرهای اضافی:
persian.LaunchProgram=اجرای %1
persian.UninstallProgram=حذف %1

[Tasks]
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"; GroupDescription: "{cm:AdditionalIcons}"

[Dirs]
; Grant standard non-admin users modify permissions in Program Files so the app
; can freely read/write settings.toml, custom profiles, and stats.dat without UAC.
Name: "{app}"; Permissions: users-modify
Name: "{app}\config"; Permissions: users-modify
Name: "{app}\config\profiles"; Permissions: users-modify

[Files]
Source: "{#BuildSourceDir}\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs; Permissions: users-modify

[Registry]
; Pre-register COM Shell Extension in HKLM so Windows File Explorer and Directory Opus
; can load VafaSoftShellExt64.dll immediately after installation without UAC prompts.
Root: HKLM; Subkey: "Software\Classes\CLSID\{{A7B4D912-3E6F-4C8A-9B15-7D2E4F8A1C30}\InprocServer32"; ValueType: string; ValueName: ""; ValueData: "{app}\assets\VafaSoftShellExt64.dll"; Flags: uninsdeletekey
Root: HKLM; Subkey: "Software\Classes\CLSID\{{A7B4D912-3E6F-4C8A-9B15-7D2E4F8A1C30}\InprocServer32"; ValueType: string; ValueName: "ThreadingModel"; ValueData: "Apartment"
Root: HKLM; Subkey: "Software\Microsoft\Windows\CurrentVersion\Shell Extensions\Approved"; ValueType: string; ValueName: "{{A7B4D912-3E6F-4C8A-9B15-7D2E4F8A1C30}"; ValueData: "VafaSoft Image Optimizer"; Flags: uninsdeletevalue
Root: HKLM; Subkey: "Software\Classes\AllFilesystemObjects\ShellEx\ContextMenuHandlers\VafaSoftImageOptimizer"; ValueType: string; ValueName: ""; ValueData: "{{A7B4D912-3E6F-4C8A-9B15-7D2E4F8A1C30}"; Flags: uninsdeletekey
Root: HKLM; Subkey: "Software\VafaSoft\ImageOptimizer"; ValueType: string; ValueName: "ConfigJsonPath"; ValueData: "{app}\config\context_menu.json"; Flags: uninsdeletekey

[Icons]
Name: "{group}\{#MyAppName}"; Filename: "{app}\{#MyAppExeName}"
Name: "{group}\{cm:UninstallProgram,{#MyAppName}}"; Filename: "{uninstallexe}"
Name: "{autodesktop}\{#MyAppName}"; Filename: "{app}\{#MyAppExeName}"; Tasks: desktopicon

[Run]
Filename: "{app}\{#MyAppExeName}"; Description: "{cm:LaunchProgram,{#StringChange(MyAppName, '&', '&&')}}"; Flags: nowait postinstall skipifsilent
