---
name: uniclass-omniclass
description: "Explains and applies construction classification systems - Uniclass (NBS; tables Co, En, SL, EF, Ss, Pr, TE, PM, Ac, FI, Zz, Ro, PC, Ma, RK) and OmniClass (tables 11-49) - and writes them into IFC models as IfcClassificationReference. Lists which elements are classified (table, CSV, JSON or issues JSON) and bulk-classifies an IFC model from a mapping CSV, checking code format, IFC class names and table-to-class fit. Use when the user asks about Uniclass or Uniclass 2015, OmniClass, classification codes, which code to use for an element or space, classifying a model, Revit Assembly Code or ClassificationCode parameters, or missing classification in IFC. Not for general IFC property edits (see ifc) or COBie sheets and the COBie Category column (see cobie-handover)."
license: MIT
compatibility: "Scripts need uv and Python 3.10+; dependencies install on first run."
---

# Uniclass and OmniClass

> **Directory build.** The scripts and code templates of this skill are not bundled here; the commands below run them from chuongmep/bim-skills at `v0.10.2`. Installing from GitHub (`/plugin marketplace add chuongmep/bim-skills`) keeps them in the plugin.

Classification gives every object a code that people and software in different
organizations interpret the same way: cost plans, specifications, COBie categories and
asset registers all key on it.

* **Uniclass** (formerly branded Uniclass 2015): UK system maintained by NBS, aligned with
  ISO 12006-2, updated quarterly; each table has its own version. Current release and
  table versions: [references/tables.md](references/tables.md). Browse at
  https://uniclass.thenbs.com.
* **OmniClass**: North American system (CSI / CSC), also ISO 12006-2 based. Table 21
  (Elements) shares roots with UniFormat; Table 22 (Work Results) with MasterFormat.

Read [references/tables.md](references/tables.md) for the table list, verified example
codes, licence and how to choose between the systems. Read
[references/classification-in-ifc.md](references/classification-in-ifc.md) when writing
code that reads or writes classification, or when setting up Revit/Archicad export.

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
  (NBS Uniclass site, or the OmniClass tables from CSI).
* Choose the most specific code that is certainly correct; a parent code beats a wrong child.
* Classify **types** where possible (all instances inherit), and only override on
  occurrences when they really differ.
* Uniclass is licensed CC BY-ND 4.0: use and share it freely, but never add or alter codes
  in the Uniclass tables. Project-specific codes go in a separate system (its own
  `IfcClassification` name); propose missing codes to NBS.
* Record the release date and **each table's version** (for example Pr v1.44, EF v1.16) in
  the BEP. `IfcClassification.Edition` holds one value: put the release date there.
* Use one system name per project (`Uniclass` or `Uniclass 2015`, not both): two names
  become two `IfcClassification` systems and IDS checks by system name miss half the codes.

COBie `Category` is taken from these references; the COBie rules live in `cobie-handover`.

## Check classification in an IFC model

```bash
uv run https://raw.githubusercontent.com/chuongmep/bim-skills/v0.10.2/plugins/management/skills/uniclass-omniclass/scripts/classify_ifc.py list model.ifc                 # table, exit 1 if any unclassified
uv run https://raw.githubusercontent.com/chuongmep/bim-skills/v0.10.2/plugins/management/skills/uniclass-omniclass/scripts/classify_ifc.py list model.ifc --unclassified  # only the gaps
uv run https://raw.githubusercontent.com/chuongmep/bim-skills/v0.10.2/plugins/management/skills/uniclass-omniclass/scripts/classify_ifc.py list model.ifc --system Uniclass  # ignore codes of other systems
uv run https://raw.githubusercontent.com/chuongmep/bim-skills/v0.10.2/plugins/management/skills/uniclass-omniclass/scripts/classify_ifc.py list model.ifc --format csv > classification.csv
uv run https://raw.githubusercontent.com/chuongmep/bim-skills/v0.10.2/plugins/management/skills/uniclass-omniclass/scripts/classify_ifc.py list model.ifc --format issues > classification-issues.json
```

References inherited from the element's type are reported too. Give `--system` when the
project requires one system: without it, an element with only an OmniClass code counts as
classified. `--format issues` writes
one issues@1 entry per unclassified element (category `classification`, stable key from
the GUID) for BCF or triage.

## Bulk-classify from a mapping

1. Copy [assets/example-mapping.csv](assets/example-mapping.csv). Columns:
   `ifc_class, name_pattern, code, title, system`, optional `edition` and `location` (a
   bSDD URI written to `IfcClassificationReference.Location`). `name_pattern` is a
   case-insensitive regex on the element Name; leave it blank to match any name.
2. Replace the example codes with codes from the official table for your project. The
   example codes were checked on the NBS Uniclass site in December 2026 (see
   `references/tables.md`) but are only a demonstration.
3. Try it, then write:

   ```bash
   uv run https://raw.githubusercontent.com/chuongmep/bim-skills/v0.10.2/plugins/management/skills/uniclass-omniclass/scripts/classify_ifc.py apply model.ifc --mapping mapping.csv --dry-run
   uv run https://raw.githubusercontent.com/chuongmep/bim-skills/v0.10.2/plugins/management/skills/uniclass-omniclass/scripts/classify_ifc.py apply model.ifc --mapping mapping.csv --output model-classified.ifc
   ```

   `--dry-run` prints the hits per mapping row, so you see which row swallows which
   elements. Every run warns about IFC classes that do not exist in the schema (`IfcWal`),
   rows that match nothing, two Uniclass system names, and table prefixes that do not suit
   the class (SL on a wall, EF/Ss/Pr on a space). A code that does not look like a Uniclass
   code (`ef_30_20`) in a Uniclass system stops the run (exit 2).

   `--target` decides where the code goes:

   | `--target` | Writes the reference on | `name_pattern` is matched against |
   |---|---|---|
   | `auto` (default) | the element's type when it has one, else the occurrence | the type name, or the occurrence name if untyped |
   | `types` | types only; untyped elements are counted and skipped | the type name |
   | `occurrences` | each occurrence | the occurrence name |

   Elements that already have a code in the same system are skipped unless you add
   `--overwrite`. A code on an occurrence overrides the code on its type: without
   `--overwrite` a warning counts the occurrences that keep their own code, with it those
   codes are removed so the type's code applies. One `IfcClassification` per system and one
   shared
   `IfcClassificationReference` per code are created. Give `--edition` (the release date
   of the tables you used) and optionally `--source`; an `edition` column in the mapping
   overrides it per system. IFC2X3 output stays valid: `Source` and `Edition` are filled
   (default `unknown`), the classification is not linked to the project (IFC2X3 does not
   allow it), and the file's `IfcOwnerHistory` is reused. Check with
   `ifcopenshell.validate` or your viewer's schema check.
4. Re-run `list` to confirm coverage.

## Limits

* Maps by IFC class and name regex only. It cannot infer the right code from geometry or
  properties, has no offline copy of the tables, and does not check that a code exists in
  the official table: only that it is shaped like one.
* One code per system per object per run: an element cannot get both an EF and a Pr code
  in the same system from one mapping. Run a second mapping, or classify types and
  occurrences separately.
* Codes written only into the IFC are lost at the next export from the authoring tool
  (see Pitfalls).
* OmniClass: the newest edition list found is from June 2018 (see `references/tables.md`);
  confirm with CSI before naming an edition. No format check is applied to
  OmniClass codes.

## Pitfalls

* Fixing codes only in the IFC: the next export from the authoring tool loses them. Feed
  them back into Revit (`ClassificationCode` or Assembly Code parameters), Archicad
  (Classification Manager) or the source of the IFC.
* Mapping rows in the wrong order: the first matching row wins, so a blank
  `name_pattern` row above a specific one swallows its elements. Put specific rows first
  and check with `--dry-run`.
* Mixing table levels: an EF code on a product type or a Pr code on a space.
* Codes without an edition: tables are revised quarterly and codes get retired, so pass
  `--edition` and record the release in the BEP.

## Related skills

`ifc` (data plugin) for other property edits, `cobie-handover` (COBie Category),
`eir-air-oir` (which tables the client requires), `bep-builder` (record the release).
