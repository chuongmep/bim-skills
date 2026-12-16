# /// script
# requires-python = ">=3.10"
# ///
"""Summarise a LandXML file (Civil 3D, 12d, OpenRoads exports): units, coordinate system,
surfaces, alignments with profiles, and pipe networks.

Flags:
  no-coordinate-system   no CoordinateSystem element (cannot be georeferenced)
  empty-surface          a surface without points or faces
  alignment-no-profile   an alignment without a vertical profile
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
    root = ET.parse(path).getroot()
    if local(root.tag) != "LandXML":
        raise ValueError("root element is not LandXML")
    version = root.tag.split("LandXML-")[-1].split("}")[0] if "}" in root.tag else root.get("version")
    units = {}
    for u in children(root, "Units"):
        for child in u:
            units = {
                "system": local(child.tag),
                **{k: v for k, v in child.attrib.items() if k.endswith("Unit")},
            }
    crs = children(root, "CoordinateSystem")
    crs_info = {k: v for k, v in crs[0].attrib.items()} if crs else None

    surfaces = []
    for s in children(root, "Surface"):
        points = children(s, "P")
        faces = children(s, "F")
        zs = []
        for p in points:
            parts = (p.text or "").split()
            if len(parts) >= 3:
                zs.append(float(parts[2]))
        surfaces.append(
            {
                "name": s.get("name"),
                "points": len(points),
                "faces": len(faces),
                "z_range": [min(zs), max(zs)] if zs else None,
            }
        )
    alignments = []
    for a in children(root, "Alignment"):
        geom = [local(c.tag) for g in children(a, "CoordGeom") for c in g]
        profiles = [p.get("name") for p in children(a, "ProfAlign")]
        alignments.append(
            {
                "name": a.get("name"),
                "length": float(a.get("length", 0) or 0),
                "sta_start": float(a.get("staStart", 0) or 0),
                "elements": {k: geom.count(k) for k in sorted(set(geom))},
                "profiles": profiles,
            }
        )
    networks = [
        {"name": n.get("name"), "pipes": len(children(n, "Pipe")), "structures": len(children(n, "Struct"))}
        for n in children(root, "PipeNetwork")
    ]

    findings = []
    if not crs:
        findings.append({"rule": "no-coordinate-system", "detail": "add the CRS (EPSG code) before export"})
    for s in surfaces:
        if not s["points"] or not s["faces"]:
            findings.append(
                {"rule": "empty-surface", "detail": f"{s['name']}: {s['points']} points, {s['faces']} faces"}
            )
    for a in alignments:
        if not a["profiles"]:
            findings.append({"rule": "alignment-no-profile", "detail": a["name"]})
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
    if not args.landxml.is_file():
        print(f"error: {args.landxml} not found", file=sys.stderr)
        return 2
    try:
        info = summarise(args.landxml)
    except (ET.ParseError, ValueError) as exc:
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
