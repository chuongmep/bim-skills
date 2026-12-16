# /// script
# requires-python = ">=3.10"
# ///
"""Check the horizontal geometry of LandXML alignments: continuity, tangency and radii.

For each alignment it lists the elements (Line, Curve, Spiral) with start station, length
and radius, and flags:

  gap            an element does not start where the previous one ends
  kink           the direction changes at a joint (not tangent), unless --allow-kinks
  min-radius     a curve radius below --min-radius
  length-sum     the alignment length differs from the sum of its elements

Directions come from the element points: Line Start->End; Curve and Spiral Start->PI and
PI->End when PI is given, otherwise (curves) from the centre. LandXML points are
"northing easting"; the checks work in that order (a mirrored plane, which flips the
sense of rot="cw"/"ccw" for curves given by their centre). Standard library only.

Examples::

    uv run scripts/landxml_alignment.py road.xml
    uv run scripts/landxml_alignment.py road.xml --min-radius 250 --tolerance 0.005 --format json

Exit codes: 0 no findings, 1 findings, 2 usage or read error.
"""

from __future__ import annotations

import argparse
import json
import math
import sys
from pathlib import Path
from xml.etree import ElementTree as ET


def local(tag: str) -> str:
    return tag.rsplit("}", 1)[-1]


def child(node: ET.Element, name: str) -> ET.Element | None:
    return next((c for c in node if local(c.tag) == name), None)


def point(node: ET.Element, name: str) -> tuple[float, float] | None:
    el = child(node, name)
    if el is None or not (el.text or "").split():
        return None
    a, b = (float(v) for v in el.text.split()[:2])
    return a, b


def heading(p: tuple[float, float], q: tuple[float, float]) -> float:
    return math.atan2(q[1] - p[1], q[0] - p[0])


def turn(a: float, b: float) -> float:
    return abs((a - b + math.pi) % (2 * math.pi) - math.pi)


def directions(el: ET.Element, kind: str, start, end) -> tuple[float | None, float | None]:
    if kind == "Line":
        return heading(start, end), heading(start, end)
    pi = point(el, "PI")
    if pi is not None:
        return heading(start, pi), heading(pi, end)
    center = point(el, "Center")
    if kind == "Curve" and center is not None:
        ccw = (el.get("rot") or "ccw").lower() == "ccw"
        # Points are (northing, easting), a mirrored plane, so a counter-clockwise turn
        # has its tangent at -90 deg from the radius here, not +90.
        offset = -math.pi / 2 if ccw else math.pi / 2
        return heading(center, start) + offset, heading(center, end) + offset
    return None, None


def check(path: Path, min_radius: float | None, tol: float, angle_tol: float, allow_kinks: bool) -> dict:
    root = ET.parse(path).getroot()
    if local(root.tag) != "LandXML":
        raise ValueError("root element is not LandXML")
    alignments, findings = [], []
    for al in (e for e in root.iter() if local(e.tag) == "Alignment"):
        name = al.get("name") or "(unnamed)"
        geom = child(al, "CoordGeom")
        station = float(al.get("staStart", 0) or 0)
        rows, prev_end, prev_dir, total = [], None, None, 0.0
        for i, el in enumerate(list(geom) if geom is not None else [], start=1):
            kind = local(el.tag)
            if kind not in ("Line", "Curve", "Spiral"):
                continue
            start, end = point(el, "Start"), point(el, "End")
            length = float(
                el.get("length") or (math.dist(start, end) if kind == "Line" and start and end else 0)
            )
            radius = el.get("radius") if kind == "Curve" else None
            rows.append(
                {
                    "n": i,
                    "type": kind,
                    "station": round(station, 4),
                    "length": round(length, 4),
                    "radius": float(radius) if radius else None,
                    "rot": el.get("rot"),
                }
            )
            if start is None or end is None:
                findings.append({"rule": "gap", "detail": f"{name} #{i} {kind}: missing Start or End"})
                prev_end = prev_dir = None
                station += length
                total += length
                continue
            d_start, d_end = directions(el, kind, start, end)
            if prev_end is not None and math.dist(prev_end, start) > tol:
                findings.append(
                    {
                        "rule": "gap",
                        "detail": f"{name} #{i} at sta {station:.3f}: "
                        f"{math.dist(prev_end, start):.4f} from previous end",
                    }
                )
            if prev_dir is not None and d_start is not None and not allow_kinks:
                t = turn(prev_dir, d_start)
                if t > angle_tol:
                    findings.append(
                        {
                            "rule": "kink",
                            "detail": f"{name} #{i} at sta {station:.3f}: {math.degrees(t):.4f} deg",
                        }
                    )
            if kind == "Curve" and radius and min_radius and float(radius) < min_radius:
                findings.append(
                    {"rule": "min-radius", "detail": f"{name} #{i} at sta {station:.3f}: R {radius}"}
                )
            prev_end, prev_dir = end, d_end
            station += length
            total += length
        declared = al.get("length")
        if declared and abs(float(declared) - total) > tol * 10:
            findings.append(
                {"rule": "length-sum", "detail": f"{name}: declared {declared}, elements {total:.4f}"}
            )
        alignments.append({"name": name, "length": round(total, 4), "elements": rows})
    return {"file": str(path), "alignments": alignments, "findings": findings}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("landxml", type=Path)
    parser.add_argument("--min-radius", type=float, help="smallest allowed curve radius (design criterion)")
    parser.add_argument("--tolerance", type=float, default=0.001, help="gap tolerance in file units")
    parser.add_argument("--angle-tolerance", type=float, default=0.01, help="kink tolerance in degrees")
    parser.add_argument("--allow-kinks", action="store_true", help="do not flag direction changes at joints")
    parser.add_argument("--format", choices=["table", "json"], default="table")
    args = parser.parse_args(argv)
    if not args.landxml.is_file():
        print(f"error: {args.landxml} not found", file=sys.stderr)
        return 2
    try:
        r = check(
            args.landxml,
            args.min_radius,
            args.tolerance,
            math.radians(args.angle_tolerance),
            args.allow_kinks,
        )
    except (ET.ParseError, ValueError) as exc:
        print(f"error: cannot read {args.landxml}: {exc}", file=sys.stderr)
        return 2
    if args.format == "json":
        print(json.dumps(r, indent=2))
    else:
        for a in r["alignments"]:
            print(f"{a['name']}: {a['length']} ({len(a['elements'])} elements)")
            for e in a["elements"]:
                rad = f" R {e['radius']} {e['rot'] or ''}" if e["radius"] else ""
                print(f"  #{e['n']:<3} {e['type']:<6} sta {e['station']:>10} L {e['length']}{rad}")
        for f in r["findings"]:
            print(f"[{f['rule']}] {f['detail']}")
        print(f"{len(r['findings'])} finding(s)")
    return 1 if r["findings"] else 0


if __name__ == "__main__":
    sys.exit(main())
