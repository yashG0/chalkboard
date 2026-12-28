; SPDX-License-Identifier: GPL-3.0-or-later
; Inno Setup script for Chalkboard Windows installer.
; Run from MSYS2 UCRT64 after: bash packaging/windows/build-windows.sh

#ifndef AppVersion
  #define AppVersion "2.6.5"
#endif

[Setup]
AppId={{8D6E84F7-3C7E-4D62-9A55-7D2F5A8D1C44}
AppName=Chalkboard
AppVersion={#AppVersion}
AppPublisher=Yash Gaurkar
AppPublisherURL=https://chalkboard.yashgaurkar.me/
AppSupportURL=https://github.com/yashG0/chalkboard/issues
AppUpdatesURL=https://github.com/yashG0/chalkboard/releases
DefaultDirName={autopf}\Chalkboard
DefaultGroupName=Chalkboard
ChangesAssociations=yes
Compression=lzma2/max
SolidCompression=yes
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
OutputDir=..\..\dist
OutputBaseFilename=Chalkboard-{#AppVersion}-Setup-x64
SetupIconFile=chalkboard.ico
UninstallDisplayIcon={app}\chalkboard.ico
LicenseFile=..\..\COPYING
WizardStyle=modern
PrivilegesRequiredOverridesAllowed=dialog

[Tasks]
Name: "desktopicon"; Description: "Create a &desktop shortcut"; GroupDescription: "Additional icons:"; Flags: unchecked

[Files]
Source: "..\..\dist-win\Chalkboard\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{group}\Chalkboard"; Filename: "{app}\bin\pythonw.exe"; Parameters: """{app}\chalkboard-launcher.py"""; WorkingDir: "{app}"; IconFilename: "{app}\chalkboard.ico"
Name: "{group}\Uninstall Chalkboard"; Filename: "{uninstallexe}"
Name: "{autodesktop}\Chalkboard"; Filename: "{app}\bin\pythonw.exe"; Parameters: """{app}\chalkboard-launcher.py"""; WorkingDir: "{app}"; IconFilename: "{app}\chalkboard.ico"; Tasks: desktopicon

[Registry]
; .chalk file association
Root: HKA; Subkey: "Software\Classes\.chalk"; ValueType: string; ValueName: ""; ValueData: "Chalkboard.Document"; Flags: uninsdeletevalue
Root: HKA; Subkey: "Software\Classes\.chalk"; ValueType: string; ValueName: "Content Type"; ValueData: "application/x-chalkboard"; Flags: uninsdeletevalue
Root: HKA; Subkey: "Software\Classes\Chalkboard.Document"; ValueType: string; ValueName: ""; ValueData: "Chalkboard Whiteboard"; Flags: uninsdeletekey
Root: HKA; Subkey: "Software\Classes\Chalkboard.Document\DefaultIcon"; ValueType: string; ValueName: ""; ValueData: "{app}\chalkboard.ico,0"
Root: HKA; Subkey: "Software\Classes\Chalkboard.Document\shell\open\command"; ValueType: string; ValueName: ""; ValueData: """{app}\bin\pythonw.exe"" ""{app}\chalkboard-launcher.py"" ""%1"""

[Run]
Filename: "{app}\bin\pythonw.exe"; Parameters: """{app}\chalkboard-launcher.py"""; WorkingDir: "{app}"; Description: "Launch Chalkboard"; Flags: nowait postinstall skipifsilent
