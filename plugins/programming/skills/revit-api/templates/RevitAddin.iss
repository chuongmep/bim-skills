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
; One block per supported Revit version. Check: installs only if that Revit is present.
Source: "..\build\R2025\{#AddinName}.addin"; DestDir: "{userappdata}\Autodesk\Revit\Addins\2025"; Flags: ignoreversion; Check: RevitInstalled('2025')
Source: "..\build\R2025\*"; Excludes: "*.addin,*.pdb"; DestDir: "{userappdata}\Autodesk\Revit\Addins\2025\{#AddinName}"; Flags: ignoreversion recursesubdirs; Check: RevitInstalled('2025')
Source: "..\build\R2026\{#AddinName}.addin"; DestDir: "{userappdata}\Autodesk\Revit\Addins\2026"; Flags: ignoreversion; Check: RevitInstalled('2026')
Source: "..\build\R2026\*"; Excludes: "*.addin,*.pdb"; DestDir: "{userappdata}\Autodesk\Revit\Addins\2026\{#AddinName}"; Flags: ignoreversion recursesubdirs; Check: RevitInstalled('2026')

[UninstallDelete]
Type: filesandordirs; Name: "{userappdata}\Autodesk\Revit\Addins\2025\{#AddinName}"
Type: filesandordirs; Name: "{userappdata}\Autodesk\Revit\Addins\2026\{#AddinName}"

[Code]
{ Pascal Script: runs inside the installer. }

function RevitInstalled(Version: String): Boolean;
begin
  { Default install folder; adjust if your users install Revit elsewhere. }
  Result := FileExists(ExpandConstant('{commonpf64}\Autodesk\Revit ' + Version + '\Revit.exe'));
end;

function AnyRevitInstalled(): Boolean;
begin
  Result := RevitInstalled('2025') or RevitInstalled('2026');
end;

function InitializeSetup(): Boolean;
begin
  Result := True;
  if not AnyRevitInstalled() then
  begin
    MsgBox('No supported Revit version (2025, 2026) was found.', mbError, MB_OK);
    Result := False;
    exit;
  end;
  if MsgBox('Close all Revit sessions before continuing. Revit locks loaded add-in files.',
            mbConfirmation, MB_OKCANCEL) = IDCANCEL then
    Result := False;
end;
