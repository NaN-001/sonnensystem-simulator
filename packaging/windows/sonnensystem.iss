; Inno-Setup-Skript für den Windows-Installer (gebaut von tools/build_windows.sh, GitHub Actions).
; Aufruf: iscc /DAppVersion=0.6.2 /DSourceDir=..\..\dist\Sonnensystem /DOutputDir=..\..\dist sonnensystem.iss
; Installiert standardmäßig nur für den eigenen Benutzer (keine Administratorrechte nötig); im Dialog
; kann man „für alle Benutzer“ wählen. Startmenü-Eintrag, auf Wunsch Desktop-Symbol, Deinstallation
; über „Apps & Features“. Szenario-Dateien (.json) werden NICHT fest mit der App verknüpft, die App
; erscheint nur unter „Öffnen mit“.

#ifndef AppVersion
  #error AppVersion fehlt (/DAppVersion=…)
#endif
#ifndef SourceDir
  #define SourceDir "..\..\dist\Sonnensystem"
#endif
#ifndef OutputDir
  #define OutputDir "..\..\dist"
#endif

[Setup]
AppId={{9D0D260F-39EF-4545-800D-5DF94C4D41B2}
AppName=Sonnensystem
AppVersion={#AppVersion}
AppVerName=Sonnensystem {#AppVersion}
AppPublisher=J. Michael Fried
AppPublisherURL=https://github.com/NaN-001/sonnensystem-simulator
AppSupportURL=https://github.com/NaN-001/sonnensystem-simulator
AppUpdatesURL=https://github.com/NaN-001/sonnensystem-simulator/releases/latest
AppCopyright=GPL-3.0-or-later
VersionInfoVersion={#AppVersion}
DefaultDirName={autopf}\Sonnensystem
DefaultGroupName=Sonnensystem
DisableProgramGroupPage=yes
PrivilegesRequired=lowest
PrivilegesRequiredOverridesAllowed=dialog
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
MinVersion=10.0
OutputDir={#OutputDir}
OutputBaseFilename=Sonnensystem-{#AppVersion}-windows-x64-setup
SetupIconFile=..\Sonnensystem.ico
UninstallDisplayIcon={app}\Sonnensystem.exe
UninstallDisplayName=Sonnensystem {#AppVersion}
Compression=lzma2/max
SolidCompression=yes
WizardStyle=modern
ShowLanguageDialog=auto
ChangesAssociations=yes

[Languages]
Name: "de"; MessagesFile: "compiler:Languages\German.isl"
Name: "en"; MessagesFile: "compiler:Default.isl"
Name: "fr"; MessagesFile: "compiler:Languages\French.isl"

[Tasks]
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"; GroupDescription: "{cm:AdditionalIcons}"; Flags: unchecked

[Files]
Source: "{#SourceDir}\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{autoprograms}\Sonnensystem"; Filename: "{app}\Sonnensystem.exe"; AppUserModelID: "Sonnensystem.Simulator"
Name: "{autodesktop}\Sonnensystem"; Filename: "{app}\Sonnensystem.exe"; Tasks: desktopicon; AppUserModelID: "Sonnensystem.Simulator"

[Registry]
; nur „Öffnen mit“ für JSON-Szenarien, keine Standardverknüpfung
Root: HKA; Subkey: "Software\Classes\Applications\Sonnensystem.exe"; ValueType: string; ValueName: "FriendlyAppName"; ValueData: "Sonnensystem"; Flags: uninsdeletekey
Root: HKA; Subkey: "Software\Classes\Applications\Sonnensystem.exe\shell\open\command"; ValueType: string; ValueData: """{app}\Sonnensystem.exe"" ""%1"""
Root: HKA; Subkey: "Software\Classes\Applications\Sonnensystem.exe\SupportedTypes"; ValueType: string; ValueName: ".json"; ValueData: ""
Root: HKA; Subkey: "Software\Classes\.json\OpenWithList\Sonnensystem.exe"; Flags: uninsdeletekey

[Run]
Filename: "{app}\Sonnensystem.exe"; Description: "{cm:LaunchProgram,Sonnensystem}"; Flags: nowait postinstall skipifsilent
