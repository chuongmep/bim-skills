---
name: ids-authoring
description: "Writes buildingSMART IDS (Information Delivery Specification, .ids) files that define machine-checkable information requirements - applicability and requirement facets for entity, attribute, property, classification, material and partOf, with value restrictions (pattern, enumeration, range), and lints an IDS for unknown entities, non-standard Psets and wrong datatypes. Use when the user wants to turn EIR/LOIN requirements or a property checklist into an IDS, edit, review or fix an IDS file, or explain what an IDS specification checks. Not for running an IDS against a model (ids-validation) or JSON property checklists (parameter-completeness)."
license: MIT
compatibility: "Scripts need uv and Python 3.10+; dependencies install on first run."
---

# IDS authoring

> **Directory build.** The scripts and code templates of this skill are not bundled here; the commands below run them from chuongmep/bim-skills at `v0.10.2`. Installing from GitHub (`/plugin marketplace add chuongmep/bim-skills`) keeps them in the plugin.

An IDS turns a sentence like *"every external wall must have a fire rating of the form
REI nn"* into XML that any IDS-compliant checker (IfcTester, Solibri, BIMcollab Zoom,
usBIM, Dalux and others) can run. This skill writes the IDS. To *run* it against a
model, use the `ids-validation` skill in the coordination plugin.

## Workflow

1. **Collect requirements** as a table: which elements (applicability), what must be
   true (requirements), at which milestone. Sources are usually the EIR/AIR, the LOIN
   table or a BEP appendix.
2. **Write the JSON spec** (compact format, see below) and show it to the user.
3. **Build the IDS**. The script lints the meaning, then checks the XML against the
   official IDS 1.0 XSD. It refuses to write a file with lint errors:

   ```bash
   uv run https://raw.githubusercontent.com/chuongmep/bim-skills/v0.10.2/plugins/data/skills/ids-authoring/scripts/ids_from_spec.py requirements.json -o requirements.ids
   uv run https://raw.githubusercontent.com/chuongmep/bim-skills/v0.10.2/plugins/data/skills/ids-authoring/scripts/ids_from_spec.py existing.ids --lint                 # someone else's IDS
   uv run https://raw.githubusercontent.com/chuongmep/bim-skills/v0.10.2/plugins/data/skills/ids-authoring/scripts/ids_from_spec.py existing.ids --lint --format json   # bim-skills/issues@1
   uv run https://raw.githubusercontent.com/chuongmep/bim-skills/v0.10.2/plugins/data/skills/ids-authoring/scripts/ids_from_spec.py existing.ids --check                # XSD only (as ids-validation)
   ```

   XSD-valid only means well-formed IDS: `IfcWal`, `FireRatin` or `IsExternal` typed
   `IfcLabel` all pass the XSD. The lint checks, for every `ifc_version`, that entities,
   partOf entities and attributes exist, that `Pset_`/`Qto_` sets and their properties are
   standard (did-you-mean on typos), that `datatype` matches the standard one, that booleans
   are lowercase and that patterns are valid XSD regex; it warns on a missing `datatype`, a
   standard set that does not apply to the entity (`Pset_WallCommon` on a door), unknown
   PredefinedType, `^`/`$` in patterns and applicability without an entity. Exit 1 on lint
   errors. Unknown JSON keys (`predefinedType`, `values`) are refused with exit 2.

4. **Test it** on a known-good and a known-bad model (`ids-validation`). A specification
   that fails 100% of elements is almost always a wrong datatype, Pset name or applicability.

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
      "applicability": [{"entity": "IfcWall"}, {"property": "Pset_WallCommon.IsExternal", "datatype": "IfcBoolean", "value": "true"}],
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

## Pitfalls

They cause most "everything fails" or "nothing is checked" reports.

* **Data types must match the model.** `FireRating` is `IfcLabel`, `IsExternal` is
  `IfcBoolean`, `ThermalTransmittance` is `IfcThermalTransmittanceMeasure`; a wrong type
  fails every element (`--lint` catches it for standard Psets).
* **A property in applicability only selects elements that have it.** `IsExternal = true`
  in applicability silently skips walls with no `IsExternal` at all; require the property
  in a separate specification so missing values are reported.
* **`partOf` with `IFCRELCONTAINEDINSPATIALSTRUCTURE`** does not match elements that are
  only referenced (`IfcRelReferencedInSpatialStructure`) or are parts of an assembly.
* **Property facets see inherited type values**: a requirement on occurrences passes when
  only the type carries the property. That is usually right; say so to whoever reads the
  report.
* **Patterns are XML Schema regex**: implicitly anchored, no `^`/`$`, `\b`, lazy quantifiers
  (`.*?`) or lookarounds; use `[0-9]` rather than `\d` across tools.
* **Booleans** are lowercase `true`/`false` (or `0`/`1`); uppercase is invalid, and IfcTester
  0.8 even reads `FALSE` as true
  ([IDS 1.0 data types](https://github.com/buildingSMART/IDS/blob/v1.0.0/Documentation/DataTypes.md),
  last verified: 2026-12-19). The script writes lowercase when `datatype` is `IfcBoolean`.
* **Numeric restrictions** (`min`/`max`, numeric enumerations) on single-number
  `*Measure` types are written with an `xs:double` base; numbers are SI (see Units).
* **Revit property sets** are often named after the parameter group (`Dimensions`,
  `Identity Data`) unless a mapping file was used. Require the standard Pset and fix the
  export mapping (`ifc`); do not chase tool-specific names.
* `ifc_version` must include the schema of the delivered model (`IFC2X3`, `IFC4`,
  `IFC4X3_ADD2`), or the specification is skipped or fails.

## Limits

* IDS 1.0 (final standard since June 2024; no later version published, last verified:
  2026-12-17) cannot express rules across elements (unique Mark, door in a fire wall),
  counts per storey, geometry or clearances, comparisons between two properties, or OR
  between requirements. Use a rule-based checker or a script (`ids-validation`,
  `model-health-check`) for those.
* The lint uses IfcOpenShell's schema and Pset templates. It cannot check custom property
  sets, classification systems or materials, nor whether a requirement is the right one for
  the project.
* Checkers differ on edge cases (measure units, regex dialect). Before
  issuing an IDS, run the buildingSMART IDS-Audit-tool
  (<https://github.com/buildingSMART/IDS-Audit-tool>) on it and test with the checker the
  recipient will use.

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
