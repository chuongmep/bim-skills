# /// script
# requires-python = ">=3.10"
# dependencies = ["ifcopenshell>=0.8.4"]
# ///
"""Flatten one or more IFC models into a SQLite database (and optional CSV files) for analysis.

Tables: models, elements, properties, quantities, materials (one row per value, long
format) plus views v_counts and v_props. Power BI, Databricks, pandas and any SQL tool
can read the result.

Examples::

    uv run scripts/ifc_to_sqlite.py arch.ifc mep.ifc -o project.sqlite
    uv run scripts/ifc_to_sqlite.py model.ifc -o model.sqlite --csv out/ --overwrite
"""

from __future__ import annotations

import argparse
import csv
import sqlite3
import sys
from pathlib import Path

SCHEMA = """
CREATE TABLE models (model TEXT PRIMARY KEY, file TEXT, schema TEXT, length_unit_m REAL,
                     exported_at TEXT DEFAULT CURRENT_TIMESTAMP);
CREATE TABLE elements (model TEXT, guid TEXT, ifc_class TEXT, name TEXT, object_type TEXT,
                       predefined_type TEXT, type_name TEXT, storey TEXT, storey_elevation REAL,
                       PRIMARY KEY (model, guid));
CREATE TABLE properties (model TEXT, guid TEXT, pset TEXT, name TEXT, value TEXT, num REAL,
                         source TEXT);
CREATE TABLE quantities (model TEXT, guid TEXT, qset TEXT, name TEXT, value REAL);
CREATE TABLE materials (model TEXT, guid TEXT, material TEXT);
CREATE INDEX ix_props ON properties (pset, name);
CREATE INDEX ix_props_guid ON properties (model, guid);
CREATE INDEX ix_qtos_guid ON quantities (model, guid);
CREATE VIEW v_counts AS
  SELECT model, ifc_class, storey, COUNT(*) AS n FROM elements GROUP BY model, ifc_class, storey;
CREATE VIEW v_props AS
  SELECT e.model, e.guid, e.ifc_class, e.name, e.storey, p.pset, p.name AS property, p.value, p.num
  FROM elements e JOIN properties p ON p.model = e.model AND p.guid = e.guid;
"""
TABLES = ["models", "elements", "properties", "quantities", "materials"]


def as_number(value) -> float | None:
    if isinstance(value, bool):
        return float(value)
    if isinstance(value, (int, float)):
        return float(value)
    return None


def export_model(con: sqlite3.Connection, path: Path, model_name: str) -> int:
    import ifcopenshell
    import ifcopenshell.util.element as eu
    import ifcopenshell.util.unit as uu

    ifc = ifcopenshell.open(str(path))
    con.execute(
        "INSERT INTO models (model, file, schema, length_unit_m) VALUES (?,?,?,?)",
        (model_name, path.name, ifc.schema, uu.calculate_unit_scale(ifc)),
    )
    spatial = "IfcSpatialStructureElement" if ifc.schema == "IFC2X3" else "IfcSpatialElement"
    products = list(ifc.by_type("IfcElement")) + list(ifc.by_type(spatial))
    for el in products:
        guid = el.GlobalId
        storey = eu.get_container(el)
        el_type = eu.get_type(el)
        elevation = getattr(storey, "Elevation", None) if storey is not None else None
        con.execute(
            "INSERT OR IGNORE INTO elements VALUES (?,?,?,?,?,?,?,?,?)",
            (
                model_name,
                guid,
                el.is_a(),
                el.Name,
                getattr(el, "ObjectType", None),
                getattr(el, "PredefinedType", None),
                el_type.Name if el_type else None,
                storey.Name if storey is not None else None,
                elevation,
            ),
        )
        # Instance values override type values with the same pset/qset and name. Read
        # each owner without inheritance so type values are counted (and labelled) once.
        rows: dict[tuple[str, str], tuple[str, str]] = {}
        qtys: dict[tuple[str, str], float] = {}
        for source, owner in (("type", el_type), ("instance", el)):
            if owner is None:
                continue
            for pset, props in eu.get_psets(owner, psets_only=True, should_inherit=False).items():
                for name, value in props.items():
                    if name != "id":
                        rows[(pset, name)] = (value, source)
            for qset, qtos in eu.get_psets(owner, qtos_only=True, should_inherit=False).items():
                for name, value in qtos.items():
                    if name != "id" and as_number(value) is not None:
                        qtys[(qset, name)] = float(value)
        con.executemany(
            "INSERT INTO quantities VALUES (?,?,?,?,?)",
            [(model_name, guid, qset, name, v) for (qset, name), v in qtys.items()],
        )
        con.executemany(
            "INSERT INTO properties VALUES (?,?,?,?,?,?,?)",
            [
                (model_name, guid, pset, name, None if v is None else str(v), as_number(v), src)
                for (pset, name), (v, src) in rows.items()
            ],
        )
        for material in eu.get_materials(el):
            label = getattr(material, "Name", None) or material.is_a()
            con.execute("INSERT INTO materials VALUES (?,?,?)", (model_name, guid, label))
    return len(products)


def write_csv(con: sqlite3.Connection, folder: Path) -> None:
    folder.mkdir(parents=True, exist_ok=True)
    for table in TABLES:
        cur = con.execute(f"SELECT * FROM {table}")
        with open(folder / f"{table}.csv", "w", newline="", encoding="utf-8") as fh:
            writer = csv.writer(fh)
            writer.writerow([c[0] for c in cur.description])
            writer.writerows(cur)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("models", nargs="+", type=Path, help="IFC files")
    parser.add_argument("-o", "--output", type=Path, required=True, help="SQLite file to create")
    parser.add_argument("--csv", type=Path, metavar="DIR", help="also write one CSV per table")
    parser.add_argument("--overwrite", action="store_true", help="replace an existing output file")
    args = parser.parse_args(argv)

    for path in args.models:
        if not path.is_file():
            print(f"error: {path} not found", file=sys.stderr)
            return 2
    names = [p.stem for p in args.models]
    if len(set(names)) != len(names):
        print("error: model file names must be unique (they become the 'model' key)", file=sys.stderr)
        return 2
    if args.output.exists():
        if not args.overwrite:
            print(f"error: {args.output} exists; use --overwrite", file=sys.stderr)
            return 2
        args.output.unlink()

    con = sqlite3.connect(args.output)
    try:
        con.executescript(SCHEMA)
        for path, name in zip(args.models, names, strict=True):
            try:
                count = export_model(con, path, name)
            except Exception as exc:  # IfcOpenShell raises various errors on broken files
                print(f"error: cannot read {path}: {exc}", file=sys.stderr)
                con.close()
                args.output.unlink(missing_ok=True)
                return 2
            print(f"{path.name}: {count} elements", file=sys.stderr)
        con.commit()
        if args.csv:
            write_csv(con, args.csv)
    finally:
        con.close()
    print(f"wrote {args.output}", file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main())
