# IFC engines: IfcOpenShell, ifcnext, IFClite

The scripts in this plugin use **IfcOpenShell** (Python, LGPL-3.0), the reference open-source
toolkit. Two newer engines, both with a CLI and an MCP server, are often faster and easier
to plug into agents. Use whichever is installed; the IFC concepts are the same.

| | IfcOpenShell | ifcnext | IFClite |
|---|---|---|---|
| Repository | [IfcOpenShell/IfcOpenShell](https://github.com/IfcOpenShell/IfcOpenShell) | [chuongmep/ifc-next](https://github.com/chuongmep/ifc-next) | [LTplus-AG/ifc-lite](https://github.com/LTplus-AG/ifc-lite) |
| Core | C++ with Python API | Rust library | Rust core compiled to WASM, TypeScript SDK |
| Interfaces | Python, Bonsai (Blender), C++ | CLI, HTTP server, MCP server, WASM, SDKs for 12 languages (Python, Node, .NET, Rust, Java, Go, ...) | Browser viewer (WebGPU), npm packages, CLI, MCP server, Python geometry wheel |
| Schemas | IFC2X3, IFC4, IFC4X3 | IFC2X3, IFC4, IFC4X3 | IFC2X3, IFC4, IFC4X3, IFC5 (IFCX) |
| Strengths | Most complete API (authoring, IDS via IfcTester, BCF, clash, drawings), largest community | Very fast open/query/mesh, converts to CSV/Excel/SQLite/Parquet/glTF, agent-first MCP | Client-side web viewer and SDK, IDS, BCF, clash, diff, merge, 2D drawings, export (glTF, Parquet, IFC5) |
| Licence | LGPL-3.0 | LGPL-3.0-or-later | MPL-2.0 |
| Install | `pip install ifcopenshell` (or `uv run` the scripts) | Prefer `pip install ifcnext`, `npm install @chuongmep/ifcnext` or `dotnet add package Ifcnext`. Install scripts exist (`https://ifcnext.org/install.ps1`, `install.sh`): download and read them before running, do not pipe them straight into a shell | `npm install -g @ifc-lite/cli`, `npm install @ifc-lite/sdk`, `pip install ifclite-geom` |

Both newer projects publish benchmarks showing large speed-ups over IfcOpenShell on
opening, querying and meshing. They are self-reported; measure on your own models if speed
decides the choice.

## ifcnext

```bash
ifcnext info     house.ifc
ifcnext elements house.ifc -t IfcDoor -s id,name,storey -g storey
ifcnext convert  house.ifc house.xlsx -t IfcWall       # also .csv .sqlite .parquet .glb .gltf .obj .stl .usd
ifcnext validate house.ifc --rules requirements.ids
ifcnext create   spec.json -o out.ifc
ifcnext edit     house.ifc changes.json -o house-v2.ifc
```

Python:

```python
import ifcnext
with ifcnext.open("house.ifc") as m:
    print(m.count(types=["IfcWall"]))
```

**As an MCP server for Claude Code** (read-only unless `--allow-write` is given):

```bash
claude mcp add ifcnext -- ifcnext mcp --root ./models
```

For a team, `ifcnext serve --root ./models` exposes a REST API (`/api/v1/*`) and MCP at
`/mcp` (Docker image `ghcr.io/chuongmep/ifc-next`). Its MCP tools include `ifc_list_models`,
`ifc_info`, `ifc_count`, `ifc_group`, `ifc_elements`, `ifc_get`, and, when enabled,
`ifc_create`, `ifc_edit` and `ifc_clash`. Filters use `FIELD OP VALUE`, for example
`storey=Level 1`, `name~door`, `Pset_WallCommon.IsExternal=true`,
`Qto_WallBaseQuantities.NetVolume>2.5`. Start with `ifc_list_models`, then `ifc_info`.

## IFClite

```bash
ifc-lite info model.ifc
ifc-lite query model.ifc --type IfcWall --json
ifc-lite schedule model.ifc --preset door
ifc-lite ids model.ifc requirements.ids
ifc-lite clash model.ifc --matrix --bcf clashes.bcfzip
ifc-lite diff model-v1.ifc model-v2.ifc
ifc-lite merge arch.ifc struct.ifc mep.ifc --out fed.ifc
ifc-lite view model.ifc                                  # opens the viewer
```

TypeScript (headless):

```js
import { readFile } from 'node:fs/promises';
import { openModel } from '@ifc-lite/sdk/headless';

const model = await openModel(await readFile('model.ifc'));
try {
  console.log(model.bim.query().byType('IfcDoor').count());
} finally {
  model.close();
}
```

**As an MCP server**: `ifc-lite mcp model.ifc` (stdio by default; `--transport http`,
`--read-only` hides mutation tools; `ifc-lite mcp install --client claude-desktop ./model.ifc`
registers it in Claude Desktop). Run `ifc-lite mcp --help` for the current tool list.

Start a web viewer project: `npx create-ifc-lite my-viewer --template react` (templates
`basic`, `react`, `threejs`, `babylonjs`, `server`, `server-native`).

## Which one?

| Need | Use |
|---|---|
| Edit or author IFC with full control, Bonsai, IfcTester IDS reports, this plugin's scripts | IfcOpenShell |
| Fast answers on large models from an agent, conversions to Excel/SQLite/Parquet/glTF, SDK in your language | ifcnext |
| A browser viewer or web app, model diff/merge, IFC5, client-side processing (data never leaves the browser) | IFClite |

Cross-check important numbers (quantities, clash counts, IDS failures) with a second engine
before they go into a report: differences usually point to geometry or unit edge cases.

Sources: project READMEs (ifc-next `dev` branch, ifc-lite `main`) and the IFClite CLI guide,
read December 2026. Both projects are young (0.x) and move fast: check `--help` and the docs.
