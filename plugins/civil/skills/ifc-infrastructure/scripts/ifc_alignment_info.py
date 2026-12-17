# /// script
# requires-python = ">=3.10"
# dependencies = ["ifcopenshell>=0.8.4,<0.9"]
# ///
"""Summarise and check IFC 4.3 infrastructure models: facilities and alignments.

Lists facilities (IfcRoad, IfcRailway, IfcBridge, IfcMarineFacility, IfcFacility) and their
parts, and for every IfcAlignment its horizontal, vertical and cant layouts: segment types,
lengths, minimum radius and grade range. Lengths are reported in metres and angles are
read in the file's PLANEANGLEUNIT (radians or degrees), so files in mm or degrees work.
Checks:

  schema               the file is not IFC4X3 (alignments and facilities need IFC 4.3)
  no-horizontal        an alignment without a horizontal layout
  no-vertical          an alignment without a vertical layout (warning for 3D work)
  no-zero-length-end   a horizontal, vertical or cant layout does not end with a segment
                       of length 0 (buildingSMART validation rule ALB015)
  tangency             a horizontal segment does not start in the direction the previous
                       one ends (checked after LINE, CIRCULARARC and CLOTHOID segments)
  gap                  a horizontal segment does not start at the point where the previous
                       one ends (checked after LINE and CIRCULARARC segments)
  vertical-continuity  a vertical segment does not start where the previous one ends
                       (distance along or height; the height is checked after
                       CONSTANTGRADIENT, PARABOLICARC and CIRCULARARC segments only)
  length-mismatch      horizontal and vertical layouts differ in length
  no-alignment         an IFC4X3 file without any IfcAlignment (also warned on stderr)

Information (listed under "info", exit code unchanged):

  not-in-project       an alignment that is neither aggregated to IfcProject (directly or
                       through a parent alignment) nor referenced in a spatial element
  no-referents         an alignment without nested IfcReferent (stations, mileposts)

Joints after other segment types (CUBIC, BLOSSCURVE, ...) cannot be checked without the
full geometry; their count is reported as "unchecked_joints".

Examples::

    uv run scripts/ifc_alignment_info.py road.ifc
    uv run scripts/ifc_alignment_info.py road.ifc --tolerance 0.001 --format json

Exit codes: 0 no findings, 1 findings, 2 usage or read error.
"""

from __future__ import annotations

import argparse
import json
import math
import sys
from collections import Counter
from pathlib import Path

FACILITIES = ("IfcRoad", "IfcRailway", "IfcBridge", "IfcMarineFacility")
LINEAR_CURVATURE = {"LINE", "CIRCULARARC", "CLOTHOID"}


def nested(obj, ifc_class: str) -> list:
    out = []
    for rel in getattr(obj, "IsNestedBy", None) or []:
        out.extend(o for o in rel.RelatedObjects if o.is_a(ifc_class))
    return out


def curvature(radius: float | None) -> float:
    """Signed curvature in 1/m; a positive radius turns left (counter-clockwise)."""
    return 1.0 / radius if radius else 0.0


def angle_diff(a: float, b: float) -> float:
    return abs((a - b + math.pi) % (2 * math.pi) - math.pi)


def zero_length_end(name: str, layout: str, lengths: list[float], tol: float, findings: list) -> None:
    if lengths and abs(lengths[-1]) > tol:
        findings.append(
            {
                "rule": "no-zero-length-end",
                "detail": f"{name}: {layout} layout ends with a segment of length "
                f"{lengths[-1]:.4f} m; add a final segment of length 0 (ALB015)",
            }
        )


def check_horizontal(name: str, segs: list, scale: dict, tol: dict, findings: list) -> dict:
    ls, angle = scale["length"], scale["angle"]
    rows = []
    for s in segs:
        p = s.DesignParameters
        if p is None:
            continue
        pt = p.StartPoint.Coordinates if p.StartPoint else None
        r1 = p.StartRadiusOfCurvature * ls if p.StartRadiusOfCurvature else 0.0
        r2 = p.EndRadiusOfCurvature * ls if p.EndRadiusOfCurvature else 0.0
        rows.append(
            {
                "type": p.PredefinedType,
                "point": (pt[0] * ls, pt[1] * ls) if pt else None,
                "dir": p.StartDirection * angle,
                "r1": r1,
                "r2": r2,
                "length": p.SegmentLength * ls,
            }
        )
    end_dir = end_pt = None
    unchecked = 0
    for i, p in enumerate(rows):
        if i and end_dir is None:
            unchecked += 1
        if end_dir is not None and angle_diff(p["dir"], end_dir) > tol["angle"]:
            findings.append(
                {
                    "rule": "tangency",
                    "detail": f"{name}: horizontal segment {i + 1} turns by "
                    f"{math.degrees(angle_diff(p['dir'], end_dir)):.4f} deg",
                }
            )
        if end_pt is not None and p["point"] is not None:
            dist = math.dist(end_pt, p["point"])
            if dist > tol["length"]:
                findings.append(
                    {
                        "rule": "gap",
                        "detail": f"{name}: horizontal segment {i + 1} starts {dist:.4f} m "
                        "from the end of the previous one",
                    }
                )
        k1, k2 = curvature(p["r1"]), curvature(p["r2"])
        length, d = p["length"], p["dir"]
        end_dir = d + length * (k1 + k2) / 2 if p["type"] in LINEAR_CURVATURE else None
        end_pt = None
        if p["point"] is not None and p["type"] in ("LINE", "CIRCULARARC"):
            x, y = p["point"]
            if p["type"] == "LINE" or not k1:
                end_pt = (x + length * math.cos(d), y + length * math.sin(d))
            else:
                d2 = d + length * k1
                end_pt = (x + (math.sin(d2) - math.sin(d)) / k1, y - (math.cos(d2) - math.cos(d)) / k1)
    zero_length_end(name, "horizontal", [p["length"] for p in rows], tol["length"], findings)
    radii = [abs(r) for p in rows for r in (p["r1"], p["r2"]) if r]
    return {
        "segments": dict(Counter(p["type"] for p in rows)),
        "length": round(sum(p["length"] for p in rows), 6),
        "min_radius": round(min(radii), 6) if radii else None,
        "unchecked_joints": unchecked,
    }


def vertical_rise(kind: str, length: float, g1: float, g2: float) -> float | None:
    """Height gained over a vertical segment, or None when it needs the full geometry."""
    if kind in ("CONSTANTGRADIENT", "PARABOLICARC"):
        return length * (g1 + g2) / 2
    if kind == "CIRCULARARC":
        # On a circle the tangent angle t runs from atan(g1) to atan(g2); dx = R cos t dt and
        # dz = R sin t dt, so rise / length = tan of the mean tangent angle (crest or sag).
        return length * math.tan((math.atan(g1) + math.atan(g2)) / 2)
    return None  # CLOTHOID and others: the end height is not checked


def check_vertical(name: str, segs: list, scale: dict, tol: dict, findings: list) -> dict:
    ls = scale["length"]
    params = [s.DesignParameters for s in segs if s.DesignParameters]
    end = None
    lengths = []
    for i, p in enumerate(params):
        start, length, height = p.StartDistAlong * ls, p.HorizontalLength * ls, p.StartHeight * ls
        lengths.append(length)
        if end is not None:
            dist, h = end
            if abs(start - dist) > tol["length"] or (h is not None and abs(height - h) > tol["length"]):
                ends_at = f"{dist:.3f}, {h:.3f}" if h is not None else f"{dist:.3f}, ?"
                findings.append(
                    {
                        "rule": "vertical-continuity",
                        "detail": f"{name}: vertical segment {i + 1} starts at "
                        f"({start:.3f}, {height:.3f}) m, previous ends at ({ends_at}) m",
                    }
                )
        rise = vertical_rise(p.PredefinedType, length, p.StartGradient, p.EndGradient)
        end = (start + length, None if rise is None else height + rise)
    zero_length_end(name, "vertical", lengths, tol["length"], findings)
    grades = [g for p in params for g in (p.StartGradient, p.EndGradient)]
    return {
        "segments": dict(Counter(p.PredefinedType for p in params)),
        "length": round(sum(lengths), 6),
        "grade_range": [min(grades), max(grades)] if grades else None,
    }


def inspect(path: Path, tol: dict) -> dict:
    import ifcopenshell
    import ifcopenshell.util.unit as uu

    model = ifcopenshell.open(str(path))
    findings = []
    if not model.schema_identifier.upper().startswith("IFC4X3"):
        findings.append(
            {"rule": "schema", "detail": f"{model.schema_identifier}: export as IFC4X3 for alignments"}
        )
        return {
            "file": str(path),
            "schema": model.schema_identifier,
            "facilities": [],
            "alignments": [],
            "findings": findings,
            "info": [],
        }
    info_list: list[dict] = []
    scale = {
        "length": uu.calculate_unit_scale(model, "LENGTHUNIT"),
        "angle": uu.calculate_unit_scale(model, "PLANEANGLEUNIT"),
    }
    facilities = []
    for cls in (*FACILITIES, "IfcFacility"):
        for f in model.by_type(cls, include_subtypes=False):
            parts = [p for rel in f.IsDecomposedBy or [] for p in rel.RelatedObjects]
            facilities.append({"class": f.is_a(), "name": f.Name, "parts": len(parts)})
    alignments = []
    for al in model.by_type("IfcAlignment"):
        name = al.Name or al.GlobalId
        info = {"name": name, "horizontal": None, "vertical": None, "cant": None}
        if not in_project(al):
            info_list.append(
                {
                    "rule": "not-in-project",
                    "detail": f"{name}: not aggregated to IfcProject or referenced by a facility",
                }
            )
        referents = nested(al, "IfcReferent")
        info["referents"] = len(referents)
        if not referents:
            info_list.append({"rule": "no-referents", "detail": f"{name}: no IfcReferent (stationing)"})
        horizontals = nested(al, "IfcAlignmentHorizontal")
        verticals = nested(al, "IfcAlignmentVertical")
        cants = nested(al, "IfcAlignmentCant")
        if horizontals:
            info["horizontal"] = check_horizontal(
                name, nested(horizontals[0], "IfcAlignmentSegment"), scale, tol, findings
            )
        else:
            findings.append({"rule": "no-horizontal", "detail": name})
        if verticals:
            info["vertical"] = check_vertical(
                name, nested(verticals[0], "IfcAlignmentSegment"), scale, tol, findings
            )
        else:
            findings.append({"rule": "no-vertical", "detail": name})
        if cants:
            segs = [s.DesignParameters for s in nested(cants[0], "IfcAlignmentSegment") if s.DesignParameters]
            info["cant"] = {"segments": len(segs)}
            zero_length_end(
                name, "cant", [s.HorizontalLength * scale["length"] for s in segs], tol["length"], findings
            )
        if info["horizontal"] and info["vertical"]:
            diff = abs(info["horizontal"]["length"] - info["vertical"]["length"])
            if diff > tol["mismatch"]:
                findings.append(
                    {
                        "rule": "length-mismatch",
                        "detail": f"{name}: horizontal "
                        f"{info['horizontal']['length']} m, vertical {info['vertical']['length']} m",
                    }
                )
        alignments.append(info)
    if not alignments:
        findings.append({"rule": "no-alignment", "detail": f"{path.name}: no IfcAlignment in the file"})
    return {
        "file": str(path),
        "schema": model.schema_identifier,
        "units": {"metres_per_length_unit": scale["length"], "radians_per_angle_unit": scale["angle"]},
        "facilities": facilities,
        "alignments": alignments,
        "findings": findings,
        "info": info_list,
    }


def in_project(alignment) -> bool:
    """Aggregated to IfcProject (possibly through parent alignments) or referenced in space."""
    current, seen = alignment, set()
    while current is not None and current.id() not in seen:
        seen.add(current.id())
        if any(rel.RelatingStructure for rel in getattr(current, "ReferencedInStructures", None) or []):
            return True
        parents = [rel.RelatingObject for rel in getattr(current, "Decomposes", None) or []]
        parents += [rel.RelatingObject for rel in getattr(current, "Nests", None) or []]
        if any(p.is_a("IfcProject") for p in parents):
            return True
        current = next((p for p in parents if p.is_a("IfcAlignment")), None)
    return False


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("ifc", type=Path)
    parser.add_argument(
        "--tolerance",
        type=float,
        default=1e-4,
        help="length tolerance in metres for gaps, vertical continuity and zero-length ends (default 1e-4)",
    )
    parser.add_argument(
        "--angle-tolerance",
        type=float,
        default=1e-4,
        help="tangency tolerance in radians, whatever the file's angle unit (default 1e-4)",
    )
    parser.add_argument(
        "--mismatch-tolerance",
        type=float,
        default=0.1,
        help="allowed difference in metres between horizontal and vertical length (default 0.1)",
    )
    parser.add_argument("--format", choices=["table", "json"], default="table")
    args = parser.parse_args(argv)
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    if not args.ifc.is_file():
        print(f"error: {args.ifc} not found", file=sys.stderr)
        return 2
    tol = {"length": args.tolerance, "angle": args.angle_tolerance, "mismatch": args.mismatch_tolerance}
    try:
        r = inspect(args.ifc, tol)
    except Exception as exc:  # unreadable IFC
        print(f"error: cannot read {args.ifc}: {exc}", file=sys.stderr)
        return 2
    if any(f["rule"] == "no-alignment" for f in r["findings"]):
        print(f"warning: {args.ifc} has no IfcAlignment: nothing was checked", file=sys.stderr)
    if args.format == "json":
        print(json.dumps(r, indent=2))
    else:
        print(f"{r['file']} ({r['schema']})")
        for f in r["facilities"]:
            print(f"  facility  {f['class']} {f['name']}: {f['parts']} part(s)")
        for a in r["alignments"]:
            print(f"  alignment {a['name']}: H {a['horizontal']}, V {a['vertical']}, cant {a['cant']}")
        for f in r["findings"]:
            print(f"  [{f['rule']}] {f['detail']}")
        for f in r["info"]:
            print(f"  info [{f['rule']}] {f['detail']}")
        print(f"{len(r['findings'])} finding(s)")
    return 1 if r["findings"] else 0


if __name__ == "__main__":
    sys.exit(main())
