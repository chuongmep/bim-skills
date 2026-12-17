# Chart recipes for BIM data

## Which chart

| Question | Chart | Seaborn / Matplotlib |
|---|---|---|
| How many elements per class, storey or discipline | Horizontal bar, sorted by value | `sns.barplot(..., orient="h")` |
| How complete is the data, class by property | Heatmap, fixed 0 to 100 % scale | `sns.heatmap(..., vmin=0, vmax=100, annot=True)` |
| How do clashes or issues change per run | Line per status, one point per run | `sns.lineplot(x="run", y="issues", hue="status")` |
| How are areas, lengths or volumes spread | Histogram or box plot per type | `sns.histplot`, `sns.boxplot` |
| Share of a whole with 2 to 4 parts | Stacked horizontal bar | `ax.barh(..., left=...)` |
| Many disciplines or storeys side by side | Small multiples | `sns.catplot(..., col="storey", col_wrap=3)` |

Avoid pie charts with more than four slices, 3D charts and dual y-axes. They hide the
comparison the reader needs.

## Rules

* **Units:** put the unit in the axis label, in SI units: "net volume (m³)", "elements (count)".
* **Source:** state the source files and the data extraction date on every chart (`bim_charts.py` puts
  them under the title). A chart without its revision is not evidence.
* **Order:** sort bars by value, or by storey elevation for storeys, never alphabetically
  by accident.
* **Scale:** fix percentage scales at 0 to 100, so two charts of different revisions
  compare honestly. Count axes use integer ticks (`MaxNLocator(integer=True)`).
* **Colour:** use one sequential colour map for magnitudes (`viridis`) and a fixed,
  colour-blind-safe mapping for categories that recur across reports (removed, added,
  unchanged; open, resolved). Do not rely on red against green alone.
* **Labels:** IFC class names are long. Use horizontal bars, rotate x labels 30 to 45
  degrees with `ha="right"`, and save with `bbox_inches="tight"`.
* **Size:** grow the figure with the number of categories (about 0.4 inch per bar). Use
  150 dpi PNG for slides and email, and SVG or PDF for printed reports.

## Matplotlib setup for scripts

```python
import matplotlib
matplotlib.use("Agg")            # no display on servers and in CI
import matplotlib.pyplot as plt
import seaborn as sns

sns.set_theme(style="whitegrid", context="notebook")
fig, ax = plt.subplots(figsize=(8, 5))
sns.barplot(data=df.to_pandas(), x="elements", y="ifc_class", orient="h", ax=ax)
ax.set_xlabel("elements (count)")
fig.savefig("counts.png", dpi=150, bbox_inches="tight")
plt.close(fig)                   # free memory in loops
```

Turn the grid off on heatmaps (`ax.grid(False)`), or the whitegrid lines show through
empty cells.
