---
name: cost-estimation
description: Builds BIM-based cost estimates (5D) that can be traced and updated - estimate levels by design stage, linking model quantities to cost items and unit rates, rate build-up (labour, material, plant, overheads, profit), national unit-rate norms (including the Vietnamese cost decree and circulars), contingency and escalation, a script that prices a takeoff CSV with a rates CSV and compares estimate revisions, and a cost report with assumptions. Use when the user prepares or reviews a cost estimate from model quantities, sets up 5D, compares design options by cost, or tracks cost changes between model revisions. Not for extracting quantities (see quantity-takeoff) or for investment or financial advice.
---

# Cost estimation (5D)

## Estimate level by stage

| Stage | Method | Typical accuracy |
|---|---|---|
| Concept | Cost per m² of floor area or per functional unit, from benchmarks | Wide (for example −30 % / +50 %) |
| Schematic | Elemental estimate (substructure, frame, envelope, services...) | Narrower |
| Detailed design | Measured quantities × unit rates per work item | Narrow (for example ±10 %) |
| Tender / construction | Priced bill of quantities, change control | Contract basis |

State the level and its accuracy range on every estimate. Accuracy bands differ by
organisation; use the ones your client or standard (for example AACE classes) defines.

## Structure

1. **Cost breakdown:** one structure for the whole project (elemental for early
   stages, work items for detailed ones), with codes that the model classification
   maps to.
2. **Quantities:** from `quantity-takeoff`, with the model revision.
3. **Unit rates:** each rate has a source and date: a rate build-up, a quote, a
   published norm or price list, or a past project. Rate build-up = labour + material +
   plant (from the norm consumptions × current prices), then overheads and profit.
4. **Not from the model:** preliminaries, temporary works, fees, items measured by
   ratio. List them separately; never hide them in rates.
5. **Contingency and escalation:** separate lines with their basis (risk register,
   price index, programme).

Keep inputs, quantities, rates and results on separate sheets (see `spreadsheet-builder`
in the documents plugin): quantities and rates are inputs, every amount is a formula.

## Linking model and cost

* Map by classification code or by a cost-code parameter on the type. Types that do not
  map are reported, never dropped.
* A 5D tool (RIB iTWO, CostX, Navisworks Quantification...) or a spreadsheet keyed by
  the takeoff CSV both work; the rule is that a new model revision can be re-imported
  without retyping.
* When the model changes, compare quantity by item, then amount by item. Report the
  items that moved most, with the model change that caused them.

### Price a takeoff with the script

```bash
uv run scripts/cost_from_qto.py qto.csv rates.csv --key type --out estimate-rev2.csv
uv run scripts/cost_from_qto.py qto.csv rates.csv --key type --compare estimate-rev1.csv
```

`qto.csv` comes from `qto_from_ifc.py --csv` (quantity columns in SI with the unit in the
name, such as `NetVolume_m3`). `rates.csv` (start from
[templates/rates.csv](templates/rates.csv)) has `key,quantity,code,description,unit,rate,source,date`:
`key` is the value of the takeoff column given by `--key` (type name, classification or
cost code), `quantity` the takeoff column to price. A key may have several rows (concrete
per m³, formwork per m²). The script reports takeoff rows with no rate (`unmapped`), units
that do not match the column (`unit-mismatch`), rates without source or date, and rates
that price nothing; `--compare` lists the change per item, largest first. Every amount is
quantity × rate, so the CSV can be pasted into the estimate workbook as input.

## Vietnam (where applicable)

Use the cost norms and price methods the project's contract and current regulations
require. The documents an estimator looks up (check which is in force on the estimate's
base date, and the transition rules for projects already approved):

| Document | Covers |
|---|---|
| Decree 10/2021/NĐ-CP, replaced from 1 July 2026 by Decree 206/2026/NĐ-CP (unverified, check the official text) | Construction investment cost management |
| Circular 11/2021/TT-BXD, amended by 60/2025/TT-BXD (unverified) | Determining costs; measuring quantities |
| Circular 12/2021/TT-BXD, replaced by 38/2026/TT-BXD from 1 July 2026 (unverified) | Construction norms (định mức, work codes such as AF.xxxxx) |
| Circular 13/2021/TT-BXD | Methods for construction prices and cost indices |
| Provincial price announcements and indices | Material, labour and plant prices; escalation |

Cite the document number and date you used, and mark any rate as *Unverified* until it
has been checked against the current source.

## Report

* The estimate level, accuracy and base date.
* Summary by element or work group, then detail.
* Assumptions, exclusions, contingency and escalation basis.
* Change from the previous estimate with reasons.

Do not give investment or financing advice; the estimate is input for the people who
decide.

## Resources

Libraries, SDKs, samples and tools: [references/resources.md](references/resources.md).
