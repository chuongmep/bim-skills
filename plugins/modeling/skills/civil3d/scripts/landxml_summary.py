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
  length-missing         an alignment without a length attribute and no segment lengths
  length-incomplete      no alignment length and only some segments have one: length is null,
                         not a partial sum
  bad-length             a length that is not a finite number ("NaN", "12,5"); treated as missing
  ambiguous-foot         linearUnit="foot": international (0.3048 m) or US survey foot
                         (1200/3937 m)? LandXML has "USSurveyFoot" for the latter; SI
                         values below assume the international foot
  unknown-unit           a linearUnit this script does not know (SI values are null)

Lengths and elevations are reported in the file's unit (length, z_range) and in metres
(length_m, z_range_m).

Standard library only. Works with LandXML 1.0, 1.1 and 1.2.

Examples::

    uv run scripts/landxml_summary.py corridor.xml
    uv run scripts/landxml_summary.py site.xml --format json
    uv run scripts/landxml_summary.py site.xml --format issues > site-issues.json

Exit codes: 0 no findings, 1 findings, 2 usage or read error.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import sys
from datetime import datetime, timezone
from pathlib import Path
from xml.etree import ElementTree as ET

# LandXML 1.2 linearUnit values -> metres
METRES = {
    "millimeter": 0.001,
    "centimeter": 0.01,
    "meter": 1.0,
    "kilometer": 1000.0,
    "foot": 0.3048,
    "USSurveyFoot": 1200 / 3937,
    "inch": 0.0254,
    "mile": 1609.344,
}

# CoordGeom children that carry a length (a Feature does not)
SEGMENTS = {"Line", "IrregularLine", "Curve", "Spiral", "Chain"}


def local(tag: str) -> str:
    return tag.rsplit("}", 1)[-1]


def number(text: str) -> float:
    """A finite number; float() alone would accept "NaN" and "INF"."""
    value = float(text)
    if not math.isfinite(value):
        raise ValueError(f"{text!r} is not a finite number")
    return value


def read_length(node: ET.Element, bad: list[str]) -> float | None:
    """The length attribute; None when absent. Unreadable text is also added to `bad`."""
    text = (node.get("length") or "").strip()
    if not text:
        return None
    try:
        return number(text)
    except ValueError:
        bad.append(f"{local(node.tag)} length {text!r}")
        return None


def children(node: ET.Element, name: str) -> list[ET.Element]:
    return [c for c in node.iter() if local(c.tag) == name]


def summarise(path: Path) -> dict:
    """Stream the file (iterparse). Surface points and faces are dropped from their parent
    as soon as they are counted and only the lowest and highest Z are kept, so memory does
    not grow with the surface size."""
    version = None
    units: dict = {}
    crs_info: dict | None = None
    surfaces: list[dict] = []
    alignments: list[dict] = []
    networks: list[dict] = []
    length_gaps: dict[int, str] = {}  # alignment index -> what is missing
    bad_lengths: dict[int, str] = {}
    surface: dict | None = None
    z_lo = z_hi = None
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
                surface, z_lo, z_hi = {"name": elem.get("name"), "points": 0, "faces": 0}, None, None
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
                z = number(parts[2])
                z_lo = z if z_lo is None or z < z_lo else z_lo
                z_hi = z if z_hi is None or z > z_hi else z_hi
            if stack:
                del stack[-1][:]  # drop the counted point from Pnts
        elif surface is not None and tag == "F":
            surface["faces"] += 1
            if stack:
                del stack[-1][:]  # drop the counted face from Faces
        elif tag == "Surface" and surface is not None:
            surface["z_range"] = [z_lo, z_hi] if z_lo is not None else None
            surfaces.append(surface)
            surface = None
            elem.clear()
        elif tag == "Alignment":
            coords = [c for g in children(elem, "CoordGeom") for c in g]
            geom = [local(c.tag) for c in coords]
            bad: list[str] = []
            length = read_length(elem, bad)
            if length is None:
                # LandXML 1.2 permits an alignment without the optional length attribute;
                # sum the element lengths, but only when every element has one.
                segments = [c for c in coords if local(c.tag) in SEGMENTS]
                found = [v for v in (read_length(c, bad) for c in segments) if v is not None]
                if found and len(found) == len(segments):
                    length = sum(found)
                elif found:
                    length_gaps[len(alignments)] = (
                        f"{len(found)} of {len(segments)} segments have a length (sum {sum(found):.3f})"
                    )
            if bad:
                bad_lengths[len(alignments)] = ", ".join(bad)
            alignments.append(
                {
                    "name": elem.get("name"),
                    "length": length,
                    "sta_start": number(elem.get("staStart") or "0"),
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
    linear = units.get("linearUnit")
    factor = METRES.get(linear) if linear else 1.0
    if linear is None:
        print("warning: no Units/linearUnit; metres assumed", file=sys.stderr)
    elif linear == "foot":
        findings.append(
            {
                "rule": "ambiguous-foot",
                "detail": 'linearUnit="foot": confirm international or US survey foot '
                '(use "USSurveyFoot" for survey feet); metres assume 0.3048',
            }
        )
    elif factor is None:
        findings.append({"rule": "unknown-unit", "detail": f"linearUnit {linear!r}"})
    for s in surfaces:
        s["z_range_m"] = [z * factor for z in s["z_range"]] if factor and s["z_range"] else None
    for a in alignments:
        a["length_m"] = a["length"] * factor if a["length"] is not None and factor else None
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
    for i, a in enumerate(alignments):
        if not a["profiles"]:
            findings.append(
                {"rule": "alignment-no-profile", "detail": f"{a['name']}: no design profile (ProfAlign)"}
            )
        if i in bad_lengths:
            findings.append({"rule": "bad-length", "detail": f"{a['name']}: {bad_lengths[i]}"})
        if i in length_gaps:
            findings.append({"rule": "length-incomplete", "detail": f"{a['name']}: {length_gaps[i]}"})
        elif a["length"] is None:
            findings.append(
                {"rule": "length-missing", "detail": f"{a['name']}: no length attribute or segment lengths"}
            )
        elif a["length"] <= 0:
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


def key(*parts: object) -> str:
    """Stable identity of a finding across runs (conventions: issues data.key)."""
    return hashlib.sha1("|".join(str(p) for p in parts).encode("utf-8")).hexdigest()[:12]


def to_issues(info: dict) -> dict:
    name = Path(info["file"]).name
    major = {"no-coordinate-system", "ambiguous-foot", "unknown-unit", "empty-surface", "bad-length"}
    issues = [
        {
            "id": f"LX-{n:04d}",
            "title": f"{f['rule']}: {f['detail']}"[:120],
            "description": f["detail"],
            "category": "data",
            "severity": "major" if f["rule"] in major else "minor",
            "status": "open",
            "location": None,
            "elements": [],
            "labels": ["landxml"],
            "assigned_to": None,
            "data": {"rule": f["rule"], "key": key("landxml_summary", name, f["rule"], f["detail"])},
        }
        for n, f in enumerate(info["findings"], start=1)
    ]
    return {
        "schema": "bim-skills/issues@1",
        "source": "modeling/civil3d",
        "generated": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "models": [name],
        "issues": issues,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("landxml", type=Path)
    parser.add_argument("--format", choices=["table", "json", "issues"], default="table")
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
    elif args.format == "issues":
        print(json.dumps(to_issues(info), indent=2, ensure_ascii=False))
    else:
        print(
            f"{info['file']}: LandXML {info['version']}, units {info['units']}, "
            f"CRS {info['coordinate_system']}"
        )
        for s in info["surfaces"]:
            print(f"  surface   {s['name']}: {s['points']} points, {s['faces']} faces, z {s['z_range']}")
        for a in info["alignments"]:
            length = "-" if a["length"] is None else f"{a['length']:.3f}"
            print(
                f"  alignment {a['name']}: {length} from sta {a['sta_start']}, "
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
