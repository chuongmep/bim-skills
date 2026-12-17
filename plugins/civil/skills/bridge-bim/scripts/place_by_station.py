# /// script
# requires-python = ">=3.10"
# ///
"""Convert station and offset to easting and northing on a LandXML alignment.

Reads one horizontal alignment (Line, Curve and clothoid Spiral elements) from a LandXML
file and a CSV with columns ``id,station,offset`` (optional ``elevation`` and ``desc`` are
passed through). Offset is positive to the right of the alignment in the direction of
increasing station. Writes ``id,station,offset,easting,northing,bearing_deg,...`` to
stdout or ``--output``, ready to compare with the design table or to place piers,
bearings and girder ends. When the alignment has a vertical profile (ProfAlign with PVI,
ParaCurve, UnsymParaCurve; CircCurve is treated as a parabola of the same length), a
``design_z`` column gives the profile elevation at the station, for comparing top-of-deck
and bearing levels.

Spirals: the curvature changes linearly from 1/radiusStart to 1/radiusEnd (``INF`` for a
tangent end) along ``length``; the start direction comes from Start->PI, else from the
previous element. Each spiral's computed end is compared with its End point; a spiral
that does not close (wrong rot, radii or a non-clothoid spiType) makes its stations error
rows. Stations outside the alignment are errors too. Station equations are not applied:
give internal stations (staStart + distance along). The coordinates are in the LandXML
units and grid; georeferencing rules are owned by the ``gis-bim`` skill. Standard library
only.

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


def spiral_xy(seg: dict, s: float) -> tuple[float, float, float]:
    """Point and direction (rad) at distance s along a clothoid segment (Simpson's rule)."""
    k0, k1, length, sign = seg["k0"], seg["k1"], seg["length"], seg["sign"]

    def theta(u: float) -> float:
        return seg["dir0"] + sign * (k0 * u + (k1 - k0) * u * u / (2 * length))

    n = max(16, 2 * math.ceil(s / 1.0))  # even number of steps, at most 0.5 m each
    h = s / n
    sx = sy = 0.0
    for i in range(n + 1):
        w = 1 if i in (0, n) else (4 if i % 2 else 2)
        t = theta(i * h)
        sx += w * math.cos(t)
        sy += w * math.sin(t)
    x = seg["start"][0] + sx * h / 3
    y = seg["start"][1] + sy * h / 3
    return x, y, theta(s)


def curvature(value: str | None) -> float:
    """1 / radius; a missing or INF radius is a tangent (0)."""
    if not value or value.strip().upper() in ("INF", "INFINITY"):
        return 0.0
    radius = float(value)
    return 0.0 if math.isinf(radius) else 1.0 / radius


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
    prev_dir = None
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
            prev_dir = seg["dir"]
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
            sign = 1 if ccw else -1
            prev_dir = a1 + sign * length / radius + sign * math.pi / 2
        else:
            length = float(el.get("length") or 0)
            pi = point(el, "PI")
            dir0 = math.atan2(pi[1] - start[1], pi[0] - start[0]) if pi is not None else prev_dir
            spi_type = (el.get("spiType") or "clothoid").lower()
            seg.update(
                dir0=dir0,
                k0=curvature(el.get("radiusStart")),
                k1=curvature(el.get("radiusEnd")),
                sign=1 if (el.get("rot") or "ccw").lower() == "ccw" else -1,
                length=length,
            )
            if spi_type != "clothoid":
                seg["error"] = f"spiral type {spi_type} is not supported (clothoid only)"
            elif length <= 0 or dir0 is None:
                seg["error"] = "spiral without length, or without PI after a non-tangent start"
            else:
                x, y, d_end = spiral_xy(seg, length)
                miss = math.dist((x, y), end)
                if miss > max(0.01, 1e-4 * length):
                    seg["error"] = (
                        f"spiral at sta {station:.3f} does not close: computed end is {miss:.3f} from its "
                        "End (check rot, radiusStart, radiusEnd and PI)"
                    )
                prev_dir = d_end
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
        if seg.get("error"):
            raise ValueError(seg["error"])
        x, y, d = spiral_xy(seg, s)
    elif seg["type"] == "Line":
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


def profile(path: Path, name: str | None, profile_name: str | None) -> list[dict]:
    """PVIs of the alignment's first (or named) ProfAlign: station, elevation, lengthIn, lengthOut."""
    root = ET.parse(path).getroot()
    al = next(
        a for a in root.iter() if local(a.tag) == "Alignment" and (name is None or a.get("name") == name)
    )
    profs = [p for p in al.iter() if local(p.tag) == "ProfAlign"]
    if profile_name is not None:
        profs = [p for p in profs if p.get("name") == profile_name]
        if not profs:
            raise ValueError(f"profile {profile_name} not found")
    pvis = []
    for el in profs[0] if profs else []:
        kind = local(el.tag)
        if kind not in ("PVI", "ParaCurve", "UnsymParaCurve", "CircCurve") or not (el.text or "").split():
            continue
        sta, z = (float(v) for v in el.text.split()[:2])
        if kind == "UnsymParaCurve":
            l_in, l_out = float(el.get("lengthIn") or 0), float(el.get("lengthOut") or 0)
        else:
            l_in = l_out = float(el.get("length") or 0) / 2 if kind != "PVI" else 0.0
        pvis.append({"station": sta, "z": z, "l_in": l_in, "l_out": l_out})
    return pvis


def design_z(pvis: list[dict], station: float) -> float | None:
    """Profile elevation at a station: tangent grades joined by (unsymmetrical) parabolas."""
    if len(pvis) < 2 or not pvis[0]["station"] - 1e-9 <= station <= pvis[-1]["station"] + 1e-9:
        return None
    grades = [(b["z"] - a["z"]) / (b["station"] - a["station"]) for a, b in zip(pvis, pvis[1:], strict=False)]
    for i in range(1, len(pvis) - 1):
        v, g1, g2 = pvis[i], grades[i - 1], grades[i]
        l1, l2 = v["l_in"], v["l_out"]
        if l1 <= 0 or l2 <= 0 or not v["station"] - l1 <= station <= v["station"] + l2:
            continue
        e = (g2 - g1) * l1 * l2 / (2 * (l1 + l2))  # offset of the curve at the PVI
        if station <= v["station"]:
            x = station - (v["station"] - l1)
            return v["z"] - g1 * l1 + g1 * x + e * (x / l1) ** 2
        x = v["station"] + l2 - station
        return v["z"] + g2 * l2 - g2 * x + e * (x / l2) ** 2
    for i, g in enumerate(grades):
        if pvis[i]["station"] <= station <= pvis[i + 1]["station"]:
            return pvis[i]["z"] + g * (station - pvis[i]["station"])
    return None


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("landxml", type=Path)
    parser.add_argument("points", type=Path, help="CSV with id,station,offset[,elevation,desc]")
    parser.add_argument("--alignment", help="alignment name (default: the first one)")
    parser.add_argument("--profile", help="ProfAlign name for design_z (default: the first one)")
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
        pvis = profile(args.landxml, args.alignment, args.profile)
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
    errors = no_z = 0
    for row in rows:
        rec = {"id": row["id"], "station": row["station"], "offset": row["offset"], "design_z": ""}
        try:
            x, y, b = locate(segs, float(row["station"]), float(row["offset"] or 0))
            rec.update(easting=f"{x:.4f}", northing=f"{y:.4f}", bearing_deg=f"{b:.6f}", error="")
            z = design_z(pvis, float(row["station"]))
            if z is not None:
                rec["design_z"] = f"{z:.4f}"
            elif pvis:
                no_z += 1
        except ValueError as exc:
            errors += 1
            rec.update(easting="", northing="", bearing_deg="", error=str(exc))
        rec.update({c: row.get(c, "") for c in extra})
        out.append(rec)
    fields = ["id", "station", "offset", "easting", "northing", "bearing_deg"]
    fields += (["design_z"] if pvis else []) + [*extra, "error"]
    if no_z:
        print(f"warning: {no_z} station(s) outside the profile have no design_z", file=sys.stderr)
    fh = args.output.open("w", newline="", encoding="utf-8") if args.output else sys.stdout
    try:
        w = csv.DictWriter(fh, fieldnames=fields, lineterminator="\n", extrasaction="ignore")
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
