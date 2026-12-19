---
name: speckle
description: "Speckle open-source AEC data platform - projects, models and versions (formerly streams, branches and commits), v3 connectors, sending and receiving, the object model (Base, displayValue, properties, applicationId), SpecklePy with a token from an environment variable, an inventory script to verify an exchange, Automate, Power BI, permissions, units, and Speckle vs IFC. Use when the user sets up or debugs a Speckle exchange, reads Speckle data in Python or Power BI, or chooses between Speckle and file-based exchange. Not for IFC files (ifc) or general CAD format exchange (cad-interop)."
license: MIT
compatibility: "Needs a Speckle server account (hosted or self-hosted) and a token; Python examples need specklepy 2026.9.3 with the bundle extra and Python 3.11 or newer."
---

# Speckle

> **Directory build.** The scripts and code templates of this skill are not bundled here; the commands below run them from chuongmep/bim-skills at `v0.10.2`. Installing from GitHub (`/plugin marketplace add chuongmep/bim-skills`) keeps them in the plugin.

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

* **A 2026.9 version is a bundle, not a root object.** It stores columnar properties and
  typed relations (`Model`, `Layer`, `Collection`, `Folder`, `Group` joined to objects by
  relations), with no `referencedObject` root to walk. Load it as a `Model` with
  `operations.receive3` and iterate `model.objects`; a version's `referencedObject` is a
  `bundle.<project>.<model>.<version>` reference, not a content hash. An older version
  (before 2026.9, not converted by the server) still has a Base object graph: a root
  `Collection` with an `elements` tree. `--from-json` reads such a legacy dump.
* On the legacy object graph everything is a `Base` object: `id` (content hash),
  `speckle_type`, dynamic members; large children are **detached** and stored separately.
* `id` changes whenever the object changes, so it is not a stable key like an IFC
  GlobalId. Track elements across versions by `applicationId` (the authoring tool's id,
  e.g. the Revit UniqueId).
* `displayValue`: the mesh used for viewing and as the fallback on receive. In a bundle it
  is a geometry relation (`obj.geometries`), not a member on the object.
* Properties: authoring data (parameters, user text, IFC properties) attached under a
  `properties` member in newer connectors; older connectors used `parameters` and other
  names. In a bundle read `obj.properties` (instance) and `obj.type_properties` (type).

## SpecklePy

The code below uses specklepy 2026.9.3 (the latest on PyPI, last verified: 2026-12-17;
Python 3.11 or newer) and the bundle path. Its calls were checked against the installed
package signatures but not run against a live server. Pin the version you test with
(`specklepy[bundle]==2026.9.3`) so a release cannot change the API under a running
automation.

```python
# uv add "specklepy[bundle]==2026.9.3". API names changed between versions.
import os
from specklepy.api import operations
from specklepy.api.client import SpeckleClient
from specklepy.api.credentials import get_account_from_token

token = os.environ["SPECKLE_TOKEN"]  # personal access token; never inline it
client = SpeckleClient(host="app.speckle.systems")
client.authenticate_with_token(token)
project_id, model_id, version_id = "abc123", "def456", "ghi789"
version = client.version.get(version_id, project_id)  # 2026.9.3: (version_id, project_id)
account = get_account_from_token(token, "https://app.speckle.systems")
with operations.receive3(account, project_id, model_id, version_id) as model:
    for obj in model.objects:
        print(obj["speckle_type"], obj.application_id, obj.name)
```

* `operations.receive3` loads every version that has a bundle, including older versions
  the server converted. Use the legacy path only for an unconverted pre-2026.9 version:
  `transport = ServerTransport(stream_id=project_id, client=client)` then
  `root = operations.receive(version.referenced_object, transport)` (the old `Base` tree).
* Never put the token in code or repos; use an env var or secret store, narrowest scopes.

## Verify an exchange

Run the inventory instead of writing the walk again:

```bash
export SPECKLE_TOKEN=...   # never on the command line
uv run https://raw.githubusercontent.com/chuongmep/bim-skills/v0.10.2/plugins/data/skills/speckle/scripts/speckle_inventory.py "https://app.speckle.systems/projects/P/models/M@V"
uv run https://raw.githubusercontent.com/chuongmep/bim-skills/v0.10.2/plugins/data/skills/speckle/scripts/speckle_inventory.py "https://app.speckle.systems/projects/P/models/M" --format json
```

[https://raw.githubusercontent.com/chuongmep/bim-skills/v0.10.2/plugins/data/skills/speckle/scripts/speckle_inventory.py](https://raw.githubusercontent.com/chuongmep/bim-skills/v0.10.2/plugins/data/skills/speckle/scripts/speckle_inventory.py) loads a 2026.9 version with
`operations.receive3` (or a legacy version with `operations.receive`), then counts objects
per `speckle_type`, elements with geometry but no properties (instance or type), elements
with no `applicationId`, and the `units` in use. A URL without `@version` takes the latest
version; `--from-json` reads a saved legacy Base object tree (`--include-display` counts
viewer meshes there; bundle geometry is held in relations, not as objects).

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

* **Calling `operations.receive(version.referenced_object, transport)` on a 2026.9
  version.** Its `referenced_object` is a `bundle.<project>.<model>.<version>` reference,
  not an object content hash; the old call can 404 or return a projected tree with less
  data. Use `operations.receive3(account, project_id, model_id, version_id)`.
* **Installing `specklepy==2026.9.3` on Python 3.10 or without the extra.** The package
  needs Python 3.11+ and `receive3` needs the `bundle` extra: `specklepy[bundle]==2026.9.3`.
* Mixing connector generations (a v2 send received by v3, or the reverse) loses or garbles
  objects: the object models differ. v2 is retired: re-publish with v3.
* Parameters sit under `properties` in newer connectors and under `parameters` or other
  names in older ones. Inspect a real object in the web viewer before writing code.
* A legacy model is a tree of collections with detached children: walk it recursively,
  never assume a fixed depth. A 2026.9 bundle has no root node: use `model.objects` and
  the relation accessors on each object rather than a tree walk.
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
  source model or check geometry. On a 2026.9 bundle it counts object/type-property
  presence and geometry relations; display meshes are not separate objects, so
  `--include-display` applies only to legacy object trees.
* Unconverted pre-2026.9 versions that have no bundle need the legacy `operations.receive`
  path; the script falls back to it when `referencedObject` is not a `bundle.` reference.

## Resources

Libraries, SDKs, samples and tools: [references/resources.md](references/resources.md).
