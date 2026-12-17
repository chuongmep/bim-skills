# /// script
# requires-python = ">=3.10"
# dependencies = ["ifcopenshell>=0.8.4,<0.9"]
# ///
"""Check that IFC models line up before a clash run (federation check).

Reads each model's header and spatial structure (no geometry, so it is fast on large
files) and compares the models with the first one (the reference):

  F01 schema          all models use the same IFC schema
  F02 map-conversion  IfcMapConversion is the same in every model that has one, and present
                      in all or none: eastings/northings/height in metres, rotation, CRS
                      name, and the effective scale Scale x map unit / project unit (so a
                      mm project with Scale 0.001 and a metre project with Scale 1.0 pass)
  F03 extents         the placement extents of the elements overlap, allowing --gap m
                      (default 50); two models that do not overlap use different origins
  F04 storeys         storeys with the same name have the same elevation within
                      --storey-tolerance m (default 0.01)

The table also lists each model's originating application, exporter (preprocessor), model
view definition (MVD), length unit and storeys, which tells you which exporter setting to
fix. Extents come from element placement origins, not from the triangulated shapes.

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
}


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


def map_conversion(model: Any, project_scale: float = 1.0) -> dict[str, Any] | None:
    if model.schema == "IFC2X3":
        return None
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


def describe(path: Path) -> dict[str, Any]:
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
        "model": path.name,
        "schema": model.schema,
        **header_info(model),
        "length_unit": unit_name,
        "map_conversion": map_conversion(model, scale),
        "elements": len(points),
        "extent": [[round(v, 3) for v in corner] for corner in extent] if extent else None,
        "storeys": storeys,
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


def compare(infos: list[dict[str, Any]], gap: float, storey_tolerance: float) -> list[dict[str, Any]]:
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


def to_issues(infos: list[dict[str, Any]], findings: list[dict[str, Any]]) -> dict[str, Any]:
    return {
        "schema": "bim-skills/issues@1",
        "source": SOURCE,
        "generated": dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "models": [i["model"] for i in infos],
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


def to_table(infos: list[dict[str, Any]], findings: list[dict[str, Any]]) -> str:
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
            "",
        ]
    if findings:
        lines.append(f"{len(findings)} finding(s):")
        lines += [f"  {f['check']} {f['severity']:<8} {f['title']}" for f in findings]
    else:
        lines.append("OK: schema, map conversion, extents and storeys line up.")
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
    parser.add_argument("--format", choices=("table", "json", "issues"), default="table")
    parser.add_argument("-o", "--output", type=Path, help="write the result to this file")
    args = parser.parse_args(argv)
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    if len(args.models) < 2:
        print("error: give at least two models to compare", file=sys.stderr)
        return 2
    infos = []
    for path in args.models:
        if not path.is_file():
            print(f"error: model not found: {path}", file=sys.stderr)
            return 2
        try:
            infos.append(describe(path))
        except Exception as exc:
            print(f"error: cannot read {path}: {exc}", file=sys.stderr)
            return 2
    findings = compare(infos, args.gap, args.storey_tolerance)
    if args.format == "table":
        text = to_table(infos, findings)
    elif args.format == "json":
        text = json.dumps({"models": infos, "findings": findings}, indent=2, ensure_ascii=False)
    else:
        text = json.dumps(to_issues(infos, findings), indent=2, ensure_ascii=False)
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(text + "\n", encoding="utf-8")
        print(f"wrote {args.output}", file=sys.stderr)
    else:
        print(text)
    return 1 if findings else 0


if __name__ == "__main__":
    sys.exit(main())
