# Parse task: IFC to Parquet rows

The job task of `databricks-bim` (section 3, ETL), saved as `src/parse_ifc.py` in the
bundle. Python with `ifcopenshell` in the job environment; pin the same version the team
uses locally (`>=0.8.4,<0.9`). It takes the catalog and project from the task
parameters and the date and revision from the folder name (`<yyyy-mm-dd>_<revision>`), parses
every file of the project that is not yet in the processed list,
and records each file it wrote, so a nightly or file-arrival run never appends a day twice.

```python
import argparse, datetime as dt, re
from pathlib import Path
import ifcopenshell, ifcopenshell.util.element as eu, ifcopenshell.util.unit as uu
from pyspark.sql import SparkSession, functions as F

spark = SparkSession.builder.getOrCreate()   # do not rely on an injected `spark` in a Python task

DELIVERY = re.compile(r"(\d{4}-\d{2}-\d{2})_([A-Za-z0-9.-]+)")   # <yyyy-mm-dd>_<revision>
KEY = "project STRING, model STRING, revision STRING, export_date STRING, guid STRING, "
# Explicit schemas: Spark cannot infer the type of a column that is empty in a whole file.
ELEMENTS = KEY + ("ifc_class STRING, name STRING, object_type STRING, predefined_type STRING, "
                  "type_name STRING, storey STRING, container STRING, props MAP<STRING, STRING>")
QUANTITIES = KEY + ("qset STRING, name STRING, value DOUBLE, unit STRING, raw_value DOUBLE, "
                    "factor DOUBLE, source STRING")
KINDS = {"IfcQuantityLength": ("LENGTHUNIT", "m"), "IfcQuantityArea": ("AREAUNIT", "m2"),
         "IfcQuantityVolume": ("VOLUMEUNIT", "m3"), "IfcQuantityWeight": ("MASSUNIT", "kg")}

def unit_to_si(unit):  # same as sqlite-bim/ifc_query: prefix to the unit's power, mass in kg
    scale = 1.0
    while unit is not None and unit.is_a("IfcConversionBasedUnit"):
        scale *= unit.ConversionFactor.ValueComponent.wrappedValue
        unit = unit.ConversionFactor.UnitComponent
    if unit is not None and unit.is_a("IfcSIUnit"):
        power = {"SQUARE_METRE": 2, "CUBIC_METRE": 3}.get(unit.Name, 1)
        scale *= uu.get_prefix_multiplier(unit.Prefix) ** power
        scale /= 1000.0 if unit.Name == "GRAM" else 1.0
    return scale

def find_storey(el):  # the storey above the element, through spaces and assemblies
    node = el
    for _ in range(32):
        parent = (eu.get_container(node) if node.is_a("IfcElement") else None) or eu.get_aggregate(node)
        if parent is None or parent.is_a("IfcBuildingStorey"):
            return parent
        node = parent
    return None

def parse(path, project, revision, export_date):
    f = ifcopenshell.open(str(path))
    project_units = {u: uu.get_project_unit(f, u) for u, _ in KINDS.values()}
    key = dict(project=project, model=path.stem, revision=revision, export_date=export_date)
    spatial = "IfcSpatialStructureElement" if f.schema == "IFC2X3" else "IfcSpatialElement"
    elements, qtos = [], []
    physical = [e for e in f.by_type("IfcElement")       # same elements as sqlite-bim
                if not e.is_a("IfcFeatureElement") and not e.is_a("IfcVirtualElement")]
    for el in physical + list(f.by_type(spatial)):
        ty, st = eu.get_type(el), find_storey(el)
        ct = eu.get_container(el) if el.is_a("IfcElement") else None
        props = {f"{ps}.{k}": None if v is None else str(v) for ps, d in eu.get_psets(el, psets_only=True).items()
                 for k, v in d.items() if k != "id"}
        elements.append(dict(**key, guid=el.GlobalId, ifc_class=el.is_a(), name=el.Name,
                            object_type=getattr(el, "ObjectType", None),
                            predefined_type=getattr(el, "PredefinedType", None),
                            type_name=ty.Name if ty else None, storey=st.Name if st else None,
                            container=ct.Name if ct else None, props=props))
        for owner in (ty, el):                           # type quantities, then the element's own
            for qset, d in (eu.get_psets(owner, qtos_only=True, should_inherit=False) if owner else {}).items():
                for q in f.by_id(d["id"]).Quantities if "id" in d else []:
                    unit_type, unit = KINDS.get(q.is_a(), (None, None))
                    if not unit_type or isinstance(q[3], bool) or not isinstance(q[3], (int, float)):
                        continue
                    factor = unit_to_si(q.Unit or project_units[unit_type])  # a quantity's own Unit wins
                    qtos.append(dict(**key, guid=el.GlobalId, qset=qset, name=q.Name,
                                    value=float(q[3]) * factor, unit=unit, raw_value=float(q[3]),
                                    factor=factor, source="type" if owner is ty else "instance"))
    return elements, qtos

args = argparse.ArgumentParser()
args.add_argument("--project", required=True)
args.add_argument("--catalog", required=True)               # bim or bim_dev, from the bundle target
a = args.parse_args()
for text in (a.project, a.catalog):                         # they become folder and table names
    if not re.fullmatch(r"[A-Za-z0-9_-]+", text):
        raise SystemExit(f"invalid project or catalog {text!r}")
RAW, OUT = Path(f"/Volumes/{a.catalog}/raw/models"), f"/Volumes/{a.catalog}/raw/exports"
PROCESSED = f"`{a.catalog}`.raw.processed_files"            # project, file, revision, parsed_at
spark.sql(f"CREATE TABLE IF NOT EXISTS {PROCESSED} (project STRING, file STRING, revision STRING, parsed_at TIMESTAMP)")
done = {r.file for r in spark.table(PROCESSED).where(F.col("project") == a.project).collect()}
folders = sorted(p for p in (RAW / a.project).iterdir() if p.is_dir())
bad = [p.name for p in folders if not DELIVERY.fullmatch(p.name)]
if bad:                                                  # the revision is part of every key: do not guess
    raise SystemExit(f"folders must be named <yyyy-mm-dd>_<revision>: {', '.join(bad)}")
for folder in folders:
    day, revision = DELIVERY.fullmatch(folder.name).groups()
    for p in sorted(folder.glob("*.ifc")):                  # one file at a time
        if str(p) in done:
            continue
        elements, qtos = parse(p, a.project, revision, day)
        spark.createDataFrame(elements, ELEMENTS).write.mode("append").parquet(f"{OUT}/elements/")
        if qtos:
            spark.createDataFrame(qtos, QUANTITIES).write.mode("append").parquet(f"{OUT}/quantities/")
        spark.createDataFrame([(a.project, str(p), revision, dt.datetime.now())],
                              "project STRING, file STRING, revision STRING, parsed_at TIMESTAMP"
                              ).write.mode("append").saveAsTable(PROCESSED)
```

* The sketch parses on the driver, one file at a time. That is enough for a few models a
  night. For many files, parallelise with a `for_each_task` over the file list (one task
  per file) or `mapInPandas` over a DataFrame of paths, and size memory for the largest
  model: IfcOpenShell holds the whole file in memory (serverless memory is limited; check
  the job's memory setting).
* `value` is SI per quantity kind (never the length factor squared); `raw_value`,
  `factor` and `source` (type or instance) are kept for audit. A quantity's own `Unit`
  wins over the project unit.
* `storey` is the `IfcBuildingStorey` found through spaces and assemblies and
  `container` the direct container, as in `sqlite-bim`; spatial elements (spaces) are
  rows too, openings and virtual elements are not, so counts match `sqlite-bim`.
* A failure after the Parquet write and before the processed row re-parses that file on
  the next run: deduplicate bronze on `(project, model, revision, guid)` or make the
  write and the record one Delta transaction. Sketch tested in parts only (unverified as
  a whole job).
