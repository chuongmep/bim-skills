# /// script
# requires-python = ">=3.10"
# dependencies = []
# ///
"""Sort scan-to-model distances into tolerance classes and summarise them.

Reads a point file with a distance column, such as a CloudCompare cloud-to-mesh result
saved as ASCII (``-C_EXPORT_FMT ASC -ADD_HEADER``), and counts the points per class:

* ``within``: |d| <= tolerance;
* ``warning``: tolerance < |d| <= warning limit;
* ``out``: |d| > warning limit (or > tolerance when no warning limit is given).

The distance column is ``--column`` or the first header containing "C2M", "C2C" or
"distance". Separators (comma, semicolon, space, tab) are detected; a leading ``//`` on
the header line (CloudCompare) is ignored. Distances are in the units of the cloud
(normally metres).

Examples::

    uv run scripts/deviation_classes.py c2m.asc --tolerance 0.010 --warning 0.020
    uv run scripts/deviation_classes.py c2m.csv --column "C2M signed distances" --tolerance 0.015

Exit codes: 0 no point out of tolerance, 1 points out of tolerance, 2 usage or input error.
"""

from __future__ import annotations

import argparse
import json
import math
import re
import sys
from pathlib import Path


def split(line: str) -> list[str]:
    for sep in (",", ";", "\t"):
        if sep in line:
            return [c.strip() for c in line.split(sep)]
    return line.split()


def find_column(header: list[str], wanted: str | None) -> int:
    if wanted:
        if wanted not in header:
            raise ValueError(f"no column {wanted!r} (columns: {', '.join(header)})")
        return header.index(wanted)
    for i, name in enumerate(header):
        if re.search(r"c2m|c2c|distance", name, re.IGNORECASE):
            return i
    raise ValueError(f"no distance column found (columns: {', '.join(header)}); use --column")


def classify(path: Path, column: str | None, tolerance: float, warning: float | None) -> dict:
    with path.open(encoding="utf-8-sig") as fh:
        lines = (line.strip() for line in fh)
        header = None
        counts = {"within": 0, "warning": 0, "out": 0}
        values: list[float] = []
        skipped = 0
        for line in lines:
            if not line:
                continue
            if header is None:
                header = split(line.lstrip("/").strip())
                idx = find_column(header, column)
                continue
            cells = split(line)
            try:
                d = float(cells[idx])
            except (ValueError, IndexError):
                skipped += 1
                continue
            if math.isnan(d):
                skipped += 1
                continue
            values.append(d)
            a = abs(d)
            if a <= tolerance:
                counts["within"] += 1
            elif warning is not None and a <= warning:
                counts["warning"] += 1
            else:
                counts["out"] += 1
    if header is None or not values:
        raise ValueError(f"{path} has no distance values")
    n = len(values)
    return {
        "file": str(path),
        "column": header[idx],
        "points": n,
        "skipped": skipped,
        "tolerance": tolerance,
        "warning": warning,
        "classes": {k: {"points": v, "percent": round(100.0 * v / n, 2)} for k, v in counts.items()},
        "min": min(values),
        "max": max(values),
        "mean": sum(values) / n,
        "rms": math.sqrt(sum(v * v for v in values) / n),
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("points", type=Path, help="ASCII point file with a header and a distance column")
    parser.add_argument("--column", help="name of the distance column")
    parser.add_argument(
        "--tolerance", type=float, required=True, help="tolerance, same unit as the distances"
    )
    parser.add_argument("--warning", type=float, help="upper limit of the warning class (> tolerance)")
    parser.add_argument("--format", choices=["table", "json"], default="table")
    args = parser.parse_args(argv)
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    if not args.points.is_file():
        print(f"error: {args.points} not found", file=sys.stderr)
        return 2
    if args.tolerance <= 0 or (args.warning is not None and args.warning <= args.tolerance):
        print("error: --tolerance must be > 0 and --warning > --tolerance", file=sys.stderr)
        return 2
    try:
        result = classify(args.points, args.column, args.tolerance, args.warning)
    except (OSError, ValueError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    if args.format == "json":
        print(json.dumps(result, indent=2))
    else:
        print(f"{result['points']} point(s), column {result['column']!r}")
        for name, c in result["classes"].items():
            print(f"  {name}: {c['points']} ({c['percent']} %)")
        print(
            f"  min {result['min']:.4f}, max {result['max']:.4f}, "
            f"mean {result['mean']:.4f}, rms {result['rms']:.4f}"
        )
    return 1 if result["classes"]["out"]["points"] else 0


if __name__ == "__main__":
    sys.exit(main())
