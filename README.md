<div align="center">

<img src="docs/assets/banner.svg" alt="bim-skills: 140+ AI agent skills for BIM, AEC and the office" width="100%">

<p>
  <a href="../../actions/workflows/ci.yml"><img alt="CI" src="https://img.shields.io/github/actions/workflow/status/chuongmep/bim-skills/ci.yml?branch=main&label=CI&logo=githubactions&logoColor=white&labelColor=151515&color=b8281e"></a>
  <a href="../../releases/latest"><img alt="Release" src="https://img.shields.io/github/v/release/chuongmep/bim-skills?logo=github&labelColor=151515&color=b8281e"></a>
  <a href="LICENSE"><img alt="License: MIT" src="https://img.shields.io/badge/license-MIT-b8281e?labelColor=151515"></a>
  <a href="https://agentskills.io"><img alt="Agent Skills format" src="https://img.shields.io/badge/Agent_Skills-open_format-b8281e?labelColor=151515"></a>
</p>

**Give your AI agent the know-how of a whole BIM team.**<br>
Query and fix IFC, write IDS, run QA/QC and clash detection, hand over BCF and COBie, plan to ISO 19650,
from modelling to facility management, in any agent that reads [Agent Skills](https://agentskills.io).

[Install](#install) · [Update](#update) · [Plugins](#plugins) · [Docs](docs/installation.md) · [Roadmap](docs/catalog.md)

</div>

## Install

```bash
# Any agent, with Node.js: pick skills and agents from a list
npx skills add chuongmep/bim-skills
```

The [`skills` CLI](https://github.com/vercel-labs/skills) works with Claude Code, Codex,
Cursor, Gemini CLI, Copilot, OpenCode and many more. Add `--skill ifc` for one skill,
`-a claude-code` for one agent, `-g` to install for your user instead of the project,
`--list` to see the skills first.

Without Node.js, use the installer:

```bash
# macOS / Linux
curl -fsSL https://github.com/chuongmep/bim-skills/releases/latest/download/install.sh | bash
```

```powershell
# Windows
irm https://github.com/chuongmep/bim-skills/releases/latest/download/install.ps1 | iex
```

The installer finds the agents on your machine and copies the skills into each one's
skills folder. Pick agents or plugins with `--agent` and `--plugin`
(`-Agent`, `-Plugin` on Windows), or install into a project with `--project`.

| Agent | How |
|---|---|
| **Claude Code** | `/plugin marketplace add chuongmep/bim-skills` then `/plugin install coordination@chuongmep-aec-skills` (adds commands and agents) |
| **Claude.ai / Desktop** | Turn on code execution, then upload a `<skill>.zip` from [Releases](https://github.com/chuongmep/bim-skills/releases/latest) in *Customize > Skills* (or *Plugins > Add > Upload plugin*) — [details](docs/installation.md#claudeai-and-claude-desktop) |
| **Codex · Gemini CLI · Copilot · Cursor · OpenCode** | `npx skills add chuongmep/bim-skills -a codex`, or the installer, e.g. `… \| bash -s -- --agent codex --agent gemini` |

Per-tool folders, options, offline install and uninstall: **[docs/installation.md](docs/installation.md)**.

## Update

Update the same way you installed. See what changed in [CHANGELOG.md](CHANGELOG.md).

| Installed with | Update with |
|---|---|
| **`npx skills`** | `npx skills update -g` (user) or `npx skills update -p` (project) |
| **Installer** | Run the install command again with the same options; bim-skills folders are replaced, other skills are left alone. Add `--version v0.5.0` (`-Version v0.5.0`) to pin a release |
| **Claude Code plugin** | `/plugin marketplace update chuongmep-aec-skills`, then `/plugin update coordination@chuongmep-aec-skills` for each installed plugin, then restart Claude Code. Check versions with `/plugin` or `claude plugin list` |
| **Claude.ai / Desktop** | Remove the old skill in *Customize > Skills*, then upload the new `<skill>.zip` from [Releases](https://github.com/chuongmep/bim-skills/releases/latest) |

Restart your agent after updating so it loads the new skills.

## Plugins

| Plugin | Skills | Covers |
|---|:-:|---|
| [**modeling**](plugins/modeling/README.md) | 24 | Revit, AutoCAD, Civil 3D, Archicad, Tekla, SketchUp, Bonsai, Blender, FreeCAD, Bentley, Allplan, Vectorworks, BricsCAD; coordinates and CAD/BIM exchange; point clouds, scan-to-BIM, LOD/LOIN, templates |
| [**design**](plugins/design/README.md) | 13 | Grasshopper, Rhino.Inside.Revit, computational design, rendering and AI rendering, Adobe presentation graphics, UI/UX and web components; areas and building codes |
| [**management**](plugins/management/README.md) | 6 | ISO 19650, BEP, EIR/AIR/OIR, MIDP/TIDP, naming, Uniclass/OmniClass. Command `/management:bep` |
| [**coordination**](plugins/coordination/README.md) | 13 | Model health, IDS validation, naming and completeness, clash detection and triage, scored QA/QC report. Commands `/coordination:clash-run`, `/coordination:qaqc-check`; agents `bim-auditor`, `clash-coordinator`; model diff, RFIs, transmittals |
| [**data**](plugins/data/README.md) | 8 | Query, edit and create IFC; IDS authoring, BCF; SQLite, Power BI, Databricks. Command `/data:ifc-summary`; Speckle, Revit schedule-Excel round trip |
| [**analysis**](plugins/analysis/README.md) | 6 | Embodied carbon, energy, daylight, green certification, structural exchange, MEP sizing |
| [**planning**](plugins/planning/README.md) | 7 | CPM, Primavera P6, MS Project, DCMA checks, updates, delay analysis |
| [**construction**](plugins/construction/README.md) | 7 | Quantity takeoff, 5D cost, 4D links, site logistics, field BIM, progress, as-built |
| [**operations**](plugins/operations/README.md) | 7 | COBie, FM asset registers, maintenance, digital twins, IoT/BMS, Brick and Haystack, space |
| [**civil**](plugins/civil/README.md) | 5 | IFC 4.3 alignments, GIS and georeferencing, corridors, bridges, earthworks |
| [**programming**](plugins/programming/README.md) | 8 | Revit, Rhino, AutoCAD, Civil 3D and Navisworks APIs; Autodesk Platform Services (APS/Forge, Forma/ACC); Dynamo, pyRevit |
| [**digital**](plugins/digital/README.md) | 9 | Digital strategy, AI and LLM agents on BIM data, tech radar, adoption, training, low-code |
| [**infrastructure**](plugins/infrastructure/README.md) | 11 | IT for AEC offices: DevOps, support, deployment, licences, CDE admin, backup and security, AI security, prompt injection scanning, IT governance |
| [**documents**](plugins/documents/README.md) | 9 | Word, PowerPoint, Excel, email, meeting notes, technical and test docs, diagrams, translation on your own templates |
| [**hr**](plugins/hr/README.md) | 4 | Recruitment, onboarding, performance reviews, HR policies |
| [**marketing**](plugins/marketing/README.md) | 5 | Marketing plans, content, video production, programmatic video, AI voice and audio |

## Contributing

New skills, fixes and real test models are welcome: read [CONTRIBUTING.md](CONTRIBUTING.md)
and start from [templates/skill-template](templates/skill-template/SKILL.md).

---

<sub>These skills support professional judgement; they do not replace it. Check results against
your contract, the appointing party's requirements and local regulations. Product and standard
names belong to their owners; this project is not affiliated with buildingSMART, Autodesk,
Graphisoft, Trimble, Bentley, McNeel, Adobe or BSI. Licensed under [MIT](LICENSE).</sub>
