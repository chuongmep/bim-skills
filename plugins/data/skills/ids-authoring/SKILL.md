---
name: ids-authoring
description: "Writes buildingSMART IDS (Information Delivery Specification, .ids) files that define machine-checkable information requirements - applicability and requirement facets for entity, attribute, property, classification, material and partOf, with value restrictions (pattern, enumeration, range). Use when the user wants to turn EIR/LOIN requirements or a property checklist into an IDS, edit or fix an IDS file, or explain what an IDS specification checks. Not for running an IDS against a model (ids-validation) or JSON property checklists (parameter-completeness)."
license: MIT
compatibility: "Scripts need uv and Python 3.10+; dependencies install on first run."
---

# IDS authoring

An IDS turns a sentence like *"every external wall must have a fire rating of the form
REI nn"* into XML that any IDS-compliant checker (IfcTester, Solibri, BIMcollab Zoom,
usBIM, Dalux and others) can run. This skill writes the IDS. To *run* it against a
model, use the `ids-validation` skill in the coordination plugin.

## Workflow

1. **Collect requirements** as a table: which elements (applicability), what must be
   true (requirements), at which milestone. Sources are usually the EIR/AIR, the LOIN
   table or a BEP appendix.
2. **Write the JSON spec** (compact format, see below) and show it to the user.
3. **Build the IDS**. The script checks it against the official IDS 1.0 XSD:

   ```bash
   uv run scripts/ids_from_spec.py requirements.json -o requirements.ids
   uv run scripts/ids_from_spec.py existing.ids --check        # XSD check only, exit 1 if invalid
   ```

   `--check` is a shortcut for the same XSD check as `ids-validation`
   (`ids_validate.py --check-ids`, same exit codes); validation against models lives there.

4. **Test it** on a known-good and a known-bad model (`ids-validation`). Most IDS bugs
   are wrong data types or Pset names, and they show up as 100% failures.

## JSON spec format

See [assets/ids-spec.json](assets/ids-spec.json) for a full example.

```json
{
  "title": "Architecture model - Stage 4",
  "specifications": [
    {
      "name": "Walls carry fire rating",
      "identifier": "ARC-001",
      "ifc_version": ["IFC4"],
      "occurs": "optional",
      "applicability": [{"entity": "IfcWall"}, {"property": "Pset_WallCommon.IsExternal", "datatype": "IfcBoolean", "value": "TRUE"}],
      "requirements": [
        {"property": "Pset_WallCommon.FireRating", "datatype": "IfcLabel", "value": {"pattern": "REI [0-9]+"}}
      ]
    }
  ]
}
```

| Facet | JSON | Notes |
|---|---|---|
| Entity | `{"entity": "IfcDoor", "predefined_type": "DOOR"}` | Applicability almost always starts with one |
| Attribute | `{"attribute": "Name", "value": {...}}` | `Name`, `Description`, `ObjectType`, `Tag`, `LongName` |
| Property | `{"property": "Pset.Name", "datatype": "IfcLabel", "value": ...}` | Always give `datatype`, in IFC type names |
| Classification | `{"classification": "Uniclass 2015", "value": {"pattern": "Pr_.*"}}` | System and/or code |
| Material | `{"material": "Concrete"}` or `{"material": null}` | `null` = any material assigned |
| Part of | `{"part_of": "IfcBuildingStorey", "relation": "IFCRELCONTAINEDINSPATIALSTRUCTURE"}` | Containment, aggregation, grouping, nesting |

Every requirement facet takes `"cardinality"`: `required` (default), `optional` (if
present it must match) or `prohibited`. A specification takes `"occurs"`: `optional`
(default, check matching elements if any), `required` (at least one must exist) or
`prohibited` (none may exist, for example "no proxies").

Value forms: exact string, `{"pattern": regex}`, `{"enumeration": [...]}`,
`{"min": x, "max": y}` (also `min_exclusive`/`max_exclusive`), `{"length": n}`,
`{"min_length": n, "max_length": n}`.

## Pitfalls (they cause most "everything fails" reports)

* **Data types must match the model.** `FireRating` is `IfcLabel`, `IsExternal` is
  `IfcBoolean`, `ThermalTransmittance` is `IfcThermalTransmittanceMeasure`. A wrong type
  fails every element. Use the table in the `ifc` skill's
  `references/common-psets.md`.
* **Patterns are XML Schema regex**: implicitly anchored, no `^`/`$`, no lookarounds,
  use `[0-9]` rather than relying on `\d` across tools.
* **Booleans** are the uppercase strings `TRUE`/`FALSE`. The buildingSMART IDS test cases
  fail lower-case booleans, even though IfcTester accepts them. The script upper-cases
  `true`/`false` (and JSON `true`/`false`) when `datatype` is `IfcBoolean`.
* **Numeric restrictions** (`min`/`max`, numeric enumerations) on any single-number
  `*Measure` type (`IfcPowerMeasure`, `IfcMassMeasure`, `IfcPlaneAngleMeasure` ...) are
  written with an `xs:double` base.
* **Numeric values are in SI units** (metres, m²), whatever the model unit.
* **Property sets from Revit exports** are often named after the parameter group
  (`Dimensions`, `Identity Data`) unless a mapping file was used. Require the standard
  Pset and fix the export mapping (`ifc`), do not chase tool-specific names.
* `ifc_version` must include the schema of the delivered model (`IFC2X3`, `IFC4`, `IFC4X3_ADD2`).

## Hand-editing XML

If you must write XML directly, keep the IDS 1.0 namespace
`http://standards.buildingsmart.org/IDS` and validate with `--check`. Reference:
<https://github.com/buildingSMART/IDS> (schema, documentation, test cases).

## Units

* Write numeric values in IDS in SI units (metres, square metres), as the IDS standard
  expects, and confirm your checker converts the model's units: otherwise a 3000 mm wall
  fails a `3.0` length check.
* For ranges, allow for rounding of exported values.

## Resources

Libraries, SDKs, samples and tools: [references/resources.md](references/resources.md).
