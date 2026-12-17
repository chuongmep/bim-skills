# programming

Programming against BIM and CAD tools, one skill per API: Revit (add-ins, API checklist, lookup, testing, deployment), Rhino (RhinoCommon, rhino3dm, MCP), AutoCAD (.NET, AutoLISP, ezdxf), Civil 3D (.NET, Dynamo), Navisworks (.NET, Clash API, automation) and Autodesk Platform Services (APS: auth, Data Management, Model Derivative, Viewer, Forma/ACC, AEC Data Model, Design Automation).

Each skill keeps a short `SKILL.md` (rules and routing) and loads details from its
`references/` only when needed.

| Skill | What it covers | Script |
|---|---|---|
| [revit-api](skills/revit-api/SKILL.md) | Add-in scaffold (Nice3point), API checklist, RevitLookup/RevitDBExplorer, AddInManager, TUnit tests, MSI/EXE deployment | – |
| [rhino-api](skills/rhino-api/SKILL.md) | RhinoCommon and rhino3dm code, .3dm handover check, Rhino MCP servers | `rhino_inspect.py` |
| [autocad-api](skills/autocad-api/SKILL.md) | .NET API, AutoLISP, accoreconsole batch, autoloader bundles, ezdxf | – |
| [civil3d-api](skills/civil3d-api/SKILL.md) | Civil 3D .NET API, station/offset and elevations, COGO points, feature lines, TIN surfaces, sample lines, CSV export, Dynamo for Civil 3D | – |
| [navisworks-api](skills/navisworks-api/SKILL.md) | Plug-ins, model tree and Search, Clash API (create, run, export), TimeLiner API, automation and batch NWD | – |
| [aps-api](skills/aps-api/SKILL.md) | APS (Forge) tokens and provisioning, Data Management, OSS upload, SVF2 translation and properties, Viewer, Forma/ACC issues and webhooks, AEC Data Model GraphQL, Design Automation | `aps.py` |
| [dynamo](skills/dynamo/SKILL.md) | Dynamo graphs, lacing, Python nodes and Dynamo Player | – |
| [pyrevit](skills/pyrevit/SKILL.md) | pyRevit extensions, buttons, forms, output, hooks, team deployment and the Agent Runtime (MCP) | – |

Install: `/plugin install programming@chuongmep-aec-skills`.
