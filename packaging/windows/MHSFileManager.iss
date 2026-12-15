; Inno-Setup-Skript für den Windows-Installer.
; Wird von build.py --dir --package aufgerufen (ISCC mit /D-Parametern), nicht von Hand.
;   AppVersion  z.B. 0.1
;   SourceDir   Programmordner von PyInstaller (dist\MHSFileManager)
;   OutputDir   Zielordner für MHSFileManager-<Version>-setup.exe
;   IconFile    Programmsymbol (.ico)
;   LicenseFile LICENSE (wird im Installer angezeigt)
;
; Installiert ohne Administratorrechte für den aktuellen Benutzer nach
; %LOCALAPPDATA%\Programs\MHSFileManager (wahlweise mit Adminrechten für alle nach „Programme“),
; legt den Startmenü-Eintrag an (derselbe, den das Programm selbst anlegen würde) und einen Eintrag
; unter „Apps & Features“ zum Deinstallieren.

#ifndef AppVersion
  #define AppVersion "0.0"
#endif

[Setup]
AppId={{AE2F9966-8707-4789-A098-A752694DC0CE}
AppName=MHSFileManager
AppVersion={#AppVersion}
AppVerName=MHSFileManager {#AppVersion}
AppPublisher=Martin Schweikert
AppPublisherURL=https://github.com/martinschweikert17/MHSFileManager
AppSupportURL=https://github.com/martinschweikert17/MHSFileManager/issues
AppCopyright=(c) 2026 Martin Schweikert, MIT License
VersionInfoVersion={#AppVersion}
VersionInfoDescription=MHSFileManager Installation
DefaultDirName={autopf}\MHSFileManager
DisableProgramGroupPage=yes
PrivilegesRequired=lowest
PrivilegesRequiredOverridesAllowed=dialog
OutputDir={#OutputDir}
OutputBaseFilename=MHSFileManager-{#AppVersion}-setup
SetupIconFile={#IconFile}
UninstallDisplayIcon={app}\MHSFileManager.exe
UninstallDisplayName=MHSFileManager
LicenseFile={#LicenseFile}
Compression=lzma2/max
SolidCompression=yes
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
WizardStyle=modern
ShowLanguageDialog=no
CloseApplications=yes

[Languages]
; Sprache des Installers nach der Windows-Oberfläche; Englisch für alle anderen Sprachen
Name: "english"; MessagesFile: "compiler:Default.isl"
Name: "german"; MessagesFile: "compiler:Languages\German.isl"

[CustomMessages]
english.AppComment=Two-pane file manager
german.AppComment=Zweispaltiger Dateimanager

[Tasks]
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"; GroupDescription: "{cm:AdditionalIcons}"; Flags: unchecked

[Files]
Source: "{#SourceDir}\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[InstallDelete]
; Reste einer älteren Version (Programmordner von PyInstaller) vor dem Kopieren entfernen
Type: filesandordirs; Name: "{app}\_internal"

[Icons]
Name: "{autoprograms}\MHSFileManager"; Filename: "{app}\MHSFileManager.exe"; Comment: "{cm:AppComment}"
Name: "{autodesktop}\MHSFileManager"; Filename: "{app}\MHSFileManager.exe"; Tasks: desktopicon

[Run]
Filename: "{app}\MHSFileManager.exe"; Description: "{cm:LaunchProgram,MHSFileManager}"; Flags: nowait postinstall skipifsilent
; Aktualisierung aus dem Programm heraus (mhsfm/update.py): stiller Lauf mit /RELAUNCH=1, danach wieder starten
Filename: "{app}\MHSFileManager.exe"; Flags: nowait runasoriginaluser; Check: WantRelaunch

[Code]
function WantRelaunch: Boolean;
begin
  Result := ExpandConstant('{param:RELAUNCH|0}') = '1';
end;
