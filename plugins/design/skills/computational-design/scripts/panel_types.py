# /// script
# requires-python = ">=3.10"
# dependencies = []
# ///
"""Count unique quad panel types and measure panel warp from corner coordinates.

Input is a CSV with one panel per row: ``id`` and the four corners in order around the
panel, ``x1,y1,z1,x2,y2,z2,x3,y3,z3,x4,y4,z4`` (export them from Grasshopper with the
panel's corner points). A JSON list of ``{"id": ..., "corners": [[x,y,z] x 4]}`` works too.

Two panels are one type when their sorted edge lengths and both diagonals match within
``--tolerance`` (mm). Sorted lengths merge a panel and its mirror image; ``--handed`` keeps
mirrored panels apart (edges compared in cyclic order, rotations allowed, reflections not);
it needs every panel's corners listed with the same winding seen from the outside face,
as Grasshopper face corners of a consistently oriented surface are.
Grouping is greedy (first panel of a type is its reference), so the count is an upper
bound that depends on input order by at most a few types near the tolerance edge.

Warp is the shortest distance between the two diagonals, in mm. ``--max-warp`` makes
panels above that value findings (take the limit from the fabricator).

    uv run scripts/panel_types.py panels.csv --units m --tolerance 2
    uv run scripts/panel_types.py panels.csv --units mm --tolerance 2 --max-warp 5 --format json
    uv run scripts/panel_types.py panels.json --handed --format csv > types.csv

A coordinate that is missing, not a number, ``nan`` or infinite is an input error that names
the panel: the counts would be wrong without it.

Exit codes: 0 no findings, 1 panels above --max-warp or degenerate panels, 2 usage or
input error.
"""

from __future__ import annotations

import argparse
import csv
import io
import json
import math
import sys
import unicodedata
from collections import Counter
from pathlib import Path

UNIT_TO_MM = {"mm": 1.0, "cm": 10.0, "m": 1000.0, "in": 25.4, "ft": 304.8}
COLUMNS = [f"{axis}{i}" for i in range(1, 5) for axis in "xyz"]


def _read_text(path: Path) -> str:
    raw = path.read_bytes()
    if raw.startswith((b"\xff\xfe", b"\xfe\xff")):
        text = raw.decode("utf-16")
    else:
        try:
            text = raw.decode("utf-8-sig")
        except UnicodeDecodeError:
            text = raw.decode("cp1252")
    return unicodedata.normalize("NFC", text)


def _corners(pid: str, points, scale: float) -> list[tuple[float, float, float]]:
    """Four scaled corners; raises ValueError naming the panel when one is unusable."""
    if len(points) != 4 or any(len(pt) < 3 for pt in points):
        raise ValueError(f"panel {pid}: need 4 corners with x, y and z")
    corners = []
    for pt in points:
        try:
            corner = tuple(float(v) * scale for v in pt[:3])
        except (TypeError, ValueError):
            corner = (math.nan,)
        if not all(math.isfinite(v) for v in corner):
            raise ValueError(f"panel {pid}: corner {list(pt)} is not three finite numbers")
        corners.append(corner)
    return corners


def load_panels(path: Path, scale: float) -> list[tuple[str, list[tuple[float, float, float]]]]:
    text = _read_text(path)
    panels = []
    if path.suffix.lower() == ".json":
        for n, item in enumerate(json.loads(text), 1):
            pid = str(item.get("id", n))
            panels.append((pid, _corners(pid, item["corners"], scale)))
        return panels
    reader = csv.DictReader(io.StringIO(text))
    header = {(h or "").strip().lower(): h for h in reader.fieldnames or []}
    missing = [c for c in COLUMNS if c not in header]
    if missing:
        raise ValueError(f"CSV needs columns id,{','.join(COLUMNS)}; missing {','.join(missing)}")
    for n, row in enumerate(reader, 1):
        pid = str(row.get(header.get("id", ""), n) or n)
        values = [row[header[c]] for c in COLUMNS]
        panels.append((pid, _corners(pid, [values[i : i + 3] for i in range(0, 12, 3)], scale)))
    return panels


def _sub(a, b):
    return (a[0] - b[0], a[1] - b[1], a[2] - b[2])


def _dot(a, b):
    return a[0] * b[0] + a[1] * b[1] + a[2] * b[2]


def _cross(a, b):
    return (a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0])


def _norm(a) -> float:
    return math.sqrt(_dot(a, a))


def warp(c) -> float:
    """Shortest distance between diagonals c0-c2 and c1-c3 (0 for a planar panel)."""
    d1, d2 = _sub(c[2], c[0]), _sub(c[3], c[1])
    n = _cross(d1, d2)
    if _norm(n) < 1e-12:
        return 0.0
    return abs(_dot(_sub(c[1], c[0]), n)) / _norm(n)


def area(c) -> float:
    return 0.5 * (
        _norm(_cross(_sub(c[1], c[0]), _sub(c[2], c[0]))) + _norm(_cross(_sub(c[2], c[0]), _sub(c[3], c[0])))
    )


def signature(c, handed: bool) -> list[tuple[float, ...]]:
    edges = [_norm(_sub(c[(i + 1) % 4], c[i])) for i in range(4)]
    diagonals = sorted([_norm(_sub(c[2], c[0])), _norm(_sub(c[3], c[1]))])
    if not handed:
        return [(*sorted(edges), *diagonals)]
    return [(*edges[k:], *edges[:k], *diagonals) for k in range(4)]


def classify(panels, tolerance: float, handed: bool, max_warp: float | None) -> dict:
    types: list[dict] = []
    rows = []
    degenerate = []
    for pid, corners in panels:
        sigs = signature(corners, handed)
        if min(sigs[0][:4]) < 1e-9:
            degenerate.append(pid)
            continue
        match, deviation = None, 0.0
        for t in types:
            dev = min(max(abs(a - b) for a, b in zip(s, t["sig"], strict=True)) for s in sigs)
            if dev <= tolerance:
                match, deviation = t, dev
                break
        if match is None:
            match = {"type": f"T{len(types) + 1:03d}", "sig": sigs[0], "count": 0, "area_m2": 0.0}
            types.append(match)
        match["count"] += 1
        a = area(corners) / 1e6
        match["area_m2"] += a
        rows.append(
            {
                "id": pid,
                "type": match["type"],
                "deviation_mm": round(deviation, 3),
                "warp_mm": round(warp(corners), 3),
                "area_m2": round(a, 4),
            }
        )
    total_area = sum(t["area_m2"] for t in types) or 1.0
    ranked = sorted(types, key=lambda t: -t["count"])
    top10 = sum(t["area_m2"] for t in ranked[:10]) / total_area
    warps = [r["warp_mm"] for r in rows]
    devs = [r["deviation_mm"] for r in rows]
    bins = [0.25, 0.5, 0.75, 1.0]
    histogram = Counter()
    for d in devs:
        label = next((f"<= {b:g} x tol" for b in bins if d <= b * tolerance + 1e-12), "> tol")
        histogram[label] += 1
    over = [r for r in rows if max_warp is not None and r["warp_mm"] > max_warp]
    findings = []
    if over:
        findings.append(
            {
                "rule": "warp-exceeds-limit",
                "detail": f"{len(over)} panel(s) above {max_warp} mm",
                "panels": [r["id"] for r in over],
            }
        )
    if degenerate:
        findings.append(
            {
                "rule": "degenerate-panel",
                "detail": f"{len(degenerate)} panel(s) with a zero-length edge",
                "panels": degenerate,
            }
        )
    return {
        "panels": len(rows),
        "types": len(types),
        "tolerance_mm": tolerance,
        "handed": handed,
        "top10_area_share": round(top10, 4),
        "warp_mm": {
            "max": max(warps, default=0.0),
            "mean": round(sum(warps) / len(warps), 3) if warps else 0.0,
        },
        "deviation_histogram": dict(histogram),
        "type_table": [
            {
                "type": t["type"],
                "count": t["count"],
                "area_m2": round(t["area_m2"], 3),
                "edges_mm": [round(v, 1) for v in t["sig"][:4]],
                "diagonals_mm": [round(v, 1) for v in t["sig"][4:]],
            }
            for t in ranked
        ],
        "panel_table": rows,
        "findings": findings,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description=__doc__.split("\n\n", 1)[0],
        epilog=__doc__.split("\n\n", 1)[1],
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument("panels", type=Path, help="CSV (id,x1..z4) or JSON list of panels")
    parser.add_argument("--units", choices=sorted(UNIT_TO_MM), default="mm", help="unit of the coordinates")
    parser.add_argument("--tolerance", type=float, default=2.0, help="type tolerance in mm (default 2)")
    parser.add_argument("--handed", action="store_true", help="count mirrored panels as separate types")
    parser.add_argument("--max-warp", type=float, metavar="MM", help="warp limit in mm from the fabricator")
    parser.add_argument(
        "--format",
        choices=["table", "json", "csv"],
        default="table",
        help="table (summary), json (everything), csv (one row per panel)",
    )
    args = parser.parse_args(argv)
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    if not args.panels.is_file():
        print(f"error: {args.panels} is not an existing file", file=sys.stderr)
        return 2
    limits = [args.tolerance] + ([args.max_warp] if args.max_warp is not None else [])
    if any(not math.isfinite(v) or v < 0 for v in limits):
        print("error: --tolerance and --max-warp must be numbers of 0 or more", file=sys.stderr)
        return 2
    try:
        panels = load_panels(args.panels, UNIT_TO_MM[args.units])
    except (ValueError, KeyError, TypeError, UnicodeDecodeError) as exc:
        print(f"error: cannot read panels from {args.panels}: {exc}", file=sys.stderr)
        return 2
    if not panels:
        print("warning: no panels in the input; nothing to classify", file=sys.stderr)
        return 1
    info = classify(panels, args.tolerance, args.handed, args.max_warp)
    for f in info["findings"]:
        print(f"[{f['rule']}] {f['detail']}", file=sys.stderr)
    if args.format == "json":
        print(json.dumps(info, indent=2, ensure_ascii=False))
    elif args.format == "csv":
        writer = csv.DictWriter(
            sys.stdout,
            fieldnames=list(info["panel_table"][0])
            if info["panel_table"]
            else ["id", "type", "deviation_mm", "warp_mm", "area_m2"],
            lineterminator="\n",
        )
        writer.writeheader()
        writer.writerows(info["panel_table"])
    else:
        print(
            f"Panels {info['panels']}, types {info['types']} at +/-{args.tolerance} mm"
            f"{' (handed)' if args.handed else ''}"
        )
        print(f"Top 10 types cover {info['top10_area_share']:.0%} of the panel area")
        print(f"Warp max {info['warp_mm']['max']:.2f} mm, mean {info['warp_mm']['mean']:.2f} mm")
        for t in info["type_table"][:20]:
            print(f"  {t['type']}  {t['count']:>6}  {t['area_m2']:>10.2f} m2  edges {t['edges_mm']}")
        if len(info["type_table"]) > 20:
            print(f"  ... {len(info['type_table']) - 20} more types")
        print(f"Findings ({len(info['findings'])})")
    return 1 if info["findings"] else 0


if __name__ == "__main__":
    sys.exit(main())
