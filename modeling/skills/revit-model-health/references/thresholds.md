# Indicative thresholds and score

These are starting values from common practice, not a standard. Agree the project's own
values in the BEP and override these. Scale them with the model: a 2 GB hospital is not a
50 MB house.

| Metric | OK | Watch | Fix |
|---|---|---|---|
| Warnings per 1000 model elements | < 20 | 20-50 | > 50 |
| Central file size | < 300 MB | 300-500 MB | > 500 MB, or growth > 10 % in a week without a reason |
| Imported CAD instances (not linked) | 0 | 1-5 in drafting views only | any in model views |
| In-place families | < 10 | 10-20 | > 20 |
| Model groups nested deeper than 2 levels | 0 | 1-5 | > 5 |
| Views not on sheets (excluding working views) | < 30 % | 30-50 % | > 50 % |
| Purgeable families and types | < 50 | 50-200 | > 200 |
| Rooms not placed, not enclosed or redundant | 0 | 1-5 | > 5 |
| Duplicate *Mark* values (doors, equipment) | 0 | - | > 0 |
| Families loaded but not placed | < 20 % of loaded | 20-40 % | > 40 % |
| Unused view templates | < 10 | 10-30 | > 30 |
| Links not found or unloaded without a reason | 0 | - | > 0 |
| Design options still open at a model issue | 0 (unless the BEP asks for them) | - | > 0 |

Count warnings per 1000 elements with `https://raw.githubusercontent.com/chuongmep/bim-skills/v0.10.2/plugins/modeling/skills/revit-model-health/scripts/warnings_summary.py --elements N`, where N
is the model element count. Two routes:

* **API (complete):** `FilteredElementCollector(doc).WhereElementIsNotElementType()`,
  keeping elements whose category is a model category (`CategoryType.Model`); see
  `revit-api`.
* **Schedule (close enough):** a *Multi-Category* schedule with *Itemize every instance*
  off and *Grand totals* showing the count. It leaves out some categories (unverified
  which), so it undercounts a little.

Use the same route each time so the numbers compare.

## Score

Give each metric 2 points for OK, 1 for watch and 0 for fix. Then:

```
score = 100 x (sum of points) / (2 x number of metrics measured)
```

Report the score with the table, never alone: one "fix" on links or corrupt elements
matters more than the total. Suggested bands: 85-100 healthy, 60-84 needs work, below 60
stop and clean before the next issue. Compare the score at each milestone, with the same
metrics, to show the trend.
