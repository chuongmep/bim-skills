---
name: cost-estimation
description: "Builds BIM-based cost estimates (5D) that can be traced and updated - estimate levels by design stage, linking model quantities to cost items and unit rates, rate build-up (labour, material, plant, overheads, profit), national unit-rate norms, contingency and escalation, a script that prices a takeoff CSV with a rates CSV, adds percentage lines and compares estimate revisions, and a cost report with assumptions. Use when the user prepares or reviews a cost estimate from model quantities, sets up 5D, compares design options by cost, or tracks cost changes between model revisions. Not for extracting quantities (see quantity-takeoff) or for investment or financial advice."
license: MIT
compatibility: "Scripts need uv and Python 3.10+; dependencies install on first run."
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
[assets/rates.csv](assets/rates.csv)) has `key,quantity,code,description,unit,rate,source,date`:
`key` is the value of the takeoff column given by `--key` (type name, classification or
cost code), `quantity` the takeoff column to price. A key may have several rows (concrete
per m³, formwork per m²). The script reports takeoff rows with no rate (`unmapped`), units
that do not match the column (`unit-mismatch`), rates without source or date, and rates
that price nothing; `--compare` lists the change per item, largest first. Every measured
amount is quantity × rate, so the CSV can be pasted into the estimate workbook as input.

Preliminaries, contingency and escalation go in `--adjustments adj.csv`
(`code,description,percent[,base]`): `base` is `measured` (percent of the measured total)
or `running` (measured total plus the lines above, for contingency and escalation). They
are output as `(adjustment)` lines with their base and percent, after the measured items.

Numbers with a decimal comma (`1,5`) are refused unless `--decimal-comma` is given, so a
locale export cannot be read ten times too large; `1,234.5` is read as a thousands
separator.

## National norms and price methods

Where the contract or the law requires a national cost norm, price method or measurement
rule, use the edition in force on the estimate's base date (and its transition rules for
approved projects), use its work codes as rate keys, and cite the document number and date.
Mark any rate as *Unverified* until it has been checked against the current source.

## Report

* The estimate level, accuracy and base date.
* Summary by element or work group, then detail.
* Assumptions, exclusions, contingency and escalation basis.
* Change from the previous estimate with reasons.

Do not give investment or financing advice; the estimate is input for the people who
decide.

## Pitfalls

* Rates from different dates are at different price levels: bring each to the estimate's
  base date with a stated index before adding them up.
* A rate built for one measure priced against another (a gross wall-area rate on a net
  takeoff column) is wrong by the openings: match the rate basis to the takeoff column and
  the measurement rules.
* Percent lines compound: a `running` base includes the lines above it, so the order of
  `adj.csv` changes the total; follow the client's estimate format.
* Preliminaries or risk hidden inside unit rates cannot be traced or compared: keep them as
  separate lines.

## Resources

Libraries, SDKs, samples and tools: [references/resources.md](references/resources.md).
