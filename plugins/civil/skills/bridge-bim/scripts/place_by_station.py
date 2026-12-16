# /// script
# requires-python = ">=3.10"
# ///
"""Convert station and offset to easting and northing on a LandXML alignment.

Reads one horizontal alignment (Line and Curve elements) from a LandXML file and a CSV
with columns ``id,station,offset`` (optional ``elevation`` and ``desc`` are passed
through). Offset is positive to the right of the alignment in the direction of
increasing station. Writes ``id,station,offset,easting,northing,bearing_deg,...`` to
stdout or ``--output``, ready to compare with the design table or to place piers,
bearings and girder ends.

Spirals are not supported: a station on a Spiral is reported as an error row. Stations
outside the alignment are errors too. Station equations are not applied: give internal
stations (staStart + distance along). Standard library only.

Examples::

    uv run scripts/place_by_station.py road.xml piers.csv
    uv run scripts/place_by_station.py road.xml piers.csv --alignment ML --output piers_xy.csv

Exit codes: 0 all rows placed, 1 some rows could not be placed, 2 usage or read error.
"""

from __future__ import annotations

import argparse
import csv
import math
import sys
from pathlib import Path
from xml.etree import ElementTree as ET


def local(tag: str) -> str:
    return tag.rsplit("}", 1)[-1]


def child(node: ET.Element, name: str) -> ET.Element | None:
    return next((c for c in node if local(c.tag) == name), None)


def point(node: ET.Element, name: str) -> tuple[float, float] | None:
    """(easting, northing) from a LandXML "northing easting" point."""
    el = child(node, name)
    if el is None or len((el.text or "").split()) < 2:
        return None
    n, e = (float(v) for v in el.text.split()[:2])
    return e, n


def elements(path: Path, name: str | None) -> tuple[str, float, list[dict]]:
    root = ET.parse(path).getroot()
    if local(root.tag) != "LandXML":
        raise ValueError("root element is not LandXML")
    found = [
        a for a in root.iter() if local(a.tag) == "Alignment" and (name is None or a.get("name") == name)
    ]
    if not found:
        raise ValueError(f"alignment {name or '(any)'} not found")
    al = found[0]
    station = float(al.get("staStart", 0) or 0)
    geom = child(al, "CoordGeom")
    out = []
    for el in list(geom) if geom is not None else []:
        kind = local(el.tag)
        if kind not in ("Line", "Curve", "Spiral"):
            continue
        start, end = point(el, "Start"), point(el, "End")
        if start is None or end is None:
            raise ValueError(f"{kind} at sta {station:.3f} has no Start or End")
        seg = {"type": kind, "station": station, "start": start, "end": end}
        if kind == "Line":
            length = math.dist(start, end)
            seg["dir"] = math.atan2(end[1] - start[1], end[0] - start[0])
        elif kind == "Curve":
            center = point(el, "Center")
            if center is None:
                raise ValueError(f"Curve at sta {station:.3f} has no Center")
            radius = math.dist(center, start)
            a1 = math.atan2(start[1] - center[1], start[0] - center[0])
            a2 = math.atan2(end[1] - center[1], end[0] - center[0])
            ccw = (el.get("rot") or "ccw").lower() == "ccw"
            sweep = (a2 - a1) % (2 * math.pi) if ccw else (a1 - a2) % (2 * math.pi)
            length = float(el.get("length") or radius * sweep)
            seg.update(center=center, radius=radius, a1=a1, ccw=ccw)
        else:
            length = float(el.get("length") or 0)
        seg["length"] = length
        out.append(seg)
        station += length
    if not out:
        raise ValueError("alignment has no Line or Curve elements")
    return al.get("name") or "(unnamed)", station, out


def locate(segs: list[dict], station: float, offset: float) -> tuple[float, float, float]:
    """Easting, northing and bearing (deg clockwise from north) at station and offset."""
    for seg in segs:
        s = station - seg["station"]
        if -1e-9 <= s <= seg["length"] + 1e-9:
            break
    else:
        raise ValueError("station outside the alignment")
    if seg["type"] == "Spiral":
        raise ValueError("station on a spiral (not supported)")
    if seg["type"] == "Line":
        d = seg["dir"]
        x, y = seg["start"][0] + s * math.cos(d), seg["start"][1] + s * math.sin(d)
    else:
        sign = 1 if seg["ccw"] else -1
        a = seg["a1"] + sign * s / seg["radius"]
        x = seg["center"][0] + seg["radius"] * math.cos(a)
        y = seg["center"][1] + seg["radius"] * math.sin(a)
        d = a + sign * math.pi / 2
    # Right of the direction of travel is the direction rotated -90 degrees.
    x += offset * math.cos(d - math.pi / 2)
    y += offset * math.sin(d - math.pi / 2)
    bearing = (90 - math.degrees(d)) % 360
    return x, y, bearing


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("landxml", type=Path)
    parser.add_argument("points", type=Path, help="CSV with id,station,offset[,elevation,desc]")
    parser.add_argument("--alignment", help="alignment name (default: the first one)")
    parser.add_argument("--output", type=Path, help="CSV file to write (default: stdout)")
    args = parser.parse_args(argv)
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    for p in (args.landxml, args.points):
        if not p.is_file():
            print(f"error: {p} not found", file=sys.stderr)
            return 2
    try:
        name, end_station, segs = elements(args.landxml, args.alignment)
        with args.points.open(newline="", encoding="utf-8-sig") as fh:
            rows = list(csv.DictReader(fh))
    except (ET.ParseError, ValueError, OSError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    if not rows or not {"id", "station", "offset"} <= set(rows[0]):
        print("error: the CSV needs columns id,station,offset", file=sys.stderr)
        return 2
    extra = [c for c in rows[0] if c not in ("id", "station", "offset")]
    out = []
    errors = 0
    for row in rows:
        rec = {"id": row["id"], "station": row["station"], "offset": row["offset"]}
        try:
            x, y, b = locate(segs, float(row["station"]), float(row["offset"] or 0))
            rec.update(easting=f"{x:.4f}", northing=f"{y:.4f}", bearing_deg=f"{b:.6f}", error="")
        except ValueError as exc:
            errors += 1
            rec.update(easting="", northing="", bearing_deg="", error=str(exc))
        rec.update({c: row.get(c, "") for c in extra})
        out.append(rec)
    fields = ["id", "station", "offset", "easting", "northing", "bearing_deg", *extra, "error"]
    fh = args.output.open("w", newline="", encoding="utf-8") if args.output else sys.stdout
    try:
        w = csv.DictWriter(fh, fieldnames=fields, lineterminator="\n")
        w.writeheader()
        w.writerows(out)
    finally:
        if args.output:
            fh.close()
    print(
        f"{name}: stations {segs[0]['station']:.3f} to {end_station:.3f}, "
        f"{len(out) - errors} placed, {errors} error(s)",
        file=sys.stderr,
    )
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())
