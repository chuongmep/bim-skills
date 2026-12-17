# /// script
# requires-python = ">=3.10"
# dependencies = []
# ///
"""Parse a BMS point list (CSV) into equipment, space and point type with a naming-convention regex.

The regex is applied to the point name column and must have the named group ``point``;
``equip`` and ``space`` are optional. ``--point-map`` (CSV ``code,point_type``) turns the
point code into a point type, for example ``SAT,Supply_Air_Temperature_Sensor`` (a Brick
class, or the tags you use). ``--equip-map`` (CSV ``code,asset``) can link equipment codes
to asset tags or IFC GlobalIds from the asset register. ``--ignore-case`` matches the regex
and the map codes without regard to case (``ahu01_sat`` finds ``AHU01`` and ``SAT``).

Output: the input rows plus ``equip``, ``space``, ``point``, ``point_type``, ``asset`` and
``status`` (``ok``, ``unparsed``, ``unknown-point``, ``unknown-equip``), to ``-o`` or stdout.
The summary goes to stderr.

Examples::

    uv run scripts/bms_points.py points.csv --pattern "^(?P<equip>AHU\\d+)_(?P<point>[A-Z]+)$"
    uv run scripts/bms_points.py points.csv \\
        --pattern "^(?P<space>L\\d{2}-\\d{3})_(?P<equip>VAV\\d+)_(?P<point>\\w+)$" \\
        --point-map point_types.csv --equip-map assets.csv -o mapping.csv

Exit codes: 0 every point mapped, 1 some points unparsed or unknown, 2 usage or input error.
"""

from __future__ import annotations

import argparse
import csv
import re
import sys
from collections import Counter
from pathlib import Path


def read_map(path: Path | None, key: str, value: str, fold: bool = False) -> dict[str, str]:
    if path is None:
        return {}
    with path.open(encoding="utf-8-sig", newline="") as fh:
        rows = {r[key].strip(): r[value].strip() for r in csv.DictReader(fh)}
    if fold:
        folded: dict[str, str] = {}
        for code, target in rows.items():
            if code.casefold() in folded and folded[code.casefold()] != target:
                raise ValueError(f"{path}: codes {code!r} differ only by case; drop --ignore-case")
            folded[code.casefold()] = target
        return folded
    return rows


def parse(
    rows: list[dict], name_col: str, pattern: re.Pattern, points: dict, equips: dict, fold: bool = False
) -> list[dict]:
    def key(text: str) -> str:
        return text.casefold() if fold else text

    out = []
    for row in rows:
        name = (row.get(name_col) or "").strip()
        match = pattern.search(name)
        groups = match.groupdict() if match else {}
        rec = {
            **row,
            "equip": groups.get("equip") or "",
            "space": groups.get("space") or "",
            "point": groups.get("point") or "",
        }
        rec["point_type"] = points.get(key(rec["point"]), "")
        rec["asset"] = equips.get(key(rec["equip"]), "")
        if not match:
            rec["status"] = "unparsed"
        elif points and not rec["point_type"]:
            rec["status"] = "unknown-point"
        elif equips and rec["equip"] and not rec["asset"]:
            rec["status"] = "unknown-equip"
        else:
            rec["status"] = "ok"
        out.append(rec)
    return out


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("points", type=Path, help="BMS point list CSV")
    parser.add_argument("--pattern", required=True, help="regex with named groups point (and equip, space)")
    parser.add_argument("--name-column", default="name", help="column with the point name (default: name)")
    parser.add_argument("--point-map", type=Path, help="CSV code,point_type")
    parser.add_argument("--equip-map", type=Path, help="CSV code,asset")
    parser.add_argument("-o", "--output", type=Path, help="mapping CSV (default: stdout)")
    parser.add_argument(
        "--ignore-case", action="store_true", help="match the pattern and the map codes regardless of case"
    )
    args = parser.parse_args(argv)
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    try:
        pattern = re.compile(args.pattern, re.IGNORECASE if args.ignore_case else 0)
    except re.error as exc:
        print(f"error: bad --pattern: {exc}", file=sys.stderr)
        return 2
    if "point" not in pattern.groupindex:
        print("error: --pattern needs a named group (?P<point>...)", file=sys.stderr)
        return 2
    try:
        with args.points.open(encoding="utf-8-sig", newline="") as fh:
            reader = csv.DictReader(fh)
            rows = list(reader)
            columns = list(reader.fieldnames or [])
        points = read_map(args.point_map, "code", "point_type", args.ignore_case)
        equips = read_map(args.equip_map, "code", "asset", args.ignore_case)
    except (OSError, KeyError, ValueError, csv.Error) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    if args.name_column not in columns:
        print(f"error: no column {args.name_column!r} in {args.points}", file=sys.stderr)
        return 2
    result = parse(rows, args.name_column, pattern, points, equips, args.ignore_case)
    fields = [*columns, "equip", "space", "point", "point_type", "asset", "status"]
    handle = args.output.open("w", newline="", encoding="utf-8") if args.output else sys.stdout
    try:
        writer = csv.DictWriter(handle, fieldnames=fields, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(result)
    finally:
        if args.output:
            handle.close()
    counts = Counter(r["status"] for r in result)
    print(
        f"{len(result)} point(s): " + ", ".join(f"{k} {v}" for k, v in sorted(counts.items())),
        file=sys.stderr,
    )
    for r in [r for r in result if r["status"] != "ok"][:20]:
        print(f"  {r['status']}: {r[args.name_column]}", file=sys.stderr)
    if not result:
        print("warning: the point list has no rows", file=sys.stderr)
        return 1
    return 0 if counts.get("ok", 0) == len(result) else 1


if __name__ == "__main__":
    sys.exit(main())
