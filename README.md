# bim-skills

**Agent skills and Claude Code plugins for BIM, openBIM and everyday AEC work.**

Practical, tested skills that let Claude (and other agents that read the
[Agent Skills](https://agentskills.io) format) query and fix IFC models, write IDS,
run QA/QC and clash detection, exchange BCF, and work to ISO 19650. Every script is
runnable on its own, has tests, and runs in CI on Linux and Windows.

Install in one line (Claude Code, Codex, Gemini CLI, GitHub Copilot, Cursor, OpenCode):

```bash
# macOS / Linux
curl -fsSL https://github.com/<owner>/bim-skills/releases/latest/download/install.sh | bash
```

```powershell
# Windows
irm https://github.com/<owner>/bim-skills/releases/latest/download/install.ps1 | iex
```

> Replace `<owner>` with the GitHub account or organisation that hosts this repository.

## Plugins

| Plugin | Skills | Highlights |
|---|---|---|
| [**modeling**](plugins/modeling/README.md) | bonsai-blenderbim | Native IFC authoring in Bonsai (Blender) |
| [**design**](plugins/design/README.md) | grasshopper, rhino-inside-revit, computational-design | Grasshopper and Hops, Rhino geometry into Revit, design studies |
| [**planning**](plugins/planning/README.md) | iso-19650, bep-builder, eir-air-oir, midp-tidp, naming-convention, uniclass-omniclass, vietnam-bim | ISO 19650 process, BEP and requirements templates, MIDP builder, container names, classification. Command `/bep` |
| [**coordination**](plugins/coordination/README.md) | model-health-check, ids-validation, naming-convention-check, parameter-completeness, qaqc-report, clash-detection, clash-matrix, clash-triage, navisworks-clash, coordination-meeting | Model QA/QC with a scored report, IDS validation, clash detection and triage. Agents `bim-auditor`, `clash-coordinator`; commands `/qaqc-check`, `/clash-run` |
| [**data**](plugins/data/README.md) | ifc-fundamentals, ifc-query, ifc-edit, ifc-create, ifc-export-mapping, ids-authoring, bcf-workflow, cobie-handover, sqlite-bim, powerbi-bim, databricks-bim | Query, fix and create IFC, IDS, BCF 2.1, COBie; IFC to SQLite, Power BI, Databricks. Command `/ifc-summary` |
| [**programming**](plugins/programming/README.md) | revit-addin-scaffold, revit-api-csharp, revit-lookup, revit-testing, rhinocommon, rhino-mcp | Revit add-ins end to end (Nice3point, API checklist, RevitLookup, TUnit, installers); RhinoCommon, rhino3dm, Rhino MCP |
| [**documents**](plugins/documents/README.md) | document-writer, presentation-deck, spreadsheet-builder, email-writer, diagrams, translation-glossary | General-purpose office work on your organisation's templates: Word, PowerPoint, Excel, email, diagrams, translation, each with a check |

The full roadmap (Revit API, APS, Rhino/Grasshopper, Speckle, digital twins, reality
capture, visualisation and more) is in [docs/catalog.md](docs/catalog.md).

## How the pieces fit

```text
            ifc-query / model-health-check / ids-validation / naming / completeness
model.ifc ──┬──────────────────────────────────────────────────────────────────────► issues JSON ─┐
            └── clash-detection ──► clash-triage ──────────────────────────────────► issues JSON ─┤
                                                                                                    ├─► qaqc-report (HTML, score)
                                                                                                    └─► bcf-workflow (.bcf for Revit, Navisworks, BIMcollab, ACC)
```

Every check writes the same [issues JSON](docs/conventions.md#4-issues-json-shared-exchange-format),
so results chain together and end up as one report or one BCF file.

## Install

The installer copies every skill into the skills folder of each AI agent it finds on
your machine (falls back to Claude Code), then tells you to restart the agent. Run it
again to update. Full details, uninstall and per-tool notes: [docs/installation.md](docs/installation.md).

| Tool | Easiest install | Skills folder (user / project) |
|---|---|---|
| **Claude Code** | `/plugin marketplace add <owner>/bim-skills` then `/plugin install data@bim-skills` (or the installer with `--agent claude`) | `~/.claude/skills` / `.claude/skills` |
| **Claude.ai, Claude Desktop** | Download `<skill>.zip` from [Releases](../../releases), *Settings > Capabilities > Skills > Upload skill* | (uploaded) |
| **OpenAI Codex** (CLI, IDE, app) | installer `--agent codex` | `~/.agents/skills` / `.agents/skills` |
| **Gemini CLI** | installer `--agent gemini` | `~/.gemini/skills` / `.gemini/skills` |
| **GitHub Copilot** (CLI, VS Code agent) | installer `--agent copilot` | `~/.copilot/skills` / `.github/skills` |
| **Cursor** | installer `--agent cursor` | `~/.cursor/skills` / `.cursor/skills` |
| **OpenCode** | installer `--agent opencode` | `~/.config/opencode/skills` / `.opencode/skills` |
| **Other Agent Skills tools** | installer `--agent agents`, or copy skill folders | `~/.agents/skills` |

Options work the same in both installers:

```bash
# only two plugins, for Codex and Gemini, pinned to a release
curl -fsSL https://github.com/<owner>/bim-skills/releases/latest/download/install.sh \
  | bash -s -- --agent codex --agent gemini --plugin data --plugin coordination --version v0.2.0
```

```powershell
# into the current project (.claude\skills, .agents\skills, ...) for every agent
& ([scriptblock]::Create((irm https://github.com/<owner>/bim-skills/releases/latest/download/install.ps1))) -Agent all -Project
```

Scripts need [uv](https://docs.astral.sh/uv/getting-started/installation/), which installs
each script's dependencies (IfcOpenShell, IfcTester, openpyxl) on first run. Or use
Python 3.10+ with those packages installed.

## Try it in two minutes

```bash
git clone https://github.com/<owner>/bim-skills && cd bim-skills
uv run plugins/data/skills/ifc-query/scripts/ifc_summary.py examples/sample-model.ifc
uv run plugins/coordination/skills/model-health-check/scripts/model_health.py examples/sample-model.ifc
uv run plugins/coordination/skills/clash-detection/scripts/ifc_clash.py examples/sample-model.ifc \
    --a IfcBeam --b IfcDuctSegment --mode intersection
```

[examples/sample-model.ifc](examples/sample-model.ifc) is a small IFC4 building with
planted defects (a duct through a beam, a duplicated column, a missing fire rating, a
badly named wall, an orphan chair), so every check has something to find.

Then ask Claude things like:

* "Summarise `arch.ifc` and tell me what is wrong with the export."
* "Write an IDS requiring fire ratings on all walls and doors, then check `arch.ifc` against it."
* "Clash `arch.ifc`, `str.ifc` and `mep.ifc` with the standard matrix and give me a BCF per discipline."
* "Draft a post-appointment BEP for a 12-storey office project under ISO 19650."

## Quality bar

* Skills follow [docs/conventions.md](docs/conventions.md): precise descriptions,
  decision rules, exact commands, pitfalls, verification steps.
* Scripts are read-only by default, write new files, use SI units and documented exit codes.
* `scripts/validate_repo.py` checks manifests, frontmatter, links and script structure;
  `pytest` exercises every script on the sample model; CI runs both on every push.
* Facts about standards are summarised in our own words with clause references, never
  copied. Items we could not verify are marked as such in the skill.

## Contributing

New skills, fixes and real-world test models are welcome. Read
[CONTRIBUTING.md](CONTRIBUTING.md) and start from [templates/skill-template](templates/skill-template/SKILL.md).

## Disclaimer

These skills support professional judgement; they do not replace it. Check results
against your contract, the appointing party's requirements and local regulations.
Software and standard names belong to their owners; this project is not affiliated with
buildingSMART, Autodesk, Graphisoft, Trimble, McNeel, Speckle or BSI.

## License

[MIT](LICENSE)
