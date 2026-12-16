---
name: pyrevit
description: pyRevit tools for Revit - extension, tab, panel and pushbutton folder structure with bundle.yaml and icons, the pyrevit module (revit, DB, forms, script), selection, transactions, forms.alert and SelectFromList, output window with print_md and linkify, CPython vs IronPython engines, user config and logging, units, testing on a copy, deploying extensions to a team from git with the pyrevit CLI, and when to move to a C# add-in. Use when the user writes, debugs or deploys a pyRevit button or extension. Not for Dynamo graphs (dynamo) or compiled C# add-ins (revit-api).
---

# pyRevit

Open-source Revit add-in that turns folders of Python scripts into ribbon buttons. Check
your pyRevit version and its docs for anything marked "check".

## Folder structure

```
MyExt.extension/
  MyTab.tab/
    MyPanel.panel/
      Renumber.pushbutton/
        script.py
        bundle.yaml        # title, tooltip, author, engine options
        icon.png           # PNG; icon.dark.png for dark theme (check)
      Tools.pulldown/      # also .stack, .splitbutton
  lib/                     # shared modules, importable from every script
```

Order follows `bundle.yaml` `layout` or the alphabet (check). Reload pyRevit after adding
buttons; script edits apply on the next click.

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

## Engines

* Default IronPython 2.7; CPython 3 per script with a `#! python3` first line or in
  `bundle.yaml` (check current options). Use CPython for `numpy`/`pandas`; .NET interop
  and some pyRevit features differ there, so test in the engine you ship.

## Settings and logging

* Per-user settings: `cfg = script.get_config()`, `cfg.key = value`, `script.save_config()`.
  Shift+click runs the button's `config.py` if present.
* `logger.debug/info/warning/error`; debug messages show only in debug mode.

## Deploy to a team

1. Keep the extension in a git repo; install the same pyRevit version on each machine.
2. Register the extension, for example
   `pyrevit extend ui MyExt https://git.example.com/bim/myext.git --branch=main`
   (check the CLI syntax with `pyrevit extend --help` for your version).
3. Updates: the pyRevit Update button or `pyrevit extensions update` (check) pulls git.
4. Alternative: a shared network folder added under Settings > Custom Extension Directories.

## Safe practice

* Test on a detached copy; one transaction per user action so Undo reverts it. Confirm
  bulk edits (count and sample first); no hard-coded ids, level names or paths.

## When to move to C#

Events and updaters, dockable panes, heavy UI, large-model performance, CI tests and a
signed installer point to a C# add-in (`revit-api`). Graph-based one-off work: `dynamo`.

## Units

* `AsDouble()` returns internal units (feet, square feet, radians). Convert with
  `DB.UnitUtils.ConvertFromInternalUnits(v, DB.UnitTypeId.Millimeters)`; details in the
  `references/units.md` in the `revit-api` skill.
* General unit checks: `cad-interop`.

## Resources

Libraries, SDKs, samples and tools: [references/resources.md](references/resources.md).
