# operations

Operations and facility management with BIM: COBie handover, FM asset registers from IFC, maintenance planning, digital twin architecture, IoT and BMS integration, Brick and Haystack semantic models (IFC to Brick), and space management.

| Skill | What it does | Script |
|---|---|---|
| [cobie-handover](skills/cobie-handover/SKILL.md) | COBie 2.4 worksheets (with Attribute) from IFC, gaps (missing values and areas, duplicate names, durations), Pset mapping | `cobie_extract.py` |
| [fm-asset-data](skills/fm-asset-data/SKILL.md) | Asset information requirements, tagging, asset register from IFC, CMMS import | `asset_register.py` |
| [maintenance-planning](skills/maintenance-planning/SKILL.md) | Strategies by criticality, task libraries, schedules, lifecycle replacement forecast with NPV, KPIs | `replacement_forecast.py` |
| [digital-twin-architecture](skills/digital-twin-architecture/SKILL.md) | Use cases, maturity, reference architecture, platform scoring template and PoC, governance, roadmap | `assets/platform-scoring.csv` |
| [iot-integration](skills/iot-integration/SKILL.md) | BMS and IoT protocols, gateways, BMS point-list parsing, data quality, OT security | `bms_points.py` |
| [brick-haystack](skills/brick-haystack/SKILL.md) | Brick (1.4 / REC), Haystack and 223P, IFC to Brick, points, SHACL and SPARQL | `ifc_to_brick.py` |
| [space-management](skills/space-management/SKILL.md) | Measurement standards, space inventory and checks from IFC, CAFM, utilisation, moves | `space_inventory.py` |

Install: `/plugin install operations@chuongmep-aec-skills`.
