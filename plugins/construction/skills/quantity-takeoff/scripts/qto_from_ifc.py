# /// script
# requires-python = ">=3.10"
# dependencies = ["ifcopenshell>=0.8.4,<0.9"]
# ///
"""Take off quantities from an IFC model, grouped by class, type and storey.

Sums every numeric quantity in the elements' quantity sets (Qto_*BaseQuantities and
custom sets) and counts elements, so each total can be traced to the model. Elements
without any quantity set are reported as ``missing-quantities``: export the IFC with
base quantities, or compute them, before you trust the totals.

Examples::

    uv run scripts/qto_from_ifc.py model.ifc
    uv run scripts/qto_from_ifc.py model.ifc --class IfcWall --class IfcSlab --group-by class,type
    uv run scripts/qto_from_ifc.py model.ifc --csv qto.csv --format json

Exit codes: 0 every element has quantities, 1 some do not, 2 usage or read error.
"""

from __future__ import annotations

import argparse
import csv
import json
import sys
from collections import defaultdict
from pathlib import Path

GROUP_KEYS = ("class", "type", "storey", "qto")
SKIP = ("IfcFeatureElement", "IfcVirtualElement")


def element_keys(element) -> dict:
    import ifcopenshell.util.element as ue

    etype = ue.get_type(element)
    storey = ue.get_container(element)
    return {
        "class": element.is_a(),
        "type": (etype.Name if etype else None) or "(no type)",
        "storey": (storey.Name if storey else None) or "(no storey)",
    }


def take_off(path: Path, classes: list[str], group_by: list[str]) -> dict:
    import ifcopenshell
    import ifcopenshell.util.element as ue
    import ifcopenshell.util.unit as uu

    model = ifcopenshell.open(str(path))
    roots = classes or ["IfcElement"]
    elements = {e.id(): e for c in roots for e in model.by_type(c)}
    elements = [e for e in elements.values() if not any(e.is_a(s) for s in SKIP)]

    groups: dict[tuple, dict] = defaultdict(lambda: {"count": 0, "quantities": defaultdict(float)})
    missing = []
    for element in elements:
        keys = element_keys(element)
        qtos = ue.get_psets(element, qtos_only=True)
        if not qtos:
            missing.append({"id": element.GlobalId, "class": element.is_a(), "name": element.Name})
        qto_names = sorted(qtos) or ["(none)"]
        keys["qto"] = ", ".join(qto_names)
        group = groups[tuple(keys[k] for k in group_by)]
        group["count"] += 1
        for qto in qtos.values():
            for name, value in qto.items():
                if name != "id" and isinstance(value, (int, float)) and not isinstance(value, bool):
                    group["quantities"][name] += value

    rows = []
    for key, data in sorted(groups.items(), key=lambda kv: [str(k) for k in kv[0]]):
        row = dict(zip(group_by, key, strict=True))
        row["count"] = data["count"]
        row.update({k: round(v, 6) for k, v in sorted(data["quantities"].items())})
        rows.append(row)
    return {
        "file": str(path),
        "schema": model.schema,
        "length_unit_in_metres": uu.calculate_unit_scale(model),
        "elements": len(elements),
        "rows": rows,
        "missing_quantities": missing,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("ifc", type=Path)
    parser.add_argument(
        "--class",
        dest="classes",
        action="append",
        default=[],
        help="IFC class to include, with subclasses (repeatable; default IfcElement)",
    )
    parser.add_argument(
        "--group-by", default="class,type,storey", help=f"comma-separated keys from {', '.join(GROUP_KEYS)}"
    )
    parser.add_argument("--csv", type=Path, help="also write the grouped table to this CSV file")
    parser.add_argument("--format", choices=["table", "json"], default="table")
    args = parser.parse_args(argv)
    group_by = [k.strip() for k in args.group_by.split(",") if k.strip()]
    if not group_by or any(k not in GROUP_KEYS for k in group_by):
        print(f"error: --group-by takes {', '.join(GROUP_KEYS)}", file=sys.stderr)
        return 2
    if not args.ifc.is_file():
        print(f"error: {args.ifc} not found", file=sys.stderr)
        return 2
    try:
        result = take_off(args.ifc, args.classes, group_by)
    except Exception as exc:  # unreadable IFC, unknown class
        print(f"error: cannot take off {args.ifc}: {exc}", file=sys.stderr)
        return 2

    columns = (
        group_by + ["count"] + sorted({k for r in result["rows"] for k in r} - set(group_by) - {"count"})
    )
    if args.csv:
        with args.csv.open("w", newline="", encoding="utf-8") as fh:
            writer = csv.DictWriter(fh, fieldnames=columns)
            writer.writeheader()
            writer.writerows(result["rows"])
    if args.format == "json":
        print(json.dumps(result, indent=2))
    else:
        print(
            f"{result['file']} ({result['schema']}), length unit = {result['length_unit_in_metres']} m, "
            f"{result['elements']} element(s)"
        )
        print(" | ".join(columns))
        for row in result["rows"]:
            print(" | ".join(str(row.get(c, "")) for c in columns))
        if result["missing_quantities"]:
            print(
                f"[missing-quantities] {len(result['missing_quantities'])} element(s) without quantity sets"
            )
    return 1 if result["missing_quantities"] else 0


if __name__ == "__main__":
    sys.exit(main())
