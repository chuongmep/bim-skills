# Package record: <product> <version> <update>

Copy one file per package and keep it next to the package source. Fill every line; "n/a"
is an answer, an empty line is not.

| Field | Value |
|---|---|
| Product and edition | e.g. Revit 2026 |
| Exact build / update level | e.g. 2026.5 (build number from Help > About) |
| Language packs | |
| Licence type and server settings | named user / network `port@server` / other |
| Included updates, add-ins and content | |
| Prerequisites and dependencies | e.g. .NET 10 desktop runtime, VC++ redistributable |
| Package format and wrapper | Intune Win32 / SCCM application / PSADT version |
| Package size | (Intune Win32 limit: 30 GB per app) |
| Silent install command | |
| Silent uninstall command | |
| Detection rule | file path + version, or product code (never a folder alone) |
| Reboot behaviour | none / soft / hard; how users are warned |
| Supersedes | previous package and whether it uninstalls first |
| Rollback | how, and whether the vendor supports removing this update |
| Tested on | clean VM image name, date, tester |
| Ring 0 sign-off | name, date |
| Pilot sign-off per discipline | names, dates |
| Known issues | |
