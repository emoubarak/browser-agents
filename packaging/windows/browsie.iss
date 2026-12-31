; Browsie-Setup.exe (.github/workflows/packages.yml): an icon in the Start menu, for this account only, no administrator needed. Its
; first click runs install.ps1, the same script as the PowerShell command, in a window. Browsie itself lives in WSL; the
; second icon, Update Browsie, runs install.ps1 again.
#ifndef Version
  #define Version "0.0.0"
#endif
[Setup]
AppId={{6C0B4C0E-6B0B-4E59-9F0C-2B1B3D7A8E51}
AppName=Browsie
AppVersion={#Version}
AppPublisher=mahdidaemon
AppPublisherURL=https://github.com/mahdidaemon/browsie
DefaultDirName={localappdata}\Programs\Browsie
PrivilegesRequired=lowest
ArchitecturesAllowed=x64os
; else {sys} is the 32-bit folder, which has no conhost.exe
ArchitecturesInstallIn64BitMode=x64os
MinVersion=10.0.19041
DisableProgramGroupPage=yes
DisableDirPage=yes
DisableWelcomePage=no
DisableReadyPage=yes
SetupIconFile=browsie.ico
UninstallDisplayIcon={app}\browsie.ico
WizardStyle=modern
OutputDir=..\..\dist
OutputBaseFilename=Browsie-Setup
Compression=lzma2
SolidCompression=yes

[Messages]
WelcomeLabel2=Browsie runs in WSL, the Linux that comes with Windows.%n%nThe next window sets it up: Windows may ask for your permission and one restart, then Browsie downloads its browser (about 2.4 GB). It usually takes 10 to 20 minutes.
FinishedLabel=Browsie is in your Start menu. Its first opening finishes the setup, in a window that shows where it is.

[Files]
Source: "..\..\install.ps1"; DestDir: "{app}"; Flags: ignoreversion
Source: "open.ps1"; DestDir: "{app}"; Flags: ignoreversion
Source: "uninstall.ps1"; DestDir: "{app}"; Flags: ignoreversion
Source: "browsie.ico"; DestDir: "{app}"; Flags: ignoreversion

[Icons]
; conhost --headless: no black window behind the app
Name: "{userprograms}\Browsie"; Filename: "{sys}\conhost.exe"; Parameters: "--headless powershell.exe -NoProfile -ExecutionPolicy Bypass -File ""{app}\open.ps1"""; IconFilename: "{app}\browsie.ico"; Comment: "Agents that do your online tasks and leave you the last click"
Name: "{userprograms}\Update Browsie"; Filename: "{sys}\conhost.exe"; Parameters: "--headless powershell.exe -NoProfile -ExecutionPolicy Bypass -File ""{app}\open.ps1"" -Update"; IconFilename: "{app}\browsie.ico"; Comment: "Get the latest Browsie"
Name: "{userdesktop}\Browsie"; Filename: "{sys}\conhost.exe"; Parameters: "--headless powershell.exe -NoProfile -ExecutionPolicy Bypass -File ""{app}\open.ps1"""; IconFilename: "{app}\browsie.ico"

[Run]
Filename: "{sys}\conhost.exe"; Parameters: "--headless powershell.exe -NoProfile -ExecutionPolicy Bypass -File ""{app}\open.ps1"""; Description: "Open Browsie and finish the setup"; Flags: postinstall nowait skipifsilent

[UninstallRun]
Filename: "powershell.exe"; Parameters: "-NoProfile -ExecutionPolicy Bypass -File ""{app}\uninstall.ps1"""; Flags: runhidden; RunOnceId: "StopBrowsie"
