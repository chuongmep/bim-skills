# Grouping, status workflow and reports

## Grouping

Group results before assigning them. One design change usually fixes many clashes.

| Group by | When |
|---|---|
| Element (Item A or B) | one beam hit by many services: one fix |
| Level + grid location | area-based coordination sessions |
| Model / system | one team resolves its own clashes |
| Status | to review only New and Active |

Use Group Clashes > Group By (Level and Grid Intersection, Item, Model) or create manual
groups. Name groups after the decision: "Duct reroute below beam B-2/3, L1".

## Status workflow

| Status | Meaning | Who sets it |
|---|---|---|
| New | found in the latest run, never reviewed | Navisworks |
| Active | found before, still clashing | Navisworks |
| Reviewed | seen, assigned, fix pending | coordinator |
| Approved | accepted as-is (not a real issue, or agreed tolerance) | coordinator with the discipline lead |
| Resolved | no longer clashing in the latest run | Navisworks |

Rules: only Navisworks sets New, Active and Resolved. Write a comment whenever you set
Approved, so the reason survives the next run. Assign every Reviewed clash to a person
or discipline with a due date.

## Viewpoints

For each group save a viewpoint with: section box, only the clashing items in colour, the
rest transparent or hidden, and a redline note. Viewpoints export with HTML and XML
reports, and BCF tools can import them as topics with snapshots.

## Reports (Report tab up to 2026, Report window in 2027)

* **Contents**: tick Summary, Clash Point, Distance, Status, Assigned To, Comments,
  Item Path, Image and the smart tags you need (Item Name, Item Type, GUID).
* **Include clashes**: choose groups and statuses (typically New, Active, Reviewed).
* **Report type**: Current test, All tests (combined) or All tests (separate).
* **Format**:
  * XML: structured data for scripts (`navisworks_xml_to_issues.py`)
  * HTML (Tabular): readable table with images for the meeting pack
  * As viewpoints: saved viewpoints in the model for the walk-through
* Write the report into an empty folder: images are written next to it.

## From Navisworks to BCF and trackers

1. Export XML (with GUIDs).
2. `uv run https://raw.githubusercontent.com/chuongmep/bim-skills/v0.10.2/plugins/coordination/skills/navisworks-clash/scripts/navisworks_xml_to_issues.py report.xml --output clashes.json`
3. `clash-triage` for grouping and responsibilities.
4. BCF export (the `bcf-workflow` skill in the `data` plugin, if installed) or the
   clash status tracker CSV in the `coordination-meeting` skill.
