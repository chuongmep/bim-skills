---
name: powerbi-bim
description: "Builds Power BI reports and dashboards on BIM data - choosing the data source (CSV or Parquet in SharePoint, SQLite, Databricks, ACC data exports), a star schema for elements, properties, quantities, issues and clashes, DAX measures for BIM KPIs (completeness, clash and issue trends, QA score, quantities), Power Query steps, refresh and sharing. Use when the user wants a Power BI dashboard or report on model data, clash or issue tracking, QA/QC results or quantities. Not for preparing the data itself (sqlite-bim, databricks-bim) or charts in Python (bim-data-analysis)."
license: MIT
compatibility: "Needs Power BI Desktop (Windows); publishing and sharing need a Power BI service licence."
---

# Power BI for BIM

> **Directory build.** The scripts and code templates of this skill are not bundled here; the commands below run them from chuongmep/bim-skills at `v0.10.2`. Installing from GitHub (`/plugin marketplace add chuongmep/bim-skills`) keeps them in the plugin.

## 1. Pick the source by how it refreshes

| Source | Refresh in the Power BI service | Use when |
|---|---|---|
| CSV files in a SharePoint or OneDrive folder (`ifc_to_sqlite.py --csv`) | Works without a gateway | Small teams, weekly model exports |
| SQLite file | Needs an SQLite ODBC driver, and an on-premises gateway to refresh online | Desktop-only analysis |
| Databricks SQL warehouse (Azure Databricks connector) | Works without a gateway | Many projects, large models, scheduled pipelines |
| ACC / BIM 360 Data Connector extracts (CSV) | Depends on where you store the extracts | Issues, RFIs and model coordination data from ACC |
| Speckle Power BI connector (Speckle's own data connector and 3D visual) | Needs an on-premises data gateway, personal or standard mode (Speckle docs, last verified: 2026-12-17) | Model data already sent to Speckle (`speckle`) |
| `bim-skills/issues@1` JSON files (clash, QA/QC, triage output) in a folder | Works without a gateway from SharePoint | Clash and issue trends (Power Query below) |
| Microsoft Fabric lakehouse / OneLake (Parquet or Delta, Direct Lake; Databricks tables can be mirrored or shortcut into OneLake) | No gateway; needs Fabric capacity (check licence) | The company already runs Fabric, or Databricks gold tables should feed many reports |
| Python script source | Needs a personal gateway | Avoid for shared reports |

Keep the exports in one folder per project, with the date in the file or folder name,
so history builds up for trend charts.

Save reports as a **Power BI Project** (`.pbip`, semantic model in TMDL text files)
instead of a single `.pbix` when the team wants them in Git: measures and Power Query
steps then diff and review like code. PBIP and developer mode reached general availability
in September 2026 (Microsoft 365 Message Center MC1465770; Microsoft Learn no longer marks
PBIP as preview), and the TMDL view in Desktop is GA (last verified: 2026-12-17). Older
Desktop builds and the Report Server edition do not support PBIP. Measures from section 3 as a script for the TMDL view:
[https://raw.githubusercontent.com/chuongmep/bim-skills/v0.10.2/plugins/data/skills/powerbi-bim/assets/bim-measures.tmdl](https://raw.githubusercontent.com/chuongmep/bim-skills/v0.10.2/plugins/data/skills/powerbi-bim/assets/bim-measures.tmdl); copy it when the tables have the names
used here.

## 2. Model: a star schema

* **Facts:** `properties` and `quantities` (long format), `issues`, `clashes`, and the
  QA findings from `qaqc-report` JSON.
* **Dimensions:** `elements` (key: `model` & `guid`; in Power Query, merge them into a
  single `ElementKey` column), `models`, `Date`, `Discipline`, `Storey`.
* Relationships are one-to-many, single direction, from dimension to fact. Do not use
  bidirectional filters unless you have no alternative.
* The clash tracker has two dates: make `'Date'[Date]` -> `tracker[raised]` the active
  relationship and add `'Date'[Date]` -> `tracker[closed]` as an **inactive** one
  (Model view: draw it, then clear *Make this relationship active*). `USERELATIONSHIP`
  in the measures below only works on that inactive relationship.
* Pivot only the few properties the report needs (Power Query → Pivot Column on
  `pset.name`). Keep the rest in long format.

**Load issues JSON** (one file per run, kept in one folder; use `SharePoint.Files` online):

```m
let
    Files  = Table.SelectRows(Folder.Files("C:\BIM\P001\issues"), each [Extension] = ".json"),
    Docs   = Table.AddColumn(Files, "doc", each Json.Document([Content])),
    Runs   = Table.AddColumn(Docs, "run_date", each Date.From(DateTimeZone.From([doc][generated]))),
    Rows   = Table.ExpandListColumn(Table.AddColumn(Runs, "issue", each [doc][issues]), "issue"),
    Wide   = Table.ExpandRecordColumn(Rows, "issue",
               {"id", "title", "category", "severity", "status", "labels", "elements", "data"}),
    Keyed  = Table.AddColumn(Wide, "key", each try [data][key] otherwise [id], type text),
    Issues = Table.SelectColumns(Keyed,
               {"Name", "run_date", "key", "id", "title", "category", "severity", "status", "elements"})
in
    Issues
```

Expand `elements` into a separate `issue_elements` table (key, guid, model) to
relate issues to the `elements` dimension.

## 3. DAX measures

```DAX
Elements = DISTINCTCOUNT ( elements[ElementKey] )

Filled = CALCULATE ( DISTINCTCOUNT ( properties[ElementKey] ),
                     NOT ISBLANK ( properties[value] ), properties[value] <> "" )

Completeness % = DIVIDE ( [Filled], [Elements] )       -- slice by property name and class
-- The denominator ignores a property slicer: elements is a dimension, and properties
-- (the fact) cannot filter it with a single-direction relationship. Keep it that way.

Open Issues = CALCULATE ( COUNTROWS ( issues ), issues[status] IN { "open", "in-progress" } )

Closed (period) =
    CALCULATE ( COUNTROWS ( tracker ), tracker[status] IN { "resolved", "closed", "approved" },
                USERELATIONSHIP ( tracker[closed], 'Date'[Date] ) )

Net Volume m3 = CALCULATE ( SUM ( quantities[value] ),
                            quantities[name] = "NetVolume", quantities[unit] = "m3" )
```

Statuses are the `bim-skills/issues@1` values (`open`, `in-progress`, `resolved`,
`closed`). Issues JSON has no resolved date: take it from the `closed` column of the clash tracker
that `coordination-meeting` (`update_tracker.py`) keeps, which stamps the run date when an
issue's key disappears (`approved` = accepted clash). Its `clash-tracker-history.csv`
has one row per run (opened, closed, reopened, open, overdue, average open age) for
trend lines without DAX. `quantities[value]` from `sqlite-bim` is already SI (m, m2, m3),
converted per quantity kind; never derive volume factors by cubing `length_unit_m`.

## 4. Pages that BIM teams use

1. **Status:** element counts by discipline and storey, model revision and export date.
2. **Information completeness:** Completeness % by class and property, a matrix with
   conditional formatting, and drill-through to the element list with GUIDs.
3. **Coordination:** open clashes and issues by discipline and severity, opened against
   closed per week, and age buckets.
4. **QA trend:** the `qaqc-report` score for each issue date.
5. **Quantities:** grouped by type and storey, with units in titles. Mark them
   "model-based, not a BoQ".

## 5. Rules

* Put the units and the data date in every visual title or subtitle.
* Use row-level security when the report is shared across companies. RLS applies only to
  Viewers: workspace Admins, Members and Contributors see every row (Microsoft Learn, last
  verified: 2026-12-17). Share through an app or the Viewer role when RLS matters.
* Publish to a workspace and schedule the refresh after the model export. Hand over
  with a short data dictionary listing each table, its source and refresh time.

## Pitfalls

* `USERELATIONSHIP ( tracker[closed], 'Date'[Date] )` needs that relationship drawn and
  inactive (section 2). A closed-count measure without it counts closures by the raised
  date.
* Following issues by `id` breaks every run (ids are renumbered); relate and count by
  `key`.
* Navisworks statuses (`new`, `active`, `reviewed`, `approved`) fall outside the
  `Open Issues` filter until Power Query maps them to the issues@1 values.
* An SQLite or Python script source refreshes in Desktop but fails in the service
  without a gateway. Pick the source by how it refreshes (section 1) before building.
* `SharePoint.Files` lists every file of the site and gets slow on large sites; use
  `SharePoint.Contents` and navigate to the project folder.

## Limits

* Power BI does not read IFC. 3D needs a custom visual (Speckle, or a commercial one) on
  data already converted; the tables come from `sqlite-bim`, `databricks-bim` or Speckle.
* Scheduled refresh: up to 8 per day on Pro, 48 on Premium Per User or Premium/Fabric
  capacity; it pauses after two months without report visits and switches off after four
  consecutive failures (Microsoft Learn, last verified: 2026-12-19).
* Every viewer needs a Pro or PPU licence unless the workspace is on a capacity that allows
  free viewers.
* Semantic model size: 1 GB on Pro, 100 GB on PPU. Max memory per model on a capacity: 3 GB
  (F2-F8), 5 GB (F16), 10 GB (F32), 25 GB (F64), 50 GB (F128); a refresh can need more than
  twice the model size (Microsoft Learn, last verified: 2026-12-19).
* Quantities in a report are model-based, not a bill of quantities.

## Units

* `sqlite-bim` and `databricks-bim` deliver quantities in SI with a `unit` column. Slice
  or filter on `unit` so a measure never sums m2 with m3.
* Data from other sources (ACC extracts, Speckle) keeps its own units: convert in Power
  Query before visuals, not in individual measures.

## Resources

Libraries, SDKs, samples and tools: [references/resources.md](references/resources.md).
