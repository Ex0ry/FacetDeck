[Setup]
AppId=FacetDeck
AppName=FacetDeck
AppVersion={#Version}
AppPublisher=FacetDeck
AppPublisherURL=https://github.com/Ex0ry/FacetDeck
AppSupportURL=https://github.com/Ex0ry/FacetDeck/issues
AppUpdatesURL=https://github.com/Ex0ry/FacetDeck/releases/latest
DefaultDirName={localappdata}\Programs\FacetDeck
PrivilegesRequired=lowest
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
MinVersion=10.0
DisableDirPage=no
DisableWelcomePage=no
DisableProgramGroupPage=yes
WizardStyle=modern
SetupIconFile={#Payload}\facetdeck\assets\FacetDeck.ico
UninstallDisplayIcon={app}\viewer\FacetDeck.exe
OutputBaseFilename=FacetDeck-Setup-x64
ChangesAssociations=yes
RestartApplications=no
VersionInfoVersion={#Version}.0

[Languages]
Name: "english"; MessagesFile: "compiler:Default.isl"
Name: "german"; MessagesFile: "compiler:Languages\German.isl"

[CustomMessages]
english.Online=Setup needs internet access to download the local 3D libraries. Close FacetDeck before continuing.
german.Online=Setup benötigt eine Internetverbindung zum Laden der 3D-Bibliotheken. Bitte schließen Sie FacetDeck vor der Installation.
english.Preparing=Downloading and checking the 3D libraries. This can take several minutes…
german.Preparing=Die 3D-Bibliotheken werden geladen und geprüft. Dies kann einige Minuten dauern…
english.Failed=Setup failed. Check your connection and free space. Details in %1
german.Failed=Installation fehlgeschlagen. Prüfen Sie Internetverbindung und Speicherplatz. Details stehen in %1
english.Defaults=Choose file types in Windows Settings
german.Defaults=Dateitypen in den Windows-Einstellungen auswählen
english.Occupied=Choose a separate folder for FacetDeck. This folder contains another installation or source files.
german.Occupied=Bitte wählen Sie einen eigenen Ordner für FacetDeck. Dieses Verzeichnis enthält eine andere Installation oder Quellcode.

[Tasks]
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"; Flags: unchecked

[Files]
Source: "{#Payload}\windows\setup.ps1"; Flags: dontcopy
Source: "{#Payload}\pyproject.toml"; Flags: dontcopy
Source: "{#Payload}\uv.lock"; Flags: dontcopy
Source: "{#Payload}\*"; DestDir: "{app}\viewer"; Flags: ignoreversion recursesubdirs createallsubdirs
Source: "{#Payload}\windows\setup.ps1"; DestDir: "{app}\viewer\windows"; DestName: "bootstrap.ps1"; Flags: ignoreversion

[Icons]
Name: "{userprograms}\FacetDeck"; Filename: "{app}\viewer\FacetDeck.exe"; WorkingDir: "{app}\viewer"
Name: "{userdesktop}\FacetDeck"; Filename: "{app}\viewer\FacetDeck.exe"; WorkingDir: "{app}\viewer"; Tasks: desktopicon

[Run]
Filename: "{app}\viewer\FacetDeck.exe"; Description: "{cm:LaunchProgram,FacetDeck}"; Flags: nowait postinstall skipifsilent
Filename: "ms-settings:defaultapps?registeredAppUser=FacetDeck"; Description: "{cm:Defaults}"; Flags: shellexec postinstall unchecked skipifsilent nowait

[UninstallRun]
Filename: "{sys}\WindowsPowerShell\v1.0\powershell.exe"; Parameters: "-NoProfile -NonInteractive -File ""{app}\viewer\windows\install.ps1"" -Wizard -Uninstall"; Flags: runhidden waituntilterminated; RunOnceId: "UnregisterFacetDeck"

[UninstallDelete]
Type: filesandordirs; Name: "{app}\viewer\.runtime"
Type: filesandordirs; Name: "{app}\viewer\.venv"
Type: filesandordirs; Name: "{app}\viewer\facetdeck\__pycache__"
Type: files; Name: "{app}\viewer\FacetDeck.exe"
Type: files; Name: "{app}\viewer\FacetDeck-*.ico"

[Code]
procedure InitializeWizard;
begin
  WizardForm.WelcomeLabel2.Caption := CustomMessage('Online');
end;

function PrepareToInstall(var NeedsRestart: Boolean): String;
var
  Root, Params: String;
  ResultCode: Integer;
begin
  Root := ExpandConstant('{app}');
  if DirExists(Root + '\.git') or FileExists(Root + '\FacetDeck.exe') or
    (DirExists(Root + '\viewer\windows') and not FileExists(Root + '\viewer\windows\bootstrap.ps1')) then
  begin
    Result := CustomMessage('Occupied');
    exit;
  end;
  WizardForm.PreparingLabel.Caption := CustomMessage('Preparing');
  if not FileExists(ExpandConstant('{tmp}\setup.ps1')) then
  begin
    ExtractTemporaryFile('setup.ps1');
    ExtractTemporaryFile('pyproject.toml');
    ExtractTemporaryFile('uv.lock');
  end;
  Params := '-NoProfile -NonInteractive -File "' + ExpandConstant('{tmp}\setup.ps1') + '" -Destination "' + Root + '\viewer"';
  if not Exec(ExpandConstant('{sys}\WindowsPowerShell\v1.0\powershell.exe'), Params,
    ExpandConstant('{tmp}'), SW_HIDE, ewWaitUntilTerminated, ResultCode) or (ResultCode <> 0) then
    Result := FmtMessage(CustomMessage('Failed'), [ExpandConstant('{localappdata}\FacetDeck-setup.log')]);
end;

procedure CurStepChanged(CurStep: TSetupStep);
var
  ResultCode: Integer;
  Root, Params, LogFile: String;
begin
  if CurStep <> ssPostInstall then exit;
  Root := ExpandConstant('{app}\viewer');
  LogFile := ExpandConstant('{localappdata}\FacetDeck-setup.log');
  WizardForm.StatusLabel.Caption := CustomMessage('Preparing');
  WizardForm.FilenameLabel.Caption := '';
  Params := '-NoProfile -NonInteractive -File "' + Root + '\windows\install.ps1" -Wizard';
  if not Exec(ExpandConstant('{sys}\WindowsPowerShell\v1.0\powershell.exe'), Params,
    Root, SW_HIDE, ewWaitUntilTerminated, ResultCode) or (ResultCode <> 0) then
  begin
    SuppressibleMsgBox(FmtMessage(CustomMessage('Failed'), [LogFile]), mbError, MB_OK, IDOK);
    Abort;
  end;
end;
