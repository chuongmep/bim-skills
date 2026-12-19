# /// script
# requires-python = ">=3.10"
# dependencies = ["ifcopenshell>=0.8.4,<0.9"]
# ///
"""Flatten one or more IFC models into a SQLite database (and optional CSV files) for analysis.

Tables: models, elements, properties, quantities, materials (one row per value, long
format) plus views v_counts and v_props. ``elements`` holds physical elements and spatial
elements: ``IfcFeatureElement`` (openings, projections, voiding features) and
``IfcVirtualElement`` are not counted, matching ``ifc_summary.py``. Quantities are stored
in SI (m, m2, m3, kg, s), each converted with the file's own unit for its kind
(LENGTHUNIT, AREAUNIT, VOLUMEUNIT, MASSUNIT, TIMEUNIT); the raw value and the factor are
kept. Properties keep their IFC measure type (``measure_type``); length, area, volume and
mass measures also get ``num_si`` (from the property's own ``Unit``, else the project
unit; empty when that unit cannot be converted), because a ``Width`` property in a Revit mm export is
900, not 0.9. Enumerated and list values are joined with "; ", complex properties are
flattened to ``Complex.Sub``. ``models`` records the authoring tool, the header time stamp
and the SHA-256 of each file, so a table can be traced back to the exact file. Power BI,
Databricks, pandas and any SQL tool can read it.

Not exported: geometry, placements, systems and groups, space boundaries, classification
references, material layer thicknesses.

Exit codes: 0 written, 2 bad input (missing or unreadable file, duplicate model names,
existing output or CSV files without --overwrite, unwritable output path).

Examples::

    uv run scripts/ifc_to_sqlite.py arch.ifc mep.ifc -o project.sqlite
    uv run scripts/ifc_to_sqlite.py model.ifc -o model.sqlite --csv out/ --overwrite
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import os
import sqlite3
import sys
from pathlib import Path

SCHEMA = """
CREATE TABLE models (model TEXT PRIMARY KEY, file TEXT, schema TEXT, length_unit_m REAL,
                     area_unit_m2 REAL, volume_unit_m3 REAL, mass_unit_kg REAL,
                     exported_at TEXT DEFAULT CURRENT_TIMESTAMP, authoring_tool TEXT,
                     file_timestamp TEXT, file_sha256 TEXT);
CREATE TABLE elements (model TEXT, guid TEXT, ifc_class TEXT, name TEXT, object_type TEXT,
                       predefined_type TEXT, type_name TEXT, storey TEXT, storey_elevation REAL,
                       container TEXT, PRIMARY KEY (model, guid));
CREATE TABLE properties (model TEXT, guid TEXT, pset TEXT, name TEXT, value TEXT, num REAL,
                         source TEXT, measure_type TEXT, num_si REAL);
CREATE TABLE quantities (model TEXT, guid TEXT, qset TEXT, name TEXT, value REAL, kind TEXT,
                         unit TEXT, raw_value REAL, factor REAL);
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


# measure type -> unit type whose project unit the value is in
MEASURE_UNITS = {
    "IfcLengthMeasure": "LENGTHUNIT",
    "IfcPositiveLengthMeasure": "LENGTHUNIT",
    "IfcNonNegativeLengthMeasure": "LENGTHUNIT",
    "IfcAreaMeasure": "AREAUNIT",
    "IfcVolumeMeasure": "VOLUMEUNIT",
    "IfcMassMeasure": "MASSUNIT",
}


def text_value(value) -> str | None:
    """One text cell: lists and enumerations joined with '; '."""
    if value is None:
        return None
    if isinstance(value, (list, tuple)):
        return "; ".join(str(v) for v in value)
    return str(value)


def flatten(name: str, value, out: dict) -> None:
    """Complex properties come back from get_psets as dicts: Complex.Sub = value."""
    if isinstance(value, dict):
        for sub, inner in value.items():
            if sub not in ("id", "type", "properties"):
                flatten(f"{name}.{sub}", inner, out)
        for sub, inner in (value.get("properties") or {}).items():
            flatten(f"{name}.{sub}", inner, out)
    else:
        out[name] = value


def measure_types(pset) -> dict[str, tuple]:
    """Property name -> (IFC measure type of its single value, the property's own Unit or None)."""
    types: dict[str, tuple] = {}
    for prop in getattr(pset, "HasProperties", None) or []:
        if prop.is_a("IfcPropertySingleValue") and prop.NominalValue is not None:
            types[prop.Name] = (prop.NominalValue.is_a(), prop.Unit)
    return types


def as_number(value) -> float | None:
    if isinstance(value, bool):
        return float(value)
    if isinstance(value, (int, float)):
        return float(value)
    return None


# IfcQuantity* class -> (kind, IfcUnitEnum, SI unit stored in quantities.unit)
QUANTITY_KINDS = {
    "IfcQuantityLength": ("length", "LENGTHUNIT", "m"),
    "IfcQuantityArea": ("area", "AREAUNIT", "m2"),
    "IfcQuantityVolume": ("volume", "VOLUMEUNIT", "m3"),
    "IfcQuantityWeight": ("mass", "MASSUNIT", "kg"),
    "IfcQuantityTime": ("time", "TIMEUNIT", "s"),
    "IfcQuantityCount": ("count", None, None),
    "IfcQuantityNumber": ("count", None, None),
}


def unit_factor(unit) -> float:
    """SI factor of one IfcNamedUnit (prefix and conversion factors applied).

    The SI prefix applies to the metre before the exponent: MILLI SQUARE_METRE is mm2 (1e-6 m2).
    """
    import ifcopenshell.util.unit as uu

    factor = 1.0
    while unit is not None and unit.is_a("IfcConversionBasedUnit"):
        component = unit.ConversionFactor
        factor *= component.ValueComponent.wrappedValue
        unit = component.UnitComponent
    if unit is not None and unit.is_a("IfcSIUnit"):
        power = {"SQUARE_METRE": 2, "CUBIC_METRE": 3}.get(unit.Name, 1)
        factor *= uu.get_prefix_multiplier(unit.Prefix) ** power
        if unit.Name == "GRAM":  # SI base for mass is the kilogram
            factor /= 1000.0
    return factor


def project_factors(ifc) -> dict[str, float]:
    """SI factor per unit type from the project's unit assignment (1.0 when not assigned)."""
    factors = {"LENGTHUNIT": 1.0, "AREAUNIT": 1.0, "VOLUMEUNIT": 1.0, "MASSUNIT": 1.0, "TIMEUNIT": 1.0}
    projects = ifc.by_type("IfcProject")
    units = projects[0].UnitsInContext if projects else None
    for unit in getattr(units, "Units", None) or []:
        unit_type = getattr(unit, "UnitType", None)
        if unit_type in factors:
            factors[unit_type] = unit_factor(unit)
    return factors


def property_factor(measure: str | None, unit, factors: dict[str, float]) -> float | None:
    """SI factor of a property value: its own Unit first, then the project unit; None if unknown."""
    unit_type = MEASURE_UNITS.get(measure or "")
    if unit_type is None:
        return None
    if unit is None:
        return factors[unit_type]
    if unit.is_a() in ("IfcSIUnit", "IfcConversionBasedUnit") and unit.UnitType == unit_type:
        return unit_factor(unit)
    return None  # derived or context-dependent unit: a wrong SI value is worse than none


def find_storey(el):
    """The IfcBuildingStorey above an element, through spaces and assemblies."""
    import ifcopenshell.util.element as eu

    node = el
    for _ in range(32):  # guard against cyclic decomposition
        parent = eu.get_container(node) if node.is_a("IfcElement") else None
        if parent is None:
            parent = eu.get_aggregate(node) or (eu.get_nest(node) if hasattr(eu, "get_nest") else None)
        if parent is None:
            return None
        if parent.is_a("IfcBuildingStorey"):
            return parent
        node = parent
    return None


def quantity_rows(owner, factors: dict[str, float]) -> dict[tuple[str, str], tuple]:
    """(qset, name) -> (si_value, kind, unit, raw_value, factor) for one element or type."""
    import ifcopenshell.util.element as eu

    rows: dict[tuple[str, str], tuple] = {}
    for qset_name, qtos in eu.get_psets(owner, qtos_only=True, should_inherit=False).items():
        qset = owner.file.by_id(qtos["id"]) if "id" in qtos else None
        for q in getattr(qset, "Quantities", None) or []:
            raw = q[3] if len(q) > 3 else None
            if isinstance(raw, bool) or not isinstance(raw, (int, float)):
                continue  # complex quantities and empty values
            kind, unit_type, si_unit = QUANTITY_KINDS.get(q.is_a(), ("other", None, None))
            if getattr(q, "Unit", None) is not None:
                factor = unit_factor(q.Unit)
            else:
                factor = factors.get(unit_type, 1.0) if unit_type else 1.0
            rows[(qset_name, q.Name)] = (float(raw) * factor, kind, si_unit, float(raw), factor)
    return rows


def export_model(con: sqlite3.Connection, path: Path, model_name: str) -> int:
    import ifcopenshell
    import ifcopenshell.util.element as eu
    import ifcopenshell.util.unit as uu

    ifc = ifcopenshell.open(str(path))
    factors = project_factors(ifc)
    try:
        header = ifc.header.file_name
        tool, stamp = header.originating_system or None, header.time_stamp or None
    except Exception:  # malformed headers are common
        tool = stamp = None
    con.execute(
        "INSERT INTO models (model, file, schema, length_unit_m, area_unit_m2, volume_unit_m3, "
        "mass_unit_kg, authoring_tool, file_timestamp, file_sha256) VALUES (?,?,?,?,?,?,?,?,?,?)",
        (
            model_name,
            path.name,
            ifc.schema,
            uu.calculate_unit_scale(ifc, "LENGTHUNIT"),
            factors["AREAUNIT"],
            factors["VOLUMEUNIT"],
            factors["MASSUNIT"],
            tool,
            stamp,
            hashlib.sha256(path.read_bytes()).hexdigest(),
        ),
    )
    spatial = "IfcSpatialStructureElement" if ifc.schema == "IFC2X3" else "IfcSpatialElement"
    physical = [
        e
        for e in ifc.by_type("IfcElement")
        if not e.is_a("IfcFeatureElement") and not e.is_a("IfcVirtualElement")
    ]
    products = physical + list(ifc.by_type(spatial))
    seen: set[str] = set()
    duplicates: list[str] = []
    for el in products:
        guid = el.GlobalId
        if guid in seen:  # a second copy would mix its properties into the first element's rows
            duplicates.append(guid)
            continue
        seen.add(guid)
        container = eu.get_container(el) if el.is_a("IfcElement") else None
        storey = find_storey(el)
        el_type = eu.get_type(el)
        elevation = getattr(storey, "Elevation", None) if storey is not None else None
        if elevation is not None:
            elevation = float(elevation) * factors["LENGTHUNIT"]
        con.execute(
            "INSERT OR IGNORE INTO elements VALUES (?,?,?,?,?,?,?,?,?,?)",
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
                container.Name if container is not None else None,
            ),
        )
        # Instance values override type values with the same pset/qset and name. Read
        # each owner without inheritance so type values are counted (and labelled) once.
        rows: dict[tuple[str, str], tuple] = {}
        qtys: dict[tuple[str, str], tuple] = {}
        for source, owner in (("type", el_type), ("instance", el)):
            if owner is None:
                continue
            for pset, props in eu.get_psets(owner, psets_only=True, should_inherit=False).items():
                types = measure_types(ifc.by_id(props["id"])) if "id" in props else {}
                values: dict = {}
                for name, value in props.items():
                    if name != "id":
                        flatten(name, value, values)
                for name, value in values.items():
                    rows[(pset, name)] = (value, source, *types.get(name, (None, None)))
            qtys.update(quantity_rows(owner, factors))
        con.executemany(
            "INSERT INTO quantities VALUES (?,?,?,?,?,?,?,?,?)",
            [(model_name, guid, qset, name, *v) for (qset, name), v in qtys.items()],
        )
        prop_rows = []
        for (pset, name), (v, src, mtype, unit) in rows.items():
            num = as_number(v)
            factor = property_factor(mtype, unit, factors)
            num_si = num * factor if num is not None and factor is not None else None
            prop_rows.append((model_name, guid, pset, name, text_value(v), num, src, mtype, num_si))
        con.executemany("INSERT INTO properties VALUES (?,?,?,?,?,?,?,?,?)", prop_rows)
        for material in eu.get_materials(el):
            label = getattr(material, "Name", None) or material.is_a()
            con.execute("INSERT INTO materials VALUES (?,?,?)", (model_name, guid, label))
    if duplicates:
        print(
            f"warning: {len(duplicates)} element(s) in {path.name} reuse a GlobalId "
            f"(first: {duplicates[0]}); only the first element of each GlobalId was exported "
            "(see model-health-check H03)",
            file=sys.stderr,
        )
    return len(products) - len(duplicates)


def write_csv(con: sqlite3.Connection, folder: Path) -> None:
    folder.mkdir(parents=True, exist_ok=True)
    for table in TABLES:
        cur = con.execute(f"SELECT * FROM {table}")
        with open(folder / f"{table}.csv", "w", newline="", encoding="utf-8") as fh:
            writer = csv.writer(fh)
            writer.writerow([c[0] for c in cur.description])
            writer.writerows(cur)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description=__doc__.splitlines()[0],
        epilog="Example: ifc_to_sqlite.py arch.ifc mep.ifc -o project.sqlite --csv out/. "
        "Exit codes: 0 written, 2 bad input.",
    )
    parser.add_argument("models", nargs="+", type=Path, help="IFC files")
    parser.add_argument("-o", "--output", type=Path, required=True, help="SQLite file to create")
    parser.add_argument("--csv", type=Path, metavar="DIR", help="also write one CSV per table")
    parser.add_argument(
        "--overwrite", action="store_true", help="replace an existing output file and CSV files"
    )
    args = parser.parse_args(argv)
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")

    for path in args.models:
        if not path.is_file():
            print(f"error: {path} not found", file=sys.stderr)
            return 2
    names = [p.stem for p in args.models]
    if len(set(names)) != len(names):
        print("error: model file names must be unique (they become the 'model' key)", file=sys.stderr)
        return 2
    if args.csv and any((args.csv / f"{table}.csv").exists() for table in TABLES):
        if not args.overwrite:
            print(f"error: {args.csv} already has CSV files; use --overwrite", file=sys.stderr)
            return 2
    if args.output.resolve() in {p.resolve() for p in args.models}:
        print(f"error: --output {args.output} is an input model", file=sys.stderr)
        return 2
    if args.output.exists() and not args.overwrite:
        print(f"error: {args.output} exists; use --overwrite", file=sys.stderr)
        return 2
    # Build next to the target and swap at the end, so a failed export keeps the old database.
    partial = args.output.with_name(f"{args.output.name}.{os.getpid()}.partial")
    try:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        partial.unlink(missing_ok=True)
        con = sqlite3.connect(partial)
    except (OSError, sqlite3.Error) as exc:
        print(f"error: cannot write {args.output}: {exc}", file=sys.stderr)
        return 2
    try:
        con.executescript(SCHEMA)
        for path, name in zip(args.models, names, strict=True):
            try:
                count = export_model(con, path, name)
            except Exception as exc:  # IfcOpenShell raises various errors on broken files
                print(f"error: cannot read {path}: {exc}", file=sys.stderr)
                return 2
            print(f"{path.name}: {count} elements", file=sys.stderr)
        con.commit()
        con.close()
        try:
            os.replace(partial, args.output)
        except OSError as exc:
            print(f"error: cannot replace {args.output}: {exc}", file=sys.stderr)
            return 2
    finally:
        con.close()
        partial.unlink(missing_ok=True)
    if args.csv:
        con = sqlite3.connect(args.output)
        try:
            write_csv(con, args.csv)
        except OSError as exc:
            print(f"error: cannot write CSV files to {args.csv}: {exc}", file=sys.stderr)
            return 2
        finally:
            con.close()
    print(f"wrote {args.output}", file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main())
