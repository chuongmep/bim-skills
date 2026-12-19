# /// script
# requires-python = ">=3.10"
# dependencies = ["ifcopenshell>=0.8.4,<0.9"]
# ///
"""Check that IFC models line up before a clash run (federation check).

Reads each model's header and spatial structure (no geometry, so it is fast on large
files) and compares the models with the first one (the reference):

  F01 schema          all models use the same IFC schema
  F02 map-conversion  IfcMapConversion (IFC2X3: ePSet_MapConversion on IfcProject or
                      IfcSite) is the same in every model that has one, and present
                      in all or none: eastings/northings/height in metres, rotation, CRS
                      name, and the effective scale Scale x map unit / project unit (so a
                      mm project with Scale 0.001 and a metre project with Scale 1.0 pass)
  F03 extents         the placement extents of the elements overlap, allowing --gap m
                      (default 50); two models that do not overlap use different origins
  F04 storeys         storeys with the same name have the same elevation within
                      --storey-tolerance m (default 0.01); a model that shares no storey
                      name with the first one is compared by elevation only
  F05 grid            intersections of straight grid axes with the same tags (A/1) are at
                      the same x, y within --grid-tolerance m (default 0.01)

The table also lists each model's originating application, exporter (preprocessor), model
view definition (MVD), length unit and storeys, which tells you which exporter setting to
fix. Extents come from element placement origins, not from the triangulated shapes. What
could not be compared (no common grid axes, no map conversion) is listed as "Not compared":
without a common grid, a horizontal shift smaller than --gap does not show.

Examples::

    uv run scripts/federation_check.py ARC.ifc STR.ifc MEP.ifc
    uv run scripts/federation_check.py ARC.ifc STR.ifc MEP.ifc --format issues -o federation.json

Exit codes: 0 the models line up, 1 at least one finding, 2 usage or input error.
"""

from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import json
import math
import re
import sys
from pathlib import Path
from typing import Any

SOURCE = "coordination/clash-detection"
CHECKS = {
    "F01": ("schema", "major"),
    "F02": ("map-conversion", "critical"),
    "F03": ("extents", "critical"),
    "F04": ("storeys", "major"),
    "F05": ("grid", "critical"),
}


def model_labels(paths: list[Path]) -> list[str]:
    """File names, with as many parent folders as needed to tell two models apart."""
    parts = [p.resolve().parts for p in paths]
    if len(set(parts)) != len(parts):
        twice = next(p for i, p in enumerate(paths) if parts[i] in parts[:i])
        raise ValueError(f"model given twice: {twice}")
    labels = []
    for i, own in enumerate(parts):
        n = 1
        while any(own[-n:] == other[-n:] for j, other in enumerate(parts) if j != i):
            n += 1
        labels.append("/".join(own[-n:]))
    return labels


def finding_key(*parts: Any) -> str:
    return hashlib.sha1("|".join(str(p) for p in parts).encode("utf-8")).hexdigest()[:12]


def header_info(model: Any) -> dict[str, str | None]:
    header = model.header
    try:
        system = header.file_name.originating_system or None
        preprocessor = header.file_name.preprocessor_version or None
    except Exception:  # broken or minimal headers
        system = preprocessor = None
    mvd = None
    try:
        for text in header.file_description.description or ():
            match = re.search(r"ViewDefinition\s*\[([^\]]*)\]", str(text))
            if match:
                mvd = match.group(1).strip()
    except Exception:
        mvd = None
    return {"originating_system": system, "preprocessor": preprocessor, "mvd": mvd}


def _length_unit_metres(unit) -> float | None:
    """Metres per map unit for IfcProjectedCRS.MapUnit (None when not a length unit)."""
    import ifcopenshell.util.unit as uu

    scale = 1.0
    while unit is not None and unit.is_a("IfcConversionBasedUnit"):
        scale *= unit.ConversionFactor.ValueComponent.wrappedValue
        unit = unit.ConversionFactor.UnitComponent
    if unit is None or not unit.is_a("IfcSIUnit") or unit.Name != "METRE":
        return None
    return scale * uu.get_prefix_multiplier(unit.Prefix)


def _unit_name_metres(text: Any) -> float | None:
    """Metres per unit for an ePSet_ProjectedCRS.MapUnit label such as MILLIMETRE."""
    import ifcopenshell.util.unit as uu

    if not text:
        return None
    label = str(text).upper().replace("METER", "METRE").replace("_", " ").strip()
    if label.endswith("METRE"):
        prefix = label[: -len("METRE")].strip()
        scale = uu.prefixes.get(prefix) if prefix else 1.0
    else:
        scale = uu.si_conversions.get(label.lower())
    if scale is None:
        raise ValueError(f"ePSet_ProjectedCRS.MapUnit {text!r} is not a length unit this script knows")
    return scale


def _ifc2x3_map_conversion(model: Any, project_scale: float) -> dict[str, Any] | None:
    """The IFC2X3 georeferencing convention: property sets on IfcProject or IfcSite."""
    import ifcopenshell.util.element as uel

    found: dict[str, dict[str, Any]] = {}
    for owner in [*model.by_type("IfcProject"), *model.by_type("IfcSite")]:
        for name, props in uel.get_psets(owner).items():
            if name.lower() in ("epset_mapconversion", "epset_projectedcrs"):
                found.setdefault(name.lower(), props)
    mc, crs = found.get("epset_mapconversion"), found.get("epset_projectedcrs", {})
    if not mc:
        return None

    def number(key: str, default: float | None = None) -> float:
        value = mc.get(key)
        if value in (None, "") and default is not None:
            return default
        try:
            return float(value)
        except (TypeError, ValueError) as exc:
            raise ValueError(f"ePSet_MapConversion.{key} is {value!r}, not a number") from exc

    abscissa, ordinate = number("XAxisAbscissa", 0.0), number("XAxisOrdinate", 0.0)
    if not abscissa and not ordinate:
        abscissa = 1.0
    map_unit = _unit_name_metres(crs.get("MapUnit")) or project_scale
    raw_scale = number("Scale", 1.0)
    if not raw_scale:
        raise ValueError("ePSet_MapConversion.Scale is 0")
    e, n, h = number("Eastings"), number("Northings"), number("OrthogonalHeight", 0.0)
    effective = round(raw_scale * map_unit / project_scale, 9)
    return {
        "eastings": e,
        "northings": n,
        "height": h,
        "eastings_m": e * map_unit,
        "northings_m": n * map_unit,
        "height_m": h * map_unit,
        "rotation_rad": round(math.atan2(ordinate, abscissa), 9),
        "scale": raw_scale,
        "map_unit_m": map_unit,
        "project_unit_m": project_scale,
        "effective_scale": effective,
        "effective_scale_xyz": [effective] * 3,
        "crs": crs.get("Name"),
    }


def map_conversion(model: Any, project_scale: float = 1.0) -> dict[str, Any] | None:
    if model.schema == "IFC2X3":
        return _ifc2x3_map_conversion(model, project_scale)
    for conv in model.by_type("IfcMapConversion"):
        abscissa = conv.XAxisAbscissa if conv.XAxisAbscissa is not None else 1.0
        ordinate = conv.XAxisOrdinate if conv.XAxisOrdinate is not None else 0.0
        crs = conv.TargetCRS
        raw_scale = float(conv.Scale) if conv.Scale is not None else 1.0
        factors = [1.0, 1.0, 1.0]
        if conv.is_a("IfcMapConversionScaled"):
            factors = [float(conv.FactorX), float(conv.FactorY), float(conv.FactorZ)]
        map_unit = _length_unit_metres(getattr(crs, "MapUnit", None))
        map_unit = project_scale if map_unit is None else map_unit
        effective = raw_scale * map_unit / project_scale
        return {
            "eastings": float(conv.Eastings),
            "northings": float(conv.Northings),
            "height": float(conv.OrthogonalHeight),
            # placements and offsets are compared in metres
            "eastings_m": float(conv.Eastings) * map_unit,
            "northings_m": float(conv.Northings) * map_unit,
            "height_m": float(conv.OrthogonalHeight) * map_unit,
            "rotation_rad": round(math.atan2(ordinate, abscissa), 9),
            "scale": raw_scale,
            "map_unit_m": map_unit,
            "project_unit_m": project_scale,
            # Scale x map unit / project unit = 1 when Scale converts the project unit
            "effective_scale": round(effective, 9),
            "effective_scale_xyz": [round(effective * f, 9) for f in factors],
            "crs": getattr(crs, "Name", None),
        }
    return None


def _axis_line(curve: Any) -> list[tuple[float, float]] | None:
    """Two points on a straight grid axis (file units), None for other curves."""
    if curve.is_a("IfcTrimmedCurve"):
        curve = curve.BasisCurve
    if curve.is_a("IfcPolyline"):
        pts = [tuple(p.Coordinates[:2]) for p in curve.Points]
    elif curve.is_a("IfcIndexedPolyCurve"):
        pts = [tuple(p[:2]) for p in curve.Points.CoordList]
    elif curve.is_a("IfcLine"):
        p, d = curve.Pnt.Coordinates, curve.Dir.Orientation.DirectionRatios
        pts = [(p[0], p[1]), (p[0] + d[0] * curve.Dir.Magnitude, p[1] + d[1] * curve.Dir.Magnitude)]
    else:
        return None
    return pts if len(pts) == 2 else None


def grid_points(model: Any, scale: float) -> dict[str, list[float]]:
    """x, y in metres of every grid intersection, by axis tags ("1/A").

    Axes are extended to infinite lines: one model may draw them shorter than another. Tags
    that mean different points within one model (a grid per building) are left out.
    """
    import ifcopenshell.util.placement as upl

    points: dict[str, list[float]] = {}
    ambiguous: set[str] = set()
    for grid in model.by_type("IfcGrid"):
        try:
            m = upl.get_local_placement(grid.ObjectPlacement)
        except Exception:
            continue
        groups = []
        for axes in (grid.UAxes, grid.VAxes, grid.WAxes):
            lines = []
            for axis in axes or ():
                line = _axis_line(axis.AxisCurve)
                if line and axis.AxisTag:
                    world = [
                        [float(m[i][0] * x + m[i][1] * y + m[i][3]) * scale for i in (0, 1)] for x, y in line
                    ]
                    lines.append((axis.AxisTag.strip(), world))
            groups.append(lines)
        for i, j in ((0, 1), (0, 2), (1, 2)):
            for tag_a, ((x1, y1), (x2, y2)) in groups[i]:
                for tag_b, ((x3, y3), (x4, y4)) in groups[j]:
                    ux, uy, vx, vy = x2 - x1, y2 - y1, x4 - x3, y4 - y3
                    den = ux * vy - uy * vx
                    if abs(den) <= 1e-6 * math.hypot(ux, uy) * math.hypot(vx, vy):
                        continue  # parallel axes
                    t = ((x3 - x1) * vy - (y3 - y1) * vx) / den
                    hit = [x1 + t * ux, y1 + t * uy]
                    tag = "/".join(sorted((tag_a, tag_b)))
                    if math.dist(points.setdefault(tag, hit), hit) > 1e-3:
                        ambiguous.add(tag)
    return {t: [round(v, 6) for v in p] for t, p in points.items() if t not in ambiguous}


def describe(path: Path, label: str | None = None) -> dict[str, Any]:
    import ifcopenshell
    import ifcopenshell.util.placement as upl
    import ifcopenshell.util.unit as uun

    model = ifcopenshell.open(str(path))
    scale = uun.calculate_unit_scale(model)
    unit = next(
        (
            u
            for a in model.by_type("IfcUnitAssignment")
            for u in a.Units
            if getattr(u, "UnitType", None) == "LENGTHUNIT"
        ),
        None,
    )
    unit_name = None
    if unit is not None:
        unit_name = (
            f"{unit.Prefix or ''}{unit.Name}".lower()
            if unit.is_a("IfcSIUnit")
            else str(getattr(unit, "Name", ""))
        )

    def origin(product: Any) -> list[float] | None:
        if not getattr(product, "ObjectPlacement", None):
            return None
        try:
            m = upl.get_local_placement(product.ObjectPlacement)
        except Exception:  # IfcGridPlacement and other placements util.placement cannot solve
            return None
        return [float(m[i][3]) * scale for i in range(3)]

    points = [p for p in (origin(e) for e in model.by_type("IfcElement")) if p]
    extent = (
        [[min(p[i] for p in points) for i in range(3)], [max(p[i] for p in points) for i in range(3)]]
        if points
        else None
    )
    storeys = []
    for s in model.by_type("IfcBuildingStorey"):
        o = origin(s)
        elevation = o[2] if o else (float(s.Elevation) * scale if s.Elevation is not None else None)
        storeys.append({"name": s.Name, "elevation": None if elevation is None else round(elevation, 4)})
    storeys.sort(key=lambda s: (s["elevation"] is None, s["elevation"] or 0.0))
    return {
        "model": label or path.name,
        "schema": model.schema,
        **header_info(model),
        "length_unit": unit_name,
        "map_conversion": map_conversion(model, scale),
        "elements": len(points),
        "extent": [[round(v, 3) for v in corner] for corner in extent] if extent else None,
        "storeys": storeys,
        "grid": grid_points(model, scale),
    }


def _overlap(a: list[list[float]], b: list[list[float]], gap: float) -> bool:
    return all(a[0][i] - gap <= b[1][i] and b[0][i] - gap <= a[1][i] for i in range(3))


def _same_conversion(a: dict[str, Any], b: dict[str, Any]) -> bool:
    offsets = all(math.isclose(a[k], b[k], abs_tol=1e-3) for k in ("eastings_m", "northings_m", "height_m"))
    effective = math.isclose(a["effective_scale"], b["effective_scale"], abs_tol=1e-6) and all(
        math.isclose(x, y, abs_tol=1e-6)
        for x, y in zip(a["effective_scale_xyz"], b["effective_scale_xyz"], strict=True)
    )
    crs = str(a.get("crs") or "").strip().casefold() == str(b.get("crs") or "").strip().casefold()
    return offsets and effective and crs and math.isclose(a["rotation_rad"], b["rotation_rad"], abs_tol=1e-6)


def _levels(info: dict[str, Any]) -> list[tuple[str, float]]:
    return [(s["name"] or "(no name)", s["elevation"]) for s in info["storeys"] if s["elevation"] is not None]


def _shared_names(a: dict[str, Any], b: dict[str, Any]) -> set[str]:
    names = [{n.strip().lower() for n, _ in _levels(i) if n != "(no name)"} for i in (a, b)]
    return names[0] & names[1]


def not_compared(infos: list[dict[str, Any]], gap: float) -> list[str]:
    """What the comparison could not look at, so that "OK" does not claim it."""
    ref, notes = infos[0], []
    if not any(i["map_conversion"] for i in infos):
        notes.append("map conversion: no model has one")
    for info in infos[1:]:
        if not ref["extent"] or not info["extent"]:
            notes.append(f"extents of {info['model']}: a model without placed elements")
        if not set(ref["grid"]) & set(info["grid"]):
            notes.append(
                f"grid of {info['model']}: no straight axes in common with {ref['model']}; a horizontal "
                f"shift under {gap:g} m would not show, compare one grid intersection by hand"
            )
        if _levels(ref) and _levels(info) and not _shared_names(ref, info):
            notes.append(f"storey names of {info['model']}: none in common, compared by elevation only")
    return notes


def compare(
    infos: list[dict[str, Any]], gap: float, storey_tolerance: float, grid_tolerance: float = 0.01
) -> list[dict[str, Any]]:
    ref = infos[0]
    findings: list[dict[str, Any]] = []

    def add(check: str, title: str, models: list[str], extra: Any = None) -> None:
        findings.append(
            {
                "check": check,
                "title": title,
                "models": models,
                "severity": CHECKS[check][1],
                "key": finding_key("federation", check, *sorted(models), extra or ""),
            }
        )

    for info in infos[1:]:
        if info["schema"] != ref["schema"]:
            add(
                "F01",
                f"{info['model']} is {info['schema']}, {ref['model']} is {ref['schema']}",
                [ref["model"], info["model"]],
            )
    with_map = [i for i in infos if i["map_conversion"]]
    if with_map and len(with_map) != len(infos):
        missing = [i["model"] for i in infos if not i["map_conversion"]]
        add("F02", f"IfcMapConversion missing in {', '.join(missing)} but present in others", missing)
    for info in with_map[1:]:
        if not _same_conversion(with_map[0]["map_conversion"], info["map_conversion"]):
            add(
                "F02",
                f"IfcMapConversion of {info['model']} differs from {with_map[0]['model']}",
                [with_map[0]["model"], info["model"]],
            )
    for info in infos[1:]:
        if ref["extent"] and info["extent"] and not _overlap(ref["extent"], info["extent"], gap):
            dist = math.dist(
                [(a + b) / 2 for a, b in zip(*ref["extent"], strict=True)],
                [(a + b) / 2 for a, b in zip(*info["extent"], strict=True)],
            )
            add(
                "F03",
                f"{info['model']} does not overlap {ref['model']} (centres {dist:.1f} m apart): "
                "different origins or coordinate base",
                [ref["model"], info["model"]],
            )
    for info in infos[1:]:
        levels, ref_levels = _levels(info), _levels(ref)
        if not levels or not ref_levels:
            empty = info["model"] if not levels else ref["model"]
            add("F04", f"Storeys not compared: {empty} has no storey with an elevation", [empty], "none")
        elif not _shared_names(ref, info):
            few, many = sorted((levels, ref_levels), key=len)
            off = [f"{n} {z:+.3f}" for n, z in few if min(abs(z - y) for _, y in many) > storey_tolerance]
            if off:
                add(
                    "F04",
                    f"{info['model']} and {ref['model']} share no storey name, and these elevations "
                    f"have no counterpart: {', '.join(off)} m",
                    [ref["model"], info["model"]],
                    "names",
                )
        shared = set(ref["grid"]) & set(info["grid"])
        if shared:
            tag = max(sorted(shared), key=lambda t: math.dist(ref["grid"][t], info["grid"][t]))
            (x0, y0), (x1, y1) = ref["grid"][tag], info["grid"][tag]
            if math.hypot(x1 - x0, y1 - y0) > grid_tolerance:
                add(
                    "F05",
                    f"Grid intersection {tag} of {info['model']} is off by dx {x1 - x0:+.3f}, "
                    f"dy {y1 - y0:+.3f} m from {ref['model']}",
                    [ref["model"], info["model"]],
                )
    by_name: dict[str, list[tuple[str, float]]] = {}
    for info in infos:
        for s in info["storeys"]:
            if s["name"] and s["elevation"] is not None:
                by_name.setdefault(s["name"].strip().lower(), []).append((info["model"], s["elevation"]))
    for name, levels in sorted(by_name.items()):
        values = [z for _, z in levels]
        if len({m for m, _ in levels}) > 1 and max(values) - min(values) > storey_tolerance:
            detail = ", ".join(f"{m} {z:+.3f}" for m, z in levels)
            add("F04", f"Storey '{name}' at different elevations: {detail} m", [m for m, _ in levels], name)
    return findings


def to_issues(
    infos: list[dict[str, Any]], findings: list[dict[str, Any]], notes: list[str] | None = None
) -> dict[str, Any]:
    return {
        "schema": "bim-skills/issues@1",
        "source": SOURCE,
        "generated": dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "models": [i["model"] for i in infos],
        "skipped_checks": [
            {"check": "federation", "title": title, "reason": reason}
            for title, _, reason in (n.partition(": ") for n in notes or [])
        ],
        "issues": [
            {
                "id": f"FED-{n:04d}",
                "title": f["title"],
                "description": f"{f['check']} {CHECKS[f['check']][0]}: fix the export before clash tests",
                "category": "model-health",
                "severity": f["severity"],
                "status": "open",
                "location": None,
                "elements": [],
                "labels": ["federation", f["check"]],
                "assigned_to": None,
                "data": {"check": f["check"], "models": f["models"], "key": f["key"]},
            }
            for n, f in enumerate(findings, start=1)
        ],
    }


def to_table(
    infos: list[dict[str, Any]], findings: list[dict[str, Any]], notes: list[str] | None = None
) -> str:
    lines = []
    for i in infos:
        conv = i["map_conversion"]
        lines += [
            f"{i['model']}: {i['schema']}, MVD {i['mvd'] or '-'}, unit {i['length_unit'] or '-'}",
            f"  written by {i['originating_system'] or '-'} / {i['preprocessor'] or '-'}",
            "  map conversion: "
            + (
                f"E {conv['eastings']:.3f} N {conv['northings']:.3f} H {conv['height']:.3f} "
                f"rot {conv['rotation_rad']:.6f} rad, scale {conv['scale']:g}, CRS {conv['crs'] or '-'}"
                if conv
                else "none"
            ),
            f"  extent (m): {i['extent'] or '-'} from {i['elements']} element placement(s)",
            "  storeys: "
            + (
                ", ".join(
                    f"{s['name']} {s['elevation']:+.3f}" for s in i["storeys"] if s["elevation"] is not None
                )
                or "-"
            ),
            f"  grid: {len(i['grid'])} intersection(s) of straight axes",
            "",
        ]
    if findings:
        lines.append(f"{len(findings)} finding(s):")
        lines += [f"  {f['check']} {f['severity']:<8} {f['title']}" for f in findings]
    else:
        compared = {
            "schema": True,
            "map conversion": any(i["map_conversion"] for i in infos),
            "extents": all(i["extent"] for i in infos),
            "storeys": True,
            "grid": all(set(infos[0]["grid"]) & set(i["grid"]) for i in infos[1:]),
        }
        lines.append(f"OK: {', '.join(name for name, ok in compared.items() if ok)} line up.")
    lines += [f"Not compared: {n}" for n in notes or []]
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument(
        "models", nargs="+", type=Path, help="IFC files to federate (the first is the reference)"
    )
    parser.add_argument(
        "--gap", type=float, default=50.0, help="F03: allowed gap between extents in m (default 50)"
    )
    parser.add_argument(
        "--storey-tolerance",
        type=float,
        default=0.01,
        help="F04: storey elevation tolerance in m (default 0.01)",
    )
    parser.add_argument(
        "--grid-tolerance",
        type=float,
        default=0.01,
        help="F05: distance allowed between the same grid intersection in m (default 0.01)",
    )
    parser.add_argument("--format", choices=("table", "json", "issues"), default="table")
    parser.add_argument("-o", "--output", type=Path, help="write the result to this file")
    args = parser.parse_args(argv)
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    if len(args.models) < 2:
        print("error: give at least two models to compare", file=sys.stderr)
        return 2
    for path in args.models:
        if not path.is_file():
            print(f"error: model not found: {path}", file=sys.stderr)
            return 2
    try:
        labels = model_labels(args.models)
    except ValueError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    infos = []
    for path, label in zip(args.models, labels, strict=True):
        try:
            infos.append(describe(path, label))
        except Exception as exc:
            print(f"error: cannot read {path}: {exc}", file=sys.stderr)
            return 2
    findings = compare(infos, args.gap, args.storey_tolerance, args.grid_tolerance)
    notes = not_compared(infos, args.gap)
    if args.format == "table":
        text = to_table(infos, findings, notes)
    elif args.format == "json":
        text = json.dumps(
            {"models": infos, "findings": findings, "not_compared": notes}, indent=2, ensure_ascii=False
        )
    else:
        text = json.dumps(to_issues(infos, findings, notes), indent=2, ensure_ascii=False)
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(text + "\n", encoding="utf-8")
        print(f"wrote {args.output}", file=sys.stderr)
    else:
        print(text)
    return 1 if findings else 0


if __name__ == "__main__":
    sys.exit(main())
