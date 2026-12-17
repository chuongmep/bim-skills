# /// script
# requires-python = ">=3.10"
# dependencies = ["ifcopenshell>=0.8.4,<0.9"]
# ///
"""Read and compare the georeferencing of one or more IFC files.

Reports, per file: IfcMapConversion (eastings, northings, orthogonal height, rotation of the
x axis, scale; IFC 4.3 IfcMapConversionScaled also FactorX/Y/Z) and the target
IfcProjectedCRS (name, e.g. EPSG:27700, geodetic and vertical datum, map projection and
zone, map unit); for IFC2X3 the ePSet_MapConversion and ePSet_ProjectedCRS property sets;
the IfcSite reference latitude, longitude, elevation and placement origin; and the TrueNorth
of the model context. Flags:

  no-georef      no map conversion (the model cannot be placed on a map)
  no-crs-code    a CRS without an EPSG-style name (EPSG:n, urn:ogc:def:crs:EPSG::n,
                 http://www.opengis.net/def/crs/EPSG/0/n), unless the name is given with
                 --allow-crs-name, is itself WKT, or an IFC 4.3 IfcWellKnownText defines it
                 (custom national grid zones often have no EPSG code)
  unit-scale     Scale does not convert the project length unit to the map unit. In IFC4
                 and 4.3, Scale is that conversion: a mm model on a metre CRS needs 0.001.
                 The effective scale, Scale x map unit / project unit, must be 1 within
                 --unit-scale-tolerance (default 0.01, which leaves room for a grid scale
                 factor written into Scale); otherwise the model lands far from its place
  north-mismatch the context TrueNorth and the map conversion rotation disagree by more
                 than --north-tolerance degrees (default 5; grid and true north differ by
                 the meridian convergence, so small differences are normal)
  crs-mismatch   files with different CRS names
  offset-mismatch / rotation-mismatch / scale-mismatch
                 files whose map conversions differ by more than the tolerances
                 (offsets converted to metres with each file's map unit; the project
                 length unit when no map unit is given; scales compared as effective
                 scales, Scale x FactorX/Y/Z x map unit / project unit)
  site-mismatch  IfcSite placement origins (in metres) differ between files, so models
                 with the same map conversion still land apart

Examples::

    uv run scripts/georef_check.py arch.ifc str.ifc civil.ifc
    uv run scripts/georef_check.py site.ifc --offset-tolerance 0.005 --format json
    uv run scripts/georef_check.py a.ifc b.ifc --allow-crs-name "Site grid TM 105-45"

Exit codes: 0 consistent, 1 findings, 2 usage or read error.
"""

from __future__ import annotations

import argparse
import json
import math
import re
import sys
from pathlib import Path


def dms(value) -> float | None:
    if not value:
        return None
    parts = list(value) + [0] * (4 - len(value))
    sign = -1 if any(p < 0 for p in parts) else 1
    d, m, s, micro = (abs(p) for p in parts[:4])
    return round(sign * (d + m / 60 + (s + micro / 1e6) / 3600), 8)


def named_unit_scale(unit) -> float | None:
    """Metres per unit of an IfcNamedUnit (SI with prefix, or conversion based)."""
    import ifcopenshell.util.unit as uu

    scale = 1.0
    while unit is not None and unit.is_a("IfcConversionBasedUnit"):
        factor = unit.ConversionFactor
        scale *= factor.ValueComponent.wrappedValue
        unit = factor.UnitComponent
    if unit is None or not unit.is_a("IfcSIUnit") or unit.Name != "METRE":
        return None
    return scale * uu.get_prefix_multiplier(unit.Prefix)


def unit_name_scale(text: str) -> float | None:
    """Metres per unit for an IFC2X3 ePSet_ProjectedCRS.MapUnit label such as MILLIMETRE."""
    import ifcopenshell.util.unit as uu

    label = text.upper().replace("METER", "METRE").replace("_", " ").strip()
    if label.endswith("METRE"):
        prefix = label[: -len("METRE")].strip()
        if not prefix:
            return 1.0
        return uu.prefixes.get(prefix)
    return uu.si_conversions.get(label.lower()) if label.lower() in ("inch", "foot", "mile") else None


def site_origin(site, scale: float) -> list[float] | None:
    """IfcSite placement origin in metres (in the model's engineering coordinates)."""
    import ifcopenshell.util.placement as up

    if site.ObjectPlacement is None:
        return None
    m = up.get_local_placement(site.ObjectPlacement)
    return [round(float(m[i][3]) * scale, 6) for i in range(3)]


def has_crs_code(crs: dict | None, allowed: set[str]) -> bool:
    if not crs:
        return False
    name = str(crs.get("name") or "")
    return bool(
        re.search(r"EPSG(?::[\d.]*)?:\d+|EPSG/[\d.]+/\d+", name, re.IGNORECASE)
        or name in allowed
        or crs.get("wkt")
        or re.match(r"\s*(PROJCS|PROJCRS|COMPD_CS|COMPOUNDCRS)\[", name, re.IGNORECASE)
    )


def true_north_deg(model, mc) -> float | None:
    """Angle (degrees, counter-clockwise) of the map rotation implied by the context TrueNorth.

    TrueNorth is the direction of north in the model's x/y; a model whose x axis is turned by
    r counter-clockwise from the map easting has north at (sin r, cos r), so r = atan2(x, y).
    """
    context = getattr(mc, "SourceCRS", None) if mc is not None else None
    if context is None or not context.is_a("IfcGeometricRepresentationContext"):
        contexts = [
            c
            for c in model.by_type("IfcGeometricRepresentationContext")
            if not c.is_a("IfcGeometricRepresentationSubContext")
        ]
        context = contexts[0] if contexts else None
    north = getattr(context, "TrueNorth", None) if context is not None else None
    if north is None or not north.DirectionRatios:
        return None
    x, y = (list(north.DirectionRatios) + [0.0])[:2]
    return round(math.degrees(math.atan2(x, y)), 8)


def read(path: Path) -> dict:
    import ifcopenshell
    import ifcopenshell.util.element as ue
    import ifcopenshell.util.unit as uu

    model = ifcopenshell.open(str(path))
    project_scale = uu.calculate_unit_scale(model)
    info = {
        "file": str(path),
        "schema": model.schema_identifier,
        "map_conversion": None,
        "crs": None,
        "site": None,
        "project_unit_in_metres": project_scale,
        "true_north_deg": None,
    }
    if model.schema_identifier != "IFC2X3":
        wkts = model.by_type("IfcWellKnownText") if model.schema_identifier.startswith("IFC4X3") else []
        conversions = model.by_type("IfcMapConversion")
        info["true_north_deg"] = true_north_deg(model, conversions[0] if conversions else None)
        if conversions:
            mc = conversions[0]
            scale = mc.Scale if mc.Scale is not None else 1.0
            factors = [1.0, 1.0, 1.0]
            if mc.is_a("IfcMapConversionScaled"):
                factors = [mc.FactorX, mc.FactorY, mc.FactorZ]
            info["map_conversion"] = {
                "eastings": mc.Eastings,
                "northings": mc.Northings,
                "height": mc.OrthogonalHeight,
                "rotation_deg": round(
                    math.degrees(math.atan2(mc.XAxisOrdinate or 0.0, mc.XAxisAbscissa or 1.0)), 8
                ),
                "scale": scale,
                "scale_xyz": [scale * f for f in factors],
            }
            crs = mc.TargetCRS
            unit = getattr(crs, "MapUnit", None)
            info["crs"] = {
                "name": crs.Name,
                "geodetic_datum": getattr(crs, "GeodeticDatum", None),
                "vertical_datum": getattr(crs, "VerticalDatum", None),
                "map_projection": getattr(crs, "MapProjection", None),
                "map_zone": getattr(crs, "MapZone", None),
                "wkt": any(w.CoordinateReferenceSystem == crs for w in wkts),
                "map_unit": (uu.get_full_unit_name(unit) if unit.is_a("IfcSIUnit") else unit.Name)
                if unit
                else None,
                "map_unit_in_metres": named_unit_scale(unit) if unit else project_scale,
            }
    else:
        for owner in model.by_type("IfcProject") + model.by_type("IfcSite"):
            psets = ue.get_psets(owner)
            mc, crs = psets.get("ePSet_MapConversion"), psets.get("ePSet_ProjectedCRS")
            if mc and info["map_conversion"] is None:
                info["map_conversion"] = {
                    "eastings": mc.get("Eastings"),
                    "northings": mc.get("Northings"),
                    "height": mc.get("OrthogonalHeight"),
                    "rotation_deg": round(
                        math.degrees(math.atan2(mc.get("XAxisOrdinate", 0.0), mc.get("XAxisAbscissa", 1.0))),
                        8,
                    ),
                    "scale": mc.get("Scale", 1.0),
                    "scale_xyz": [mc.get("Scale", 1.0)] * 3,
                }
            if crs and info["crs"] is None:
                info["crs"] = {
                    "name": crs.get("Name"),
                    "geodetic_datum": crs.get("GeodeticDatum"),
                    "vertical_datum": crs.get("VerticalDatum"),
                    "map_projection": crs.get("MapProjection"),
                    "map_zone": crs.get("MapZone"),
                    "wkt": False,
                    "map_unit": crs.get("MapUnit"),
                    "map_unit_in_metres": unit_name_scale(str(crs["MapUnit"]))
                    if crs.get("MapUnit")
                    else project_scale,
                }
    sites = model.by_type("IfcSite")
    if sites:
        s = sites[0]
        info["site"] = {
            "latitude": dms(s.RefLatitude),
            "longitude": dms(s.RefLongitude),
            "elevation": s.RefElevation,
            "origin_m": site_origin(s, project_scale),
        }
    mc, unit = info["map_conversion"], map_unit_scale(info)
    if mc is not None and unit:
        # Scale x map unit / project unit: 1.0 when Scale converts project units to map units.
        ratio = unit / project_scale
        mc["effective_scale"] = round(float(mc["scale"] or 1.0) * ratio, 9)
        mc["effective_scale_xyz"] = [round(float(s) * ratio, 9) for s in mc["scale_xyz"]]
        mc["expected_scale"] = round(project_scale / unit, 9)
    return info


def map_unit_scale(info: dict) -> float | None:
    return (info["crs"] or {}).get("map_unit_in_metres", info.get("project_unit_in_metres"))


def compare(
    infos: list[dict],
    offset_tol: float,
    angle_tol: float,
    scale_tol: float = 1e-6,
    allowed=(),
    unit_scale_tol: float = 0.01,
    north_tol: float = 5.0,
) -> list[dict]:
    findings = []
    for i in infos:
        mc = i["map_conversion"]
        if not mc:
            findings.append({"rule": "no-georef", "detail": i["file"]})
            continue
        if not has_crs_code(i["crs"], set(allowed)):
            findings.append({"rule": "no-crs-code", "detail": f"{i['file']}: {i['crs']}"})
        effective = mc.get("effective_scale")
        if effective is not None and abs(effective - 1.0) > unit_scale_tol:
            findings.append(
                {
                    "rule": "unit-scale",
                    "detail": f"{i['file']}: Scale {mc['scale']} with project unit "
                    f"{i['project_unit_in_metres']} m and map unit {map_unit_scale(i)} m puts the model "
                    f"at {effective:g} x its size; expected Scale {mc['expected_scale']:g}",
                }
            )
        north = i.get("true_north_deg")
        if north is not None and abs((north - mc["rotation_deg"] + 180) % 360 - 180) > north_tol:
            findings.append(
                {
                    "rule": "north-mismatch",
                    "detail": f"{i['file']}: TrueNorth implies {north} deg, map conversion rotation "
                    f"{mc['rotation_deg']} deg",
                }
            )
    ref = next((i for i in infos if i["map_conversion"]), None)
    if ref is None:
        return findings
    for i in infos:
        if i is ref or not i["map_conversion"]:
            continue
        a, b = ref["map_conversion"], i["map_conversion"]
        if (ref["crs"] or {}).get("name") != (i["crs"] or {}).get("name"):
            findings.append(
                {
                    "rule": "crs-mismatch",
                    "detail": f"{i['file']}: {(i['crs'] or {}).get('name')} vs "
                    f"{(ref['crs'] or {}).get('name')}",
                }
            )
        sa, sb = map_unit_scale(ref), map_unit_scale(i)
        if sa is None or sb is None:  # unknown unit: compare as written
            sa = sb = 1.0
            unit = " (map units; unit not known)"
        else:
            unit = " m"
        deltas = [abs((a[k] or 0.0) * sa - (b[k] or 0.0) * sb) for k in ("eastings", "northings", "height")]
        if max(deltas) > offset_tol:
            findings.append(
                {
                    "rule": "offset-mismatch",
                    "detail": f"{i['file']}: differs by up to {max(deltas):.4f}{unit}",
                }
            )
        if abs((a["rotation_deg"] - b["rotation_deg"] + 180) % 360 - 180) > angle_tol:
            findings.append(
                {
                    "rule": "rotation-mismatch",
                    "detail": f"{i['file']}: {b['rotation_deg']} vs {a['rotation_deg']} deg",
                }
            )
        sa_xyz = a.get("effective_scale_xyz") or a.get("scale_xyz") or [1.0] * 3
        sb_xyz = b.get("effective_scale_xyz") or b.get("scale_xyz") or [1.0] * 3
        if max(abs(x - y) for x, y in zip(sa_xyz, sb_xyz, strict=True)) > scale_tol:
            findings.append({"rule": "scale-mismatch", "detail": f"{i['file']}: {sb_xyz} vs {sa_xyz}"})
    sites = [i for i in infos if (i["site"] or {}).get("origin_m") is not None]
    for i in sites[1:]:
        a, b = sites[0]["site"]["origin_m"], i["site"]["origin_m"]
        delta = max(abs(x - y) for x, y in zip(a, b, strict=True))
        if delta > offset_tol:
            findings.append(
                {
                    "rule": "site-mismatch",
                    "detail": f"{i['file']}: IfcSite origin {b} m vs {a} m ({sites[0]['file']})",
                }
            )
    return findings


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("ifc", type=Path, nargs="+")
    parser.add_argument("--offset-tolerance", type=float, default=0.001, help="in metres (default 0.001)")
    parser.add_argument("--angle-tolerance", type=float, default=0.0001, help="degrees (default 0.0001)")
    parser.add_argument("--scale-tolerance", type=float, default=1e-6, help="map scale (default 1e-6)")
    parser.add_argument(
        "--unit-scale-tolerance",
        type=float,
        default=0.01,
        help="allowed deviation of Scale x map unit / project unit from 1 (default 0.01)",
    )
    parser.add_argument(
        "--north-tolerance", type=float, default=5.0, help="TrueNorth vs rotation, degrees (default 5)"
    )
    parser.add_argument(
        "--allow-crs-name",
        action="append",
        default=[],
        metavar="NAME",
        help="CRS name accepted without an EPSG code (repeatable), e.g. a local national grid zone",
    )
    parser.add_argument("--format", choices=["table", "json"], default="table")
    args = parser.parse_args(argv)
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    missing = [p for p in args.ifc if not p.is_file()]
    if missing:
        print(f"error: not found: {', '.join(map(str, missing))}", file=sys.stderr)
        return 2
    try:
        infos = [read(p) for p in args.ifc]
    except Exception as exc:  # unreadable IFC
        print(f"error: {exc}", file=sys.stderr)
        return 2
    findings = compare(
        infos,
        args.offset_tolerance,
        args.angle_tolerance,
        args.scale_tolerance,
        args.allow_crs_name,
        args.unit_scale_tolerance,
        args.north_tolerance,
    )
    if args.format == "json":
        print(json.dumps({"files": infos, "findings": findings}, indent=2))
    else:
        for i in infos:
            print(f"{i['file']} ({i['schema']})")
            print(f"  map conversion: {i['map_conversion']}")
            print(f"  CRS:            {i['crs']}")
            print(f"  site:           {i['site']}")
            if i["true_north_deg"] is not None:
                print(f"  true north:     {i['true_north_deg']} deg (rotation implied by TrueNorth)")
        for f in findings:
            print(f"[{f['rule']}] {f['detail']}")
        print(f"{len(findings)} finding(s)")
    return 1 if findings else 0


if __name__ == "__main__":
    sys.exit(main())
