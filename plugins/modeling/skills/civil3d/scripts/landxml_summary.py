# /// script
# requires-python = ">=3.10"
# ///
"""Summarise a LandXML file (Civil 3D, 12d, OpenRoads exports): units, coordinate system,
surfaces, alignments with profiles, and pipe networks.

Flags:
  no-coordinate-system   no CoordinateSystem element (cannot be georeferenced)
  coordinate-system-incomplete
                         a CoordinateSystem without epsgCode, ogcWktCode,
                         horizontalCoordinateSystemName or name
  empty-surface          a surface without points or faces
  alignment-no-profile   an alignment without a design profile (ProfAlign)
  zero-length            an alignment with length 0

Standard library only. Works with LandXML 1.0, 1.1 and 1.2.

Examples::

    uv run scripts/landxml_summary.py corridor.xml
    uv run scripts/landxml_summary.py site.xml --format json

Exit codes: 0 no findings, 1 findings, 2 usage or read error.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from xml.etree import ElementTree as ET


def local(tag: str) -> str:
    return tag.rsplit("}", 1)[-1]


def children(node: ET.Element, name: str) -> list[ET.Element]:
    return [c for c in node.iter() if local(c.tag) == name]


def summarise(path: Path) -> dict:
    """Stream the file (iterparse). Surface points and faces are dropped from their parent
    as soon as they are counted, so memory does not grow with the surface size."""
    version = None
    units: dict = {}
    crs_info: dict | None = None
    surfaces: list[dict] = []
    alignments: list[dict] = []
    networks: list[dict] = []
    surface: dict | None = None
    zs: list[float] = []
    network: dict | None = None
    first = True
    stack: list[ET.Element] = []
    for event, elem in ET.iterparse(path, events=("start", "end")):
        tag = local(elem.tag)
        if event == "start":
            stack.append(elem)
        else:
            stack.pop()
        if first:
            first = False
            if tag != "LandXML":
                raise ValueError("root element is not LandXML")
            version = elem.tag.split("LandXML-")[-1].split("}")[0] if "}" in elem.tag else elem.get("version")
            continue
        if event == "start":
            if tag == "Surface":
                surface, zs = {"name": elem.get("name"), "points": 0, "faces": 0}, []
            elif tag == "PipeNetwork":
                network = {"name": elem.get("name"), "pipes": 0, "structures": 0}
            continue
        if tag == "Units":
            for child in elem:
                units = {
                    "system": local(child.tag),
                    **{k: v for k, v in child.attrib.items() if k.endswith("Unit")},
                }
        elif tag == "CoordinateSystem" and crs_info is None:
            crs_info = dict(elem.attrib)
        elif surface is not None and tag == "P":
            surface["points"] += 1
            parts = (elem.text or "").split()
            if len(parts) >= 3:
                zs.append(float(parts[2]))
            if stack:
                del stack[-1][:]  # drop the counted point from Pnts
        elif surface is not None and tag == "F":
            surface["faces"] += 1
            if stack:
                del stack[-1][:]  # drop the counted face from Faces
        elif tag == "Surface" and surface is not None:
            surface["z_range"] = [min(zs), max(zs)] if zs else None
            surfaces.append(surface)
            surface = None
            elem.clear()
        elif tag == "Alignment":
            geom = [local(c.tag) for g in children(elem, "CoordGeom") for c in g]
            alignments.append(
                {
                    "name": elem.get("name"),
                    "length": float(elem.get("length", 0) or 0),
                    "sta_start": float(elem.get("staStart", 0) or 0),
                    "elements": {k: geom.count(k) for k in sorted(set(geom))},
                    "profiles": [p.get("name") for p in children(elem, "ProfAlign")],
                }
            )
            elem.clear()
        elif network is not None and tag == "Pipe":
            network["pipes"] += 1
        elif network is not None and tag == "Struct":
            network["structures"] += 1
        elif tag == "PipeNetwork" and network is not None:
            networks.append(network)
            network = None
            elem.clear()
    if first:
        raise ValueError("empty file")
    crs = crs_info is not None
    crs_keys = ("epsgCode", "ogcWktCode", "horizontalCoordinateSystemName", "name")

    findings = []
    if not crs:
        findings.append({"rule": "no-coordinate-system", "detail": "add the CRS (EPSG code) before export"})
    elif not any((crs_info or {}).get(k, "").strip() for k in crs_keys):
        findings.append(
            {
                "rule": "coordinate-system-incomplete",
                "detail": "CoordinateSystem has no EPSG code, WKT or name",
            }
        )
    for s in surfaces:
        if not s["points"] or not s["faces"]:
            findings.append(
                {"rule": "empty-surface", "detail": f"{s['name']}: {s['points']} points, {s['faces']} faces"}
            )
    for a in alignments:
        if not a["profiles"]:
            findings.append(
                {"rule": "alignment-no-profile", "detail": f"{a['name']}: no design profile (ProfAlign)"}
            )
        if a["length"] <= 0:
            findings.append({"rule": "zero-length", "detail": a["name"]})
    return {
        "file": str(path),
        "version": version,
        "units": units,
        "coordinate_system": crs_info,
        "surfaces": surfaces,
        "alignments": alignments,
        "pipe_networks": networks,
        "findings": findings,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("landxml", type=Path)
    parser.add_argument("--format", choices=["table", "json"], default="table")
    args = parser.parse_args(argv)
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    if not args.landxml.is_file():
        print(f"error: {args.landxml} not found", file=sys.stderr)
        return 2
    try:
        info = summarise(args.landxml)
    except (ET.ParseError, ValueError, OSError) as exc:
        print(f"error: cannot read {args.landxml}: {exc}", file=sys.stderr)
        return 2
    if args.format == "json":
        print(json.dumps(info, indent=2))
    else:
        print(
            f"{info['file']}: LandXML {info['version']}, units {info['units']}, "
            f"CRS {info['coordinate_system']}"
        )
        for s in info["surfaces"]:
            print(f"  surface   {s['name']}: {s['points']} points, {s['faces']} faces, z {s['z_range']}")
        for a in info["alignments"]:
            print(
                f"  alignment {a['name']}: {a['length']:.3f} from sta {a['sta_start']}, "
                f"{a['elements']}, profiles {a['profiles']}"
            )
        for n in info["pipe_networks"]:
            print(f"  network   {n['name']}: {n['pipes']} pipes, {n['structures']} structures")
        for f in info["findings"]:
            print(f"  [{f['rule']}] {f['detail']}")
        print(f"{len(info['findings'])} finding(s)")
    return 1 if info["findings"] else 0


if __name__ == "__main__":
    sys.exit(main())
