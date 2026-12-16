# pyRevit extension features beyond a pushbutton

Names and options change between pyRevit versions. Anything marked "check" should be
confirmed in [docs.pyrevitlabs.io](https://docs.pyrevitlabs.io/) for your version.

## Bundle types

| Folder suffix | What it makes | Key files or `bundle.yaml` keys |
|---|---|---|
| `.pushbutton` | Button that runs `script.py` | `title`, `tooltip`, `author`, `context` |
| `.pulldown`, `.splitbutton`, `.splitpushbutton` | Menu of buttons | child `.pushbutton` folders, `layout` |
| `.stack` | Two or three small buttons stacked | child buttons |
| `.smartbutton` | Button that sets itself up at load time | `__selfinit__` in `script.py` |
| `.urlbutton` | Opens a web page | `hyperlink:` |
| `.invokebutton` | Runs an `IExternalCommand` from a DLL | `assembly:`, `command_class:` (check) |
| `.linkbutton` | Runs a command from another loaded add-in | `assembly:`, `command_class:` (check) |
| `.content` | Loads or places a family | `.rfa` file in the folder (check) |

Smart button:

```python
def __selfinit__(script_cmp, ui_button_cmp, __rvt__):
    # Runs while pyRevit loads; return False to disable the button.
    return True
```

With `script.toggle_icon(state)`, a smart button can show on and off icons
(`on.png`, `off.png`; check the file names).

## Script-level options

* `context: selection` in `bundle.yaml`, or `__context__ = "selection"` in the script,
  enables the button only while something is selected. Categories also work, for
  example `doors` (check the accepted values).
* `__shiftclick__` is `True` when the user Shift+clicks; `config.py` runs instead when
  it exists.
* Files next to the script: `script.get_bundle_file("template.xlsx")`.
* Per-user data files: `script.get_data_file("cache", "json")`, or
  `script.store_data(...)` and `script.load_data(...)` (check).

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
type. List them with `lookup_pyrevit_api` or the pyRevit API reference (check names).
A plain `FilteredElementCollector` always works.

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
  `command-before-exec[ID_INPLACE_COMPONENT].py` (check the event list for your version).
* In a hook, `from pyrevit import EXEC_PARAMS` and read `EXEC_PARAMS.event_args`. Some
  events can be cancelled through the event args.
* `startup.py` in the extension root runs once when pyRevit loads.
* Hooks run on every event. Keep them fast, never show a dialog in a frequent event, and
  catch every exception so a hook cannot block users.

## Routes (HTTP API)

```python
from pyrevit import routes, DB

api = routes.API("bim-tools")

@api.route("/doors/", methods=["GET"])
def list_doors(doc, request):
    ids = [d.Id.IntegerValue for d in DB.FilteredElementCollector(doc)
           .OfCategory(DB.BuiltInCategory.OST_Doors).WhereElementIsNotElementType()]
    return routes.make_response(data={"count": len(ids), "ids": ids})
```

* Turn the Routes server on in pyRevit Settings; the default port is `48884` (check).
  The route above is then served at `http://<machine>:48884/bim-tools/doors/`.
* The Routes server has **no authentication** and can bind every network interface. The
  pyRevit Agent Runtime docs call this out. Use it on trusted networks only, and never for
  model changes from outside. For AI agents, use the Agent Runtime
  ([agent-runtime.md](agent-runtime.md)).

## CLI for admins and batch work

| Task | Command (check with `pyrevit --help`) |
|---|---|
| Installed clones | `pyrevit clones` |
| Attach a clone to Revit | `pyrevit attach <clone> default --installed` |
| Environment report | `pyrevit env` |
| Clear caches after odd load errors | `pyrevit caches clear --all` |
| Run a script on model files without the UI | `pyrevit run script.py model.rvt --revit=2025` |
| Register / update an extension | `pyrevit extend ui ...`, `pyrevit extensions update` |

`pyrevit run` opens each model in a Revit instance it starts. Script it with the same
safety rules as a button: work on copies and log every file it changes.
