# Parse task: IFC to Parquet rows

The job task of `databricks-bim` (section 3, ETL). Python with `ifcopenshell` in the job
environment; pin the same version the team uses locally (`>=0.8.4,<0.9`).

```python
from pathlib import Path
import ifcopenshell, ifcopenshell.util.element as eu, ifcopenshell.util.unit as uu
from pyspark.sql import Row

KINDS = {"IfcQuantityLength": ("LENGTHUNIT", "m"), "IfcQuantityArea": ("AREAUNIT", "m2"),
         "IfcQuantityVolume": ("VOLUMEUNIT", "m3"), "IfcQuantityWeight": ("MASSUNIT", "kg")}

def scales(f):  # each kind by its own unit: Revit mm exports keep m2 and m3
    s = {u: uu.calculate_unit_scale(f, u) for u, _ in KINDS.values()}
    if uu.get_project_unit(f, "MASSUNIT") is not None:
        s["MASSUNIT"] /= 1000                             # IFC mass is gram-based
    return s

def parse(path, project, revision, export_date):
    f = ifcopenshell.open(str(path))
    sc, key = scales(f), dict(project=project, model=path.stem, revision=revision,
                              export_date=export_date)
    elements, qtos = [], []
    for el in f.by_type("IfcElement"):
        st, ty = eu.get_container(el), eu.get_type(el)
        props = {f"{ps}.{k}": str(v) for ps, d in eu.get_psets(el, psets_only=True).items()
                 for k, v in d.items() if k != "id"}
        elements.append(Row(**key, guid=el.GlobalId, ifc_class=el.is_a(), name=el.Name,
                            type_name=ty.Name if ty else None,
                            storey=st.Name if st else None, props=props))
        for rel in getattr(el, "IsDefinedBy", []):
            qset = getattr(rel, "RelatingPropertyDefinition", None)
            if qset is None or not qset.is_a("IfcElementQuantity"):
                continue
            for q in qset.Quantities:
                unit_type, unit = KINDS.get(q.is_a(), (None, None))
                if unit_type and isinstance(q[3], (int, float)):
                    qtos.append(Row(**key, guid=el.GlobalId, qset=qset.Name, name=q.Name,
                                    value=float(q[3]) * sc[unit_type], unit=unit,
                                    raw_value=float(q[3]), factor=sc[unit_type]))
    return elements, qtos

day = Path("/Volumes/bim/raw/models/P001/2026-12-16")    # volumes are mounted as paths
for p in sorted(day.glob("*.ifc")):                      # one file at a time
    elements, qtos = parse(p, "P001", "C03", day.name)
    spark.createDataFrame(elements).write.mode("append").parquet("/Volumes/bim/raw/exports/elements/")
    if qtos:
        spark.createDataFrame(qtos).write.mode("append").parquet("/Volumes/bim/raw/exports/quantities/")
```

The sketch reads instance quantities only; add the type's (`eu.get_type`) when your
exporter puts `Qto_*` on types. `value` is SI; `raw_value` and `factor` are kept for audit.

