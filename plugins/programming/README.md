# programming

Programming against BIM and CAD tools, one skill per API: Revit (add-ins, API checklist, lookup, testing, deployment), Rhino (RhinoCommon, rhino3dm, MCP), AutoCAD (.NET, AutoLISP, ezdxf), Civil 3D (.NET, Dynamo), Navisworks (.NET, Clash API, automation) and Autodesk Platform Services (APS: auth, Data Management, Model Derivative, Viewer, Forma/ACC, AEC Data Model, Design Automation).

Each skill keeps a short `SKILL.md` (rules, limits and routing) and loads details from its
`references/` only when needed. Output-quality test cases live in each skill's `evals/evals.json`.

| Skill | What it covers | Script |
|---|---|---|
| [revit-api](skills/revit-api/SKILL.md) | Add-in scaffold (Nice3point), API checklist, RevitLookup/RevitDBExplorer, AddInManager, TUnit tests, MSI/EXE deployment, add-in folders per host and year | `revit_compat_scan.py`, `addin_manifest_check.py` |
| [rhino-api](skills/rhino-api/SKILL.md) | RhinoCommon and rhino3dm code, plug-in targets for Rhino 8/9, .3dm handover check (ids, SI extents, geometry, issues JSON), Rhino MCP servers | `rhino_inspect.py` |
| [autocad-api](skills/autocad-api/SKILL.md) | .NET API, AutoLISP, accoreconsole batch, autoloader bundles, ezdxf | `acc_batch.py` |
| [civil3d-api](skills/civil3d-api/SKILL.md) | Civil 3D .NET API, station/offset and elevations, COGO points, feature lines, TIN surfaces, sample lines, CSV export, Dynamo for Civil 3D | – |
| [navisworks-api](skills/navisworks-api/SKILL.md) | Plug-ins, model tree and Search, Clash API (create, run, export), TimeLiner API, automation and batch NWD | – |
| [aps-api](skills/aps-api/SKILL.md) | APS (Forge) tokens, Developer Hub and Free/Paid tiers, Data Management, OSS upload, SVF2 translation and properties, Viewer, Forma/ACC issues and webhooks, AEC Data Model GraphQL, Automation API (Design Automation) | `aps.py` |
| [dynamo](skills/dynamo/SKILL.md) | Dynamo graphs, lacing, Python nodes, Dynamo Player, Revit 2027 readiness | `dyn_inspect.py` |
| [pyrevit](skills/pyrevit/SKILL.md) | pyRevit extensions, buttons, forms, output, hooks, team deployment and the Agent Runtime (MCP) | `pyrevit_ext_lint.py` |

Install: `/plugin install programming@bim-skills`.
