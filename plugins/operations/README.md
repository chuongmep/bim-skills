# operations

Operations and facility management with BIM: COBie handover and checking, FM asset registers from IFC, maintenance planning and PPM schedules, digital twin architecture and platform scoring, IoT and BMS integration with timeseries quality checks, Brick and Haystack semantic models (IFC to Brick, SHACL validation), and space management with utilisation analysis.

| Skill | What it does | Scripts |
|---|---|---|
| [cobie-handover](skills/cobie-handover/SKILL.md) | COBie 2.4 worksheets from IFC with a Gaps list (missing values, duplicates, cross-references, attribute keys), checks for any COBie workbook, COBie 2.4 versus V3 | `cobie_extract.py`, `cobie_check.py` |
| [fm-asset-data](skills/fm-asset-data/SKILL.md) | Which assets, hierarchy and criticality, tagging (Revit Tag is the ElementId), asset register and checks from IFC, CMMS import | `asset_register.py` |
| [maintenance-planning](skills/maintenance-planning/SKILL.md) | Strategy selection (P-F interval, RCM), levelled 52-week PPM schedule, lifecycle replacement forecast with NPV and phased backlog, KPIs, ISO 55001 / 41001 | `ppm_schedule.py`, `replacement_forecast.py` |
| [digital-twin-architecture](skills/digital-twin-architecture/SKILL.md) | Use cases, latency and sizing, reference architecture, platform scoring with must-criteria and sensitivity, PoC with exit test, governance, roadmap | `twin_scoring.py` |
| [iot-integration](skills/iot-integration/SKILL.md) | BMS and IoT protocols, gateways, BMS point-list and EDE parsing, timeseries quality, sensor accuracy, BACnet/SC and OT security | `bms_points.py`, `ts_quality.py` |
| [brick-haystack](skills/brick-haystack/SKILL.md) | Brick 1.3-1.5 (REC), Haystack 4 and 5, 223P status, IFC to Brick, SHACL validation of your own entities, SPARQL | `ifc_to_brick.py`, `brick_validate.py` |
| [space-management](skills/space-management/SKILL.md) | Space inventory with area basis and checks from IFC, CAFM, utilisation (frequency, occupancy, P90), moves | `space_inventory.py`, `utilisation.py` |

QA scripts can write `bim-skills/issues@1` JSON (`--format issues`) for the BCF tool.

Install: `/plugin install operations@bim-skills`.
