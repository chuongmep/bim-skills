# /// script
# requires-python = ">=3.10"
# ///
"""Check a gbXML export before energy simulation and report the window-to-wall ratio.

Reports the units declared on the root, then these findings:

* ``no-units``: the root has no ``lengthUnit`` / ``areaUnit`` (tools then guess);
* ``space-no-surface``: a Space that no Surface names in ``AdjacentSpaceId``;
* ``missing-adjacency``: an interior surface (InteriorWall, InteriorFloor, Ceiling, Air)
  with fewer than 2 adjacent spaces, or an exterior or ground surface with none;
* ``orphan-opening``: an opening on a Shade or Air surface.

The window-to-wall ratio (WWR) is the opening area over the gross exterior wall area,
per orientation (N, E, S, W from the surface azimuth) and in total, using the
RectangularGeometry width and height of each surface and opening. Areas are reported in
m2 when the file is in metres or feet.

Examples::

    uv run scripts/gbxml_check.py model.xml
    uv run scripts/gbxml_check.py model.xml --format json

Exit codes: 0 no findings, 1 findings, 2 unreadable file.
"""

from __future__ import annotations

import argparse
import json
import sys
import xml.etree.ElementTree as ET
from collections import defaultdict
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


def rect_area(elem: ET.Element) -> float | None:
    rect = child(elem, "RectangularGeometry")
    width, height = number(rect, "Width"), number(rect, "Height")
    return width * height if width and height else None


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
    used: set[str] = set()
    wall = defaultdict(float)
    glass = defaultdict(float)
    surfaces = [e for e in root.iter() if local(e.tag) == "Surface"]
    for s in surfaces:
        sid, stype = s.get("id", "?"), s.get("surfaceType", "")
        adjacent = [c.get("spaceIdRef") for c in s if local(c.tag) == "AdjacentSpaceId"]
        used.update(a for a in adjacent if a)
        if stype in INTERIOR and len(adjacent) < 2:
            findings["missing-adjacency"].append(f"{sid} ({stype}, {len(adjacent)} space)")
        elif stype in EXTERIOR and not adjacent:
            findings["missing-adjacency"].append(f"{sid} ({stype}, 0 spaces)")
        openings = [c for c in s if local(c.tag) == "Opening"]
        if openings and stype in NO_SPACE | {"Air"}:
            findings["orphan-opening"].append(sid)
        if stype == "ExteriorWall" and scale:
            side = orientation(number(child(s, "RectangularGeometry"), "Azimuth"))
            wall[side] += (rect_area(s) or 0.0) * scale**2
            for o in openings:
                glass[side] += (rect_area(o) or 0.0) * scale**2
    for space_id in sorted(set(spaces) - used):
        findings["space-no-surface"].append(space_id)

    wwr = {
        side: {
            "wall_m2": round(wall[side], 2),
            "opening_m2": round(glass[side], 2),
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
        "wwr_note": None if scale else f"WWR skipped: unknown lengthUnit {units['lengthUnit']!r}",
        "findings": [{"rule": r, "detail": v} for r, v in sorted(findings.items())],
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("gbxml", type=Path)
    parser.add_argument("--format", choices=["table", "json"], default="table")
    args = parser.parse_args(argv)
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    try:
        result = check(args.gbxml)
    except (OSError, ET.ParseError, ValueError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    if args.format == "json":
        print(json.dumps(result, indent=2))
    else:
        u = result["units"]
        print(f"{result['file']}: {result['spaces']} spaces, {result['surfaces']} surfaces")
        print(f"  units: length {u['lengthUnit']}, area {u['areaUnit']}, volume {u['volumeUnit']}")
        for side, row in result["wwr"].items():
            print(f"  WWR {side}: {row['wwr']} ({row['opening_m2']} / {row['wall_m2']} m2)")
        print(f"  WWR total: {result['wwr_total']}")
        if result["wwr_note"]:
            print(f"  {result['wwr_note']}")
        for f in result["findings"]:
            print(f"  [{f['rule']}] {len(f['detail'])}: {', '.join(f['detail'][:8])}")
    return 1 if result["findings"] else 0


if __name__ == "__main__":
    sys.exit(main())
