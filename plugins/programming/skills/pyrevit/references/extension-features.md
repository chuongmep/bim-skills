# pyRevit extension features beyond a pushbutton

Checked against the pyRevit source (`pyrevitlib/pyrevit/extensions/__init__.py`,
`script.py`) and docs on the develop branch, latest release 7.1 (December 2026). Names and
options change between versions: confirm in [docs.pyrevitlabs.io](https://docs.pyrevitlabs.io/)
for yours.

## Bundle types

| Folder suffix | What it makes | Key files or `bundle.yaml` keys |
|---|---|---|
| `.pushbutton` | Button that runs `script.py` | `title`, `tooltip`, `author`, `context` |
| `.pulldown`, `.splitbutton`, `.splitpushbutton` | Menu of buttons | child `.pushbutton` folders, `layout` |
| `.stack` | Two or three small buttons stacked | child buttons |
| `.smartbutton` | Button that sets itself up at load time | `__selfinit__` in `script.py` |
| `.urlbutton` | Opens a web page | `hyperlink:` |
| `.invokebutton` | Runs an `IExternalCommand` from a DLL without loading it into Revit (the DLL can be rebuilt while Revit runs) | `assembly:`, `command_class:` (optional when the DLL has one command) |
| `.linkbutton` | Runs a command from another add-in that is already loaded | `assembly:`, `command_class:`, optional `availability_class:` |
| `.content` | Loads or places a family | `content.rfa` (or `content_2026.rfa` per Revit year); `other.rfa` for the alternate click |

Smart button:

```python
def __selfinit__(script_cmp, ui_button_cmp, __rvt__):
    # Runs while pyRevit loads; return False to disable the button.
    return True
```

With `script.toggle_icon(state)`, a smart button switches between `on.png` and
`off.png` in its folder.

## Script-level options

* `context: selection` in `bundle.yaml`, or `__context__ = "selection"` in the script,
  enables the button only while something is selected. Other values: `zero-doc`,
  `doc-project`, `doc-family`, `doc-workshared`, `doc-cloud`, or a category. Use
  `OST_Doors` rather than `Doors`: built-in category names work in every Revit language.
  `context: {exact: [OST_Walls]}` requires a selection of walls only.
* `__shiftclick__` is `True` when the user Shift+clicks; `config.py` runs instead when
  it exists.
* Files next to the script: `script.get_bundle_file("template.xlsx")`.
* Per-user data files: `script.get_data_file("cache", "json")`, or
  `script.store_data(slot_name, data)` and `script.load_data(slot_name)` (per project by
  default, `this_project=False` for all projects).
* `min_revit_version` / `max_revit_version` in `bundle.yaml` hide a button on Revit years
  it does not support.

## Selection and queries

```python
from pyrevit import revit, DB

el = revit.pick_element("Pick a wall")              # None if the user cancels
pt = revit.pick_point("Pick a point")
revit.get_selection().set_to([el.Id])               # replace the selection
doors = (DB.FilteredElementCollector(revit.doc)
         .OfCategory(DB.BuiltInCategory.OST_Doors)
         .WhereElementIsNotElementType().ToElements())
```

`revit.query` holds helpers for common lookups, such as getting elements by category or
type; their names change between versions, so look them up in the pyRevit API reference
(or with `lookup_pyrevit_api` in the Agent Runtime). A plain `FilteredElementCollector`
always works.

## Custom WPF window

```python
from pyrevit import forms

class RenameWindow(forms.WPFWindow):
    def __init__(self):
        forms.WPFWindow.__init__(self, "RenameWindow.xaml")   # file next to script.py

    def ok_click(self, sender, args):          # Click="ok_click" in the XAML
        self.result = self.prefix_tb.Text      # x:Name="prefix_tb"
        self.Close()

win = RenameWindow()
win.ShowDialog()
```

Keep transactions out of event handlers in modal dialogs. Close the window first, then
change the model. Modeless windows need an `ExternalEvent` to edit the model.

## Output window extras

| Need | Call |
|---|---|
| Title and cleanup | `output.set_title("Audit")`, `output.close_others()` |
| Image | `output.print_image(path)` |
| Progress | `output.update_progress(i, total)` |
| Bar or pie chart | `chart = output.make_bar_chart()`, then `chart.data.labels = [...]`, `ds = chart.data.new_dataset("Count")`, `ds.data = [...]`, `chart.draw()` |
| Link to several elements | `output.linkify([id1, id2], title="Select all")` |

## Hooks and startup

* Put event hooks in a `hooks/` folder in the extension root. Name each file after the
  event, for example `doc-opened.py`, `doc-saving.py`,
  `command-before-exec[ID_INPLACE_COMPONENT].py` (full list: the pyRevit "hooks" docs page).
  One hook file per event per extension.
* In a hook, `from pyrevit import EXEC_PARAMS` and read `EXEC_PARAMS.event_args`. Some
  events can be cancelled through the event args.
* `startup.py` in the extension root runs once when pyRevit loads.
* Hooks run on every event. Keep them fast, never show a dialog in a frequent event, and
  catch every exception so a hook cannot block users.

## Routes (HTTP API)

```python
from pyrevit import routes, DB

api = routes.API("bim-tools")

def id_value(element_id):
    """64-bit id on Revit 2024+ (`Value`); `IntegerValue` only exists up to Revit 2025."""
    value = getattr(element_id, "Value", None)
    return value if value is not None else element_id.IntegerValue

@api.route("/doors/", methods=["GET"])
def list_doors(doc, request):
    ids = [id_value(d.Id) for d in DB.FilteredElementCollector(doc)
           .OfCategory(DB.BuiltInCategory.OST_Doors).WhereElementIsNotElementType()]
    return routes.make_response(data={"count": len(ids), "ids": ids})
```

* Turn the Routes server on in pyRevit Settings; the default port is `48884`, and each
  further Revit instance takes the next port (`48885`, ...). The route above is then served
  at `http://<machine>:48884/bim-tools/doors/`.
* The Routes server has **no authentication** and can bind every network interface. The
  pyRevit Agent Runtime docs call this out. Use it on trusted networks only, and never for
  model changes from outside. For AI agents, use the Agent Runtime
  ([agent-runtime.md](agent-runtime.md)).

## CLI for admins and batch work

| Task | Command (`pyrevit --help` lists the options of your version) |
|---|---|
| Installed clones | `pyrevit clones` |
| Attach a clone to Revit | `pyrevit attach <clone> default --installed` |
| Environment report | `pyrevit env` |
| Clear caches after odd load errors | `pyrevit caches clear --all` |
| Run a script on model files without the UI | `pyrevit run script.py model.rvt --revit=2025` |
| Register / update an extension | `pyrevit extend ui <name> <git-url> --dest=<folder>`, `pyrevit extensions update <name>` or `--all` |

`pyrevit run` opens each model in a Revit instance it starts. Script it with the same
safety rules as a button: work on copies and log every file it changes.
