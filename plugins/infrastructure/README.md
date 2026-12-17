# infrastructure

IT infrastructure for AEC offices: DevOps and CI/CD, IT support for BIM/CAD workstations, help desk, software deployment, licence management, CDE administration, workstation standards, and backup and security.

| Skill | What it does | Script |
|---|---|---|
| [ai-security](skills/ai-security/SKILL.md) | Secures AI tools and agents: data rules, vendor review, agent permissions, incidents | `ai_register_check.py` |
| [backup-security](skills/backup-security/SKILL.md) | Protects project data in an AEC office | – |
| [cde-administration](skills/cde-administration/SKILL.md) | Administers common data environment and collaboration platforms | `cde_access_review.py` |
| [devops-ci-cd](skills/devops-ci-cd/SKILL.md) | Sets up source control and CI/CD for an AEC firm's in-house code | – |
| [help-desk](skills/help-desk/SKILL.md) | Runs a service desk process | `sla_report.py` |
| [it-support](skills/it-support/SKILL.md) | Troubleshoots workstations running BIM and CAD software (Revit, AutoCAD, Civil 3D, Navisworks, MicroStation, Archicad, Tekla, SketchUp) | `addin_inventory.py` |
| [it-governance](skills/it-governance/SKILL.md) | Decision rights, IT policies, change management, risk register, compliance, KPIs | `risk_register_check.py` |
| [license-management](skills/license-management/SKILL.md) | Manages design software licences as software asset management | `licence_usage_report.py` |
| [prompt-injection-scan](skills/prompt-injection-scan/SKILL.md) | Scans incoming files (IFC, BCF, Office, PDF, e-mail, text) for prompt injection before an agent reads them | `scan_injection.py` |
| [software-deployment](skills/software-deployment/SKILL.md) | Packages and mass-deploys design software on Windows | `addin_inventory.py` |
| [workstation-standards](skills/workstation-standards/SKILL.md) | Defines hardware and OS baselines for BIM, CAD, rendering and visualisation workstations | – |

Every skill has a `## Limits` section (what it cannot do and how accurate it is); every
skill also ships output-quality test cases in `evals/evals.json`.

Install: `/plugin install infrastructure@bim-skills`.
