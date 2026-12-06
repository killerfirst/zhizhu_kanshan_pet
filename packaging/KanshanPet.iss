; Compile only a verified Nuitka Standalone candidate using build_installer.ps1.
#ifndef CandidateDir
  #error CandidateDir must point to the checked portable directory
#endif
#ifndef AppVersion
  #define AppVersion "1.0.0"
#endif

[Setup]
AppId={{8E111E7A-0D69-4BF0-AB5F-03C58AE2F2D7}
AppName=看山桌宠
AppVersion={#AppVersion}
DefaultDirName={localappdata}\Programs\KanshanPet
DefaultGroupName=看山桌宠
DisableDirPage=no
DisableProgramGroupPage=yes
AllowNoIcons=yes
PrivilegesRequired=lowest
ArchitecturesAllowed=x64os
ArchitecturesInstallIn64BitMode=x64os
MinVersion=10.0
UninstallDisplayIcon={app}\KanshanPet.exe
OutputBaseFilename=KanshanPet-v{#AppVersion}-Windows-x64-Setup
Compression=lzma2/fast
SolidCompression=yes
WizardStyle=modern
CloseApplications=yes
RestartApplications=no
Uninstallable=yes

[Languages]
#ifdef ChineseLanguage
Name: "chinesesimplified"; MessagesFile: "compiler:Languages\ChineseSimplified.isl"
#endif
Name: "english"; MessagesFile: "compiler:Default.isl"

[Tasks]
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"; Flags: unchecked

[Files]
Source: "{#CandidateDir}\*"; DestDir: "{app}"; Excludes: "knowledge_service.json"; Flags: ignoreversion recursesubdirs createallsubdirs
; Preserve a user's selected backend address on upgrade.
Source: "{#CandidateDir}\knowledge_service.json"; DestDir: "{app}"; Flags: onlyifdoesntexist

[Icons]
Name: "{autoprograms}\看山桌宠"; Filename: "{app}\KanshanPet.exe"; WorkingDir: "{app}"
Name: "{autodesktop}\看山桌宠"; Filename: "{app}\KanshanPet.exe"; WorkingDir: "{app}"; Tasks: desktopicon

[Run]
Filename: "{app}\KanshanPet.exe"; Description: "{cm:LaunchProgram,看山桌宠}"; WorkingDir: "{app}"; Flags: nowait postinstall skipifsilent unchecked

; Deliberately no UninstallDelete entries: local history, notes and preferences
; in Qt AppLocalDataLocation are not installer-owned files.
