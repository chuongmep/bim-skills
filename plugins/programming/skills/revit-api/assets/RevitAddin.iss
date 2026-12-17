; Inno Setup script for a multi-version Revit add-in (per-user install, no admin rights).
; Build: ISCC.exe RevitAddin.iss
; Expects build output in ..\build\R<version>\ (for example ..\build\R2026\MyAddin.dll)
; and one manifest MyAddin.addin per version in the same folder.

#define AppName "My Revit Add-in"
#define AppVersion "1.0.0"
#define Publisher "My Company"
#define AddinName "MyAddin"

[Setup]
; Keep AppId stable forever: it identifies the product for upgrades and uninstall.
AppId={{00000000-0000-0000-0000-000000000000}
AppName={#AppName}
AppVersion={#AppVersion}
AppPublisher={#Publisher}
PrivilegesRequired=lowest
DefaultDirName={userappdata}\Autodesk\Revit\Addins
DisableDirPage=yes
DisableProgramGroupPage=yes
OutputBaseFilename={#AddinName}-{#AppVersion}-setup
Compression=lzma2
SolidCompression=yes
WizardStyle=modern
; SignTool=mysigntool sign /fd sha256 /tr http://timestamp.digicert.com /td sha256 $f

[Files]
; One block per supported Revit version (add a block, an [UninstallDelete] line and the year
; in AnyRevitInstalled for each new release). Check: installs only if that Revit is present.
Source: "..\build\R2025\{#AddinName}.addin"; DestDir: "{userappdata}\Autodesk\Revit\Addins\2025"; Flags: ignoreversion; Check: RevitInstalled('2025')
Source: "..\build\R2025\*"; Excludes: "*.addin,*.pdb"; DestDir: "{userappdata}\Autodesk\Revit\Addins\2025\{#AddinName}"; Flags: ignoreversion recursesubdirs; Check: RevitInstalled('2025')
Source: "..\build\R2026\{#AddinName}.addin"; DestDir: "{userappdata}\Autodesk\Revit\Addins\2026"; Flags: ignoreversion; Check: RevitInstalled('2026')
Source: "..\build\R2026\*"; Excludes: "*.addin,*.pdb"; DestDir: "{userappdata}\Autodesk\Revit\Addins\2026\{#AddinName}"; Flags: ignoreversion recursesubdirs; Check: RevitInstalled('2026')
Source: "..\build\R2027\{#AddinName}.addin"; DestDir: "{userappdata}\Autodesk\Revit\Addins\2027"; Flags: ignoreversion; Check: RevitInstalled('2027')
Source: "..\build\R2027\*"; Excludes: "*.addin,*.pdb"; DestDir: "{userappdata}\Autodesk\Revit\Addins\2027\{#AddinName}"; Flags: ignoreversion recursesubdirs; Check: RevitInstalled('2027')

[UninstallDelete]
Type: filesandordirs; Name: "{userappdata}\Autodesk\Revit\Addins\2025\{#AddinName}"
Type: filesandordirs; Name: "{userappdata}\Autodesk\Revit\Addins\2026\{#AddinName}"
Type: filesandordirs; Name: "{userappdata}\Autodesk\Revit\Addins\2027\{#AddinName}"

[Code]
{ Pascal Script: runs inside the installer. }

function RevitInstalled(Version: String): Boolean;
begin
  { Default install folder; adjust if your users install Revit elsewhere. }
  Result := FileExists(ExpandConstant('{commonpf64}\Autodesk\Revit ' + Version + '\Revit.exe'));
end;

function AnyRevitInstalled(): Boolean;
begin
  Result := RevitInstalled('2025') or RevitInstalled('2026') or RevitInstalled('2027');
end;

function RevitRunning(): Boolean;
var
  Locator, Service, Processes: Variant;
begin
  { WMI query for running Revit.exe processes. }
  Result := False;
  try
    Locator := CreateOleObject('WbemScripting.SWbemLocator');
    Service := Locator.ConnectServer('.', 'root\CIMV2');
    Processes := Service.ExecQuery('SELECT ProcessId FROM Win32_Process WHERE Name = ''Revit.exe''');
    Result := Processes.Count > 0;
  except
    Result := False; { WMI unavailable: carry on; files in use fail with a retry prompt }
  end;
end;

function InitializeSetup(): Boolean;
begin
  Result := True;
  if not AnyRevitInstalled() then
  begin
    MsgBox('No supported Revit version (2025, 2026, 2027) was found.', mbError, MB_OK);
    Result := False;
    exit;
  end;
  { Revit locks loaded add-in files: ask until every session is closed, or cancel. }
  while RevitRunning() do
  begin
    if MsgBox('Revit is running. Close every Revit session, then click OK to continue.',
              mbError, MB_OKCANCEL) = IDCANCEL then
    begin
      Result := False;
      exit;
    end;
  end;
end;
