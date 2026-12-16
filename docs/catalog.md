# Catalog and roadmap

There is one plugin per work area. Status key: ✅ released · 📋 planned.

| Plugin | Released | Planned |
|---|---|---|
| **modeling** | ✅ bonsai-blenderbim | 📋 modeling-architecture, modeling-structure, modeling-mep, family-creation, template-setup, lod-loin-guide, revit-model-health, drawing-production, shared-coordinates, cad-interop, tekla-modeling, archicad-gdl, scan-to-bim, point-cloud-processing |
| **design** | ✅ grasshopper, rhino-inside-revit, computational-design | 📋 render-engines, ai-render, design-brief, area-calculation, building-codes, site-analysis, accessibility-design, generative-design, autodesk-forma |
| **planning** | ✅ iso-19650, bep-builder, eir-air-oir, midp-tidp, naming-convention, uniclass-omniclass, vietnam-bim | 📋 4d-scheduling, cost-estimation, quantity-takeoff, cde-platforms, bim-scope-fee, bim-manual |
| **coordination** | ✅ model-health-check, ids-validation, naming-convention-check, parameter-completeness, qaqc-report, clash-detection, clash-matrix, clash-triage, navisworks-clash, coordination-meeting | 📋 model-diff, solibri-checking, issue-platforms, rfi-writer, transmittal |
| **data** | ✅ ifc-fundamentals, ifc-query, ifc-edit, ifc-create, ifc-export-mapping, ids-authoring, bcf-workflow, cobie-handover, sqlite-bim, powerbi-bim, databricks-bim | 📋 speckle, digital-twin-architecture, iot-integration, fm-asset-data, brick-haystack, schedule-excel-roundtrip |
| **programming** | ✅ revit-addin-scaffold, revit-api-csharp, revit-lookup, revit-testing, rhinocommon, rhino-mcp | 📋 pyrevit, dynamo, revit-mcp, aps (auth, data management, model derivative, viewer, design automation, ACC), tekla-open-api, archicad-python-api |
| **documents** | ✅ document-writer, presentation-deck, spreadsheet-builder, email-writer, diagrams, translation-glossary | 📋 template-builder, document-review |
| **innovation** | – | 📋 ai-in-aec, llm-bim-agents, digital-strategy, innovation-proposal, tech-radar-aec, low-code-automation |

**Where a new skill goes:** use the work area the user is in, not the tool they use.
Examples: a Revit modelling rule goes in `modeling`, Revit API code in `programming`,
and a Power BI dashboard in `data`. General-purpose skills, such as documents and slides,
go in `documents` and must not depend on any one domain.

Want one of these sooner, or something missing? Open a skill request issue.
