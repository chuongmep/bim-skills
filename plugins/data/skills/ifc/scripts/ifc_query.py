# /// script
# requires-python = ">=3.10"
# dependencies = ["ifcopenshell>=0.8.4,<0.9"]
# ///
"""Select IFC elements with an IfcOpenShell selector query and tabulate their values.

Examples::

    uv run scripts/ifc_query.py model.ifc "IfcWall"
    uv run scripts/ifc_query.py model.ifc "IfcWall, Pset_WallCommon.FireRating=NULL" --count
    uv run scripts/ifc_query.py model.ifc "IfcDoor, location=\"Level 1\"" \\
        -c Name -c type.Name -c Pset_DoorCommon.FireRating --format csv -o doors.csv
    uv run scripts/ifc_query.py model.ifc "IfcElement" --group-by class

Columns are IfcOpenShell value queries: attribute names (``Name``, ``Tag``,
``PredefinedType``), ``Pset.Property`` / ``Qto.Quantity``, ``type.Name``,
``storey.Name``, ``container.Name``, ``material.Name``, ``class``, ``id``.

``--si`` converts quantity columns (``Qto_WallBaseQuantities.NetVolume``) to SI with the
quantity's own ``Unit``, else the file's unit for that kind (LENGTHUNIT, AREAUNIT,
VOLUMEUNIT, MASSUNIT). Without it, quantities are printed as stored in the file; the
converted columns and their SI units are listed on stderr (column names stay the same,
so scripts reading the JSON keep working).
Property values (``Pset_DoorCommon.Width`` style measures in a Pset) are never converted.

Exit codes: 0 done (also when nothing matches), 2 bad input (missing file, unknown IFC class,
invalid selector).
"""

from __future__ import annotations

import argparse
import csv
import io
import json
import re
import sys
from collections import Counter
from pathlib import Path

import ifcopenshell
import ifcopenshell.ifcopenshell_wrapper as wrapper
import ifcopenshell.util.selector

DEFAULT_COLUMNS = ["id", "class", "GlobalId", "Name", "type.Name", "storey.Name"]


def value(element: ifcopenshell.entity_instance, query: str):
    if query == "id":
        return element.id()
    if query == "class":
        return element.is_a()
    try:
        result = ifcopenshell.util.selector.get_element_value(element, query)
    except Exception:  # unknown attribute for this class, malformed query, ...
        return None
    if isinstance(result, ifcopenshell.entity_instance):
        return getattr(result, "Name", None) or f"#{result.id()}"
    if isinstance(result, (list, tuple)):
        return "; ".join(str(v) for v in result)
    return result


SI_UNIT = {"LENGTHUNIT": "m", "AREAUNIT": "m2", "VOLUMEUNIT": "m3", "MASSUNIT": "kg"}
QUANTITY_UNITS = {
    "IfcQuantityLength": "LENGTHUNIT",
    "IfcQuantityArea": "AREAUNIT",
    "IfcQuantityVolume": "VOLUMEUNIT",
    "IfcQuantityWeight": "MASSUNIT",
}


def unit_to_si(unit) -> float:
    """SI factor (m, m2, m3, kg) of one IFC named unit.

    ifcopenshell.util.unit.calculate_unit_scale applies an SI prefix once and measures mass
    from grams. Here the prefix applies to the metre before the exponent (MILLI SQUARE_METRE
    is mm2, 1e-6 m2) and mass is in kilograms.
    """
    import ifcopenshell.util.unit as uu

    scale = 1.0
    while unit is not None and unit.is_a("IfcConversionBasedUnit"):
        factor = unit.ConversionFactor
        scale *= factor.ValueComponent.wrappedValue
        unit = factor.UnitComponent
    if unit is not None and unit.is_a("IfcSIUnit"):
        power = {"SQUARE_METRE": 2, "CUBIC_METRE": 3}.get(unit.Name, 1)
        scale *= uu.get_prefix_multiplier(unit.Prefix) ** power
        if unit.Name == "GRAM":
            scale /= 1000.0
    return scale


def project_unit_scale(model, unit_type: str) -> float:
    """SI factor of the project's unit of one type (1.0 when the type is not assigned)."""
    import ifcopenshell.util.unit as uu

    unit = uu.get_project_unit(model, unit_type)
    return unit_to_si(unit) if unit is not None else 1.0


def si_factors(model) -> dict[str, float]:
    return {u: project_unit_scale(model, u) for u in QUANTITY_UNITS.values()}


def quantity_factor(
    element, column: str, factors: dict[str, float], units: dict | None = None
) -> float | None:
    """SI factor for a ``Qset.Quantity`` column, from the quantity's own class; else None."""
    import ifcopenshell.util.element as eu

    qset_name, _, name = column.partition(".")
    if not name:
        return None
    for owner in (element, eu.get_type(element)):
        if owner is None:
            continue
        qtos = eu.get_psets(owner, qtos_only=True, should_inherit=False).get(qset_name)
        if not qtos or "id" not in qtos:
            continue
        for q in element.file.by_id(qtos["id"]).Quantities or []:
            if q.Name == name:
                unit_type = QUANTITY_UNITS.get(q.is_a())
                if unit_type and units is not None:
                    units[column] = SI_UNIT[unit_type]
                if unit_type is None:
                    return None
                own_unit = getattr(q, "Unit", None)  # overrides the project unit
                return factors[unit_type] if own_unit is None else unit_to_si(own_unit)
    return None


class UnknownClass(ValueError):
    """A class named in the selector is not in the model's schema."""


CLASS_TOKEN = re.compile(r"^!?\s*(Ifc[A-Za-z0-9_]+)$")


def check_classes(selector: str, schema: str) -> None:
    """Reject class names the schema does not declare, so a typo is not a silent 0."""
    for part in re.split(r"[,+]", selector):
        match = CLASS_TOKEN.match(part.strip())
        if not match:
            continue
        try:
            wrapper.schema_by_name(schema).declaration_by_name(match.group(1))
        except Exception:  # RuntimeError / IndexError for unknown names, depending on version
            raise UnknownClass(f"unknown IFC class {match.group(1)!r} in {schema} (typo?)") from None


def query(
    path: Path, selector: str, columns: list[str], si: bool = False, units: dict | None = None
) -> list[dict]:
    model = ifcopenshell.open(str(path))
    check_classes(selector, model.schema)
    elements = ifcopenshell.util.selector.filter_elements(model, selector)
    factors = si_factors(model) if si else {}
    rows = []
    for e in elements:
        row = {col: value(e, col) for col in columns}
        if si:
            for col, val in row.items():
                if isinstance(val, (int, float)) and not isinstance(val, bool):
                    factor = quantity_factor(e, col, factors, units)
                    if factor is not None:
                        row[col] = val * factor
        rows.append(row)
    rows.sort(key=lambda r: (str(r.get("class") or ""), str(r.get("Name") or ""), r.get("id") or 0))
    return rows


def render(rows: list[dict], columns: list[str], fmt: str) -> str:
    if fmt == "json":
        return json.dumps(rows, indent=2, default=str)
    if fmt == "csv":
        buffer = io.StringIO()
        writer = csv.DictWriter(buffer, fieldnames=columns, lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)
        return buffer.getvalue()
    if not rows:
        return "(no elements)"
    cells = [[("" if r[c] is None else str(r[c])) for c in columns] for r in rows]
    widths = [min(max(len(c), *(len(row[i]) for row in cells)), 48) for i, c in enumerate(columns)]
    lines = ["  ".join(c.ljust(w) for c, w in zip(columns, widths, strict=True))]
    lines.append("  ".join("-" * w for w in widths))
    lines += ["  ".join(v[:w].ljust(w) for v, w in zip(row, widths, strict=True)) for row in cells]
    lines.append(f"\n{len(rows)} row(s)")
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description=__doc__.splitlines()[0],
        epilog='Example: ifc_query.py model.ifc "IfcDoor" -c Name -c Qto_DoorBaseQuantities.Area --si '
        "--format csv -o doors.csv. Exit codes: 0 done, 2 bad input.",
    )
    parser.add_argument("ifc", type=Path, help="path to the .ifc file")
    parser.add_argument("selector", help='selector query, e.g. "IfcWall, Pset_WallCommon.IsExternal=TRUE"')
    parser.add_argument("-c", "--column", action="append", dest="columns", help="value query (repeatable)")
    parser.add_argument("--count", action="store_true", help="print only the number of matches")
    parser.add_argument("--group-by", metavar="QUERY", help="count matches grouped by a value query")
    parser.add_argument("--limit", type=int, default=0, help="show at most N rows (0 = all)")
    parser.add_argument("--si", action="store_true", help="convert quantity columns to m, m2, m3, kg")
    parser.add_argument("--format", choices=["table", "csv", "json"], default="table")
    parser.add_argument("-o", "--output", type=Path, help="write to a file instead of stdout")
    args = parser.parse_args(argv)
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")

    if not args.ifc.is_file():
        print(f"error: {args.ifc} not found", file=sys.stderr)
        return 2
    if args.output and args.output.resolve() == args.ifc.resolve():
        print("error: --output is the input IFC file", file=sys.stderr)
        return 2
    columns = args.columns or DEFAULT_COLUMNS
    if args.group_by and args.group_by not in columns:
        columns = [*columns, args.group_by]
    try:
        converted: dict[str, str] = {}
        rows = query(args.ifc, args.selector, columns, args.si, converted)
    except UnknownClass as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    except Exception as exc:  # selector syntax errors come from the lark parser
        print(f"error: invalid selector {args.selector!r}: {exc}", file=sys.stderr)
        return 2

    if args.si:
        note = ", ".join(f"{c} [{u}]" for c, u in converted.items()) or "none (no Qto_ quantity columns)"
        print(f"SI columns: {note}", file=sys.stderr)
    if not rows:
        print(f"warning: no element matches {args.selector!r}", file=sys.stderr)
    if args.count:
        text = str(len(rows))
    elif args.group_by:
        counts = Counter("" if r[args.group_by] is None else str(r[args.group_by]) for r in rows)
        grouped = [{args.group_by: k, "count": n} for k, n in counts.most_common()]
        text = render(grouped, [args.group_by, "count"], args.format)
    else:
        text = render(rows[: args.limit] if args.limit else rows, columns, args.format)

    if args.output:
        args.output.write_text(text + ("" if text.endswith("\n") else "\n"), encoding="utf-8")
        print(f"wrote {args.output} ({len(rows)} element(s))", file=sys.stderr)
    else:
        print(text)
    return 0


if __name__ == "__main__":
    sys.exit(main())
