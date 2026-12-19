# coordination

Model QA/QC and coordination: model health, IDS validation, naming and completeness checks, clash detection and triage, coordination meetings and a scored report.

| Skill | What it does |
|---|---|
| [model-health-check](skills/model-health-check/SKILL.md) | Fifteen integrity checks on IFC models (header, schema, storeys, site), grouped by class on request |
| [ids-validation](skills/ids-validation/SKILL.md) | Validate IFC against IDS to console, JSON, HTML, BCF |
| [naming-convention-check](skills/naming-convention-check/SKILL.md) | Check names (or LongName, Tag, ...) of elements, types and spaces with regex rules |
| [parameter-completeness](skills/parameter-completeness/SKILL.md) | Information completeness against a requirements list, classification codes included |
| [qaqc-report](skills/qaqc-report/SKILL.md) | Merge all findings into one HTML/Markdown report scored by pattern, density or issue |
| [clash-detection](skills/clash-detection/SKILL.md) | Federation alignment check, then hard, clearance and duplicate clashes with coverage |
| [clash-matrix](skills/clash-matrix/SKILL.md) | Discipline pairs, tolerances and exclusions; BEP table from the config |
| [clash-triage](skills/clash-triage/SKILL.md) | Group clashes into issues, assign disciplines, flag structural review, locate by storey |
| [navisworks-clash](skills/navisworks-clash/SKILL.md) | Navisworks Clash Detective set-up and XML import |
| [coordination-meeting](skills/coordination-meeting/SKILL.md) | Agenda, issue review pack, decisions, actions and a clash tracker updated by key |
| [model-diff](skills/model-diff/SKILL.md) | Added, removed, changed, moved and rotated elements between two IFC versions |
| [rfi-writer](skills/rfi-writer/SKILL.md) | Clear RFIs and an RFI log with overdue and response-time statistics |
| [transmittal](skills/transmittal/SKILL.md) | Transmittals, document registers, a folder-versus-register check and a SHA-256 manifest |

* Commands: `/clash-run`, `/qaqc-check`
* Agents: `bim-auditor`, `clash-coordinator`

Install: `/plugin install coordination@bim-skills`. Roadmap: [docs/catalog.md](../../docs/catalog.md).
