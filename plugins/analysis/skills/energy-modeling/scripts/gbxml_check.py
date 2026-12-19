# /// script
# requires-python = ">=3.10"
# ///
"""Check a gbXML export before energy simulation and report the window-to-wall ratio.

Reports the units declared on the root, then these findings:

* ``empty-model``: the file has no Space or no Surface, so there is nothing to check;
* ``no-units``: the root has no ``lengthUnit`` / ``areaUnit`` (tools then guess);
* ``space-no-surface``: a Space that no Surface names in ``AdjacentSpaceId``;
* ``dangling-space-ref``: an ``AdjacentSpaceId`` that names a Space the file does not have;
* ``missing-adjacency``: an interior surface (InteriorWall, InteriorFloor, Ceiling, Air)
  with fewer than 2 adjacent spaces, or an exterior or ground surface with none;
* ``orphan-opening``: an opening on a Shade or Air surface;
* ``shade-with-space``: a Shade surface that names a space (tools may treat it as envelope);
* ``zero-area``: a surface or opening whose geometry has no area;
* ``opening-exceeds-host``: the openings of a surface add up to more than its area (a WWR
  above 1 is impossible: the opening belongs to another surface or has the wrong size);
* ``dangling-construction-ref``: a ``constructionIdRef`` or ``windowTypeIdRef`` that names a
  Construction or WindowType the file does not have (the tool falls back to a default);
* ``duplicate-id``: an ``id`` used twice (gbXML ids are unique in the document).

Warning (does not change the exit code): ``no-location``, the Campus has no Location with
Latitude and Longitude, so the tool cannot place the sun or pick the weather file.

``--format issues`` writes bim-skills/issues@1 JSON (one issue per finding, stable
``data.key``) for the BCF chain.

The window-to-wall ratio (WWR) is the glazed opening area over the gross exterior wall
area, per orientation (N, E, S, W from the RectangularGeometry azimuth, else from the
outward normal of the PlanarGeometry polygon, +y taken as north) and in total. Glazed openings
are FixedWindow, OperableWindow, FixedSkylight, OperableSkylight and SlidingDoor (and
openings without an ``openingType``); NonSlidingDoor, Air and other opaque openings are
reported as ``door_m2`` and not counted. Areas come from RectangularGeometry width and
height, else from the PlanarGeometry polygon, and are reported in m2 when the file's
lengthUnit is known.

Examples::

    uv run scripts/gbxml_check.py model.xml
    uv run scripts/gbxml_check.py model.xml --format json

Exit codes: 0 no findings, 1 findings, 2 unreadable file.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import sys
import xml.etree.ElementTree as ET
from collections import Counter, defaultdict
from datetime import datetime, timezone
from pathlib import Path

INTERIOR = {"InteriorWall", "InteriorFloor", "Ceiling", "Air"}
EXTERIOR = {
    "ExteriorWall",
    "Roof",
    "RaisedFloor",
    "SlabOnGrade",
    "UndergroundWall",
    "UndergroundSlab",
    "UndergroundCeiling",
    "ExposedFloor",
}
NO_SPACE = {"Shade", "FreestandingColumn", "EmbeddedColumn"}
GLAZED = {"FixedWindow", "OperableWindow", "FixedSkylight", "OperableSkylight", "SlidingDoor"}
LENGTH_TO_M = {"Meters": 1.0, "Millimeters": 0.001, "Centimeters": 0.01, "Feet": 0.3048, "Inches": 0.0254}


def local(tag: str) -> str:
    return tag.rsplit("}", 1)[-1]


def child(elem: ET.Element, name: str) -> ET.Element | None:
    return next((c for c in elem if local(c.tag) == name), None)


def number(elem: ET.Element | None, name: str) -> float | None:
    node = child(elem, name) if elem is not None else None
    try:
        return float(node.text) if node is not None and node.text else None
    except ValueError:
        return None


def newell(elem: ET.Element) -> tuple[float, float, float] | None:
    """Newell normal (length = twice the area) of the first PlanarGeometry PolyLoop."""
    planar = child(elem, "PlanarGeometry")
    loop = child(planar, "PolyLoop") if planar is not None else None
    if loop is None:
        return None
    pts = []
    for cp in loop:
        coords = [float(c.text) for c in cp if local(c.tag) == "Coordinate" and c.text]
        if len(coords) == 3:
            pts.append(coords)
    if len(pts) < 3:
        return (0.0, 0.0, 0.0)
    nx = ny = nz = 0.0
    for i, (x1, y1, z1) in enumerate(pts):
        x2, y2, z2 = pts[(i + 1) % len(pts)]
        nx += (y1 - y2) * (z1 + z2)
        ny += (z1 - z2) * (x1 + x2)
        nz += (x1 - x2) * (y1 + y2)
    return nx, ny, nz


def polygon_area(elem: ET.Element) -> float | None:
    """Area of the first PlanarGeometry PolyLoop (Newell's method), or None without one."""
    n = newell(elem)
    return None if n is None else 0.5 * (n[0] ** 2 + n[1] ** 2 + n[2] ** 2) ** 0.5


def polygon_azimuth(elem: ET.Element) -> float | None:
    """Azimuth (degrees clockwise from +y) of the polygon's outward normal.

    gbXML orders PolyLoop points counter-clockwise seen from outside, so the Newell normal
    points out. None for a horizontal or degenerate surface.
    """
    n = newell(elem)
    if n is None:
        return None
    horizontal, norm = math.hypot(n[0], n[1]), math.hypot(*n)
    if norm == 0 or horizontal < 1e-6 * norm:
        return None
    return math.degrees(math.atan2(n[0], n[1])) % 360


def rect_area(elem: ET.Element) -> float | None:
    """Area from RectangularGeometry, else PlanarGeometry; None when neither is given."""
    rect = child(elem, "RectangularGeometry")
    width, height = number(rect, "Width"), number(rect, "Height")
    if width is not None and height is not None:
        return width * height
    return polygon_area(elem)


def orientation(azimuth: float | None) -> str:
    if azimuth is None:
        return "?"
    return ["N", "E", "S", "W"][int(((azimuth % 360) + 45) // 90) % 4]


def check(path: Path) -> dict:
    root = ET.parse(path).getroot()
    if local(root.tag) != "gbXML":
        raise ValueError(f"{path}: root element is {local(root.tag)}, not gbXML")
    units = {k: root.get(k) for k in ("lengthUnit", "areaUnit", "volumeUnit", "temperatureUnit")}
    findings: dict[str, list[str]] = defaultdict(list)
    if not units["lengthUnit"] or not units["areaUnit"]:
        findings["no-units"].append("lengthUnit / areaUnit missing on the gbXML root")
    scale = LENGTH_TO_M.get(units["lengthUnit"] or "Meters")

    spaces = {e.get("id"): e for e in root.iter() if local(e.tag) == "Space"}
    ids = Counter(e.get("id") for e in root.iter() if e.get("id"))
    findings["duplicate-id"].extend(sorted(i for i, n in ids.items() if n > 1))
    targets = {
        "constructionIdRef": {e.get("id") for e in root.iter() if local(e.tag) == "Construction"},
        "windowTypeIdRef": {e.get("id") for e in root.iter() if local(e.tag) == "WindowType"},
    }
    for e in root.iter():
        for attr, known in targets.items():
            ref = e.get(attr)
            if ref and ref not in known:
                findings["dangling-construction-ref"].append(f"{e.get('id', '?')} {attr}={ref}")
    warnings = []
    campus = next((e for e in root if local(e.tag) == "Campus"), None)
    location = child(campus, "Location") if campus is not None else None
    if location is None or number(location, "Latitude") is None or number(location, "Longitude") is None:
        warnings.append({"rule": "no-location", "detail": ["Campus/Location Latitude and Longitude"]})
    used: set[str] = set()
    wall = defaultdict(float)
    glass = defaultdict(float)
    doors = defaultdict(float)
    surfaces = [e for e in root.iter() if local(e.tag) == "Surface"]
    for tag, found in (("Space", spaces), ("Surface", surfaces)):
        if not found:
            findings["empty-model"].append(f"no {tag}")
    for s in surfaces:
        sid, stype = s.get("id", "?"), s.get("surfaceType", "")
        adjacent = [c.get("spaceIdRef") for c in s if local(c.tag) == "AdjacentSpaceId"]
        used.update(a for a in adjacent if a)
        for ref in adjacent:
            if ref and ref not in spaces:
                findings["dangling-space-ref"].append(f"{sid} -> {ref}")
        if stype in INTERIOR and len(adjacent) < 2:
            findings["missing-adjacency"].append(f"{sid} ({stype}, {len(adjacent)} space)")
        elif stype in EXTERIOR and not adjacent:
            findings["missing-adjacency"].append(f"{sid} ({stype}, 0 spaces)")
        elif stype == "Shade" and adjacent:
            findings["shade-with-space"].append(sid)
        openings = [c for c in s if local(c.tag) == "Opening"]
        if openings and stype in NO_SPACE | {"Air"}:
            findings["orphan-opening"].append(sid)
        area = rect_area(s)
        if area is not None and area <= 1e-9:
            findings["zero-area"].append(sid)
        opening_total = 0.0
        for o in openings:
            o_area = rect_area(o)
            if o_area is not None and o_area <= 1e-9:
                findings["zero-area"].append(f"{sid}/{o.get('id', '?')}")
            opening_total += o_area or 0.0
        if area and opening_total > area * (1 + 1e-6):
            findings["opening-exceeds-host"].append(
                f"{sid} (openings {opening_total * scale**2 if scale else opening_total:.1f}"
                f" > surface {area * scale**2 if scale else area:.1f})"
            )
        if stype == "ExteriorWall" and scale:
            azimuth = number(child(s, "RectangularGeometry"), "Azimuth")
            side = orientation(azimuth if azimuth is not None else polygon_azimuth(s))
            wall[side] += (area or 0.0) * scale**2
            for o in openings:
                kind = o.get("openingType")
                target = glass if kind is None or kind in GLAZED else doors
                target[side] += (rect_area(o) or 0.0) * scale**2
    for space_id in sorted(set(spaces) - used):
        findings["space-no-surface"].append(space_id)

    wwr = {
        side: {
            "wall_m2": round(wall[side], 2),
            "opening_m2": round(glass[side], 2),
            "door_m2": round(doors[side], 2),
            "wwr": round(glass[side] / wall[side], 3) if wall[side] else None,
        }
        for side in sorted(wall)
    }
    total_wall, total_glass = sum(wall.values()), sum(glass.values())
    return {
        "file": str(path),
        "units": units,
        "spaces": len(spaces),
        "surfaces": len(surfaces),
        "wwr": wwr,
        "wwr_total": round(total_glass / total_wall, 3) if total_wall else None,
        "door_m2_total": round(sum(doors.values()), 2),
        "wwr_note": None if scale else f"WWR skipped: unknown lengthUnit {units['lengthUnit']!r}",
        "findings": [{"rule": r, "detail": v} for r, v in sorted(findings.items()) if v],
        "warnings": warnings,
    }


GEOMETRY_RULES = {"zero-area", "opening-exceeds-host", "missing-adjacency", "space-no-surface"}


def as_issues(result: dict) -> dict:
    """bim-skills/issues@1: one issue per finding detail, keyed by rule and detail."""
    issues = []
    for f in result["findings"]:
        for detail in f["detail"]:
            key = hashlib.sha1(f"gbxml_check|{f['rule']}|{detail}".encode()).hexdigest()[:12]
            issues.append(
                {
                    "id": f"GBX-{len(issues) + 1:04d}",
                    "title": f"{f['rule']}: {detail}",
                    "description": f"gbXML check {f['rule']} on {detail}",
                    "category": "geometry" if f["rule"] in GEOMETRY_RULES else "data",
                    "severity": "critical" if f["rule"] in {"no-units", "empty-model"} else "major",
                    "status": "open",
                    "elements": [],
                    "labels": ["energy", "gbXML"],
                    "assigned_to": None,
                    "data": {"key": key, "rule": f["rule"], "detail": detail},
                }
            )
    return {
        "schema": "bim-skills/issues@1",
        "source": "analysis/energy-modeling",
        "generated": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "models": [Path(result["file"]).name],
        "issues": issues,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("gbxml", type=Path)
    parser.add_argument("--format", choices=["table", "json", "issues"], default="table")
    args = parser.parse_args(argv)
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    try:
        result = check(args.gbxml)
    except (OSError, ET.ParseError, ValueError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    for w in result["warnings"]:
        print(f"warning: {w['rule']}: {', '.join(w['detail'])}", file=sys.stderr)
    if args.format == "json":
        print(json.dumps(result, indent=2))
    elif args.format == "issues":
        print(json.dumps(as_issues(result), indent=2))
    else:
        u = result["units"]
        print(f"{result['file']}: {result['spaces']} spaces, {result['surfaces']} surfaces")
        print(f"  units: length {u['lengthUnit']}, area {u['areaUnit']}, volume {u['volumeUnit']}")
        for side, row in result["wwr"].items():
            door = f", doors {row['door_m2']} m2 not counted" if row["door_m2"] else ""
            print(f"  WWR {side}: {row['wwr']} ({row['opening_m2']} / {row['wall_m2']} m2{door})")
        print(f"  WWR total: {result['wwr_total']}")
        if result["wwr_note"]:
            print(f"  {result['wwr_note']}")
        for f in result["findings"]:
            print(f"  [{f['rule']}] {len(f['detail'])}: {', '.join(f['detail'][:8])}")
    return 1 if result["findings"] else 0


if __name__ == "__main__":
    sys.exit(main())
