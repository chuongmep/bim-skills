---
name: grasshopper
description: "Designs, cleans up and reviews Grasshopper definitions - layout and naming conventions, data trees (graft, flatten, path mapping), clusters, script components (Python 3 and C# in Rhino 8), performance, plug-in dependencies, versioning .gh files, and running definitions as services with Hops, ghhops-server (Python) and Rhino.Compute. Use when the user builds or debugs a Grasshopper definition, has data tree problems, wants to share a definition with a team, or wants to call Python or a remote Grasshopper from Grasshopper. Not for Revit components (rhino-inside-revit) or design method choices (computational-design)."
license: MIT
compatibility: "Needs Rhino 8 with Grasshopper."
---

# Grasshopper

## A definition others can use

Lay the canvas out **left to right**, in groups:

**Inputs → Processing → Outputs/Bake.**

* **Inputs:** sliders, panels and parameters, named and grouped in one place, with
  units in the names (`Floor height [m]`). Use Number sliders with sensible bounds.
  Do not leave hidden values in component inputs.
* **Groups:** colour each group and title it with what it does. Use one colour per
  stage, kept the same across the team's files.
* **Clusters:** use them for logic you repeat. Give each one named inputs and outputs
  and a description.
* **Outputs:** make one clearly marked output group. Bake with a named layer and user
  text, or send the result to Rhino.Inside.Revit or Speckle.
* **Wires:** keep them tidy. Use relays for long jumps and hidden wires only for
  global inputs.
* **Notes:** add a scribble or panel at the top with the purpose, author, date,
  required plug-ins and Rhino version.

## Data trees

| Symptom | Cause | Fix |
|---|---|---|
| Too many or too few results | Mismatched list lengths or tree structures | Check with Param Viewer and Panel. Match structures with Graft, Flatten or Path Mapper |
| Results combined across branches | One input grafted, the other flat | Graft both, or use "Longest list" deliberately |
| Paths like `{0;0;1;0}` grow | Each component adds a level | Use Simplify (right-click an output) or Trim Tree |
| Wrong pairing after Cull or Sort | Lists sorted separately | Sort the keys and the values together (Sort List with values input) |

Rule: know the expected tree before you wire, and check it with the Param Viewer after
each stage.

## Script components (Rhino 8)

* Use the Python 3 or C# script component. Declare inputs with types and access mode
  (item, list or tree) instead of converting inside the code.
* Write geometry rules as in the `rhino-api` skill: use the document tolerance and
  check for null results.
* Keep scripts short. Logic that grows belongs in a cluster, a plug-in or a Hops service.

## Performance

* Find slow components with the Profiler widget, which shows time per component.
* Disable preview of heavy geometry. Use Data Dam or Trigger for expensive stages, and
  internalise static geometry.
* Avoid Brep booleans on hundreds of objects: use meshes, or do the boolean once at
  the end.

## Sharing and versioning

* List plug-in dependencies with versions (Package Manager names) in the note. Unknown
  plug-ins load as missing components.
* List script dependencies there too: the `# r: package==version` lines of Rhino 8
  Python 3 script components (pip packages) and the packages and URL of every Hops
  server (see Pitfalls).
* Save `.gh` (binary) for use, and keep a `.ghx` (XML) copy if you want readable diffs
  in Git.
* Internalise reference geometry only when it is small. Otherwise reference a `.3dm`
  stored next to the definition.

## Hops and Rhino.Compute

**Hops** is a Grasshopper component (installed from the Package Manager) that calls a
function over HTTP. The function can be:

* another Grasshopper definition run by a headless Rhino/Grasshopper (Rhino.Compute),
  locally or on another machine;
* **Python** served by `ghhops_server` (MIT):

```python
from flask import Flask
import ghhops_server as hs

app = Flask(__name__)
hops = hs.Hops(app)

@hops.component("/pointat", name="PointAt", description="Point on a curve at parameter t",
                inputs=[hs.HopsCurve("Curve", "C", "Curve to evaluate"),
                        hs.HopsNumber("t", "t", "Parameter on the curve")],
                outputs=[hs.HopsPoint("P", "P", "Point on the curve at t")])
def pointat(curve, t):
    return curve.PointAt(t)   # inputs arrive as rhino3dm geometry

if __name__ == "__main__":
    app.run()  # serves http://127.0.0.1:5000/pointat
```

Install with `pip install ghhops-server flask` and run it with `python app.py`, then set the Hops component's URL to
`http://127.0.0.1:5000/pointat`. Use this to call numpy, pandas or ML models from Grasshopper.

**Running Rhino.Compute:**

* Locally, Hops starts its own Rhino.Compute child processes when Grasshopper launches;
  nothing to install beyond Hops. Settings: Grasshopper *File > Preferences > Solver*
  (Hops section): *Hops-Compute server URL* for remote servers, *Max concurrent
  requests*, *Child process count* (about the number of CPU cores), *Launch Local
  Rhino.Compute at Start*.
* A self-built `rhino.compute` (from the `mcneel/compute.rhino3d` branch matching your
  Rhino, 8.x for Rhino 8) serves `http://localhost:6500`; check it with
  `http://localhost:6500/healthcheck` and `/version`, then put that URL in
  *Hops-Compute server URL*.
* Point a Hops component at a `.gh` file path or URL to run that definition on the server.

**Rhino.Compute licensing:** on Windows Server, Rhino.Compute is billed per core-hour
(based on uptime) through a service account; check the current McNeel price and terms
before you deploy a server.

Sources: developer.rhino3d.com (Compute development guide, Hops component guide,
core-hour billing), ghhops-server README (PyPI 1.5.5), read December 2026.

## Units

* Grasshopper uses the Rhino document units and tolerance; hard-coded numbers in scripts
  break when the file is mm instead of m. In a script component, scale input values:
  `Rhino.RhinoMath.UnitScale(Rhino.UnitSystem.Meters, Rhino.RhinoDoc.ActiveDoc.ModelUnitSystem)`
  converts metres to model units; read tolerances from
  `RhinoDoc.ActiveDoc.ModelAbsoluteTolerance`. State the expected units in the
  definition's input group name (for example `Inputs [m]`), and check them with a panel
  showing `ModelUnitSystem` at the top of shared definitions.
* General unit rules (SI output, unit scales): `ifc`.

## Pitfalls

* A colleague's copy fails silently when `# r:` pip packages of Python 3 script components
  or Hops server URLs are missing: they are not saved with the plug-in list, so list them
  in the note (Sharing and versioning).
* Hard-coded numbers in script components break when the document is in mm instead of m:
  scale with `RhinoMath.UnitScale` and read the tolerance from the document (Units).
* Sorting keys and values separately pairs them wrongly after Sort or Cull: use Sort List
  with the values input (Data trees).
* Grafting one input and not the other combines results across branches: check each
  stage with the Param Viewer before wiring on.
* A Rhino.Compute server on Windows Server is billed per core-hour of uptime: stop servers
  that are not in use.

## Resources

Libraries, SDKs, samples and tools: [references/resources.md](references/resources.md).
