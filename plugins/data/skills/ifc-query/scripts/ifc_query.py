# /// script
# requires-python = ">=3.10"
# dependencies = ["ifcopenshell>=0.8.4"]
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
"""

from __future__ import annotations

import argparse
import csv
import io
import json
import sys
from collections import Counter
from pathlib import Path

import ifcopenshell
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


def query(path: Path, selector: str, columns: list[str]) -> list[dict]:
    model = ifcopenshell.open(str(path))
    elements = ifcopenshell.util.selector.filter_elements(model, selector)
    rows = [{col: value(e, col) for col in columns} for e in elements]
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
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("ifc", type=Path, help="path to the .ifc file")
    parser.add_argument("selector", help='selector query, e.g. "IfcWall, Pset_WallCommon.IsExternal=TRUE"')
    parser.add_argument("-c", "--column", action="append", dest="columns", help="value query (repeatable)")
    parser.add_argument("--count", action="store_true", help="print only the number of matches")
    parser.add_argument("--group-by", metavar="QUERY", help="count matches grouped by a value query")
    parser.add_argument("--limit", type=int, default=0, help="show at most N rows (0 = all)")
    parser.add_argument("--format", choices=["table", "csv", "json"], default="table")
    parser.add_argument("-o", "--output", type=Path, help="write to a file instead of stdout")
    args = parser.parse_args(argv)

    if not args.ifc.is_file():
        print(f"error: {args.ifc} not found", file=sys.stderr)
        return 2
    columns = args.columns or DEFAULT_COLUMNS
    if args.group_by and args.group_by not in columns:
        columns = [*columns, args.group_by]
    try:
        rows = query(args.ifc, args.selector, columns)
    except Exception as exc:  # selector syntax errors come from the lark parser
        print(f"error: invalid selector {args.selector!r}: {exc}", file=sys.stderr)
        return 2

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
