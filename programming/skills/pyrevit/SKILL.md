---
name: pyrevit
description: "Builds, debugs and deploys pyRevit buttons and extensions for Revit (bundle folders and bundle.yaml, the pyrevit module, forms and output, engines, settings, team deployment from git with the pyrevit CLI), lints an extension before release, and connects AI agents such as Claude Code to a live Revit model through the pyRevit Agent Runtime (MCP). Use when the user writes, debugs or deploys a pyRevit button, script.py or .extension, asks which Python engine to use in pyRevit, or wants an agent to query or change Revit through pyRevit. Not for Dynamo graphs (dynamo), compiled C# add-ins (revit-api) or designing agent tools in general (llm-bim-agents)."
license: MIT
compatibility: "Needs Autodesk Revit with pyRevit installed; pyrevit_ext_lint.py needs uv and Python 3.10+ only."
---

# pyRevit

> **Directory build.** The scripts and code templates of this skill are not bundled here; the commands below run them from chuongmep/bim-skills at `v0.10.2`. Installing from GitHub (`/plugin marketplace add chuongmep/bim-skills`) keeps them in the plugin.

Open-source Revit add-in that turns folders of Python scripts into ribbon buttons. Names
below were checked against the pyRevit source and docs (release v7.1.0, tag
`v7.1.0.26319+1907` of 15 November 2026, and the develop branch; Last verified: 2026-12); options change between versions, so check `pyrevit --help` and
docs.pyrevitlabs.io for yours.

## Folder structure

```
MyExt.extension/
  MyTab.tab/
    MyPanel.panel/
      Renumber.pushbutton/
        script.py
        bundle.yaml        # title, tooltip, author, engine options
        icon.png           # PNG; icon.dark.png for the dark theme
      Tools.pulldown/      # also .stack, .splitbutton
  lib/                     # shared modules, importable from every script
```

Order follows the `layout` list in the parent's `bundle.yaml`; a bundle without `layout`
shows all children. In 6.0-7.1 children missing from a `layout` show after the listed
ones; the develop-branch docs (unreleased as of 2026-12-17, latest release 7.1) hide
them, so list every child now. Reload pyRevit after adding buttons; script edits apply
on the next click.

Before pushing an extension, run
[https://raw.githubusercontent.com/chuongmep/bim-skills/v0.10.2/plugins/programming/skills/pyrevit/scripts/pyrevit_ext_lint.py](https://raw.githubusercontent.com/chuongmep/bim-skills/v0.10.2/plugins/programming/skills/pyrevit/scripts/pyrevit_ext_lint.py):
`uv run https://raw.githubusercontent.com/chuongmep/bim-skills/v0.10.2/plugins/programming/skills/pyrevit/scripts/pyrevit_ext_lint.py MyExt.extension` (missing scripts and icons, invalid
`bundle.yaml`, children outside `layout`, `IntegerValue` without a fallback in any `.py`,
`lib/` included, engine conflicts; exit 1 on findings, `--format issues` for issues@1).

## Script skeleton

```python
from pyrevit import revit, DB, forms, script

doc = revit.doc
output, logger = script.get_output(), script.get_logger()
walls = [e for e in revit.get_selection().elements if isinstance(e, DB.Wall)]
if not walls:
    forms.alert("Select at least one wall.", exitscript=True)
value = forms.ask_for_string(default="A", prompt="Comment to write")
if value is None:
    script.exit()
failed = []
with revit.Transaction("Set wall comments"):
    for w in walls:
        p = w.get_Parameter(DB.BuiltInParameter.ALL_MODEL_INSTANCE_COMMENTS)
        if p is None or p.IsReadOnly or not p.Set(value):
            failed.append(w)

output.print_md("## Updated {} of {} walls".format(len(walls) - len(failed), len(walls)))
for w in failed:
    print("Failed: {}".format(output.linkify(w.Id)))   # clickable, selects the element
```

| Need | Call |
|---|---|
| Pick from a list | `forms.SelectFromList.show(items, multiselect=True, title=...)` |
| Pick sheets or views | `forms.select_sheets()`, `forms.select_views()` |
| Yes/No | `forms.alert(msg, yes=True, no=True)` |
| Table in output | `output.print_table(rows, columns=[...])` |

API rules (parameters, StorageType, transactions, collectors): `revit-api`.

## More extension features

Smart, URL, invoke and content buttons, `context` and Shift+click, selection helpers,
WPF windows, output charts, event hooks, `startup.py`, the Routes HTTP API and the admin
CLI (`pyrevit run`, `clones`, `caches`):
[references/extension-features.md](references/extension-features.md).

## Engines

* IronPython 2.7.12 is the default; IronPython 3.4.2 is an alternative engine
  (`pyrevit attach <clone> 342 ...`). CPython 3.12 per script with a `#! python3` first
  line; an `engine: type` key in `bundle.yaml` takes precedence.
* Use CPython for `numpy`/`pandas`; .NET interop and some pyRevit forms differ there
  (unported forms raise `PyRevitCPythonNotSupported`), so test in the engine you ship.
* IronPython 2.7 is Python 2: no f-strings, `str` is bytes-like, most PyPI packages do not
  import, and tight loops run several times slower than CPython. Move loops over 10k+
  elements into a collector filter, or into a C# helper.

## Several Revit versions

* `ElementId.Value` (64-bit) exists from Revit 2024; `IntegerValue` is removed in 2026.
  Code for 2023 and later: `getattr(eid, "Value", None)` with an `IntegerValue` fallback.
* Revit 2025-2026 run on .NET 8, 2027 and the 2025.5/2026.5 updates on .NET 10: .NET
  Framework 4.8 assemblies in `lib/` or `bin/` do not load there, a .NET 8 build usually
  does, and old `clr.AddReference` names can fail. Re-test every DLL after each update;
  ship one build per framework or limit the button with
  `min_revit_version`/`max_revit_version` in `bundle.yaml`.
* Revit 2027 is supported from pyRevit 6.0 (February 2026), but use 6.4 or later: it fixes the
  all-users add-in path for 2027. 7.1 was qualified on Revit 2023-2027 (GitHub release
  notes; last verified: 2026-12-19).
* Test each button on every Revit year you support, for example
  `pyrevit run script.py model.rvt --revit=2024` and again with `--revit=2026`.
* pyRevit ships a static Revit API compatibility checker in its repository
  (`dev/checks/check_revit_api_compat.py --revit-years 2023-2027 My.extension`) that
  finds removed APIs not guarded by a version check.

## Settings and logging

* Per-user settings: `cfg = script.get_config()`, `cfg.key = value`, `script.save_config()`.
  Shift+click runs the button's `config.py` if present.
* `logger.debug/info/warning/error`; debug messages show only in debug mode.

## Deploy to a team

1. Keep the extension in a git repo; install the same pyRevit version on each machine.
2. Register the extension, for example
   `pyrevit extend ui MyExt https://git.example.com/bim/myext.git --dest="C:\pyRevit\Extensions"`
   (`--branch=` to pin a branch; `pyrevit extend --help` lists the options).
3. Updates: the pyRevit Update button, or `pyrevit extensions update MyExt` (`--all` for
   every extension). It overwrites local edits to tracked files: never edit a deployed
   extension in place.
4. Alternative: a shared network folder added under Settings > Custom Extension Directories.

## Safe practice

* Test on a detached copy; one transaction per user action so Undo reverts it. Confirm
  bulk edits (count and sample first); no hard-coded ids, level names or paths.

## Agent Runtime (MCP)

Experimental, off by default, Windows only. It lets an MCP client such as Claude Code
send Python to a live Revit session:

```
pyrevit configs agent enable          # reload pyRevit afterwards
pyrevit mcp install claude --project  # or without --project for user scope
pyrevit agent status
```

* Keep policy `ask`, so every change waits for Keep/Discard in Revit.
* Agents read with `run_query` and change with `run_modify`; run `dry_run=true` first.
  Scripts open their own transaction and return data in `result`.
* There is no sandbox: scripts can reach the file system and network as the user.
* Tools, the script contract, guard errors, the CLI and security notes:
  [references/agent-runtime.md](references/agent-runtime.md). For agent design in
  general, see `llm-bim-agents`.

## Limits and when to move to C#

* `IUpdater`s and event handlers do not survive pyRevit reloads reliably, dockable panes
  and heavy UI are awkward, and large-model performance is limited by the engine: these
  point to a C# add-in (`revit-api`), as do CI tests and a signed installer.
* An extension has no signed installer of its own: trust comes from the git repo and the
  machines' pyRevit set-up.
* The Routes server has no authentication: never expose it beyond localhost or a trusted
  network ([references/extension-features.md](references/extension-features.md)).
* The Agent Runtime has no sandbox (see above). Graph-based one-off work: `dynamo`.

## Units

* `AsDouble()` returns internal units (feet, square feet, radians). Convert with
  `DB.UnitUtils.ConvertFromInternalUnits(v, DB.UnitTypeId.Millimeters)`; details in the
  `references/units.md` in the `revit-api` skill.
* General unit rules (SI output, unit scales): `ifc`.

## Pitfalls

* A button that works on your machine but not the team's: usually an engine or a DLL
  that only your machine has (CPython packages, `lib/` builds). Test from a fresh clone.
* Different pyRevit versions on team machines load the same extension differently
  (layout rules, engines): pin one version for the team.

## Resources

Libraries, SDKs, samples and tools: [references/resources.md](references/resources.md).
