---
name: model-diff
description: "Compares two versions of an IFC model to show what changed between issues: added, removed, changed, moved and rotated elements by GlobalId (or by tag or name and placement when GlobalIds were regenerated), as a table, JSON or issues JSON. Use when the user asks what changed between two IFC or model versions, checks a consultant's revised model, verifies that comments were addressed, or reports changes per issue. Not for clashes between disciplines (clash-detection) or a full QA check of one model (model-health-check)."
license: MIT
compatibility: "Scripts need uv and Python 3.10+; dependencies install on first run."
---

# Model diff

> **Directory build.** The scripts and code templates of this skill are not bundled here; the commands below run them from chuongmep/bim-skills at `v0.10.2`. Installing from GitHub (`/plugin marketplace add chuongmep/bim-skills`) keeps them in the plugin.

## 1. Run it

```
uv run https://raw.githubusercontent.com/chuongmep/bim-skills/v0.10.2/plugins/coordination/skills/model-diff/scripts/ifc_diff.py arch_v03.ifc arch_v04.ifc
uv run https://raw.githubusercontent.com/chuongmep/bim-skills/v0.10.2/plugins/coordination/skills/model-diff/scripts/ifc_diff.py old.ifc new.ifc --class IfcWall --class IfcDoor --format json
uv run https://raw.githubusercontent.com/chuongmep/bim-skills/v0.10.2/plugins/coordination/skills/model-diff/scripts/ifc_diff.py old.ifc new.ifc --format issues -o diff-issues.json
```

| Option | Use |
|---|---|
| `--class` | Limit to classes (subclasses included); default all `IfcProduct` |
| `--no-psets` | Skip property and quantity values: faster on big models |
| `--tolerance` | Placement and bounding-box tolerance in metres (default 0.001) |
| `--geometry` | Also compare world bounding-box sizes: catches shapes changed in place (slower) |
| `--angle-tolerance` | Rotation tolerance in radians (default 0.001) |
| `--match-by` | `guid` (default), `tag` (class + Tag, the Revit element id) or `name-placement` (class + Name + origin to the mm) when GlobalIds were regenerated |
| `--format issues` | Shared issues JSON for `qaqc-report` and BCF export (`bcf-workflow`) |

Exit code 0 means no differences, 1 differences found, 2 a read error or a `--class`
that is not an IFC class of the schema (typo). A GlobalId used by two elements of one file
also gives 1: only one of them could be compared (named on stderr). Issues carry a
stable `data.key` (change kind + GlobalId), so BCF topics follow the element across rounds. The script reads
units from each file, so a mm and a m export of the same model compare correctly. The
table starts with a count per class (added / removed / changed) and the share of
GlobalIds that match.

## 2. What it detects

| Change | Detected | Note |
|---|---|---|
| Added or removed elements | ✅ | By GlobalId |
| Class, Name, ObjectType, Tag, PredefinedType, Description | ✅ | |
| Type and container (storey, space) | ✅ | By name |
| Property and quantity values | ✅ | Type properties are included as inherited values |
| Moved elements | ✅ | Placement origin |
| Rotated elements | ✅ | Placement X and Z axes |
| Lost or gained geometry (no representation) | ✅ | With `--geometry` also a shape that fails in one version only |
| Shape changed in place (thicker wall, longer beam) | with `--geometry` | Bounding-box size; also compare `Qto_*` quantities |
| Shape changed inside the same box (new opening) | ❌ | Compare `Qto_*` net quantities or check visually |

## 3. Stable GlobalIds first

A diff is only meaningful when the same element keeps its GlobalId between exports.

* Revit: IFC GUIDs come from the element's UniqueId, so the same element keeps its GUID.
  GUIDs change when elements are deleted and redrawn (or copied from another model), when
  *Split walls, columns, ducts by level* is on (each part gets a new GUID), when the
  exporter version or settings change between issues, and when parts or assemblies are
  rebuilt (exporter details unverified). Storing the IFC GUID in a parameter helps trace
  them. Before reviewing, diff one element you know did not change.
* When fewer than half of the GlobalIds match, the script warns that the export
  regenerated them. Fix the export if you can; otherwise rerun with `--match-by tag` (if
  the Tag holds a stable element id) or `--match-by name-placement`, and report the match
  method with the result. Elements whose key is not unique (two with the same name and
  origin) stay unmatched.
* Archicad, Tekla and others keep GUIDs per element; deleting and redrawing creates a new
  one.

## 4. Review a revised model

1. Run the diff against the last accepted version.
2. Check that the changes match the transmittal or the issue list (`transmittal`,
   `bcf-workflow`); unexpected removals are the first thing to question.
3. Confirm requested fixes: closed issues should show the expected changes.
4. Re-run model checks on the new version (`model-health-check`, `ids-validation`).
5. Record the summary (added, removed, changed by class) with the model's acceptance.

This skill is the home of version-to-version comparison. `bim-data-analysis` (`diff`
chart) and `sqlite-bim` (`ATTACH` two databases) only chart or query the result.

## Units

* Placements are converted to metres, and `Qto_*` quantities to SI with each quantity's
  own unit (length, area, volume, mass), so an export that switched mm to m does not show
  every quantity as changed. Other property values are compared as stored.
* Elements whose placement cannot be resolved (for example `IfcGridPlacement`) get no
  placement comparison instead of stopping the run.

## Limits

* No shape comparison inside the same bounding box (a new opening, a changed profile with
  the same extents): compare `Qto_*` net quantities or look.
* No relationship diff: hosts and voids, system membership, aggregation and
  classification references are not compared.
* Custom property values are compared as stored; a unit change in the exporter shows as
  a change on every element.
* IFC only: native files (RVT, PLN, DGN) need the authoring tool's own compare, or two
  IFC exports with the same settings.
* `name-placement` and `tag` matching are heuristics; a renamed and moved element looks
  removed and added.

## Pitfalls

* Almost everything removed and added means the export regenerated GlobalIds (section 3).
  Fix the export instead of reviewing the diff.
* "Moved" and "rotated" use the placement only: a shape changed inside the same bounding
  box is not reported. Add `--geometry` and compare `Qto_*` net quantities.
* Type and container are compared by name: renaming a storey or a type reports every
  element on it as changed. Check the name change first, then filter it out.

## Resources

Related tools (Revit version tracking, delta formats): [references/resources.md](references/resources.md).
