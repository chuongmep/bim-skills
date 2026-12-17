---
name: uniclass-omniclass
description: "Explains and applies construction classification systems - Uniclass 2015 (tables Co, En, SL, EF, Ss, Pr, TE, PM, Ac, FI, Zz, Ro, PC, Ma, RK) and OmniClass (tables 11-49) - and writes them into IFC models as IfcClassificationReference. Lists which elements are classified and bulk-classifies an IFC model from a mapping CSV. Use when the user asks about Uniclass, OmniClass, classification codes, which code to use for an element, classifying a model, Revit assembly codes or keynotes mapping, COBie category, or missing classification in IFC. Not for general IFC property edits (ifc) or COBie handover sheets (cobie-handover)."
license: MIT
compatibility: "Scripts need uv and Python 3.10+; dependencies install on first run."
---

# Uniclass 2015 and OmniClass

Classification gives every object a code that people and software in different
organizations interpret the same way: cost plans, specifications, COBie categories and
asset registers all key on it.

* **Uniclass 2015**: UK system maintained by NBS, free to use, aligned with ISO 12006-2,
  updated quarterly (latest release: 1 Oct 2026). Record each table's version (shown on
  the NBS download page) in the BEP. Browse at https://uniclass.thenbs.com.
* **OmniClass**: North American system (CSI / CSC), also ISO 12006-2 based. Table 21
  (Elements) shares roots with UniFormat; Table 22 (Work Results) with MasterFormat.

Table overview and choice guidance: [references/tables.md](references/tables.md).
IFC storage details: [references/classification-in-ifc.md](references/classification-in-ifc.md).

## Which table for which object?

| Question | Uniclass table | OmniClass table |
|---|---|---|
| What is the whole project / complex? | Co Complexes, En Entities | 11 Construction entities by function, 12 by form |
| What is this room or space? | SL Spaces/locations | 13 Spaces by function, 14 by form |
| What function does this part of the building perform (cost plan at early stages)? | EF Elements/functions | 21 Elements |
| What system is it (specification of a set of products)? | Ss Systems | 22 Work results (closest) |
| What product is it (manufacturer item, COBie Type)? | Pr Products | 23 Products |
| What activity / project-management item? | Ac Activities, PM Project management | 31 Phases, 32 Services |
| Who / what role? | Ro Roles | 33 Disciplines, 34 Organizational roles |
| Tools and equipment, information forms | TE, FI | 35 Tools, 36 Information |
| Materials, risks | Ma Materials, RK Risk | 41 Materials |

Typical practice in Uniclass projects: **EF** at concept, **Ss** on types during
design/specification, **Pr** for products at construction and handover, **SL** on spaces.

## Rules for picking codes

* Never invent or guess a code. Look it up in the current release of the official table
  (NBS Uniclass toolkit, or the OmniClass tables from CSI) and record the release
  version in the BEP.
* Choose the most specific code that is certainly correct; a parent code beats a wrong child.
* Classify **types** where possible (all instances inherit), and only override on
  occurrences when they really differ.

## COBie Category

COBie `Category` on Type rows is the code and title of the type's Uniclass Pr (or Ss)
reference in the form `Pr_xx_xx_xx : Title`; Space rows use an SL code the same way.
Take code and title from the same `IfcClassificationReference`, never retype them. COBie
sheets themselves: see `cobie-handover`.

## Check classification in an IFC model

```bash
uv run scripts/classify_ifc.py list model.ifc                 # table, exit 1 if any unclassified
uv run scripts/classify_ifc.py list model.ifc --unclassified  # only the gaps
uv run scripts/classify_ifc.py list model.ifc --format csv > classification.csv
```

References inherited from the element's type are reported too.

## Bulk-classify from a mapping

1. Copy [assets/example-mapping.csv](assets/example-mapping.csv). Columns:
   `ifc_class, name_pattern, code, title, system`. `name_pattern` is a case-insensitive
   regex on the element Name; leave it blank to match any name.
2. Replace the example codes with codes from the official table for your project. The
   example rows were checked against the NBS Uniclass site (EF_25_10 Walls,
   EF_25_10_25 External walls, EF_30_20 Floors, EF_20_10 Superstructure, EF_65_40
   Ventilation) but are only a demonstration.
3. Run:

   ```bash
   uv run scripts/classify_ifc.py apply model.ifc --mapping mapping.csv --output model-classified.ifc
   ```

   `--target` decides where the code goes:

   | `--target` | Writes the reference on | `name_pattern` is matched against |
   |---|---|---|
   | `auto` (default) | the element's type when it has one, else the occurrence | the type name, or the occurrence name if untyped |
   | `types` | types only; untyped elements are counted and skipped | the type name |
   | `occurrences` | each occurrence | the occurrence name |

   Elements that already have a code in the same system are skipped unless you add
   `--overwrite`. One `IfcClassification` per system and one shared
   `IfcClassificationReference` per code are created. Give `--edition` (e.g. the release
   date of the table you used) and optionally `--source`; an `edition` column in the
   mapping overrides it per system.
   IFC2X3 output stays valid: `Source` and `Edition` are filled (default `unknown`), the
   classification is not linked to the project (IFC2X3 does not allow it), and the file's
   `IfcOwnerHistory` is reused. Check with `ifcopenshell.validate` or your viewer's
   schema check.
4. Re-run `list` to confirm coverage.

## Pitfalls

* Fixing codes only in the IFC: the next export from the authoring tool loses them. Feed
  them back into Revit (Assembly Code / Classification parameters), Archicad
  (Classification Manager) or the source of the IFC.
* Mapping rows in the wrong order: the first matching row wins, so a blank
  `name_pattern` row above a specific one swallows its elements. Put specific rows first.
* Mixing table levels: an EF code on a product type or a Pr code on a space; use EF
  early, Ss on system types, Pr on products, SL on spaces.
* Codes without an edition: Uniclass tables are revised quarterly and codes get retired,
  so pass `--edition` and record the release in the BEP.
* Retyping the COBie Category: take code and title from the same reference, or the two
  drift apart.

## Related skills

`ifc` (data plugin) for other property edits, `eir-air-oir` (which tables the
client requires), `bep-builder` (record the classification release).
