; Nimastro — Inno Setup 6
; Once PyInstaller ile dist\Nimastro olustur, sonra bu dosyayi derle.
#define AppName "Nimastro"
#define AppVersion "1.2.0"

[Setup]
AppId={{B4A1A1D2-7E5B-4F8D-9F7A-NIMASTRO0001}
AppName={#AppName}
AppVersion={#AppVersion}
DefaultDirName={autopf}\{#AppName}
DefaultGroupName={#AppName}
DisableProgramGroupPage=yes
OutputDir=output
OutputBaseFilename=Nimastro-Setup-{#AppVersion}
Compression=lzma2
SolidCompression=yes
WizardStyle=modern
ArchitecturesInstallIn64BitMode=x64compatible
PrivilegesRequired=lowest
UninstallDisplayIcon={app}\Nimastro.exe

[Languages]
Name: "turkish"; MessagesFile: "compiler:Languages\Turkish.isl"

[Tasks]
Name: "desktopicon"; Description: "Masaüstü kısayolu"; GroupDescription: "Kısayollar:"

[Files]
Source: "..\dist\Nimastro\*"; DestDir: "{app}"; Flags: recursesubdirs createallsubdirs

[Icons]
Name: "{group}\{#AppName}"; Filename: "{app}\Nimastro.exe"
Name: "{autodesktop}\{#AppName}"; Filename: "{app}\Nimastro.exe"; Tasks: desktopicon

[Run]
Filename: "{app}\Nimastro.exe"; Description: "Nimastro'yu başlat"; Flags: nowait postinstall skipifsilent
