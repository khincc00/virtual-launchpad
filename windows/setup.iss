; Virtual Launchpad - skrip Inno Setup untuk membuat VirtualLaunchpad-Setup.exe
; Dikompilasi otomatis oleh build_exe.bat setelah VirtualLaunchpad.exe dibuat.
; Path di bawah relatif terhadap folder windows\ (tempat file ini berada).

[Setup]
AppName=Virtual Launchpad
AppVersion=1.1.0
AppPublisher=Virtual Launchpad
DefaultDirName={localappdata}\Programs\Virtual Launchpad
DefaultGroupName=Virtual Launchpad
PrivilegesRequired=lowest
ArchitecturesInstallIn64BitMode=x64compatible
OutputDir=dist
OutputBaseFilename=VirtualLaunchpad-Setup
Compression=lzma2
SolidCompression=yes
UninstallDisplayIcon={app}\VirtualLaunchpad.exe
WizardStyle=modern

[Languages]
Name: "english"; MessagesFile: "compiler:Default.isl"

[Tasks]
Name: "desktopicon"; Description: "Buat shortcut di Desktop"; GroupDescription: "Shortcut:"

[Files]
Source: "dist\VirtualLaunchpad.exe"; DestDir: "{app}"; Flags: ignoreversion

[Icons]
Name: "{group}\Virtual Launchpad"; Filename: "{app}\VirtualLaunchpad.exe"
Name: "{group}\Uninstall Virtual Launchpad"; Filename: "{uninstallexe}"
Name: "{autodesktop}\Virtual Launchpad"; Filename: "{app}\VirtualLaunchpad.exe"; Tasks: desktopicon

[Run]
Filename: "{app}\VirtualLaunchpad.exe"; Description: "Jalankan Virtual Launchpad"; Flags: nowait postinstall skipifsilent
