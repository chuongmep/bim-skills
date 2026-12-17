---
name: pyrevit
description: "pyRevit tools for Revit - extension, tab, panel and pushbutton folder structure with bundle.yaml and icons, smart, URL, invoke and content buttons, the pyrevit module (revit, DB, forms, script), selection, transactions, forms.alert, SelectFromList and WPF windows, output window with print_md, linkify and charts, event hooks and Routes, CPython vs IronPython engines, user config and logging, units, testing on a copy, deploying extensions to a team from git with the pyrevit CLI, the pyRevit Agent Runtime that lets MCP agents such as Claude Code run queries and approved changes in a live Revit model (pyrevit mcp, run_query, run_modify), and when to move to a C# add-in. Use when the user writes, debugs or deploys a pyRevit button or extension, or connects an AI agent to Revit through pyRevit. Not for Dynamo graphs (dynamo), compiled C# add-ins (revit-api) or designing agent tools in general (llm-bim-agents)."
license: MIT
compatibility: "Needs Autodesk Revit with pyRevit installed."
---

# pyRevit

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
        (button icon)      # a PNG named icon, plus icon.dark for the dark theme
      Tools.pulldown/      # also .stack, .splitbutton
  lib/                     # shared modules, importable from every script
```

Order follows the `layout` list in the parent's `bundle.yaml`; a bundle without `layout`
shows all children. From pyRevit 7.2 docs, children missing from a `layout` are hidden
(6.0-7.1 showed them after the listed ones). Reload pyRevit after adding buttons; script
edits apply on the next click.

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

## Several Revit versions

* `ElementId.Value` (64-bit) exists from Revit 2024; `IntegerValue` is removed in 2026.
  Code for 2023 and later: `getattr(eid, "Value", None)` with an `IntegerValue` fallback.
* Revit 2025-2026 run on .NET 8 and 2027 on .NET 10: .NET Framework assemblies in `lib/`
  or `bin/` may not load there, and old `clr.AddReference` names can fail. Ship one build
  per framework or limit the button with `min_revit_version`/`max_revit_version` in
  `bundle.yaml`.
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

## When to move to C#

Events and updaters, dockable panes, heavy UI, large-model performance, CI tests and a
signed installer point to a C# add-in (`revit-api`). Graph-based one-off work: `dynamo`.

## Units

* `AsDouble()` returns internal units (feet, square feet, radians). Convert with
  `DB.UnitUtils.ConvertFromInternalUnits(v, DB.UnitTypeId.Millimeters)`; details in the
  `references/units.md` in the `revit-api` skill.
* General unit rules (SI output, unit scales): `ifc`.

## Pitfalls

* `ElementId.IntegerValue` is removed in Revit 2026: read `Value` with an `IntegerValue`
  fallback for older years (Several Revit versions).
* From pyRevit 7.2 docs, children missing from a `layout` list are hidden: add new buttons
  to the parent's `bundle.yaml`.
* `pyrevit extensions update` overwrites local edits to tracked files: never edit a
  deployed extension in place.
* Under CPython, unported pyRevit forms raise `PyRevitCPythonNotSupported`: test in the
  engine you ship.
* The Agent Runtime has no sandbox: scripts reach the file system and network as the user,
  so keep policy `ask` and run `dry_run=true` first.

## Resources

Libraries, SDKs, samples and tools: [references/resources.md](references/resources.md).
