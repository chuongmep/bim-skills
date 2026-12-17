---
name: speckle
description: "Speckle open-source data platform for AEC - projects, models and versions (formerly streams, branches and commits), connectors for Revit, Rhino, Grasshopper, AutoCAD, Civil 3D, Archicad, Tekla, Blender, Power BI and Excel, sending and receiving, the object model (Base objects, displayValue, properties), hosted vs self-hosted servers, SpecklePy with a token from an environment variable, automations, permissions and data privacy, units and coordinates on exchange, and Speckle vs IFC. Use when the user sets up or debugs a Speckle exchange, reads Speckle data in Python or Power BI, or chooses between Speckle and file-based exchange. Not for IFC files (ifc) or general CAD format exchange (cad-interop)."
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
and more; check the current list. Connector generations (v2 and v3 "next gen") differ in
object model (see Pitfalls). Speckle has moved development to
the v3 connectors; treat v2 connectors as legacy and check their support status for your
server before a new project relies on them (unverified, last checked: 2026-12).

* **Send** a selection, view or filter to a model; each send is a new version.
* **Receive** a model version; what cannot convert to native arrives as meshes (or
  DirectShapes in Revit). Record which version you received.

## Object model

* Everything is a `Base` object: `id` (content hash), `speckle_type`, dynamic members;
  large children are **detached** and stored separately.
* `displayValue`: the mesh used for viewing and as the fallback on receive.
* Properties: authoring data (parameters, user text, IFC properties) attached under a
  `properties` member in newer connectors; older connectors used `parameters` and other
  names.
* A model is a tree of collections.

## SpecklePy

The code below uses the specklepy names of the project/model/version era
(`client.version`, `ServerTransport(stream_id=...)`). The latest release on PyPI at
2026-12 is 2026.9.3; the snippet was not run against it (unverified). Pin the version
you test with (`specklepy==<version>`) so a release cannot change the API under a
running automation.

```python
# pip install specklepy  (or: uv add specklepy). API names changed between versions;
# check the specklepy docs for yours.
from specklepy.api.client import SpeckleClient
from specklepy.api import operations
from specklepy.transports.server import ServerTransport

client = SpeckleClient(host="app.speckle.systems")
client.authenticate_with_token("YOUR_SPECKLE_TOKEN")  # personal access token; never commit a real one
project_id, version_id = "abc123", "def456"
version = client.version.get(version_id, project_id)  # argument order differs between
                                                       # specklepy releases (unverified)
transport = ServerTransport(stream_id=project_id, client=client)
root = operations.receive(version.referencedObject, transport)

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

* Count objects per `speckle_type` on both sides with `walk` above
  (`collections.Counter(o.speckle_type for o, _ in walk(root))`) and compare with the
  element count in the authoring tool or the IFC.
* Check `units` on a few objects and one known dimension (a wall length) after receive.
* Record the version id you received, and check it is the latest one you meant to take.

## Server, automations, Power BI

* Hosted app.speckle.systems (formerly speckle.xyz) or self-hosted open-source server;
  check current plans, limits and data residency.
* **Automate**: functions that run on new versions (checks, reports); check your plan.
* **Power BI**: the connector loads a version as a table plus 3D visual; report design
  and the other data sources: `powerbi-bim`.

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

* Sending with a v2 connector and receiving with v3 (or the reverse) loses or garbles
  objects: the object models differ. Use the same connector generation on both sides.
* Parameters sit under `properties` in newer connectors and under `parameters` or other
  names in older ones. Inspect a real object in the web viewer before writing code.
* A model is a tree of collections with detached children: walk it recursively, never
  assume a fixed depth.
* SpecklePy names changed between releases (stream/branch/commit to
  project/model/version, `client.version.get` argument order). Pin the version you tested.
* A public or link-shared project exposes all geometry and parameter values; check the
  sharing setting before sending client data.

## Units

* Every object carries `units`; connectors scale on receive, but custom code must read
  `units` and convert. Large coordinates far from the origin lose precision; agree a base
  point first (`shared-coordinates`).

## Resources

Libraries, SDKs, samples and tools: [references/resources.md](references/resources.md).
