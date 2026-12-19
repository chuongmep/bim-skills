---
name: grasshopper
description: "Designs, cleans up and reviews Grasshopper definitions in Rhino 8 and Rhino 9 (Grasshopper 1 and Grasshopper 2, GH2) - layout and naming, data trees (graft, flatten, path mapping), clusters, script components (Python 3 and C# in the ScriptEditor), performance ceilings, plug-in and package dependencies (gh_deps.py checks a .ghx), versioning .gh and .ghx files, and running definitions as services with Hops, ghhops-server (Python) and Rhino.Compute. Use when the user builds or debugs a Grasshopper definition, has data tree problems, shares a definition with a team, moves to GH2, or calls Python or a remote Grasshopper with Hops. Not for Revit components (rhino-inside-revit) or design method choices (computational-design)."
license: MIT
compatibility: "Needs Rhino 8 or 9 with Grasshopper; gh_deps.py needs uv and Python 3.10+."
---

# Grasshopper

> **Directory build.** The scripts and code templates of this skill are not bundled here; the commands below run them from chuongmep/bim-skills at `v0.10.2`. Installing from GitHub (`/plugin marketplace add chuongmep/bim-skills`) keeps them in the plugin.

## Which Grasshopper (last verified: 2026-12-17)

Rhino 9 (released October 2026; Service Release 1, 9.1, on 2026-12-04) ships
**Grasshopper 2**, a ground-up rewrite, alongside Grasshopper 1; McNeel says a GH1
component dropped on the GH2 canvas runs. Rhino 9 also brings a unified ScriptEditor
(Python 3 with CPython 3.13, and C#) and .NET 10 (rhino3d.com/9/new, McNeel forum).

* **Running projects:** stay on the Rhino and GH version the definition was built in
  until the team has tested it; note the version in the definition.
* **New projects:** GH1 in Rhino 8 or 9 is the safe choice while your plug-ins (solvers,
  Ladybug Tools, Rhino.Inside.Revit) have not confirmed GH2 support. Whether a given GH1
  plug-in works inside GH2 is **not verified** here: test it on a copy.
* `gh_deps.py` covers GH1 `.ghx` files only; the GH2 file format was not checked here.

## A definition others can use

Lay the canvas out left to right, **Inputs → Processing → Outputs/Bake**, in coloured,
titled groups (one colour per stage, the same across the team). Inputs carry units in
their names (`Floor height [m]`) and sensible slider bounds; leave no hidden values in
component inputs. Clusters get named inputs, outputs and a description. Bake with a named
layer and user text, or send to Rhino.Inside.Revit or Speckle. Put a note (Panel or
Scribble) at the top with purpose, author, date, Rhino and GH version, plug-ins with
versions, script packages and Hops URLs.

## Data trees

| Symptom | Cause | Fix |
|---|---|---|
| Too many or too few results | Mismatched list lengths or tree structures | Check with Param Viewer and Panel. Match structures with Graft, Flatten or Path Mapper |
| Results combined across branches | One input grafted, the other flat | Graft both, or use "Longest list" deliberately |
| Paths like `{0;0;1;0}` grow | Each component adds a level | Use Simplify (right-click an output) or Trim Tree |
| Wrong pairing after Cull or Sort | Lists sorted separately | Sort the keys and the values together (Sort List with values input) |

Rule: know the expected tree before you wire, and check it with the Param Viewer after
each stage.

## Script components

* Rhino 8 and 9: use the Python 3 or C# script component (ScriptEditor). Declare inputs
  with types and access mode (item, list or tree) instead of converting inside the code.
* Pip packages are declared with `# r: package==version` lines (Python 3); C# uses
  `#r "nuget: Package, version"`. Both must be listed in the note: they are not part of
  the plug-in list a colleague sees as missing.
* Write geometry rules as in the `rhino-api` skill: document tolerance, null checks.
* Keep scripts short. Logic that grows belongs in a cluster, a plug-in or a Hops service.

## Performance

* Find slow components with the Profiler widget (time per component).
* Disable preview of heavy geometry; use Data Dam or a Trigger before expensive stages;
  internalise static geometry.
* Avoid Brep booleans on hundreds of objects: use meshes, or one boolean at the end.
* **Ceilings (rules of thumb, not measured limits):** trees of more than about 10⁵
  branches make the canvas visibly slow; previews above about 10⁶ mesh faces should be
  off. Measure with the Profiler on your machine before you redesign.

## Sharing and versioning

* Check dependencies before you share. Save a `.ghx` copy and run:

  ```bash
  uv run https://raw.githubusercontent.com/chuongmep/bim-skills/v0.10.2/plugins/design/skills/grasshopper/scripts/gh_deps.py facade.ghx                 # libraries, packages, URLs, findings
  uv run https://raw.githubusercontent.com/chuongmep/bim-skills/v0.10.2/plugins/design/skills/grasshopper/scripts/gh_deps.py facade.ghx --format json --ignore Kangaroo2
  ```

  It lists plug-in libraries (name, version), `# r:` and `#r "nuget:"` packages and
  Hops/remote URLs, and exits 1 when one is not named in a Panel or Scribble note. It
  reads GH1 `.ghx` only (binary `.gh` needs Rhino) and cannot see dependencies loaded at
  run time by scripts.
* Save `.gh` (binary) for use; keep a `.ghx` (XML) copy in Git for diffs.
* Internalise reference geometry only when it is small; otherwise reference a `.3dm`
  stored next to the definition.

## Hops and Rhino.Compute

**Hops** (Package Manager) calls a function over HTTP: another Grasshopper definition run
by a headless Rhino (**Rhino.Compute**, local or remote), or a **Python** function served
by `ghhops-server`. Setup code, Compute settings and the Rhino 9 notes are in
[references/hops.md](references/hops.md): read it when you set up a server or debug a call.

Decision rules:

* Use Hops to call CPython libraries (numpy, ML models) or to run a slow definition on
  other cores; keep fast logic in the definition.
* Send parameters, not geometry: inputs and outputs travel as JSON, and meshes or Breps
  of tens of MB slow or time out the call.
* Turn **Asynchronous** off on a Hops component when anything downstream bakes or writes
  to Revit (Rhino.Inside.Revit): async solves return later and downstream writes run on
  stale or empty data.
* A Python Hops server keeps no state between calls; cache results yourself.
* **Hops 9** needs Rhino 9 on both sides for its new data format; with a Rhino 7 or 8
  Compute server it falls back to JSON (announced 2026-10-29).

**Rhino.Compute licensing (last verified: 2026-12-17):** on a Windows Server OS with a
service account, Rhino.Compute is billed at $0.10 per core per hour of Rhino uptime,
pro-rated per minute (developer.rhino3d.com, core-hour billing). Rhino 9 adds Compute on
Linux servers, which also needs a Core-Hour Billing token; no separate Linux rate is
published (last verified: 2026-12-19): check with McNeel before you deploy.

## Units

* Grasshopper uses the Rhino document units and tolerance. In a script component, scale
  inputs with `Rhino.RhinoMath.UnitScale(Rhino.UnitSystem.Meters,
  Rhino.RhinoDoc.ActiveDoc.ModelUnitSystem)` and read
  `RhinoDoc.ActiveDoc.ModelAbsoluteTolerance`. Show `ModelUnitSystem` in a panel at the
  top of shared definitions.
* General unit rules (SI output, unit scales): `ifc`.

## Limits

* GH1 solves on the UI thread: a running solve or script component blocks Rhino until it
  finishes (GH2 solver behaviour not verified here).
* Undo does not reverse a large Bake as one step you can trust: bake to a new layer, so
  you can delete it.
* `.gh` is binary and cannot be diffed; `.ghx` diffs work but are noisy (GUIDs, positions).
* Hops payloads are JSON over HTTP; there is no streaming of large geometry.
* `gh_deps.py` reads GH1 `.ghx` XML only; dependencies loaded at run time (paths, URLs
  built in code) are invisible to it.

## Pitfalls

* A colleague's copy fails silently when `# r:` packages or Hops URLs are missing: they
  are not in the plug-in list, so name them in the note and run `gh_deps.py`.
* Hard-coded numbers in script components break when the document is in mm instead of m
  (Units).
* Grafting one input and not the other combines results across branches: check each
  stage with the Param Viewer before wiring on.
* An asynchronous Hops component upstream of a Bake or a Revit write sends stale data.
* A Rhino.Compute server on Windows Server bills per core-hour of uptime: stop idle servers.

## Resources

Libraries, SDKs, samples and tools: [references/resources.md](references/resources.md).
