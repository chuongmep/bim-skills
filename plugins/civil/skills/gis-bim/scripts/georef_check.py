# /// script
# requires-python = ">=3.10"
# dependencies = ["ifcopenshell>=0.8.4,<0.9"]
# ///
"""Read and compare the georeferencing of one or more IFC files.

Reports, per file: IfcMapConversion (eastings, northings, orthogonal height, rotation of the
x axis, scale) and the target IfcProjectedCRS (name, e.g. EPSG:3405, geodetic and vertical
datum, map unit); for IFC2X3 the ePSet_MapConversion and ePSet_ProjectedCRS property sets;
and the IfcSite reference latitude, longitude and elevation. Flags:

  no-georef      no map conversion (the model cannot be placed on a map)
  no-crs-code    a CRS without an EPSG-style name
  crs-mismatch   files with different CRS names
  offset-mismatch / rotation-mismatch
                 files whose map conversions differ by more than the tolerances

Examples::

    uv run scripts/georef_check.py arch.ifc str.ifc civil.ifc
    uv run scripts/georef_check.py site.ifc --offset-tolerance 0.005 --format json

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


def read(path: Path) -> dict:
    import ifcopenshell
    import ifcopenshell.util.element as ue

    model = ifcopenshell.open(str(path))
    info = {
        "file": str(path),
        "schema": model.schema_identifier,
        "map_conversion": None,
        "crs": None,
        "site": None,
    }
    if model.schema_identifier != "IFC2X3":
        conversions = model.by_type("IfcMapConversion")
        if conversions:
            mc = conversions[0]
            info["map_conversion"] = {
                "eastings": mc.Eastings,
                "northings": mc.Northings,
                "height": mc.OrthogonalHeight,
                "rotation_deg": round(
                    math.degrees(math.atan2(mc.XAxisOrdinate or 0.0, mc.XAxisAbscissa or 1.0)), 8
                ),
                "scale": mc.Scale if mc.Scale is not None else 1.0,
            }
            crs = mc.TargetCRS
            info["crs"] = {
                "name": crs.Name,
                "geodetic_datum": getattr(crs, "GeodeticDatum", None),
                "vertical_datum": getattr(crs, "VerticalDatum", None),
                "map_unit": crs.MapUnit.Name if getattr(crs, "MapUnit", None) else None,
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
                }
            if crs and info["crs"] is None:
                info["crs"] = {
                    "name": crs.get("Name"),
                    "geodetic_datum": crs.get("GeodeticDatum"),
                    "vertical_datum": crs.get("VerticalDatum"),
                    "map_unit": crs.get("MapUnit"),
                }
    sites = model.by_type("IfcSite")
    if sites:
        s = sites[0]
        info["site"] = {
            "latitude": dms(s.RefLatitude),
            "longitude": dms(s.RefLongitude),
            "elevation": s.RefElevation,
        }
    return info


def compare(infos: list[dict], offset_tol: float, angle_tol: float) -> list[dict]:
    findings = []
    for i in infos:
        if not i["map_conversion"]:
            findings.append({"rule": "no-georef", "detail": i["file"]})
        elif not i["crs"] or not re.search(r"EPSG:\d+", str(i["crs"].get("name") or "")):
            findings.append({"rule": "no-crs-code", "detail": f"{i['file']}: {i['crs']}"})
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
        deltas = [abs((a[k] or 0.0) - (b[k] or 0.0)) for k in ("eastings", "northings", "height")]
        if max(deltas) > offset_tol:
            findings.append(
                {"rule": "offset-mismatch", "detail": f"{i['file']}: differs by up to {max(deltas):.4f}"}
            )
        if abs(a["rotation_deg"] - b["rotation_deg"]) > angle_tol:
            findings.append(
                {
                    "rule": "rotation-mismatch",
                    "detail": f"{i['file']}: {b['rotation_deg']} vs {a['rotation_deg']} deg",
                }
            )
    return findings


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("ifc", type=Path, nargs="+")
    parser.add_argument("--offset-tolerance", type=float, default=0.001, help="in map units (default 0.001)")
    parser.add_argument("--angle-tolerance", type=float, default=0.0001, help="degrees (default 0.0001)")
    parser.add_argument("--format", choices=["table", "json"], default="table")
    args = parser.parse_args(argv)
    missing = [p for p in args.ifc if not p.is_file()]
    if missing:
        print(f"error: not found: {', '.join(map(str, missing))}", file=sys.stderr)
        return 2
    try:
        infos = [read(p) for p in args.ifc]
    except Exception as exc:  # unreadable IFC
        print(f"error: {exc}", file=sys.stderr)
        return 2
    findings = compare(infos, args.offset_tolerance, args.angle_tolerance)
    if args.format == "json":
        print(json.dumps({"files": infos, "findings": findings}, indent=2))
    else:
        for i in infos:
            print(f"{i['file']} ({i['schema']})")
            print(f"  map conversion: {i['map_conversion']}")
            print(f"  CRS:            {i['crs']}")
            print(f"  site:           {i['site']}")
        for f in findings:
            print(f"[{f['rule']}] {f['detail']}")
        print(f"{len(findings)} finding(s)")
    return 1 if findings else 0


if __name__ == "__main__":
    sys.exit(main())
