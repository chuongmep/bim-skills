# /// script
# requires-python = ">=3.10"
# ///
"""Turn a daylight grid result into "% of area passing" per space, with pass/fail per target.

The grid CSV has one row per sensor point: ``x,y,value`` and optionally ``space`` (the
column names can be changed with ``--x``, ``--y``, ``--value``, ``--space``). Points
without a space are assigned with ``--spaces``, a CSV of polygon vertices in order:
``space,x,y`` (one row per vertex, same plan coordinates and units as the grid). A space in
several parts, or with a hole (atrium, core), adds a ``part`` column: one ring per
``space,part``; a point is in the space when it is inside an odd number of its rings, so
a hole ring drawn inside the outer ring removes its area.

A point meets the threshold when ``value >= threshold`` (``--compare ge``, sDA, DF,
illuminance) or ``value > threshold`` (``--compare gt``, ASE hours above 250). The result
per space is the share of points that meet it. Pass/fail needs ``--min-percent`` (sDA: at
least 55 % of points) or ``--max-percent`` (ASE: at most 10 % of points). With a regular
grid the share of points equals the share of area; ``--cell-area`` (m²) adds the area.

The ``total`` line is area-weighted over all spaces (points meeting / all points, on a
regular grid): the figure LEED v4.1 and v5 score, which is not the mean of the space
percentages (also given, as ``mean_of_spaces``). ``--scale leed-v4.1`` or ``leed-v5``
turns the total into points (v4.1: 40/55/75 % for 1/2/3; v5: 40/55/65/75 % for 1-4, IES
LM-83-23; last verified 2026-12-17 on LEEDuser). The scale only reads sDA (threshold 50 on
a grid of % of hours): it is refused with ``--compare gt`` or ``--max-percent``, which are for
ASE, a separate run. The grid must be regular: with an irregular grid the share of points is not the
share of area.

Every space in ``--spaces`` must have at least one grid point. A space with no grid
points cannot be assessed: it is reported (``empty_spaces``), counted as failing when a
target is given, and no LEED points are awarded from an incomplete grid.

Examples::

    uv run scripts/grid_passing.py sda.csv --spaces rooms.csv --threshold 50 --min-percent 55
    uv run scripts/grid_passing.py ase.csv --threshold 250 --compare gt --max-percent 10 --format json

Exit codes: 0 every space passes (or no target given), 1 a space fails, a space has no
grid points, or points fall in no space (unless ``--allow-outside``), 2 usage or input
error.
"""

from __future__ import annotations

import argparse
import csv
import json
import math
import sys
from pathlib import Path


def read_csv(path: Path) -> list[dict[str, str]]:
    with path.open(encoding="utf-8-sig", newline="") as fh:
        rows = list(csv.DictReader(fh))
    if not rows:
        raise ValueError(f"{path.name} has no rows")
    return rows


def number(row: dict[str, str], key: str, line: int, name: str) -> float:
    try:
        value = float(row[key])
        if not math.isfinite(value):
            raise ValueError
        return value
    except (KeyError, TypeError, ValueError):
        raise ValueError(f"{name} line {line}: column {key!r} must be a finite number") from None


Ring = list[tuple[float, float]]
LEED_SCALES = {"leed-v4.1": (40.0, 55.0, 75.0), "leed-v5": (40.0, 55.0, 65.0, 75.0)}


def read_polygons(path: Path) -> dict[str, list[Ring]]:
    """Rings per space; the optional ``part`` column splits a space into several rings."""
    rings: dict[str, dict[str, Ring]] = {}
    for n, row in enumerate(read_csv(path), start=2):
        name = (row.get("space") or "").strip()
        if not name:
            raise ValueError(f"{path.name} line {n}: space is empty")
        part = (row.get("part") or "").strip()
        point = (number(row, "x", n, path.name), number(row, "y", n, path.name))
        rings.setdefault(name, {}).setdefault(part, []).append(point)
    for name, parts in rings.items():
        for part, pts in parts.items():
            if len(pts) < 3:
                label = f"space {name!r}" + (f" part {part!r}" if part else "")
                raise ValueError(f"{path.name}: {label} has fewer than 3 vertices")
    return {name: list(parts.values()) for name, parts in rings.items()}


def in_space(x: float, y: float, rings: list[Ring]) -> bool:
    """Inside an odd number of the space's rings (separate parts add, a hole subtracts)."""
    return sum(inside(x, y, ring) for ring in rings) % 2 == 1


def inside(x: float, y: float, poly: list[tuple[float, float]]) -> bool:
    """Even-odd ray casting."""
    hit = False
    j = len(poly) - 1
    for i, (xi, yi) in enumerate(poly):
        xj, yj = poly[j]
        if (yi > y) != (yj > y) and x < (xj - xi) * (y - yi) / (yj - yi) + xi:
            hit = not hit
        j = i
    return hit


def evaluate(
    points: list[tuple[str | None, float]],
    threshold: float,
    compare: str,
    min_pct: float | None,
    max_pct: float | None,
    cell_area: float | None,
    space_names: list[str] | None = None,
) -> list[dict]:
    groups: dict[str, list[float]] = {name: [] for name in (space_names or [])}
    for space, value in points:
        if space is not None:
            groups.setdefault(space, []).append(value)
    results = []
    has_target = min_pct is not None or max_pct is not None
    for space in sorted(groups):
        values = groups[space]
        if not values:
            row = {
                "space": space,
                "points": 0,
                "meeting": 0,
                "percent": None,
                "pass": False if has_target else None,
            }
            if cell_area:
                row["area_m2"] = None
                row["area_meeting_m2"] = None
            results.append(row)
            continue
        meets = sum(1 for v in values if (v > threshold if compare == "gt" else v >= threshold))
        pct = 100.0 * meets / len(values)
        ok = None
        if has_target:
            ok = (min_pct is None or pct >= min_pct) and (max_pct is None or pct <= max_pct)
        row = {"space": space, "points": len(values), "meeting": meets, "percent": round(pct, 1), "pass": ok}
        if cell_area:
            row["area_m2"] = round(len(values) * cell_area, 2)
            row["area_meeting_m2"] = round(meets * cell_area, 2)
        results.append(row)
    return results


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("grid", type=Path, help="grid result CSV (x,y,value[,space])")
    parser.add_argument("--spaces", type=Path, help="space polygons CSV (space,x,y per vertex)")
    parser.add_argument("--threshold", type=float, required=True, help="value a point must reach")
    parser.add_argument("--compare", choices=["ge", "gt"], default="ge", help="value >= or > threshold")
    parser.add_argument("--min-percent", type=float, help="pass when at least this %% of points meet it")
    parser.add_argument("--max-percent", type=float, help="pass when at most this %% of points meet it")
    parser.add_argument("--cell-area", type=float, help="area per grid point, m2 (regular grid)")
    parser.add_argument(
        "--scale", choices=sorted(LEED_SCALES), help="turn the area-weighted sDA total into LEED points"
    )
    parser.add_argument(
        "--allow-outside", action="store_true", help="points in no space are reported, not a failure"
    )
    parser.add_argument("--x", default="x")
    parser.add_argument("--y", default="y")
    parser.add_argument("--value", default="value")
    parser.add_argument("--space", default="space", help="space column of the grid CSV")
    parser.add_argument("--format", choices=["table", "json", "csv"], default="table")
    args = parser.parse_args(argv)
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")

    try:
        if args.scale and (args.compare == "gt" or args.max_percent is not None):
            raise ValueError("--scale scores sDA, not an ASE run (--compare gt, --max-percent)")
        if args.scale and args.threshold != 50:
            print("warning: LEED scores sDA with --threshold 50 on a grid of % of hours", file=sys.stderr)
        rows = read_csv(args.grid)
        polygons = read_polygons(args.spaces) if args.spaces else {}
        if not polygons and args.space not in rows[0]:
            raise ValueError(f"the grid has no {args.space!r} column: give --spaces")
        if args.cell_area is not None and args.cell_area <= 0:
            raise ValueError("--cell-area must be positive")
        points: list[tuple[str | None, float]] = []
        outside = 0
        for n, row in enumerate(rows, start=2):
            value = number(row, args.value, n, args.grid.name)
            space = (row.get(args.space) or "").strip() or None
            if space is None and polygons:
                x, y = number(row, args.x, n, args.grid.name), number(row, args.y, n, args.grid.name)
                space = next((name for name, rings in polygons.items() if in_space(x, y, rings)), None)
            if space is None:
                outside += 1
            points.append((space, value))
    except (OSError, ValueError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2

    results = evaluate(
        points,
        args.threshold,
        args.compare,
        args.min_percent,
        args.max_percent,
        args.cell_area,
        space_names=list(polygons) if polygons else None,
    )
    empty_spaces = [r["space"] for r in results if r["points"] == 0]
    incomplete = bool(empty_spaces)
    if not results:
        print("warning: no grid point falls inside a space", file=sys.stderr)
        return 1
    if empty_spaces:
        print(
            f"warning: {len(empty_spaces)} space(s) have no grid points and cannot be assessed: "
            + ", ".join(empty_spaces[:10])
            + (" ..." if len(empty_spaces) > 10 else ""),
            file=sys.stderr,
        )
    if outside:
        print(f"warning: {outside} grid point(s) fall in no space and are not counted", file=sys.stderr)
    total = summary(results, args.cell_area, args.scale, incomplete=incomplete, empty_spaces=empty_spaces)

    if args.format == "json":
        out = {
            "threshold": args.threshold,
            "compare": args.compare,
            "spaces": results,
            "total": total,
            "outside": outside,
            "incomplete": incomplete,
            "empty_spaces": empty_spaces,
        }
        print(json.dumps(out, indent=2))
    elif args.format == "csv":
        writer = csv.DictWriter(sys.stdout, fieldnames=list(results[0]), lineterminator="\n")
        writer.writeheader()
        writer.writerows(results)
    else:
        for r in results:
            if r["points"] == 0:
                print(f"{r['space']}: no grid points (not assessed)")
                continue
            verdict = "" if r["pass"] is None else ("  pass" if r["pass"] else "  FAIL")
            area = f", {r['area_meeting_m2']} of {r['area_m2']} m2" if r.get("area_m2") is not None else ""
            print(f"{r['space']}: {r['percent']} % of {r['points']} points{area}{verdict}")
        area = (
            f", {total['area_meeting_m2']} of {total['area_m2']} m2"
            if total.get("area_m2") is not None
            else ""
        )
        mean = "n/a" if total["mean_of_spaces"] is None else f"{total['mean_of_spaces']} %"
        print(
            f"TOTAL (area-weighted): {total['percent']} % of {total['points']} points{area}"
            f" (mean of spaces {mean})"
        )
        if "points_scored" in total:
            print(f"  {args.scale}: {total['points_scored']} point(s)")
        if incomplete:
            print(f"  incomplete: {len(empty_spaces)} space(s) have no grid points; no LEED points awarded")
    failed = any(r["pass"] is False for r in results)
    return 1 if failed or (outside and not args.allow_outside) or incomplete else 0


def summary(
    results: list[dict],
    cell_area: float | None,
    scale: str | None,
    incomplete: bool = False,
    empty_spaces: list[str] | None = None,
) -> dict:
    """Area-weighted share over all spaces (a regular grid: points stand for area)."""
    points = sum(r["points"] for r in results)
    meeting = sum(r["meeting"] for r in results)
    pct = 100.0 * meeting / points if points else 0.0
    percents = [r["percent"] for r in results if r["percent"] is not None]
    total = {
        "points": points,
        "meeting": meeting,
        "percent": round(pct, 1),
        "mean_of_spaces": round(sum(percents) / len(percents), 1) if percents else None,
    }
    if cell_area:
        areas = [r for r in results if r.get("area_m2") is not None]
        total["area_m2"] = round(sum(r["area_m2"] for r in areas), 2) if areas else None
        total["area_meeting_m2"] = round(sum(r["area_meeting_m2"] for r in areas), 2) if areas else None
    if scale and not incomplete:
        total["points_scored"] = sum(1 for step in LEED_SCALES[scale] if pct >= step)
    if incomplete:
        total["incomplete"] = True
        total["empty_spaces"] = empty_spaces or []
    return total


if __name__ == "__main__":
    sys.exit(main())
