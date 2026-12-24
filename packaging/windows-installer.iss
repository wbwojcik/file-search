; Inno Setup script. Build with: iscc /DAppVersion=0.1.0 packaging\windows-installer.iss
; Run after PyInstaller (needs dist\FileSearch). Per-user install, no admin rights.
#ifndef AppVersion
  #define AppVersion "0.1.0"
#endif

[Setup]
AppId={{B6B1F0B2-5C0E-4D7B-9E55-6F1A3C6A7E21}
AppName=File Search
AppVersion={#AppVersion}
DefaultDirName={autopf}\File Search
DefaultGroupName=File Search
PrivilegesRequired=lowest
OutputDir=..\dist
OutputBaseFilename=FileSearch-Setup
SetupIconFile=..\file_search\assets\icons\icon.ico
UninstallDisplayIcon={app}\FileSearch.exe
Compression=lzma2
SolidCompression=yes
ArchitecturesInstallIn64BitMode=x64compatible
DisableProgramGroupPage=yes

[Files]
Source: "..\dist\FileSearch\*"; DestDir: "{app}"; Flags: recursesubdirs createallsubdirs ignoreversion

[Icons]
Name: "{autoprograms}\File Search"; Filename: "{app}\FileSearch.exe"; IconFilename: "{app}\FileSearch.exe"
Name: "{autodesktop}\File Search"; Filename: "{app}\FileSearch.exe"; Tasks: desktopicon

[Tasks]
Name: "desktopicon"; Description: "Create a desktop shortcut"; Flags: unchecked

[Run]
Filename: "{app}\FileSearch.exe"; Description: "Start File Search"; Flags: nowait postinstall skipifsilent
