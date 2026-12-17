---
name: quantity-takeoff
description: "Takes off quantities from BIM models in a way that can be traced and checked - agreeing the measurement rules first (NRM, CESMM, national norms), what the model can and cannot give (net vs gross, openings, finishes, items not modelled), exporting base quantities, a takeoff script that groups IFC quantities by class, type and storey in SI units without double counting aggregates, reconciliation against manual or 2D takeoff, and a takeoff report with assumptions. Use when the user needs quantities or a bill of quantities from Revit or IFC models, checks model quantities, or prepares quantities for cost estimating. Not for pricing (see cost-estimation) or 4D links (see 4d-scheduling)."
license: MIT
compatibility: "Scripts need uv and Python 3.10+; dependencies install on first run."
---

# Quantity takeoff from BIM

## 1. Agree the rules before you extract

| Question | Why |
|---|---|
| Which measurement standard? (NRM 2, CESMM4, POMI, the national norm and its work codes) | It decides net or gross, deductions for openings, units and item breakdown |
| Does a national norm set the measurement rules and work codes? | Use its work code as the item code so `cost-estimation` can price it |
| Which model, which version, which LOD? | Quantities are only as good as the model; record the source |
| Which items are **not** modelled? (rebar, formwork, finishes, small fixings, temporary works) | They need another method: ratios, 2D takeoff or the specialist |
| How are items coded? (classification, work breakdown, cost codes) | So quantities map to bill items without retyping |

## 2. Get quantities into the model

* **Revit:** schedules with calculated fields for quick checks; for IFC, export with
  *Export base quantities* switched on (the IFC exporter setting).
* **IFC from any tool:** base quantities are in `Qto_*BaseQuantities` sets (for example
  `Qto_WallBaseQuantities.NetVolume`). If they are missing, compute them (Bonsai or
  IfcOpenShell quantity tools) and record that they were computed.
* Prefer **net** quantities (after openings and joins) for most items, gross where the
  standard measures gross. Never mix them in one bill item.

## 3. Extract

```bash
uv run scripts/qto_from_ifc.py model.ifc --group-by class,type,storey --csv qto.csv
uv run scripts/qto_from_ifc.py model.ifc --class IfcWall --class IfcSlab --group-by type
```

The script sums the additive quantities in each group and counts the elements, so a total
can be traced to the elements behind it. Additive means areas, volumes, weights, counts
and the lengths `Length`, `Perimeter`, `GrossPerimeter` and `NetPerimeter`; dimensions
such as `Width`, `Height`, `Depth` or `Thickness` are left out, because their sum over
a group means nothing. Each quantity name is counted once per element: from a standard
`Qto_*` set when one has it, else from the first other set in name order, so a value
exported in both `Qto_WallBaseQuantities` and `BaseQuantities` is not doubled.
Values are converted to SI per kind of quantity: lengths with the project LENGTHUNIT,
areas with AREAUNIT, volumes with VOLUMEUNIT, weights with MASSUNIT (in kg), or with the
quantity's own unit when it has one. The column names carry the unit (`Length_m`, `NetArea_m2`, `NetVolume_m3`, `NetWeight_kg`).

Aggregates are counted once, on their parts: when a curtain wall, stair, roof or
`IfcElementAssembly` and its parts are both selected, the parent is left out (listed in
`aggregates_skipped`) and the parts take the parent's storey. Select the parent class
alone to measure it as one item.

Elements without quantity sets are listed as `missing-quantities` (exit code 1): do not
issue totals until they are resolved or excluded on purpose.

## 4. Check before you issue

* **Completeness:** element counts per class against the model health report; elements
  with no storey or type are usually modelling errors.
* **Plausibility ratios:** concrete m³ per m² of floor, rebar kg per m³, wall area per
  floor area, against benchmarks of similar projects.
* **Reconcile:** compare 3 to 5 major items with a manual or 2D takeoff. A difference
  above the agreed tolerance (for example 3 %) needs an explanation.

## 5. Report

Issue the quantities with:

* the source models (file, date, revision) and the standard used;
* the table by item code with unit and quantity;
* **assumptions and exclusions** (what is not modelled and how it was measured instead);
* the reconciliation result.

Hand the table to `cost-estimation`. Keep the CSV and the command used, so the takeoff
can be rerun on the next model revision and compared.

## Pitfalls

* Never square or cube the length scale: a Revit export in millimetres usually has areas
  in m² and volumes in m³ already. The script converts each kind with its own unit.
* Double counting: finishes modelled both as layers and as separate elements, slabs in
  both the structural and the architectural model, an aggregate and its parts both
  carrying quantities (the script counts the parts only; check any other tool does too).
* Net and gross in one bill item: pick per item what the measurement standard says and
  never mix them.
* Missing base quantities are not zero: elements listed as `missing-quantities` drop out
  of the totals until fixed or excluded on purpose.

## Resources

Libraries, SDKs, samples and tools: [references/resources.md](references/resources.md).
