---
name: model-diff
description: Compares two versions of a model to show what changed between issues - added, removed and changed elements by IFC GlobalId, changed names, types, storeys, property and quantity values and moved elements, with a script that writes a table, JSON or the shared issues JSON; plus how to keep GlobalIds stable on export, comparing Revit versions, and reviewing changes before accepting a new model into the federated set. Use when the user asks what changed between two IFC or model versions, checks a consultant's revised model, verifies that comments were addressed, or reports changes per issue. Not for clashes between disciplines (clash-detection) or a full QA check of one model (model-health-check).
---

# Model diff

## 1. Run it

```
uv run scripts/ifc_diff.py arch_v03.ifc arch_v04.ifc
uv run scripts/ifc_diff.py old.ifc new.ifc --class IfcWall --class IfcDoor --format json
uv run scripts/ifc_diff.py old.ifc new.ifc --format issues -o diff-issues.json
```

| Option | Use |
|---|---|
| `--class` | Limit to classes (subclasses included); default all `IfcProduct` |
| `--no-psets` | Skip property and quantity values: faster on big models |
| `--tolerance` | Placement tolerance in metres (default 0.001) |
| `--format issues` | Shared issues JSON for `qaqc-report` and BCF export (`bcf-workflow`) |

Exit code 0 means no differences, 1 differences found, 2 a read error. The script reads
units from each file, so a mm and a m export of the same model compare correctly.

## 2. What it detects

| Change | Detected | Note |
|---|---|---|
| Added or removed elements | ✅ | By GlobalId |
| Class, Name, ObjectType, Tag, PredefinedType, Description | ✅ | |
| Type and container (storey, space) | ✅ | By name |
| Property and quantity values | ✅ | Type properties are included as inherited values |
| Moved elements | ✅ | Placement origin only |
| Shape changed in place (thicker wall, new opening) | ❌ | Compare quantities (`Qto_*`) or check visually |

## 3. Stable GlobalIds first

A diff is only meaningful when the same element keeps its GlobalId between exports.

* Revit: IFC GUIDs come from the element's UniqueId; keep the same exporter settings and
  option to store the IFC GUID in a parameter (check your exporter version).
* Archicad, Tekla and others keep GUIDs per element; deleting and redrawing creates a new
  one.
* If almost everything shows as removed and added, the export changed the GUIDs; fix the
  export before reviewing.

## 4. Review a revised model

1. Run the diff against the last accepted version.
2. Check that the changes match the transmittal or the issue list (`transmittal`,
   `bcf-workflow`); unexpected removals are the first thing to question.
3. Confirm requested fixes: closed issues should show the expected changes.
4. Re-run model checks on the new version (`model-health-check`, `ids-validation`).
5. Record the summary (added, removed, changed by class) with the model's acceptance.

## Units

* The script converts placements to metres; property and quantity values are compared as
  stored, so a changed export unit shows every length quantity as changed.
* General unit checks: `cad-interop`.

## Resources

Libraries, SDKs, samples and tools: [references/resources.md](references/resources.md).
