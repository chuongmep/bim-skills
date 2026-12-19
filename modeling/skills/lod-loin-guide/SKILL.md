---
name: lod-loin-guide
description: "Explains Level of Development (VDCForum, formerly BIMForum, LOD 100-500 including LOD 250) and ISO 7817-1 Level of Information Need, and builds and checks element-by-stage LOD/LOIN matrices (CSV). Use when the user asks what a LOD number means (350 vs 300, whether 500 is more detail), compares LOD, LOI and LOG, sets geometry, property and document requirements per milestone, or writes a LOD/LOIN matrix for an EIR or BEP. Not for writing the EIR or BEP (eir-air-oir, bep-builder), IDS files (ids-authoring) or scan accuracy LOA (point-cloud-processing)."
license: MIT
compatibility: "The matrix check script needs uv and Python 3.10+ (standard library only)."
---

# LOD and Level of Information Need

> **Directory build.** The scripts and code templates of this skill are not bundled here; the commands below run them from chuongmep/bim-skills at `v0.10.2`. Installing from GitHub (`/plugin marketplace add chuongmep/bim-skills`) keeps them in the plugin.

## 1. Terms

| Term | Means | Source |
|---|---|---|
| LOD (Level of Development) | How far an element's geometry and information can be relied on | VDCForum LOD Specification (2026 edition, published October 2026; formerly BIMForum; updated yearly; last verified: 2026-12-17) |
| LOD (Level of Detail) | Older or loose use: how much geometric detail is shown | Informal, regional |
| LOG / LOI | Level of Geometry / Level of Information, split out (UK PAS 1192 era) | Superseded by LOIN in ISO practice |
| LOIN | Level of Information Need: what information is needed, for what purpose, when, by whom | ISO 7817-1:2024 (formerly EN 17412-1) |

## 2. LOD 100-500 (VDCForum, formerly BIMForum)

| LOD | Element is... | Example (wall) |
|---|---|---|
| 100 | Symbolic or generic; not geometrically reliable | Massing, area |
| 200 | Generic system with approximate size, shape, location | Generic wall, nominal thickness |
| 250 | Optional intermediate: as 200, but quantity is specific and extents/interfaces are predictable within a stated tolerance (VDCForum default ±2 in unless noted) | Generic wall, sized and placed within the stated tolerance |
| 300 | Specific size, shape, location, orientation; measurable | Wall type with real layers, correct extents |
| 350 | As 300, plus interfaces with other systems | Openings, connections, head/base details coordinated |
| 400 | Fabrication and installation detail | Framing members, fixings, for the fabricator |
| 500 | Field-verified as-built (not a higher detail level) | Verified against site; often defined by the contract |

## 3. LOIN (ISO 7817-1)

Define each requirement with:

* **Purpose:** why the information is needed (cost plan, clash detection, FM handover).
* **Milestone:** the information delivery milestone or stage.
* **Actor:** who supplies it and who receives it.
* **Object:** the element or system (classified, for example with Uniclass; see `uniclass-omniclass`).
* Then the three parts: **geometrical** (detail, dimensionality, location, appearance, parametric behaviour), **alphanumerical** (identification and properties), **documentation** (drawings, datasheets, certificates).

LOIN describes need, not a number; a LOD label is at most a shorthand for its geometry part.
One LOD number cannot express the five geometry aspects; when the purpose needs them,
write them as separate columns (for example location ±50 mm, dimensionality 3D,
appearance not required).

The VDCForum LOD Specification (formerly BIMForum; 2026 edition, October 2026) is a
reference, not a contract: LOD obliges nobody until the contract or BEP adopts it with
an element table. LOD 250 is optional and was introduced in the 2025 edition; it is not
a replacement for LOD 300 when full design resolution is required.

## 4. Build the matrix

Start from [assets/loin-matrix.csv](assets/loin-matrix.csv): one row per element,
classification and stage, with purpose, supplier, receiver, LOD, the five geometry aspects
(detail, dimensionality, location, appearance, parametric behaviour; leave blank when not
needed), property sets, documents and the IDS file that checks it (same columns as
`ids-authoring` needs). Check the matrix before it goes into the BEP:

```bash
uv run https://raw.githubusercontent.com/chuongmep/bim-skills/v0.10.2/plugins/modeling/skills/lod-loin-guide/scripts/loin_matrix_check.py loin-matrix.csv --ids-dir ids/
```

It flags missing required columns, rows without element, stage, purpose, supplier or
receiver, properties not written as `PropertySet.Property`, rows with properties but no
IDS file (or, with `--ids-dir`, an IDS file that does not exist), duplicate
element/classification/stage rows, rows with more values than the header, and LOD cells
without a VDCForum value (100, 200, 250, 300, 350, 400 or 500). Exit code 1 means findings.
Without a property, IDS or LOD column it cannot check them: it warns and lists them as not
checked.

1. List elements by classification (rows) and stages or milestones (columns).
2. Per cell: LOD (geometry), required properties (by property set), required documents, responsible party.
3. Tie each requirement to a purpose from the EIR (`eir-air-oir`); drop cells with no purpose.
4. Put the matrix in the BEP or as its appendix (`bep-builder`), and into the MIDP/TIDP (`midp-tidp`).
5. Turn the alphanumeric part into IDS files (`ids-authoring`) and check deliveries with `ids-validation`.

## 5. Example rows

Short names for reading; in the matrix write `PropertySet.Property`.

| Element | Stage | LOD | Properties (examples) | Documents | Purpose |
|---|---|---|---|---|---|
| External wall | Concept | 200 | IsExternal, nominal thickness | - | Area, massing |
| External wall | Technical design | 300 | FireRating, ThermalTransmittance, AcousticRating | Wall type sheet | Compliance, cost |
| External wall | Handover | 300 (500 if verified) | Manufacturer, finish | O&M, warranty | FM |
| Door | Developed design | 300 | FireRating, clear width, hand | Door schedule | Regulations, schedule |
| Door | Handover | 300 | Manufacturer, model, serial, hardware set | Datasheet, warranty | FM, COBie |
| Duct (main) | Developed design | 200-300 | System, size, flow | - | Space allocation |
| Duct (main) | Construction | 350-400 | Insulation, hangers, joints | Shop drawings | Coordination, fabrication |

## Pitfalls

* **"The model is LOD 300."** LOD applies per element and stage, never to a whole model.
* **LOD 400 is not "more accurate 300";** it is fabrication content, usually by the trade contractor.
* **LOD 500 is about verification,** not geometry detail; the VDCForum spec itself does not define it in depth (2026 edition).
* **Higher LOD everywhere is not better:** it costs time and file size with no purpose.
* **Geometry and information progress separately:** a LOD 200 object may need full FM data, and vice versa.
* **Regional terms differ;** state which definition the contract uses.

## Limits

* LOD and LOIN say nothing about measured accuracy of existing conditions; that is LOA
  (`point-cloud-processing`).
* A matrix only states requirements; whether a model meets them is checked with IDS
  (`ids-validation`) for data and by review for geometry, which no IDS checks.
* `loin_matrix_check.py` checks the form of the matrix, not whether a requirement is
  sensible, nor that property names exist in the IFC schema or the IDS.
* The VDCForum (formerly BIMForum) specification is updated yearly; cite the edition the
  contract adopts (2026 edition: https://vdcforum.org/resource-library/lod-specification-2026-english/).
* LOD 250 is an optional intermediate level: a matrix written against a pre-2025 edition
  has no 250, so add it only when the contract adopts the 2025 or 2026 edition.
