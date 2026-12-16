#define ProjectDir ExtractFileDir(SourcePath) + "\.."

[Setup]
AppId={{0aa05009-9de4-4efd-ac05-e1ada2784b68}}
AppName=Trombinoscope
AppVersion={#AppVersion}
DefaultDirName={autopf}\Trombinoscope
DefaultGroupName=Trombinoscope
PrivilegesRequired=lowest
OutputDir={#ProjectDir}\dist\installer
OutputBaseFilename=trombinoscope_setup_{#AppVersion}
Compression=lzma2
SolidCompression=yes
WizardStyle=modern
UninstallDisplayIcon={app}\trombinoscope.exe

[Languages]
Name: "french"; MessagesFile: "compiler:Languages\French.isl"

[Tasks]
Name: "desktopicon"; Description: "Créer un raccourci sur le Bureau"; GroupDescription: "Options supplémentaires :"; Flags: unchecked

[Files]
Source: "{#ProjectDir}\dist\main.dist\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{autoprograms}\Trombinoscope"; Filename: "{app}\trombinoscope.exe"; IconFilename: "{app}\trombinoscope.exe"
Name: "{autodesktop}\Trombinoscope"; Filename: "{app}\trombinoscope.exe"; IconFilename: "{app}\trombinoscope.exe"; Tasks: desktopicon

[Run]
Filename: "{app}\trombinoscope.exe"; Description: "Lancer Trombinoscope"; Flags: postinstall nowait skipifsilent
