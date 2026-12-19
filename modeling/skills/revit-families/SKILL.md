---
name: revit-families
description: "Builds and checks Revit loadable families and type catalogues, with a catalogue check script. Use when the user creates or fixes a family that flexes wrong, sets reference planes, formulas, shared or nested parameters, detail-level visibility or the IFC export class, makes a heavy family lighter, writes a type catalogue (.txt), or publishes to a family library. Not for system families in a project (revit-modeling), IFC mapping files (ifc) or family code through the API (revit-api)."
license: MIT
compatibility: "Scripts need uv and Python 3.10+; dependencies install on first run. Family steps need Autodesk Revit; the script reads exported type catalogs without it."
---

# Revit families

> **Directory build.** The scripts and code templates of this skill are not bundled here; the commands below run them from chuongmep/bim-skills at `v0.10.2`. Installing from GitHub (`/plugin marketplace add chuongmep/bim-skills`) keeps them in the plugin.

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
* A **type** parameter's formula cannot use an **instance** parameter (Revit refuses it).
  **Reporting** parameters read a dimension (for example a host wall's thickness) but
  cannot drive geometry; use them only for formulas and schedules.
* Use type catalogues for families with many sizes, so projects load only the sizes
  they need. Rules: the `.txt` has the same name as the `.rfa` and sits in the same
  folder; the first header cell is empty; each other header is
  `Name##TYPE##UNIT`, for example `,Width##LENGTH##MILLIMETERS,Height##LENGTH##MILLIMETERS`;
  comma-separated with a decimal point (Excel in a European locale saves `;` and `2,5`);
  save it as ANSI or UTF-16 ("Unicode") when names have non-ASCII characters. Autodesk
  help does not state the encodings; UTF-8 with a BOM is reported to work, unverified
  (last verified: 2026-12-17). A column only sets a parameter that already exists in the
  family with that name and type; other columns are ignored without a warning.
  Check it before publishing:

  ```bash
  uv run https://raw.githubusercontent.com/chuongmep/bim-skills/v0.10.2/plugins/modeling/skills/revit-families/scripts/catalog_check.py Door_Single.txt
  ```

  It flags bad headers, unknown units for length/area/volume/angle, duplicate
  parameter or type names, rows with the wrong number of columns (text with a comma needs
  double quotes), semicolon delimiters, decimal commas, non-numeric values in numeric
  columns, a file without type rows and a missing `.rfa` next to the file. Exit code 1 means findings;
  `--format issues` writes issues@1 for `qaqc-report`.
* **IFC class:** set the built-in *Export Type to IFC As* and *Type IFC Predefined Type*
  on the type (instance overrides: *Export to IFC As*, *IFC Predefined Type*). Older
  libraries use the shared parameters `IfcExportAs` / `IfcExportType`; check which ones
  your exporter version reads (unverified per version). Mapping rules and syntax:
  `ifc`, references/export-mapping.md. Add the parameters the project's IDS needs.
* **Property sets:** the family only carries the parameters. Revit 2026.3 and later map
  them to property sets in *Export IFC > Modify Setup* (a saved property mapping setup that
  can be imported and exported, still as text files); older versions use the user-defined
  property set text file (last verified: 2026-12-17).

## 4. Graphics and weight

* Coarse, Medium and Fine: show simple lines or boxes at Coarse and full geometry at
  Fine only. Use symbolic lines for plan symbols.
* Subcategories (for example `Frame`, `Panel`, `Clearance`), with materials given by
  parameter, so projects can control them.
* Nested families: make them **shared** only if the project must schedule or tag them
  separately. Only shared nested families appear in project schedules and tags and can
  carry their own IFC class; non-shared ones export as part of the parent.
* Set a target file size per category in the library standard (for example, a door
  under about 1 MB; an example, not a published norm) and check it in the publish list.
* Keep the family light: no imported CAD, no unused nested families or materials, and
  purge before saving. Use as few voids and arrays as possible.

## Units

* Give each dimension parameter the right data type (Length, Area, Angle), not Number;
  Number has no unit and does not convert. Test a shared family in a metric and an
  imperial project. General unit checks: `cad-interop`.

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

* **Geometry locked to geometry:** flexing then breaks or moves the wrong face; lock solids
  to named reference planes.
* **Formulas at their limits** fail at zero or at the extremes (division, negative
  lengths); flex each parameter to its minimum, maximum and zero.
* **Project parameters for data that tags:** a project parameter can be scheduled but not
  tagged; a tag, or one column over several families, needs a shared parameter (last
  verified: 2026-12-19, Revit help).
* **Garbled or missing types after loading a catalogue:** encoding, `;` delimiter or a
  decimal comma; run `catalog_check.py`.
* **Catalogue values that do nothing:** the column name or type does not match a family
  parameter exactly, and Revit ignores it silently.

## Limits

* The hosting (wall, face, ceiling, unhosted) is fixed by the template; changing it means
  rebuilding the family. *Family Category and Parameters* only offers categories that fit.
* A face-based instance whose host face in a link is deleted keeps its place but loses
  its host; Revit warns, and it must be re-hosted (*Pick New Host*).
* Families saved in a newer Revit never open in an older one; there is no save-back.
* `catalog_check.py` reads the `.txt` only. It cannot open the `.rfa`, so it cannot tell
  whether a column matches a real family parameter, or whether formulas fail.

## Resources

Libraries, SDKs, samples and tools: [references/resources.md](references/resources.md).
