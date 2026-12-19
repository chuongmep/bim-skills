# /// script
# requires-python = ">=3.10"
# dependencies = []
# ///
"""Sort scan-to-model distances into tolerance classes and summarise them.

Reads a point file with a distance column, such as a CloudCompare cloud-to-mesh result
saved as ASCII (``-C_EXPORT_FMT ASC -ADD_HEADER``), and counts the points per class:

* ``within``: -tolerance <= d <= +tolerance;
* ``warning``: outside the tolerance but within the warning limits;
* ``out``: outside the warning limits (or the tolerance when no warning limit is given).

``--tolerance`` and ``--warning`` set both sides; ``--tolerance-minus`` / ``--tolerance-plus``
and ``--warning-minus`` / ``--warning-plus`` set one side each (as magnitudes), for
asymmetric limits such as a slab level of +5 / -10 mm.

Acceptance: scans always carry some noise, so ``--max-out-percent`` accepts the check when
at most that share of points is out (for example 5 for "95 % within the warning limits").
The default 0 fails on any point out.

Besides the classes it reports min, max, mean, RMS and the 50th, 95th and 99th
percentiles of |d|: a mean near zero hides a wall that leans one way and a slab that sags
the other. The counts follow scan density, not area (surfaces near the scanner dominate):
subsample the cloud to a uniform spacing first when the shares matter.

``--max-dist`` is the -MAX_DIST of the CloudCompare run. CloudCompare gives every point
farther away that limit itself as its distance, not NaN. These points are counted as
``beyond``: they count as out for the acceptance, never as within, and are left out of the
statistics (their true distance is unknown). The limit must be larger than the tolerance and
warning limits. Without the option a pile-up at the largest distance is warned about.

Lines without a readable distance (NaN, text) are counted as skipped. When they are more
than ``--max-skipped-percent`` (default 5) of all lines the check is not accepted: too much
was not measured.

Distances are kept in memory as 8-byte floats (about 0.8 GB for 100 million points):
subsample or crop larger clouds.

The distance column is ``--column`` or the first header containing "C2M", "C2C" or
"distance". Separators (comma, semicolon, space, tab) are detected; a leading ``//`` on
the header line (CloudCompare) is ignored. Distances are in the units of the cloud
(normally metres).

Examples::

    uv run scripts/deviation_classes.py c2m.asc --tolerance 0.010 --warning 0.020
    uv run scripts/deviation_classes.py c2m.csv --column "C2M signed distances" --tolerance 0.015
    uv run scripts/deviation_classes.py c2m.asc --tolerance-minus 0.010 --tolerance-plus 0.005 \\
        --max-out-percent 5

Exit codes: 0 accepted (out share at most --max-out-percent, skipped share at most
--max-skipped-percent), 1 not accepted, 2 usage or input error.
"""

from __future__ import annotations

import argparse
import json
import math
import re
import sys
from array import array
from bisect import bisect_left
from pathlib import Path


def open_text(path: Path):
    """Open a text file: UTF-16 with BOM, UTF-8 (BOM or not), else cp1252."""
    head = path.open("rb").read(65536)
    if head[:2] in (b"\xff\xfe", b"\xfe\xff"):
        return path.open(encoding="utf-16")
    try:
        head.decode("utf-8-sig")
        encoding = "utf-8-sig"
    except UnicodeDecodeError as exc:
        encoding = "cp1252" if exc.start < len(head) - 3 else "utf-8-sig"
    return path.open(encoding=encoding, errors="strict")


def percentile(sorted_values, q: float) -> float:
    """Linear-interpolation percentile (q in 0..100) of an ascending sequence."""
    if not sorted_values:
        return float("nan")
    pos = (len(sorted_values) - 1) * q / 100.0
    lo = math.floor(pos)
    hi = min(lo + 1, len(sorted_values) - 1)
    return sorted_values[lo] + (sorted_values[hi] - sorted_values[lo]) * (pos - lo)


def separator(header: str) -> str | None:
    """The separator of the header, used for every line (None: white space)."""
    return next((sep for sep in (",", ";", "\t") if sep in header), None)


def split(line: str, sep: str | None) -> list[str]:
    return [c.strip() for c in line.split(sep)]


def find_column(header: list[str], wanted: str | None) -> int:
    if wanted:
        if wanted not in header:
            raise ValueError(f"no column {wanted!r} (columns: {', '.join(header)})")
        return header.index(wanted)
    for i, name in enumerate(header):
        if re.search(r"c2m|c2c|distance", name, re.IGNORECASE):
            return i
    raise ValueError(f"no distance column found (columns: {', '.join(header)}); use --column")


def classify(
    path: Path,
    column: str | None,
    tolerance: float | tuple[float, float],
    warning: float | tuple[float, float] | None,
    max_dist: float | None = None,
) -> dict:
    """Count points per class; tolerance and warning are a magnitude or (minus, plus) magnitudes."""
    tol_minus, tol_plus = tolerance if isinstance(tolerance, tuple) else (tolerance, tolerance)
    if warning is None:
        warn_minus = warn_plus = None
    else:
        warn_minus, warn_plus = warning if isinstance(warning, tuple) else (warning, warning)
    with open_text(path) as fh:
        lines = (line.strip() for line in fh)
        header = None
        counts = {"within": 0, "warning": 0, "out": 0}
        if max_dist is not None:
            counts["beyond"] = 0
        limit = math.inf if max_dist is None else max_dist * (1 - 1e-5)  # room for ASCII rounding
        values = array("d")
        skipped = 0
        for line in lines:
            if not line:
                continue
            if header is None:
                sep = separator(line)
                header = split(line.lstrip("/").strip(), sep)
                idx = find_column(header, column)
                continue
            cells = split(line, sep)
            try:
                d = float(cells[idx])
            except (ValueError, IndexError):
                skipped += 1
                continue
            if not math.isfinite(d):
                skipped += 1
                continue
            if abs(d) >= limit:
                counts["beyond"] += 1
                continue
            values.append(d)
            if -tol_minus <= d <= tol_plus:
                counts["within"] += 1
            elif warn_minus is not None and -warn_minus <= d <= warn_plus:
                counts["warning"] += 1
            else:
                counts["out"] += 1
    n = len(values) + counts.get("beyond", 0)
    if header is None or not n:
        raise ValueError(f"{path} has no distance values")
    magnitudes = sorted(abs(v) for v in values)
    return {
        "file": str(path),
        "column": header[idx],
        "points": n,
        "skipped": skipped,
        "skipped_percent": round(100.0 * skipped / (n + skipped), 2),
        "max_dist": max_dist,
        "tolerance": {"minus": tol_minus, "plus": tol_plus},
        "warning": None if warn_minus is None else {"minus": warn_minus, "plus": warn_plus},
        "classes": {k: {"points": v, "percent": round(100.0 * v / n, 2)} for k, v in counts.items()},
        "at_largest": len(magnitudes) - bisect_left(magnitudes, magnitudes[-1]) if magnitudes else 0,
        "min": min(values, default=None),
        "max": max(values, default=None),
        "mean": sum(values) / len(values) if values else None,
        "rms": math.sqrt(sum(v * v for v in values) / len(values)) if values else None,
        "abs_percentiles": {f"p{q}": percentile(magnitudes, q) if magnitudes else None for q in (50, 95, 99)},
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("points", type=Path, help="ASCII point file with a header and a distance column")
    parser.add_argument("--column", help="name of the distance column")
    parser.add_argument("--tolerance", type=float, help="tolerance both sides, same unit as the distances")
    parser.add_argument("--tolerance-minus", type=float, help="tolerance below the model (magnitude)")
    parser.add_argument("--tolerance-plus", type=float, help="tolerance above the model (magnitude)")
    parser.add_argument("--warning", type=float, help="limit of the warning class both sides (> tolerance)")
    parser.add_argument("--warning-minus", type=float, help="warning limit below the model (magnitude)")
    parser.add_argument("--warning-plus", type=float, help="warning limit above the model (magnitude)")
    parser.add_argument(
        "--max-dist",
        type=float,
        help="-MAX_DIST of the CloudCompare run: points at it are beyond, not within",
    )
    parser.add_argument(
        "--max-skipped-percent",
        type=float,
        default=5.0,
        help="not accepted when more than this %% of the lines has no distance (default 5)",
    )
    parser.add_argument(
        "--max-out-percent",
        type=float,
        default=0.0,
        help="accept when at most this %% of points is out (default 0)",
    )
    parser.add_argument("--format", choices=["table", "json"], default="table")
    args = parser.parse_args(argv)
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    if not args.points.is_file():
        print(f"error: {args.points} not found", file=sys.stderr)
        return 2
    tol_minus = args.tolerance_minus if args.tolerance_minus is not None else args.tolerance
    tol_plus = args.tolerance_plus if args.tolerance_plus is not None else args.tolerance
    warn_minus = args.warning_minus if args.warning_minus is not None else args.warning
    warn_plus = args.warning_plus if args.warning_plus is not None else args.warning
    problems = []
    if tol_minus is None or tol_plus is None:
        problems.append("give --tolerance, or --tolerance-minus and --tolerance-plus")
    elif tol_minus <= 0 or tol_plus <= 0:
        problems.append("tolerances must be > 0")
    elif (warn_minus is None) != (warn_plus is None):
        problems.append("give both warning limits")
    elif warn_minus is not None and (warn_minus <= tol_minus or warn_plus <= tol_plus):
        problems.append("warning limits must be larger than the tolerances")
    if not problems and args.max_dist is not None:
        if not args.max_dist > max(tol_minus, tol_plus, warn_minus or 0, warn_plus or 0):
            problems.append("--max-dist must be larger than the tolerance and warning limits")
    if not 0 <= args.max_out_percent <= 100 or not 0 <= args.max_skipped_percent <= 100:
        problems.append("--max-out-percent and --max-skipped-percent must be between 0 and 100")
    if problems:
        print(f"error: {'; '.join(problems)}", file=sys.stderr)
        return 2
    warning = None if warn_minus is None else (warn_minus, warn_plus)
    try:
        result = classify(args.points, args.column, (tol_minus, tol_plus), warning, args.max_dist)
    except (OSError, ValueError, UnicodeDecodeError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    out_share = 100.0 * sum(c["points"] for name, c in result["classes"].items() if name in ("out", "beyond"))
    out_share /= result["points"]
    measured = result["skipped_percent"] <= args.max_skipped_percent
    result["max_out_percent"] = args.max_out_percent
    result["max_skipped_percent"] = args.max_skipped_percent
    result["accepted"] = out_share <= args.max_out_percent and measured
    piled = result.pop("at_largest")
    if args.max_dist is None and piled >= 10 and piled > 0.01 * result["points"]:
        largest = max(abs(result["min"]), abs(result["max"]))
        print(
            f"warning: {piled} points have exactly the largest distance {largest:g}: if that is the "
            "-MAX_DIST of the CloudCompare run they are farther away; give --max-dist",
            file=sys.stderr,
        )
    if args.format == "json":
        print(json.dumps(result, indent=2))
    else:
        print(f"{result['points']} point(s), {result['skipped']} skipped, column {result['column']!r}")
        for name, c in result["classes"].items():
            print(f"  {name}: {c['points']} ({c['percent']} %)")
        if result["min"] is not None:
            print(
                f"  min {result['min']:.4f}, max {result['max']:.4f}, "
                f"mean {result['mean']:.4f}, rms {result['rms']:.4f}"
            )
            pct = result["abs_percentiles"]
            print(f"  |d| P50 {pct['p50']:.4f}, P95 {pct['p95']:.4f}, P99 {pct['p99']:.4f}")
        verdict = "accepted" if result["accepted"] else "NOT accepted"
        print(f"  {verdict}: {round(out_share, 2)} % out, limit {args.max_out_percent} %")
        if not measured:
            print(
                f"  {result['skipped_percent']} % of the lines without a distance, "
                f"limit {args.max_skipped_percent} %"
            )
    return 0 if result["accepted"] else 1


if __name__ == "__main__":
    sys.exit(main())
