# Hops and Rhino.Compute: setup details

Read this when you set up a Python Hops server, run Rhino.Compute yourself, or debug a
Hops call. The decision rules and limits stay in `SKILL.md`.

## A Python function as a Hops component (ghhops-server)

`ghhops-server` (MIT) turns a Python function into a Hops endpoint:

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

Install with `pip install ghhops-server flask`, run `python app.py`, then set the Hops
component's URL to `http://127.0.0.1:5000/pointat`. Inputs arrive as `rhino3dm`
geometry, not RhinoCommon: only what `rhino3dm` implements is available (no booleans,
no meshing of breps). Pin the package versions in a `requirements.txt` next to the app
and name it in the definition's note. The PyPI version of `ghhops-server` could not be
checked when this was written (PyPI refused the fetch): read it from PyPI before you pin.

The server keeps no state between calls unless you write it: each solve is a fresh
request. Cache expensive results yourself (for example keyed on a hash of the inputs).

## Rhino.Compute

* **Local (default):** Hops starts its own Rhino.Compute child processes when
  Grasshopper launches. Settings are in Grasshopper *File > Preferences > Solver*
  (Hops section): *Hops-Compute server URL* for remote servers, *Max concurrent
  requests*, *Child process count* (about the number of CPU cores), *Launch Local
  Rhino.Compute at Start*.
* **Self-built server:** build `rhino.compute` from the `mcneel/compute.rhino3d` branch
  that matches your Rhino major version (8.x for Rhino 8; check the repository for the
  Rhino 9 branch name, not verified here). It serves `http://localhost:6500`; check
  `http://localhost:6500/healthcheck` and `/version`, then put that URL in *Hops-Compute
  server URL*.
* Point a Hops component at a `.gh` file path or URL to run that definition on the server.
* **Rhino 9:** Hops 9.0.0 (2026-10-29) needs Rhino 9 on both sides for its new data
  format; against a Rhino 7 or 8 Compute server it falls back to sending JSON as before
  (McNeel forum announcement, last verified: 2026-12-17). McNeel lists Rhino.Compute on
  Linux servers as new in Rhino 9 (rhino3d.com/9/new, last verified: 2026-12-17); the
  Linux licensing and billing terms were not published on the core-hour page then.

## Payload and timeouts

Hops sends inputs and outputs as JSON over HTTP. Large meshes or Breps (tens of MB of
serialised geometry) make calls slow or time out. Send parameters and build the
geometry on the server, return only what the caller needs, and raise the timeout in the
Hops preferences only after you have cut the payload.

Sources: developer.rhino3d.com (Compute development guide, Hops component guide,
core-hour billing), McNeel forum "Hops version 9.0.0 is now available for Rhino 9",
ghhops-server README; last verified: 2026-12-17.
