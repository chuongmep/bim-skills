---
name: revit-families
description: "Builds and reviews Revit loadable families that flex, schedule and stay light - choosing the template and category, reference planes and constraints, type vs instance and shared parameters, formulas, nested and shared families, visibility and detail levels, subcategories and materials, IFC class per family, naming, type catalogues with a check script, and a flex-test checklist before publishing to the library. Use when the user creates, fixes or audits a Revit family, a type catalogue (.txt) or a family library. Not for system families and project modelling (revit-modeling), IFC export setups and mapping files (ifc) or family code via the API (revit-api)."
license: MIT
compatibility: "Scripts need uv and Python 3.10+; dependencies install on first run. Family steps need Autodesk Revit; the script reads exported type catalogs without it."
---

# Revit families

## 1. Plan before modelling

* **Category:** choose the template (`.rft`) for the real category, such as Doors,
  Mechanical Equipment or Generic Model. The category drives scheduling, tagging,
  visibility, IFC export and clash rules, and it is hard to change later.
* **Hosting:** decide between wall/face/ceiling-based and unhosted. Face-based families
  work on any face, including faces in links. Hosted families break when the host changes.
* **Parameters:** decide what varies per type (catalogue sizes) and what varies per
  instance (a mounting height, for example). Any parameter that tags or schedules must
  be a **shared** parameter from the project's shared parameter file.

## 2. Build it in the right order

1. **Reference planes:** draw them and name them (`Left`, `Right`, `Front`, `Back`,
   `Top`). Set *Is Reference* to Strong, Weak or Not a Reference on purpose.
2. **Dimensions:** dimension between the reference planes and label them with
   parameters. Lock geometry to planes, not to other geometry.
3. **Geometry:** add solids last, aligned and locked to the planes. Prefer extrusions
   and blends to complex sweeps.
4. **Flex after every step:** change each parameter to its minimum and maximum, then to
   zero where that is allowed.

## 3. Parameters and formulas

* Names follow the library standard, and units come from the parameter type (Length,
  Area...).
* Formulas use the parameter names exactly (case-sensitive). Examples:
  `if(Width < 900 mm, 1, 2)`, `Height * 0.5`. Use `not()`, `and()` and `or()` for
  Yes/No parameters.
* Use type catalogues for families with many sizes, so projects load only the sizes
  they need. Rules: the `.txt` has the same name as the `.rfa` and sits in the same
  folder; the first header cell is empty; each other header is
  `Name##TYPE##UNIT`, for example `,Width##LENGTH##MILLIMETERS,Height##LENGTH##MILLIMETERS`;
  save it as ANSI or UTF-16 ("Unicode") when names have non-ASCII characters.
  Check it before publishing:

  ```bash
  uv run scripts/catalog_check.py Door_Single.txt
  ```

  It flags bad headers, unknown units for length/area/volume/angle, duplicate
  parameter or type names, rows with the wrong number of columns, non-numeric values in
  numeric columns and a missing `.rfa` next to the file. Exit code 1 means findings.
* **IFC class:** set the built-in *Export Type to IFC As* and *Type IFC Predefined Type*
  on the type (instance overrides: *Export to IFC As*, *IFC Predefined Type*). Older
  libraries use the shared parameters `IfcExportAs` / `IfcExportType`; check which ones
  your exporter version reads (unverified per version). Mapping rules and syntax:
  `ifc`, references/export-mapping.md. Add the parameters the project's IDS needs.
* **Property sets:** the family only carries the parameters. Revit 2027+ maps them to
  property sets in *Export IFC > Modify Setup* (a saved property mapping setup that can
  be imported and exported); older versions use the user-defined property set text file
  (last verified: 2026-12).

## 4. Graphics and weight

* Coarse, Medium and Fine: show simple lines or boxes at Coarse and full geometry at
  Fine only. Use symbolic lines for plan symbols.
* Subcategories (for example `Frame`, `Panel`, `Clearance`), with materials given by
  parameter, so projects can control them.
* Nested families: make them **shared** only if the project must schedule or tag them
  separately.
* Keep the family light: no imported CAD, no unused nested families or materials, and
  purge before saving. Use as few voids and arrays as possible.

## Units

* Give each dimension parameter the right data type (Length, Area, Angle), not Number;
  Number has no unit and does not convert.
* A missing or wrong unit in a type catalogue header gives wrong sizes silently; run
  `catalog_check.py`.
* Test the family in a metric and an imperial project if it will be shared.

## 5. Publish checklist

* [ ] The category, hosting and origin (insertion point at the logical point) are right
* [ ] Every parameter flexes, and the formulas do not fail at their limits
* [ ] It looks right in plan, elevation and 3D at each detail level
* [ ] Shared parameters, IFC and classification values are present
* [ ] The name follows the standard (for example `Discipline_Category_Description_Variant`)
* [ ] The family is purged, the file is a reasonable size, and it was saved in the
      library's Revit version (families cannot be opened in older versions)
* [ ] Tested in a project: load, place, tag, schedule, then export to IFC

## Pitfalls

* **Wrong category:** the category drives schedules, tags, IFC and clash rules and is hard
  to change later; start from the template of the real category.
* **Geometry locked to geometry:** flexing then breaks or moves the wrong face; lock solids
  to named reference planes.
* **Formulas at their limits** fail at zero or at the extremes (division, negative
  lengths); flex each parameter to its minimum, maximum and zero.
* **Project parameters for data that tags:** only shared parameters can be tagged and
  scheduled across families.
* **Catalogue encoding:** a type catalogue saved as UTF-8 garbles non-ASCII names; save it
  as ANSI or UTF-16 and run `catalog_check.py`.
* **Saved in a newer Revit:** families cannot be opened in older versions; save in the
  library's version.

## Resources

Libraries, SDKs, samples and tools: [references/resources.md](references/resources.md).
