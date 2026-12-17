# coordination

Model QA/QC and coordination: model health, IDS validation, naming and completeness checks, clash detection and triage, coordination meetings and a scored report.

| Skill | What it does |
|---|---|
| [model-health-check](skills/model-health-check/SKILL.md) | Thirteen health checks on IFC models, schema validity included |
| [ids-validation](skills/ids-validation/SKILL.md) | Validate IFC against IDS to console, JSON, HTML, BCF |
| [naming-convention-check](skills/naming-convention-check/SKILL.md) | Check element, type and space names with regex rules |
| [parameter-completeness](skills/parameter-completeness/SKILL.md) | Information completeness against a requirements list |
| [qaqc-report](skills/qaqc-report/SKILL.md) | Merge all findings into one scored HTML/Markdown report |
| [clash-detection](skills/clash-detection/SKILL.md) | Hard (with a collision pass), clearance and duplicate clashes across federated IFC |
| [clash-matrix](skills/clash-matrix/SKILL.md) | Discipline pairs, tolerances and exclusions |
| [clash-triage](skills/clash-triage/SKILL.md) | Group clashes into issues by element or grid cell, assign disciplines |
| [navisworks-clash](skills/navisworks-clash/SKILL.md) | Navisworks Clash Detective set-up and XML import |
| [coordination-meeting](skills/coordination-meeting/SKILL.md) | Agenda, issue review pack, decisions, actions and a clash tracker updated by key |
| [model-diff](skills/model-diff/SKILL.md) | Added, removed and changed elements between two IFC versions |
| [rfi-writer](skills/rfi-writer/SKILL.md) | Clear RFIs and an RFI log with responses and impacts (templates) |
| [transmittal](skills/transmittal/SKILL.md) | Transmittals, document registers and a folder-versus-register check |

* Commands: `/clash-run`, `/qaqc-check`
* Agents: `bim-auditor`, `clash-coordinator`

Install: `/plugin install coordination@chuongmep-aec-skills`. Roadmap: [docs/catalog.md](../../docs/catalog.md).
