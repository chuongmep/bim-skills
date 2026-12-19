# accoreconsole in depth

`accoreconsole.exe` is the AutoCAD core without UI, in the AutoCAD program folder. It runs
one drawing and one script per call. `https://raw.githubusercontent.com/chuongmep/bim-skills/v0.10.2/plugins/programming/skills/autocad-api/scripts/acc_batch.py` wraps the loop below; read
this file when you need the switches, a PowerShell-only loop, or to debug a batch.

## Switches

| Switch | Use |
|---|---|
| `/i <dwg>` | Drawing to open |
| `/s <scr>` | Script to run (one command per line; the file must end with a newline) |
| `/l <lang>` | Language pack, for example `en-US`, so English command names and log text are predictable |
| `/product <id>` | Load a vertical, for example `C3D` (Civil 3D). Unverified per release: check `accoreconsole /?` |
| `/isolate <userid> <folder>` | Run with a separate user profile and registry data in `<folder>`, so a batch does not change the user's settings. Unverified per release: check `accoreconsole /?` |
| `/ld <dbx>` | Load an ObjectDBX module first. Forum practice for Civil 3D objects: `/ld "C:\Program Files\Autodesk\AutoCAD 20xx\AecBase.dbx"` (unverified; confirm on your release) |

## Script

```
_.SECURELOAD 0
_.NETLOAD "C:/tools/MyBatch.dll"
MYBATCHCMD
_.QSAVE
```

Prefer putting the DLL in a trusted path (`TRUSTEDPATHS`, or under `%ProgramFiles%`)
over `SECURELOAD 0`; if you set it to 0, set it back at the end of the script.

## PowerShell loop (when Python is not available)

```powershell
$ver = 2027
$acc = "C:\Program Files\Autodesk\AutoCAD $ver\accoreconsole.exe"
New-Item -ItemType Directory -Force out, logs | Out-Null
Get-ChildItem in\*.dwg | ForEach-Object {
    $copy = Copy-Item $_.FullName out\ -PassThru            # never run on the source
    $before = $copy.LastWriteTimeUtc
    # accoreconsole writes UTF-16: strip the NUL characters or the grep below never matches
    $log = (& $acc /i $copy.FullName /s run.scr /l en-US | Out-String) -replace "`0", ""
    $log | Out-File "logs\$($_.BaseName).log" -Encoding utf8
    if ((Get-Item $copy.FullName).LastWriteTimeUtc -le $before) { Write-Warning "$($_.Name): not saved" }
}
Select-String -Path logs\*.log -Pattern "error|Unknown command|failed"   # exit codes are not reliable
```

## Rules

* Only `AcCoreMgd` and `AcDbMgd` load: a DLL that references `AcMgd` (UI, palettes,
  `Application.ShowAlertDialog`) fails to load. Commands must not prompt for input the
  script does not give, or the run hangs until the timeout.
* The process exit code does not tell you whether the commands worked: read the log and
  check the output files.
* Several instances in parallel work only on separate copies of the drawings and, with a
  shared profile, can still collide on settings: use `/isolate` per instance or run one
  at a time.
* Drawings that need a missing Object Enabler open with proxy objects, which stay
  proxies: install the vertical (or its Object Enabler) on the batch machine.
