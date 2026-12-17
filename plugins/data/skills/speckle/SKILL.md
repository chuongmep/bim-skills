---
name: speckle
description: "Speckle open-source AEC data platform - projects, models and versions (formerly streams, branches and commits), v3 connectors, sending and receiving, the object model (Base, displayValue, properties, applicationId), SpecklePy with a token from an environment variable, an inventory script to verify an exchange, Automate, Power BI, permissions, units, and Speckle vs IFC. Use when the user sets up or debugs a Speckle exchange, reads Speckle data in Python or Power BI, or chooses between Speckle and file-based exchange. Not for IFC files (ifc) or general CAD format exchange (cad-interop)."
license: MIT
compatibility: "Needs a Speckle server account (hosted or self-hosted) and a token; Python examples need specklepy."
---

# Speckle

Open-source data platform: connectors send model objects from authoring tools to a server,
where they are versioned, viewed in the browser and received by other tools or code.
Older docs, scripts and SpecklePy versions use the old terms.

| Current | Older (Speckle 2 era) | Meaning |
|---|---|---|
| Project | Stream | Container with members and permissions |
| Model | Branch | One data set in a project, e.g. "Architecture/Level 1" |
| Version | Commit | One send of a model; immutable |
| Workspace | (none) | Organisation level above projects, on newer servers (check) |

## Connectors

Revit, Rhino, Grasshopper, AutoCAD, Civil 3D, Archicad, Tekla, Blender, Power BI, Excel
and more; check the current list. The v2 connectors and Speckle Manager are retired: no
longer supported or updated, with no guarantee they work with the current server. Install
v3 connectors from the web app. Models published with v2 stay readable on the server, but
re-publish them with v3 before building on them (Speckle docs, last verified: 2026-12-17).

* **Send** a selection, view or filter to a model; each send is a new version.
* **Receive** a model version. Receive is lossy: what the target cannot build natively
  arrives as meshes (DirectShapes in Revit), not editable and without native parameters.
  Record which version you received.

## Object model

* Everything is a `Base` object: `id` (content hash), `speckle_type`, dynamic members;
  large children are **detached** and stored separately.
* `id` changes whenever the object changes, so it is not a stable key like an IFC
  GlobalId. Track elements across versions by `applicationId` (the authoring tool's id,
  e.g. the Revit UniqueId).
* `displayValue`: the mesh used for viewing and as the fallback on receive.
* Properties: authoring data (parameters, user text, IFC properties) attached under a
  `properties` member in newer connectors; older connectors used `parameters` and other
  names.
* A model is a tree of collections.

## SpecklePy

The code below uses the specklepy names of the project/model/version era. Its calls were
checked against the signatures of specklepy 2026.9.3 (the latest on PyPI, last verified:
2026-12-17) but not run against a live server. Pin the version you test with
(`specklepy==2026.9.3`) so a release cannot change the API under a running automation.

```python
# uv add specklepy==2026.9.3. API names changed between versions.
import os
from specklepy.api.client import SpeckleClient
from specklepy.api import operations
from specklepy.transports.server import ServerTransport

client = SpeckleClient(host="app.speckle.systems")
client.authenticate_with_token(os.environ["SPECKLE_TOKEN"])  # personal access token
project_id, version_id = "abc123", "def456"
version = client.version.get(version_id, project_id)  # 2026.9.3: (version_id, project_id)
transport = ServerTransport(stream_id=project_id, client=client)
root = operations.receive(version.referenced_object, transport)  # snake_case in 2026.9.3

def walk(obj, depth=0):
    yield obj, depth
    for name in obj.get_member_names():
        val = getattr(obj, name, None)
        for child in (val if isinstance(val, list) else [val]):
            if hasattr(child, "get_member_names"):
                yield from walk(child, depth + 1)

for obj, d in walk(root):
    print("  " * d, obj.speckle_type, getattr(obj, "name", ""))
```

* Never put the token in code or repos; use an env var or secret store, narrowest scopes.

## Verify an exchange

Run the inventory instead of writing the walk again:

```bash
export SPECKLE_TOKEN=...   # never on the command line
uv run scripts/speckle_inventory.py "https://app.speckle.systems/projects/P/models/M@V"
uv run scripts/speckle_inventory.py "https://app.speckle.systems/projects/P/models/M" --format json
```

[scripts/speckle_inventory.py](scripts/speckle_inventory.py) counts objects per
`speckle_type` (without the `displayValue` meshes unless `--include-display`), elements with
no `properties`/`parameters`, elements with no `applicationId`, and the `units` in use. A URL
without `@version` takes the latest version; `--from-json` reads a saved object tree.

* Compare the counts with the element count in the authoring tool or the IFC.
* Check `units` on a few objects and one known dimension (a wall length) after receive.
* Record the version id you received, and check it is the latest one you meant to take.

## Server, automations, Power BI

* Hosted app.speckle.systems (formerly speckle.xyz) or self-hosted open-source server;
  check current plans, limits and data residency.
* **Automate**: functions that run in Speckle-hosted containers on new versions (checks,
  reports); run time and number of runs depend on the plan (check the pricing page).
* **Power BI**: the connector loads a version as a table plus 3D visual. Scheduled
  refresh in the Power BI service needs an on-premises data gateway (personal or standard
  mode, with `Speckle.pqx` in the gateway's custom connectors folder for standard mode;
  Speckle docs, last verified: 2026-12-17). Report design: `powerbi-bim`.

## Permissions and privacy

* Project roles (owner, contributor, reviewer); public or link-shared projects expose all
  geometry and parameter values. Check client rules before using a hosted server;
  self-host when data must stay on premises. Review access when a project ends.

## Speckle vs IFC

| Use Speckle | Use IFC (`ifc`) |
|---|---|
| Live, frequent exchange between tools in a team | Contractual deliverable, archive, openBIM requirement |
| Data to dashboards and code | Validation against IDS, regulators, other parties without Speckle |

Many teams do both: Speckle for iterations, IFC at milestones.

## Pitfalls

* Mixing connector generations (a v2 send received by v3, or the reverse) loses or garbles
  objects: the object models differ. v2 is retired: re-publish with v3.
* Parameters sit under `properties` in newer connectors and under `parameters` or other
  names in older ones. Inspect a real object in the web viewer before writing code.
* A model is a tree of collections with detached children: walk it recursively, never
  assume a fixed depth.
* A public or link-shared project exposes all geometry and parameter values; check the
  sharing setting before sending client data.

## Units

* Every object carries `units`; connectors scale on receive, but custom code must read
  `units` and convert. Large coordinates far from the origin lose precision; agree a base
  point first (`shared-coordinates`).

## Limits

* Not a contractual or openBIM deliverable and no replacement for IDS checks or QA: use IFC
  (`ifc`, `ids-authoring`) at milestones.
* Receive is lossy (meshes for what the target cannot build), and parameters exist only if
  the sending connector exported them.
* `speckle_inventory.py` counts and checks presence; it does not compare values with the
  source model or check geometry.

## Resources

Libraries, SDKs, samples and tools: [references/resources.md](references/resources.md).
