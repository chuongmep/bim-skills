# /// script
# requires-python = ">=3.10"
# ///
"""Check LandXML alignments: horizontal continuity, tangency, radii, grades and K-values.

For each alignment it lists the elements (Line, Curve, Spiral) with start station, length
and radius, the vertical profile (PVI, ParaCurve, UnsymParaCurve, CircCurve) with grades
and K-values, and flags:

  gap            an element does not start where the previous one ends
  kink           the direction changes at a joint (not tangent), unless --allow-kinks
  min-radius     a curve radius below --min-radius
  no-length      an element without a length attribute; for a curve the length R x delta
                 is computed from Start, End and Center (or PI), otherwise it counts as 0
                 and every later station is wrong
  length-sum     the alignment length differs from the sum of its elements
  sta-equation   a station equation without staInternal (cannot be applied)
  max-grade      a profile grade steeper than --max-grade (percent)
  min-k-crest    a crest vertical curve with K = L / |g2 - g1| below --min-k-crest
  min-k-sag      a sag vertical curve with K below --min-k-sag
  curve-overlap  two vertical curves overlap (half lengths exceed the PVI spacing)

K is the curve length per 1 % change of grade (m/% for metric files, ft/% for imperial).
Station equations (StaEquation with staInternal) are applied to the reported stations.
Directions come from the element points: Line Start->End; Curve and Spiral Start->PI and
PI->End when PI is given, otherwise (curves) from the centre. A joint after a Spiral
without PI cannot be checked for kinks; such joints are counted as "unchecked_joints".
LandXML points are "northing easting"; the checks work in that order (a mirrored plane,
which flips the sense of rot="cw"/"ccw" for curves given by their centre). Standard
library only.

Examples::

    uv run scripts/landxml_alignment.py road.xml
    uv run scripts/landxml_alignment.py road.xml --min-radius 250 --tolerance 0.005 --format json
    uv run scripts/landxml_alignment.py road.xml --max-grade 6 --min-k-crest 30 --min-k-sag 20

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


def units(root: ET.Element) -> dict:
    """Linear and area units declared in the LandXML Units element."""
    node = child(root, "Units")
    for system in list(node) if node is not None else []:
        return {
            "system": local(system.tag),
            "linear": system.get("linearUnit"),
            "area": system.get("areaUnit"),
            "volume": system.get("volumeUnit"),
            "angular": system.get("angularUnit"),
        }
    return {"system": None, "linear": None, "area": None, "volume": None, "angular": None}


def curve_length(el: ET.Element, start, end) -> float | None:
    """Arc length R x delta from Center (or PI) when the length attribute is missing."""
    center, pi = point(el, "Center"), point(el, "PI")
    radius = float(el.get("radius")) if el.get("radius") else None
    if center is not None and start is not None and end is not None:
        radius = radius or math.dist(center, start)
        a1, a2 = heading(center, start), heading(center, end)
        ccw = (el.get("rot") or "ccw").lower() == "ccw"
        # Mirrored (northing, easting) plane: a counter-clockwise curve turns clockwise here.
        delta = (a1 - a2) % (2 * math.pi) if ccw else (a2 - a1) % (2 * math.pi)
        return radius * delta
    if radius and pi is not None and start is not None and end is not None:
        return radius * turn(heading(start, pi), heading(pi, end))
    return None


def station_map(al: ET.Element, findings: list, name: str):
    """Return a function internal station -> displayed station (station equations)."""
    eqs = []
    for eq in (c for c in al if local(c.tag) == "StaEquation"):
        if eq.get("staInternal") is None or eq.get("staAhead") is None:
            findings.append(
                {
                    "rule": "sta-equation",
                    "detail": f"{name}: StaEquation without staInternal/staAhead is not applied",
                }
            )
            continue
        eqs.append((float(eq.get("staInternal")), float(eq.get("staAhead"))))
    eqs.sort()

    def display(internal: float) -> float:
        out = internal
        for at, ahead in eqs:
            if internal >= at:
                out = ahead + internal - at
        return out

    return display


VERTICAL = ("PVI", "ParaCurve", "UnsymParaCurve", "CircCurve")


def check_profile(al: ET.Element, name: str, crit: dict, findings: list) -> list[dict]:
    profiles = []
    for prof in (e for e in al.iter() if local(e.tag) == "ProfAlign"):
        pvis = []
        for el in prof:
            kind = local(el.tag)
            if kind not in VERTICAL or not (el.text or "").split():
                continue
            sta, z = (float(v) for v in el.text.split()[:2])
            if kind == "UnsymParaCurve":
                length = float(el.get("lengthIn") or 0) + float(el.get("lengthOut") or 0)
            else:
                length = float(el.get("length") or 0)
            pvis.append({"type": kind, "station": sta, "elevation": z, "length": length})
        pname = f"{name}/{prof.get('name') or 'profile'}"
        grades = []
        for a, b in zip(pvis, pvis[1:], strict=False):
            run = b["station"] - a["station"]
            grades.append(100 * (b["elevation"] - a["elevation"]) / run if run else 0.0)
        for i, g in enumerate(grades):
            if crit["max_grade"] is not None and abs(g) > crit["max_grade"]:
                findings.append(
                    {
                        "rule": "max-grade",
                        "detail": f"{pname}: {g:.3f} % between sta {pvis[i]['station']:.3f} "
                        f"and {pvis[i + 1]['station']:.3f}",
                    }
                )
        curves = []
        for i in range(1, len(pvis) - 1):
            v = pvis[i]
            if v["type"] == "PVI" or v["length"] <= 0:
                continue
            g1, g2 = grades[i - 1], grades[i]
            change = g2 - g1
            k = v["length"] / abs(change) if change else None
            kind = "crest" if change < 0 else "sag"
            curves.append({"station": v["station"], "length": v["length"], "kind": kind, "K": k})
            limit = crit["min_k_crest"] if kind == "crest" else crit["min_k_sag"]
            if k is not None and limit is not None and k < limit:
                findings.append(
                    {
                        "rule": f"min-k-{kind}",
                        "detail": f"{pname}: {kind} curve at sta {v['station']:.3f}, "
                        f"L {v['length']:.3f}, A {change:.3f} %, K {k:.2f} < {limit}",
                    }
                )
        for a, b in zip(pvis, pvis[1:], strict=False):
            if (a["length"] + b["length"]) / 2 > b["station"] - a["station"] + 1e-9:
                findings.append(
                    {
                        "rule": "curve-overlap",
                        "detail": f"{pname}: curves at sta {a['station']:.3f} and {b['station']:.3f} overlap",
                    }
                )
        profiles.append(
            {
                "name": pname,
                "grades_percent": [round(g, 4) for g in grades],
                "max_grade_percent": round(max((abs(g) for g in grades), default=0.0), 4),
                "curves": [{**c, "K": round(c["K"], 3) if c["K"] else None} for c in curves],
            }
        )
    return profiles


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


def check(
    path: Path, min_radius: float | None, tol: float, angle_tol: float, allow_kinks: bool, crit=None
) -> dict:
    crit = crit or {"max_grade": None, "min_k_crest": None, "min_k_sag": None}
    root = ET.parse(path).getroot()
    if local(root.tag) != "LandXML":
        raise ValueError("root element is not LandXML")
    alignments, findings = [], []
    for al in (e for e in root.iter() if local(e.tag) == "Alignment"):
        name = al.get("name") or "(unnamed)"
        geom = child(al, "CoordGeom")
        display = station_map(al, findings, name)
        station = float(al.get("staStart", 0) or 0)
        rows, prev_end, prev_dir, total, unchecked = [], None, None, 0.0, 0
        for i, el in enumerate(list(geom) if geom is not None else [], start=1):
            kind = local(el.tag)
            if kind not in ("Line", "Curve", "Spiral"):
                continue
            start, end = point(el, "Start"), point(el, "End")
            if el.get("length"):
                length = float(el.get("length"))
            elif kind == "Line" and start and end:
                length = math.dist(start, end)
            else:
                computed = curve_length(el, start, end) if kind == "Curve" else None
                length = computed or 0.0
                how = (
                    f"computed R x delta = {computed:.4f}"
                    if computed
                    else "counted as 0, later stations are wrong"
                )
                findings.append(
                    {
                        "rule": "no-length",
                        "detail": f"{name} #{i} {kind} at sta {display(station):.3f}: {how}",
                    }
                )
            radius = el.get("radius") if kind == "Curve" else None
            rows.append(
                {
                    "n": i,
                    "type": kind,
                    "station": round(display(station), 4),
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
            sta = display(station)
            if prev_end is not None and math.dist(prev_end, start) > tol:
                findings.append(
                    {
                        "rule": "gap",
                        "detail": f"{name} #{i} at sta {sta:.3f}: "
                        f"{math.dist(prev_end, start):.4f} from previous end",
                    }
                )
            if rows[:-1] and (prev_dir is None or d_start is None):
                unchecked += 1
            if prev_dir is not None and d_start is not None and not allow_kinks:
                t = turn(prev_dir, d_start)
                if t > angle_tol:
                    findings.append(
                        {
                            "rule": "kink",
                            "detail": f"{name} #{i} at sta {sta:.3f}: {math.degrees(t):.4f} deg",
                        }
                    )
            if kind == "Curve" and radius and min_radius and float(radius) < min_radius:
                findings.append({"rule": "min-radius", "detail": f"{name} #{i} at sta {sta:.3f}: R {radius}"})
            prev_end, prev_dir = end, d_end
            station += length
            total += length
        declared = al.get("length")
        if declared and abs(float(declared) - total) > tol * 10:
            findings.append(
                {"rule": "length-sum", "detail": f"{name}: declared {declared}, elements {total:.4f}"}
            )
        alignments.append(
            {
                "name": name,
                "length": round(total, 4),
                "unchecked_joints": unchecked,
                "elements": rows,
                "profiles": check_profile(al, name, crit, findings),
            }
        )
    return {"file": str(path), "units": units(root), "alignments": alignments, "findings": findings}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("landxml", type=Path)
    parser.add_argument("--min-radius", type=float, help="smallest allowed curve radius (design criterion)")
    parser.add_argument("--max-grade", type=float, help="steepest allowed profile grade, percent")
    parser.add_argument(
        "--min-k-crest", type=float, help="smallest crest curve K (length per %% grade change)"
    )
    parser.add_argument("--min-k-sag", type=float, help="smallest sag curve K (length per %% grade change)")
    parser.add_argument("--tolerance", type=float, default=0.001, help="gap tolerance in file units")
    parser.add_argument("--angle-tolerance", type=float, default=0.01, help="kink tolerance in degrees")
    parser.add_argument("--allow-kinks", action="store_true", help="do not flag direction changes at joints")
    parser.add_argument("--format", choices=["table", "json"], default="table")
    args = parser.parse_args(argv)
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    if not args.landxml.is_file():
        print(f"error: {args.landxml} not found", file=sys.stderr)
        return 2
    crit = {"max_grade": args.max_grade, "min_k_crest": args.min_k_crest, "min_k_sag": args.min_k_sag}
    try:
        r = check(
            args.landxml,
            args.min_radius,
            args.tolerance,
            math.radians(args.angle_tolerance),
            args.allow_kinks,
            crit,
        )
    except (ET.ParseError, ValueError, OSError) as exc:
        print(f"error: cannot read {args.landxml}: {exc}", file=sys.stderr)
        return 2
    if not r["alignments"]:
        print(f"warning: no Alignment elements in {args.landxml}", file=sys.stderr)
    for a in r["alignments"]:
        if a["unchecked_joints"]:
            print(
                f"warning: {a['name']}: {a['unchecked_joints']} joint(s) after spirals without PI "
                "not checked for kinks",
                file=sys.stderr,
            )
    if args.format == "json":
        print(json.dumps(r, indent=2))
    else:
        u = r["units"]
        print(f"units: {u['system'] or 'not declared'} {u['linear'] or ''}".rstrip())
        for a in r["alignments"]:
            print(f"{a['name']}: {a['length']} ({len(a['elements'])} elements)")
            for e in a["elements"]:
                rad = f" R {e['radius']} {e['rot'] or ''}" if e["radius"] else ""
                print(f"  #{e['n']:<3} {e['type']:<6} sta {e['station']:>10} L {e['length']}{rad}")
            for pr in a["profiles"]:
                print(f"  profile {pr['name']}: max grade {pr['max_grade_percent']} %")
                for c in pr["curves"]:
                    print(f"    {c['kind']:<5} sta {c['station']:>10} L {c['length']} K {c['K']}")
        for f in r["findings"]:
            print(f"[{f['rule']}] {f['detail']}")
        print(f"{len(r['findings'])} finding(s)")
    return 1 if r["findings"] else 0


if __name__ == "__main__":
    sys.exit(main())
