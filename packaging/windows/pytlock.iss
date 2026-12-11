; Inno-Setup-Skript für pytlock (Windows 10/11 x64).
; Aufruf im Projektwurzelverzeichnis nach dem PyInstaller-Build:
;   iscc /DAppVersion=0.1.4 packaging\windows\pytlock.iss
; Erwartet den onedir-Build unter dist\pytlock\. Ergebnis:
;   dist-installer\pytlock-windows-x64-setup.exe
;
; Installation ohne Adminrechte möglich: Standard ist „nur für mich“
; (%LOCALAPPDATA%\Programs\pytlock). Mit Adminrechten kann im Dialog
; „für alle Benutzer“ (Program Files) gewählt werden.

#ifndef AppVersion
  #define AppVersion "0.0.0"
#endif

[Setup]
; AppId nie ändern, sonst erkennt Windows Updates nicht als dieselbe App.
AppId={{6B0E5C1A-3F7D-4C8E-9A21-5D4F0B7E2C93}
AppName=pytlock
AppVersion={#AppVersion}
AppVerName=pytlock {#AppVersion}
AppPublisher=fz@zenmeister.de
AppPublisherURL=https://github.com/effzett/pytlock
AppSupportURL=https://github.com/effzett/pytlock/issues
DefaultDirName={autopf}\pytlock
DefaultGroupName=pytlock
DisableProgramGroupPage=yes
PrivilegesRequired=lowest
PrivilegesRequiredOverridesAllowed=dialog
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
MinVersion=10.0
LicenseFile=..\..\LICENSE
OutputDir=..\..\dist-installer
OutputBaseFilename=pytlock-windows-x64-setup
SetupIconFile=..\icons\pytlock.ico
UninstallDisplayIcon={app}\pytlock.ico
Compression=lzma2/max
SolidCompression=yes
WizardStyle=modern
CloseApplications=yes

[Languages]
Name: "de"; MessagesFile: "compiler:Languages\German.isl"
Name: "en"; MessagesFile: "compiler:Default.isl"

[Tasks]
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"; GroupDescription: "{cm:AdditionalIcons}"

[Files]
Source: "..\..\dist\pytlock\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs
Source: "..\LIESMICH-Windows.txt"; DestDir: "{app}"; Flags: ignoreversion
; Icon separat ablegen: Verknüpfungen zeigen es dann unabhängig vom
; Icon-Cache und davon, ob es in der exe steckt.
Source: "..\icons\pytlock.ico"; DestDir: "{app}"; Flags: ignoreversion

[InstallDelete]
; Reste einer älteren Version entfernen (PyInstaller-Dateinamen ändern sich).
Type: filesandordirs; Name: "{app}\_internal"

[Icons]
Name: "{autoprograms}\pytlock"; Filename: "{app}\pytlock.exe"; IconFilename: "{app}\pytlock.ico"
Name: "{autodesktop}\pytlock"; Filename: "{app}\pytlock.exe"; IconFilename: "{app}\pytlock.ico"; Tasks: desktopicon

[Run]
Filename: "{app}\pytlock.exe"; Description: "{cm:LaunchProgram,pytlock}"; Flags: nowait postinstall skipifsilent
