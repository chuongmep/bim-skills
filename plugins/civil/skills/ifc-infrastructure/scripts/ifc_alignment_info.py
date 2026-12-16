# /// script
# requires-python = ">=3.10"
# dependencies = ["ifcopenshell>=0.8.4,<0.9"]
# ///
"""Summarise and check IFC 4.3 infrastructure models: facilities and alignments.

Lists facilities (IfcRoad, IfcRailway, IfcBridge, IfcMarineFacility, IfcFacility) and their
parts, and for every IfcAlignment its horizontal, vertical and cant layouts: segment types,
lengths, minimum radius and grade range. Checks:

  schema               the file is not IFC4X3 (alignments and facilities need IFC 4.3)
  no-horizontal        an alignment without a horizontal layout
  no-vertical          an alignment without a vertical layout (warning for 3D work)
  tangency             a horizontal segment does not start in the direction the previous
                       one ends (LINE, CIRCULARARC and CLOTHOID; angles in radians)
  vertical-continuity  a vertical segment does not start where the previous one ends
                       (distance along or height; the height is checked after
                       CONSTANTGRADIENT, PARABOLICARC and CIRCULARARC segments only)
  length-mismatch      horizontal and vertical layouts differ in length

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
    return 1.0 / radius if radius else 0.0


def angle_diff(a: float, b: float) -> float:
    return abs((a - b + math.pi) % (2 * math.pi) - math.pi)


def check_horizontal(name: str, segs: list, tol: float, findings: list) -> dict:
    params = [s.DesignParameters for s in segs if s.DesignParameters]
    types = Counter(p.PredefinedType for p in params)
    radii = [abs(r) for p in params for r in (p.StartRadiusOfCurvature, p.EndRadiusOfCurvature) if r]
    end_dir = None
    for i, p in enumerate(params):
        if end_dir is not None and angle_diff(p.StartDirection, end_dir) > tol:
            findings.append(
                {
                    "rule": "tangency",
                    "detail": f"{name}: horizontal segment {i + 1} turns by "
                    f"{math.degrees(angle_diff(p.StartDirection, end_dir)):.4f} deg",
                }
            )
        if p.PredefinedType in LINEAR_CURVATURE:
            k1, k2 = curvature(p.StartRadiusOfCurvature), curvature(p.EndRadiusOfCurvature)
            end_dir = p.StartDirection + p.SegmentLength * (k1 + k2) / 2
        else:
            end_dir = None  # cannot check the next joint without full geometry
    return {
        "segments": dict(types),
        "length": round(sum(p.SegmentLength for p in params), 6),
        "min_radius": round(min(radii), 6) if radii else None,
    }


def vertical_rise(p) -> float | None:
    """Height gained over a vertical segment, or None when it needs the full geometry."""
    length, g1, g2 = p.HorizontalLength, p.StartGradient, p.EndGradient
    if p.PredefinedType in ("CONSTANTGRADIENT", "PARABOLICARC"):
        return length * (g1 + g2) / 2
    if p.PredefinedType == "CIRCULARARC":
        # On a circle the tangent angle t runs from atan(g1) to atan(g2); dx = R cos t dt and
        # dz = R sin t dt, so rise / length = tan of the mean tangent angle (crest or sag).
        return length * math.tan((math.atan(g1) + math.atan(g2)) / 2)
    return None  # CLOTHOID and others: the end height is not checked


def check_vertical(name: str, segs: list, tol: float, findings: list) -> dict:
    params = [s.DesignParameters for s in segs if s.DesignParameters]
    types = Counter(p.PredefinedType for p in params)
    end = None
    for i, p in enumerate(params):
        if end is not None:
            dist, height = end
            if abs(p.StartDistAlong - dist) > tol or (
                height is not None and abs(p.StartHeight - height) > tol
            ):
                ends_at = f"{dist:.3f}, {height:.3f}" if height is not None else f"{dist:.3f}, ?"
                findings.append(
                    {
                        "rule": "vertical-continuity",
                        "detail": f"{name}: vertical segment {i + 1} starts at "
                        f"({p.StartDistAlong:.3f}, {p.StartHeight:.3f}), previous ends at ({ends_at})",
                    }
                )
        rise = vertical_rise(p)
        end = (p.StartDistAlong + p.HorizontalLength, None if rise is None else p.StartHeight + rise)
    grades = [g for p in params for g in (p.StartGradient, p.EndGradient)]
    return {
        "segments": dict(types),
        "length": round(sum(p.HorizontalLength for p in params), 6),
        "grade_range": [min(grades), max(grades)] if grades else None,
    }


def inspect(path: Path, tol: float) -> dict:
    import ifcopenshell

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
        horizontals = nested(al, "IfcAlignmentHorizontal")
        verticals = nested(al, "IfcAlignmentVertical")
        cants = nested(al, "IfcAlignmentCant")
        if horizontals:
            info["horizontal"] = check_horizontal(
                name, nested(horizontals[0], "IfcAlignmentSegment"), tol, findings
            )
        else:
            findings.append({"rule": "no-horizontal", "detail": name})
        if verticals:
            info["vertical"] = check_vertical(
                name, nested(verticals[0], "IfcAlignmentSegment"), tol, findings
            )
        else:
            findings.append({"rule": "no-vertical", "detail": name})
        if cants:
            info["cant"] = {"segments": len(nested(cants[0], "IfcAlignmentSegment"))}
        if info["horizontal"] and info["vertical"]:
            if abs(info["horizontal"]["length"] - info["vertical"]["length"]) > max(tol, 1e-6) * 1000:
                findings.append(
                    {
                        "rule": "length-mismatch",
                        "detail": f"{name}: horizontal "
                        f"{info['horizontal']['length']}, vertical {info['vertical']['length']}",
                    }
                )
        alignments.append(info)
    return {
        "file": str(path),
        "schema": model.schema_identifier,
        "facilities": facilities,
        "alignments": alignments,
        "findings": findings,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("ifc", type=Path)
    parser.add_argument(
        "--tolerance",
        type=float,
        default=1e-4,
        help="angle (rad) and length tolerance for continuity checks (default 1e-4)",
    )
    parser.add_argument("--format", choices=["table", "json"], default="table")
    args = parser.parse_args(argv)
    if not args.ifc.is_file():
        print(f"error: {args.ifc} not found", file=sys.stderr)
        return 2
    try:
        r = inspect(args.ifc, args.tolerance)
    except Exception as exc:  # unreadable IFC
        print(f"error: cannot read {args.ifc}: {exc}", file=sys.stderr)
        return 2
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
        print(f"{len(r['findings'])} finding(s)")
    return 1 if r["findings"] else 0


if __name__ == "__main__":
    sys.exit(main())
