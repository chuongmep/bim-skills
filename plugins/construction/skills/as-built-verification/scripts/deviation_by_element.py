# /// script
# requires-python = ">=3.10"
# dependencies = []
# ///
"""Check scan-to-model distances per element and report elements out of tolerance or not covered.

Input: one or more ASCII point files with a header, a distance column (CloudCompare
cloud-to-mesh saved with ``-C_EXPORT_FMT ASC -ADD_HEADER``) and the element each point
belongs to:

* ``--element-column GlobalId``: a column with the element id (from a tool that exports
  per-point element ids, or added when you split the cloud by element), or
* no ``--element-column``: one file per element, the file name (without extension) is the
  element id, for example ``2O2Fr$t4X7Zf8NOew3FLOH.asc`` from a loop that runs C2M once
  per element mesh.

Tolerances: ``--tolerances tol.csv`` with ``class,minus,plus`` (magnitudes, same unit as
the distances) per IFC class, else ``--tolerance`` for both sides. The class of an element
comes from ``--elements elements.csv`` (``GlobalId,class,name``); that file is also the
list of elements that should be there: an element with fewer than ``--min-points``
points (default 50) is ``no-coverage``. Cloud-to-mesh measures only where there are
points, so an element that was not built, or that the scanner could not see, shows no
deviation at all: coverage is the check for it.

An element is ``out`` when more than ``--max-out-percent`` (default 5) of its points lie
outside its tolerance. Per element it reports points, mean, min, max, P95 of |d| and the
out share.

``--max-dist`` is the -MAX_DIST of the CloudCompare run: points at that distance are farther
away, so they count as out (column ``beyond``) and are left out of mean, min, max and P95.
An element whose lines are more than ``--max-skipped-percent`` (default 5) without a readable
distance is ``unmeasured``, not ok; lines without an element id are reported the same way.

``--format issues`` writes bim-skills/issues@1 JSON (category geometry; stable
``data.key`` = sha1 of the check and the element id) for ``bcf-workflow``.

Examples::

    uv run scripts/deviation_by_element.py c2m.asc --element-column GlobalId \\
        --elements elements.csv --tolerances tol.csv --format issues > deviations.json
    uv run scripts/deviation_by_element.py per-element/*.asc --tolerance 0.015

Exit codes: 0 every element within tolerance and covered, 1 elements out, not covered or
unmeasured, or more than --max-skipped-percent of the lines without an element id, 2 usage or input error.
"""

from __future__ import annotations

import argparse
import csv
import datetime as dt
import hashlib
import io
import json
import math
import re
import sys
import unicodedata
from pathlib import Path

FIELDS = [
    "GlobalId",
    "class",
    "name",
    "points",
    "mean",
    "min",
    "max",
    "p95_abs",
    "beyond",
    "skipped",
    "out_percent",
    "status",
]


def read_text(path: Path) -> str:
    """UTF-8 (BOM or not), UTF-16 with BOM, else cp1252; NFC. ValueError when undecodable."""
    raw = path.read_bytes()
    if raw[:2] in (b"\xff\xfe", b"\xfe\xff"):
        text = raw.decode("utf-16")
    else:
        try:
            text = raw.decode("utf-8-sig")
        except UnicodeDecodeError:
            try:
                text = raw.decode("cp1252")
            except UnicodeDecodeError as exc:
                raise ValueError(f"{path}: cannot decode as UTF-8, UTF-16 or cp1252") from exc
    return unicodedata.normalize("NFC", text)


def separator(header: str) -> str | None:
    """The separator of the header, used for every line (None: white space)."""
    return next((sep for sep in (",", ";", "\t") if sep in header), None)


def split(line: str, sep: str | None) -> list[str]:
    return [c.strip() for c in line.split(sep)]


def column_index(header: list[str], wanted: str | None, pattern: str, what: str) -> int:
    if wanted:
        if wanted not in header:
            raise ValueError(f"no {what} column {wanted!r} (columns: {', '.join(header)})")
        return header.index(wanted)
    for i, name in enumerate(header):
        if re.search(pattern, name, re.IGNORECASE):
            return i
    raise ValueError(f"no {what} column found (columns: {', '.join(header)})")


def read_points(
    path: Path, distance: str | None, element: str | None, by_element: dict, skipped: dict[str, int]
) -> None:
    """Add (x, y, z, d) per element id from one file; count unusable lines per id ("" without one)."""
    lines = [line.strip() for line in read_text(path).splitlines() if line.strip()]
    if not lines:
        raise ValueError(f"{path} is empty")
    sep = separator(lines[0])
    header = split(lines[0].lstrip("/").strip(), sep)
    d_idx = column_index(header, distance, r"c2m|c2c|distance", "distance")
    e_idx = column_index(header, element, r"^$", "element") if element else None
    xyz = [header.index(c) if c in header else None for c in ("X", "Y", "Z")]
    for line in lines[1:]:
        cells = split(line, sep)
        if e_idx is None:
            key = unicodedata.normalize("NFC", path.stem)
        else:
            key = cells[e_idx] if e_idx < len(cells) else ""
        try:
            d = float(cells[d_idx])
        except (ValueError, IndexError):
            d = math.nan
        if not math.isfinite(d) or not key:
            skipped[key] = skipped.get(key, 0) + 1
            continue
        try:
            point = tuple(float(cells[i]) if i is not None else math.nan for i in xyz)
        except (ValueError, IndexError):
            point = (math.nan, math.nan, math.nan)
        by_element.setdefault(key, []).append((*point, d))


def read_table(path: Path, required: set[str]) -> list[dict]:
    rows = list(csv.DictReader(io.StringIO(read_text(path), newline="")))
    if not rows or not required <= set(rows[0]):
        raise ValueError(f"{path} needs the columns {', '.join(sorted(required))}")
    return [{k: (v or "").strip() for k, v in r.items() if k} for r in rows]


def p95(values: list[float]) -> float:
    ordered = sorted(abs(v) for v in values)
    pos = (len(ordered) - 1) * 0.95
    lo = math.floor(pos)
    hi = min(lo + 1, len(ordered) - 1)
    return ordered[lo] + (ordered[hi] - ordered[lo]) * (pos - lo)


def evaluate(args) -> dict:
    by_element: dict[str, list[tuple]] = {}
    skipped: dict[str, int] = {}
    stems = [unicodedata.normalize("NFC", p.stem) for p in args.points]
    if not args.element_column and len(set(stems)) < len(stems):
        twice = sorted({s for s in stems if stems.count(s) > 1})
        print(f"warning: several files for {', '.join(twice)}: their points are merged", file=sys.stderr)
    for path in args.points:
        read_points(path, args.column, args.element_column, by_element, skipped)
    info: dict[str, dict] = {}
    if args.elements:
        for row in read_table(args.elements, {"GlobalId", "class"}):
            if info.get(row["GlobalId"], row) != row:
                raise ValueError(f"elements: {row['GlobalId']} is listed twice with different values")
            info[row["GlobalId"]] = row
    tolerances: dict[str, tuple[float, float]] = {}
    if args.tolerances:
        for row in read_table(args.tolerances, {"class", "minus", "plus"}):
            try:
                pair = (float(row["minus"]), float(row["plus"]))
            except ValueError:
                pair = (-1.0, -1.0)
            if not all(math.isfinite(v) and v >= 0 for v in pair):
                raise ValueError(f"tolerances: minus and plus of {row['class']} must be numbers >= 0")
            if tolerances.get(row["class"], pair) != pair:
                raise ValueError(f"tolerances: {row['class']} is listed twice with different values")
            tolerances[row["class"]] = pair
    default = (args.tolerance, args.tolerance) if args.tolerance is not None else None
    limit = math.inf
    if args.max_dist is not None:
        if not args.max_dist > max(v for pair in [*tolerances.values(), default or (0, 0)] for v in pair):
            raise ValueError("--max-dist must be larger than every tolerance")
        limit = args.max_dist * (1 - 1e-5)  # room for ASCII rounding
    results = []
    for gid in sorted(set(by_element) | set(info) | (set(skipped) - {""})):
        meta = info.get(gid, {})
        cls = meta.get("class", "")
        tol = tolerances.get(cls, default)
        if tol is None:
            raise ValueError(f"no tolerance for {gid} (class {cls or 'unknown'}): give --tolerance")
        points = by_element.get(gid, [])
        values = [p[3] for p in points if abs(p[3]) < limit]
        beyond, lost = len(points) - len(values), skipped.get(gid, 0)
        row = {"GlobalId": gid, "class": cls, "name": meta.get("name", ""), "points": len(points)}
        row.update(beyond=beyond, skipped=lost)
        row["tolerance"] = {"minus": tol[0], "plus": tol[1]}
        if points:
            out = beyond + sum(1 for v in values if not -tol[0] <= v <= tol[1])
            row["out_percent"] = round(100.0 * out / len(points), 2)
            if values:
                row.update(
                    mean=round(sum(values) / len(values), 6),
                    min=min(values),
                    max=max(values),
                    p95_abs=round(p95(values), 6),
                )
            located = [p for p in points if not any(math.isnan(c) for c in p[:3])]
            if located:
                row["location"] = [round(sum(p[i] for p in located) / len(located), 3) for i in range(3)]
        if len(points) < args.min_points:
            row["status"] = "no-coverage"
        elif row["out_percent"] > args.max_out_percent:
            row["status"] = "out"
        elif 100.0 * lost / (len(points) + lost) > args.max_skipped_percent:
            row["status"] = "unmeasured"
        else:
            row["status"] = "ok"
        results.append(row)
    if not results:
        raise ValueError("no points and no elements")
    return {
        "elements": results,
        "skipped": sum(skipped.values()),
        "unassigned": skipped.get("", 0),
        "lines": sum(len(p) for p in by_element.values()) + sum(skipped.values()),
        "min_points": args.min_points,
        "max_out_percent": args.max_out_percent,
    }


def to_issues(result: dict, sources: list[Path]) -> dict:
    issues = []
    for row in result["elements"]:
        if row["status"] == "ok":
            continue
        check = "as-built-deviation" if row["status"] == "out" else "as-built-coverage"
        key = hashlib.sha1(f"{check}|{row['GlobalId']}".encode()).hexdigest()[:12]
        if row["status"] == "out":
            desc = (
                f"{row['out_percent']} % of {row['points']} points outside -{row['tolerance']['minus']}"
                f"/+{row['tolerance']['plus']} ({row['beyond']} beyond the search limit); "
                f"mean {row.get('mean')}, P95 |d| {row.get('p95_abs')}"
            )
        elif row["status"] == "unmeasured":
            desc = f"{row['skipped']} of {row['points'] + row['skipped']} points have no distance"
        else:
            desc = (
                f"{row['points']} point(s), fewer than {result['min_points']}: "
                "not built, hidden or not scanned"
            )
        issues.append(
            {
                "id": f"AB-{len(issues) + 1:04d}",
                "title": f"{row['class'] or 'element'} {row['name'] or row['GlobalId']}: {row['status']}",
                "description": desc,
                "category": "geometry",
                "severity": "major" if row["status"] == "out" else "minor",
                "status": "open",
                "location": row.get("location"),
                "elements": [{"guid": row["GlobalId"], "ifc_class": row["class"], "name": row["name"]}],
                "labels": ["AS-BUILT"],
                "assigned_to": None,
                "data": {k: row.get(k) for k in FIELDS[3:]} | {"tolerance": row["tolerance"], "key": key},
            }
        )
    return {
        "schema": "bim-skills/issues@1",
        "source": "construction/as-built-verification",
        "generated": dt.datetime.now(dt.timezone.utc)
        .replace(microsecond=0)
        .isoformat()
        .replace("+00:00", "Z"),
        "models": [p.name for p in sources],
        "issues": issues,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("points", type=Path, nargs="+", help="ASCII point file(s) with a distance column")
    parser.add_argument("--column", help="distance column (default: first header with C2M, C2C or distance)")
    parser.add_argument("--element-column", help="column with the element id (default: the file name)")
    parser.add_argument("--elements", type=Path, help="CSV GlobalId,class,name of the elements expected")
    parser.add_argument("--tolerances", type=Path, help="CSV class,minus,plus per IFC class")
    parser.add_argument(
        "--tolerance", type=float, help="tolerance both sides for classes not in --tolerances"
    )
    parser.add_argument(
        "--max-dist", type=float, help="-MAX_DIST of the CloudCompare run: points at it count as out"
    )
    parser.add_argument(
        "--max-skipped-percent",
        type=float,
        default=5.0,
        help="an element is unmeasured above this %% of lines without a distance (default 5)",
    )
    parser.add_argument("--min-points", type=int, default=50, help="fewer points is no-coverage (default 50)")
    parser.add_argument(
        "--max-out-percent", type=float, default=5.0, help="an element is out above this %% (default 5)"
    )
    parser.add_argument("--format", choices=["table", "json", "csv", "issues"], default="table")
    try:
        args = parser.parse_args(argv)
    except SystemExit as exc:
        return int(exc.code or 0)
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    for p in [*args.points, args.elements, args.tolerances]:
        if p is not None and not p.is_file():
            print(f"error: {p} not found", file=sys.stderr)
            return 2
    if args.tolerance is None and args.tolerances is None:
        print("error: give --tolerance or --tolerances", file=sys.stderr)
        return 2
    if (args.tolerance is not None and args.tolerance <= 0) or args.min_points < 1:
        print("error: --tolerance must be > 0 and --min-points >= 1", file=sys.stderr)
        return 2
    if not 0 <= args.max_out_percent <= 100 or not 0 <= args.max_skipped_percent <= 100:
        print("error: --max-out-percent and --max-skipped-percent must be between 0 and 100", file=sys.stderr)
        return 2
    try:
        result = evaluate(args)
    except (OSError, ValueError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    failed = [r for r in result["elements"] if r["status"] != "ok"]
    lost = result["unassigned"]
    too_many = lost > 0 and 100.0 * lost / result["lines"] > args.max_skipped_percent
    if lost:
        print(f"warning: {lost} of {result['lines']} line(s) have no element id", file=sys.stderr)
    if not args.elements:
        print("warning: no --elements list: elements without any point cannot be reported", file=sys.stderr)
    if args.format == "issues":
        print(json.dumps(to_issues(result, args.points), indent=2))
    elif args.format == "json":
        print(json.dumps(result, indent=2))
    elif args.format == "csv":
        writer = csv.DictWriter(sys.stdout, fieldnames=FIELDS, extrasaction="ignore", lineterminator="\n")
        writer.writeheader()
        writer.writerows(result["elements"])
    else:
        print(" | ".join(FIELDS))
        for row in result["elements"]:
            print(" | ".join(str(row.get(c, "")) for c in FIELDS))
        print(
            f"{len(failed)} of {len(result['elements'])} element(s) out, not covered or unmeasured; "
            f"{result['skipped']} point line(s) skipped"
        )
    return 1 if failed or too_many else 0


if __name__ == "__main__":
    sys.exit(main())
