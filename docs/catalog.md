# Catalog and roadmap

There is one plugin per work area.

| Plugin | Released | Planned |
|---|---|---|
| **modeling** | 3dsmax, allplan, archicad, autocad, blender, bonsai-blenderbim, bricscad-bim, cad-interop, civil3d, formit, freecad, microstation-openroads, revit-documentation, revit-families, revit-model-health, revit-modeling, shared-coordinates, sketchup, tekla-structures, vectorworks | lod-loin-guide, template-setup, scan-to-bim, point-cloud-processing |
| **design** | ai-render, computational-design, grasshopper, illustrator, indesign, photoshop, render-engines, rhino-inside-revit, rhino-modeling, ui-ux-design, web-ui-components | design-brief, area-calculation, building-codes, site-analysis, accessibility-design, generative-design, autodesk-forma |
| **planning** | delay-analysis, ms-project, primavera-p6, schedule-quality-check, schedule-updating, scheduling-fundamentals, scheduling-tools | asta-powerproject, synchro-4d, linear-scheduling, resource-loading, schedule-risk-analysis |
| **management** | iso-19650, bep-builder, eir-air-oir, midp-tidp, naming-convention, uniclass-omniclass, vietnam-bim | cde-platforms, bim-scope-fee, bim-manual |
| **coordination** | model-health-check, ids-validation, naming-convention-check, parameter-completeness, qaqc-report, clash-detection, clash-matrix, clash-triage, navisworks-clash, coordination-meeting | model-diff, solibri-checking, issue-platforms, rfi-writer, transmittal |
| **data** | ifc, ids-authoring, bcf-workflow, sqlite-bim, powerbi-bim, databricks-bim | speckle, schedule-excel-roundtrip |
| **analysis** | embodied-carbon, energy-modeling, daylight-solar, green-certification, structural-analysis-exchange, mep-calculations | cfd-airflow, acoustics, fire-egress, wind-comfort |
| **construction** | quantity-takeoff, cost-estimation, 4d-scheduling, site-logistics, field-bim, progress-tracking, as-built-verification | safety-planning, prefabrication-dfma, handover-commissioning |
| **operations** | cobie-handover, fm-asset-data, maintenance-planning, digital-twin-architecture, iot-integration, brick-haystack, space-management | energy-management, aim-maintenance, smart-building-analytics |
| **civil** | alignment-corridor, bridge-bim, earthworks, gis-bim, ifc-infrastructure | drainage-utilities, rail-bim, tunnel-bim, survey-data |
| **programming** | revit-api, rhino-api, autocad-api, civil3d-api, navisworks-api | aps-api (auth, data management, model derivative, viewer, design automation, ACC), dynamo, pyrevit, tekla-api, archicad-api |
| **infrastructure** | ai-security, backup-security, cde-administration, devops-ci-cd, help-desk, it-governance, it-support, license-management, software-deployment, workstation-standards | network-vpn, identity-access, it-asset-inventory |
| **digital** | ai-in-aec, digital-strategy, innovation-proposal, knowledge-management, llm-bim-agents, low-code-automation, tech-radar-aec, technology-adoption, training-program | reality-capture-ai, robotics-construction, digital-kpi-dashboard |
| **documents** | diagrams, document-writer, email-writer, meeting-notes, presentation-deck, spreadsheet-builder, technical-writing, test-documentation, translation-glossary | template-builder, document-review |
| **hr** | hr-policy, onboarding-offboarding, performance-review, recruitment | compensation-benefits, employee-engagement, workforce-planning |
| **marketing** | ai-voice-audio, content-marketing, marketing-plan, programmatic-video, video-production | tender-marketing, event-marketing, brand-guidelines |

**Where a new skill goes:** by work area. Authoring a model in any tool goes in `modeling`
(one skill per tool); code against a tool's API goes in `programming`
(one skill per API, details in `references/`);
a Power BI dashboard goes in `data`. General-purpose skills, such as documents and slides,
go in `documents` and must not depend on any one domain. `planning` is project
scheduling (P6, MS Project); `management` is ISO 19650 information management. `civil` is civil/infrastructure
engineering; `infrastructure` is IT infrastructure (DevOps, support, help desk).

Want one of these sooner, or something missing? Open a skill request issue.
