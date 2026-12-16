---
name: powerbi-bim
description: Builds Power BI reports and dashboards on BIM data - choosing the data source (CSV or Parquet in SharePoint, SQLite, Databricks, ACC data exports), a star schema for elements, properties, quantities, issues and clashes, DAX measures for BIM KPIs (completeness, clash and issue trends, QA score, quantities), Power Query steps, refresh and sharing. Use when the user wants a Power BI dashboard or report on model data, clash or issue tracking, QA/QC results or quantities. Not for preparing the data itself (sqlite-bim, databricks-bim).
---

# Power BI for BIM

## 1. Pick the source by how it refreshes

| Source | Refresh in the Power BI service | Use when |
|---|---|---|
| CSV files in a SharePoint or OneDrive folder (`ifc_to_sqlite.py --csv`) | Works without a gateway | Small teams, weekly model exports |
| SQLite file | Needs an SQLite ODBC driver, and an on-premises gateway to refresh online | Desktop-only analysis |
| Databricks SQL warehouse (Azure Databricks connector) | Works without a gateway | Many projects, large models, scheduled pipelines |
| ACC / BIM 360 Data Connector extracts (CSV) | Depends on where you store the extracts | Issues, RFIs and model coordination data from ACC |
| Python script source | Needs a personal gateway | Avoid for shared reports |

Keep the exports in one folder per project, with the date in the file or folder name,
so history builds up for trend charts.

## 2. Model: a star schema

* **Facts:** `properties` and `quantities` (long format), `issues`, `clashes`, and the
  QA findings from `qaqc-report` JSON.
* **Dimensions:** `elements` (key: `model` & `guid`; in Power Query, merge them into a
  single `ElementKey` column), `models`, `Date`, `Discipline`, `Storey`.
* Relationships are one-to-many, single direction, from dimension to fact. Do not use
  bidirectional filters unless you have no alternative.
* Pivot only the few properties the report needs (Power Query → Pivot Column on
  `pset.name`). Keep the rest in long format.

## 3. DAX measures

```DAX
Elements = DISTINCTCOUNT ( elements[ElementKey] )

Filled = CALCULATE ( DISTINCTCOUNT ( properties[ElementKey] ),
                     NOT ISBLANK ( properties[value] ), properties[value] <> "" )

Completeness % = DIVIDE ( [Filled], [Elements] )       -- slice by property name and class

Open Clashes = CALCULATE ( COUNTROWS ( clashes ), clashes[status] IN { "new", "active" } )

Clashes Closed (period) =
    CALCULATE ( COUNTROWS ( clashes ), clashes[status] = "resolved",
                USERELATIONSHIP ( clashes[resolved_date], 'Date'[Date] ) )

Net Volume m3 = SUMX ( FILTER ( quantities, quantities[name] = "NetVolume" ),
                       quantities[value] * RELATED ( models[volume_to_m3] ) )
```

`volume_to_m3` is a column you add to `models` in Power Query (the cube of
`length_unit_m` for volumes). Never sum quantities from models with different units
without it.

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
* Use row-level security when the report is shared across companies.
* Publish to a workspace and schedule the refresh after the model export. Hand over
  with a short data dictionary listing each table, its source and refresh time.

## Units

* Convert units in the data model (Power Query) before visuals, not in individual measures,
  so every visual uses the same SI values.
* General unit checks: `cad-interop`.

## Resources

Libraries, SDKs, samples and tools: [references/resources.md](references/resources.md).
