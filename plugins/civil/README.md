# civil

Civil and infrastructure BIM: IFC 4.3 alignments and facilities, GIS and georeferencing, alignments and corridors, bridges and earthworks. The IFC checks mirror the buildingSMART validation rules (ALB, ALS, GRF) so files can be checked offline before upload, and the checks write `bim-skills/issues@1` for triage and BCF.

| Skill | What it does | Scripts |
|---|---|---|
| [alignment-corridor](skills/alignment-corridor/SKILL.md) | Designs and checks road and rail alignments and corridors as data | `landxml_alignment.py`, `alignment_compare.py` |
| [bridge-bim](skills/bridge-bim/SKILL.md) | Models bridges with BIM along an alignment | `place_by_station.py` |
| [earthworks](skills/earthworks/SKILL.md) | Calculates and plans earthworks from surfaces | `cut_fill.py`, `mass_haul.py` |
| [gis-bim](skills/gis-bim/SKILL.md) | Georeferences BIM models and moves data between BIM and GIS | `georef_check.py`, `crs_probe.py` |
| [ifc-infrastructure](skills/ifc-infrastructure/SKILL.md) | Works with IFC 4.3 (ISO 16739-1:2024) for infrastructure | `ifc_alignment_info.py` |

Each skill with scripts has output-quality evals in `evals/evals.json`.

Install: `/plugin install civil@bim-skills`.
