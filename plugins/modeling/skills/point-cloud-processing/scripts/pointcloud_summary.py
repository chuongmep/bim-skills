# /// script
# requires-python = ">=3.10"
# ///
"""Summarise a LAS or LAZ point cloud header: version, point format, point count, bounding
box, scale and offset, CRS (EPSG code, WKT name, linear unit) and, for uncompressed LAS,
the point count per classification code.

Flags:
  no-crs              no GeoTIFF keys or WKT record: the cloud cannot be georeferenced
  non-metre-units     the CRS linear unit is not the metre (feet or US survey feet)
  unit-unknown        a CRS (EPSG code, user-defined or WKT) without a linear unit: check it
  geographic-crs      longitude/latitude in degrees, not a projected CRS: size and density
                      are null; reproject before use
  truncated           an uncompressed file shorter than its header says: points are missing
  large-coordinates   coordinates more than 10 000 units from the origin: link with a
                      stated offset or by shared coordinates, never at the origin
  no-points           the header says the file has no points
  coarse-scale        a scale factor above --max-scale metres (default 0.001): a scale of
                      0.01 quantises every point to 1 cm, coarser than LOA40/LOA50
  offset-far-from-data the stored integers use more than half of the signed 32-bit range
                      (offset far from the data): re-processing at a finer scale or adding
                      points further out overflows; rewrite with an offset near the data
  geotiff-in-pdrf6+   point format 6-10 with GeoTIFF keys and no WKT: LAS 1.4 requires WKT
                      for these formats and some readers ignore the GeoTIFF keys

Density is points_per_m2: the point count over the bounding-box plan area in m² (CRS unit
converted; metres assumed when the CRS gives no unit, null when the CRS is in degrees or its
unit has no known size). It is a mean over the bbox, not the
point spacing on a surface.

Standard library only: it reads the header, the variable length records and (LAS 1.4) the
extended VLRs at the end of the file, which LAZ keeps uncompressed. In a compound WKT the
unit of the horizontal (projected) part is used, not the vertical one. For E57 use
`pdal info` or CloudCompare.

Examples::

    uv run scripts/pointcloud_summary.py level2.las
    uv run scripts/pointcloud_summary.py site.laz --format json
    uv run scripts/pointcloud_summary.py airborne.laz --max-scale 0.01 --format issues

Exit codes: 0 no findings, 1 findings, 2 usage or read error.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import struct
import sys
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

FAR = 10_000.0
INT32 = 2**31 - 1
LINEAR_UNITS = {
    9001: "metre",
    9002: "foot",
    9003: "US survey foot",
    1025: "millimetre",
    1033: "centimetre",
    9036: "kilometre",
}
UNIT_METRES = {
    "metre": 1.0,
    "foot": 0.3048,
    "US survey foot": 1200 / 3937,
    "millimetre": 0.001,
    "centimetre": 0.01,
    "kilometre": 1000.0,
}
DEGREE_M = 111_320.0  # one degree of latitude, for the scale check of a geographic cloud
# ASPRS standard classes, LAS 1.4 R15 (8 and 12 are reserved since LAS 1.4)
CLASS_NAMES = {
    0: "never classified",
    1: "unclassified",
    2: "ground",
    3: "low vegetation",
    4: "medium vegetation",
    5: "high vegetation",
    6: "building",
    7: "low point (noise)",
    8: "reserved (model key-point before LAS 1.4)",
    9: "water",
    10: "rail",
    11: "road surface",
    12: "reserved (overlap before LAS 1.4)",
    13: "wire - guard (shield)",
    14: "wire - conductor (phase)",
    15: "transmission tower",
    16: "wire-structure connector (insulator)",
    17: "bridge deck",
    18: "high noise",
    19: "overhead structure",
    20: "ignored ground",
    21: "snow",
    22: "temporal exclusion",
}
# Projected CRSs in metres that writers often give without a unit key (3076).
METRE_EPSG = (
    range(32601, 32661),  # WGS 84 / UTM north
    range(32701, 32761),  # WGS 84 / UTM south
    range(25828, 25839),  # ETRS89 / UTM
    range(26901, 26924),  # NAD83 / UTM
)
# UNIT["name",factor (WKT1) or LENGTHUNIT["name",factor (WKT2); not ANGLEUNIT or SCALEUNIT
WKT_UNIT = re.compile(r'(?<![A-Z])(?:LENGTH)?UNIT\[\s*"([^"]*)"\s*(?:,\s*([-+.\dE]+))?')
ANGULAR = ("DEGREE", "RADIAN", "GRAD", "GON", "ARC-")


def unit_metres(label: str) -> float | None:
    """Metres per unit; None when the size of the unit is not known."""
    if label in UNIT_METRES:
        return UNIT_METRES[label]
    m = re.search(r"\(([-+.\de]+) m\)$", label)  # written by wkt_linear_unit
    return float(m[1]) if m else None


def _geokeys(data: bytes) -> dict[int, int]:
    """GeoKeyDirectoryTag (record 34735): keys stored directly as SHORT values."""
    shorts = struct.unpack(f"<{len(data) // 2}H", data[: len(data) // 2 * 2])
    if len(shorts) < 4:
        return {}
    keys = {}
    for i in range(shorts[3]):
        entry = shorts[4 + 4 * i : 8 + 4 * i]
        if len(entry) == 4 and entry[1] == 0:
            keys[entry[0]] = entry[3]
    return keys


def _block(text: str, start: int) -> str:
    """The WKT node that starts at `start`, up to its matching closing bracket."""
    depth = 0
    for i in range(start, len(text)):
        if text[i] in "[(":
            depth += 1
        elif text[i] in ")]":
            depth -= 1
            if depth == 0:
                return text[start : i + 1]
    return text[start:]


def wkt_linear_unit(wkt: str) -> str | None:
    """The horizontal linear unit of a WKT1/WKT2 CRS: the last unit inside the first
    PROJCS/PROJCRS node, so the vertical unit of a compound CRS is ignored."""
    upper = wkt.upper()
    starts = [i for i in (upper.find("PROJCS["), upper.find("PROJCRS[")) if i >= 0]
    if starts:
        part = _block(upper, min(starts))
    else:  # no projected part: ignore any vertical CRS
        ends = [i for i in (upper.find("VERT_CS["), upper.find("VERTCRS[")) if i >= 0]
        part = upper[: min(ends)] if ends else upper
    units = [(n, f) for n, f in WKT_UNIT.findall(part) if not any(word in n for word in ANGULAR)]
    if not units:
        return None
    name, factor = units[-1]
    try:
        metres = float(factor)
    except ValueError:  # no conversion factor: only the name is left
        if "SURVEY FOOT" in name or "FOOT_US" in name:
            return "US survey foot"
        return {"FOOT": "foot", "FEET": "foot", "METRE": "metre", "METER": "metre"}.get(name)
    # the factor decides, not the name: "Millimetre" contains "metre"
    for label, size in UNIT_METRES.items():
        if abs(metres - size) <= 1e-7 * size:  # foot and US survey foot differ by 2e-6
            return label
    return f"{name.lower()} ({metres:g} m)"


def wkt_is_geographic(wkt: str) -> bool:
    """Longitude/latitude without a projected part (a vertical part may follow)."""
    upper = wkt.upper()
    if "PROJCS[" in upper or "PROJCRS[" in upper:
        return False
    return any(word in upper for word in ("GEOGCS[", "GEOGCRS[")) or (
        "GEODCRS[" in upper and "CS[ELLIPSOIDAL" in upper
    )


def _projection_record(crs: dict, record: int, data: bytes) -> None:
    if record == 34735:
        crs["geotiff_keys"] = True
        keys = _geokeys(data)
        # GTModelTypeGeoKey 1024: 1 projected, 2 geographic
        geographic = keys.get(1024) == 2 or (3072 not in keys and 2048 in keys and keys.get(1024) != 1)
        if "wkt" not in crs:
            crs["geographic"] = geographic
        code = keys.get(2048) if geographic else keys.get(3072)
        if code and code != 32767:  # 32767 = user-defined, no EPSG code
            crs["epsg"] = code
        else:
            crs["user_defined"] = True
        if 3076 in keys:
            crs["linear_unit"] = LINEAR_UNITS.get(keys[3076], f"EPSG unit {keys[3076]}")
    elif record == 2112:
        wkt = data.split(b"\0", 1)[0].decode("utf-8", "replace")
        crs["wkt"] = wkt
        crs["geographic"] = wkt_is_geographic(wkt)  # the WKT wins over GeoTIFF keys
        crs["name"] = wkt.split('"', 2)[1] if wkt.count('"') >= 2 else ""
        unit = wkt_linear_unit(wkt)
        if unit:
            crs.setdefault("linear_unit", unit)


def read_header(path: Path) -> dict:
    with path.open("rb") as fh:
        head = fh.read(375)
        if len(head) < 227 or head[:4] != b"LASF":
            raise ValueError("not a LAS/LAZ file (no LASF signature)")
        major, minor = head[24], head[25]
        header_size = struct.unpack_from("<H", head, 94)[0]
        point_offset, n_vlr = struct.unpack_from("<II", head, 96)
        fmt_raw, rec_len = struct.unpack_from("<BH", head, 104)
        count = struct.unpack_from("<I", head, 107)[0]
        if (major, minor) >= (1, 4) and len(head) >= 255:
            count = struct.unpack_from("<Q", head, 247)[0] or count
        scale = struct.unpack_from("<3d", head, 131)
        offset = struct.unpack_from("<3d", head, 155)
        max_x, min_x, max_y, min_y, max_z, min_z = struct.unpack_from("<6d", head, 179)

        crs: dict = {}
        fh.seek(header_size)
        for _ in range(n_vlr):
            vh = fh.read(54)
            if len(vh) < 54:
                break
            user = vh[2:18].split(b"\0", 1)[0].decode("ascii", "replace")
            record, length = struct.unpack_from("<HH", vh, 18)
            data = fh.read(length)
            if user == "LASF_Projection":
                _projection_record(crs, record, data)
        if (major, minor) >= (1, 4) and len(head) >= 247:
            evlr_start, n_evlr = struct.unpack_from("<QI", head, 235)
            if evlr_start and n_evlr:
                fh.seek(evlr_start)
                for _ in range(n_evlr):
                    vh = fh.read(60)
                    if len(vh) < 60:
                        break
                    user = vh[2:18].split(b"\0", 1)[0].decode("ascii", "replace")
                    record, length = struct.unpack_from("<HQ", vh, 18)
                    if user != "LASF_Projection" or record not in (34735, 2112) or length > 1 << 20:
                        fh.seek(length, 1)
                        continue
                    _projection_record(crs, record, fh.read(length))
    return {
        "version": f"{major}.{minor}",
        "point_format": fmt_raw & 0x3F,
        "compressed": bool(fmt_raw & 0x80) or path.suffix.lower() == ".laz",
        "points": count,
        "point_offset": point_offset,
        "record_length": rec_len,
        "scale": list(scale),
        "offset": list(offset),
        "bbox": {"min": [min_x, min_y, min_z], "max": [max_x, max_y, max_z]},
        "crs": crs or None,
    }


def count_classes(path: Path, info: dict) -> dict[str, int]:
    """Classification per point, uncompressed LAS only. Formats 0-5: low 5 bits of byte 15;
    formats 6-10: byte 16."""
    pos = 15 if info["point_format"] <= 5 else 16
    mask = 0x1F if info["point_format"] <= 5 else 0xFF
    size = info["record_length"]
    counts: Counter[int] = Counter()
    with path.open("rb") as fh:
        fh.seek(info["point_offset"])
        left = info["points"]
        while left:
            chunk = fh.read(size * min(left, 100_000))
            n = len(chunk) // size
            if not n:
                break
            counts.update(chunk[i * size + pos] & mask for i in range(n))
            left -= n
    return {f"{code} {CLASS_NAMES.get(code, '')}".strip(): n for code, n in sorted(counts.items())}


def summarise(path: Path, classes: bool, max_scale: float = 0.001) -> dict:
    info = read_header(path)
    geotiff = bool(info["crs"] and info["crs"].pop("geotiff_keys", False))
    info["crs_records"] = [
        r for r, has in (("geotiff", geotiff), ("wkt", "wkt" in (info["crs"] or {}))) if has
    ]
    if classes and not info["compressed"] and info["points"]:
        info["classes"] = count_classes(path, info)
    findings = []
    crs = info["crs"] or {}
    geographic = crs.pop("geographic", False)
    if geographic:
        crs["geographic"] = True  # only written when true
        crs.pop("linear_unit", None)  # at most the unit of the heights
    if not info["crs"]:
        findings.append({"rule": "no-crs", "detail": "no CRS record; ask the surveyor for the EPSG code"})
    elif geographic:
        findings.append(
            {
                "rule": "geographic-crs",
                "detail": f"{crs.get('name') or 'EPSG:' + str(crs.get('epsg', '?'))} is in degrees: "
                "size and density not computed; reproject to the project CRS",
            }
        )
    elif crs.get("linear_unit") not in (None, "metre"):
        unit = crs["linear_unit"]
        unknown = "" if unit_metres(unit) else " (size unknown: size and density not computed)"
        findings.append({"rule": "non-metre-units", "detail": f"coordinates in {unit}{unknown}"})
    elif crs.get("linear_unit") is None and "epsg" not in crs:
        findings.append(
            {
                "rule": "unit-unknown",
                "detail": "the CRS has no EPSG code and no linear unit: metres assumed, ask the surveyor",
            }
        )
    elif crs.get("linear_unit") is None:
        code = crs["epsg"]
        if any(code in r for r in METRE_EPSG):
            info["crs"]["linear_unit"] = "metre"
        else:
            findings.append(
                {
                    "rule": "unit-unknown",
                    "detail": f"no unit key or WKT unit: check the unit of EPSG:{code} "
                    "(State Plane and other national grids are often in feet)",
                }
            )
    need = info["point_offset"] + info["points"] * info["record_length"]
    if not info["compressed"] and path.stat().st_size < need:
        findings.append(
            {
                "rule": "truncated",
                "detail": f"{path.stat().st_size:,} bytes, but {info['points']:,} points need {need:,}",
            }
        )
    if not info["points"]:
        findings.append({"rule": "no-points", "detail": "the header point count is 0"})
    else:
        reach = max(abs(v) for v in info["bbox"]["min"][:2] + info["bbox"]["max"][:2])
        if reach > FAR:
            findings.append(
                {"rule": "large-coordinates", "detail": f"extents reach {reach:,.0f} units from the origin"}
            )
    to_m = None if geographic else unit_metres(crs.get("linear_unit") or "metre")
    if geographic:
        scale_m = max(max(info["scale"][:2]) * DEGREE_M, info["scale"][2])
    else:
        scale_m = max(info["scale"]) * to_m if to_m else 0.0
    if scale_m > max_scale * (1 + 1e-9):
        findings.append(
            {
                "rule": "coarse-scale",
                "detail": f"scale {info['scale'] if geographic else max(info['scale'])} "
                f"({scale_m * 1000:g} mm) > {max_scale * 1000:g} mm: "
                "every point is quantised to it; ask for 0.001 m for building scans",
            }
        )
    if info["points"] and all(info["scale"]):
        used = max(
            abs(v - o) / sc
            for lo, hi, o, sc in zip(
                info["bbox"]["min"], info["bbox"]["max"], info["offset"], info["scale"], strict=True
            )
            for v in (lo, hi)
        )
        if used > INT32 / 2:
            findings.append(
                {
                    "rule": "offset-far-from-data",
                    "detail": f"offset {info['offset']} uses {used / INT32:.0%} of the 32-bit range; "
                    "rewrite with an offset near the data (e.g. PDAL writers.las offset_x=auto)",
                }
            )
    if info["point_format"] >= 6 and info["crs_records"] == ["geotiff"]:
        findings.append(
            {
                "rule": "geotiff-in-pdrf6+",
                "detail": f"point format {info['point_format']} stores the CRS as GeoTIFF keys; "
                "LAS 1.4 requires WKT for formats 6-10",
            }
        )
    size = [hi - lo for hi, lo in zip(info["bbox"]["max"], info["bbox"]["min"], strict=True)]
    area_m2 = size[0] * size[1] * to_m**2 if to_m else 0.0
    info["size"] = size
    info["size_m"] = [v * to_m for v in size] if to_m else None
    info["points_per_m2"] = float(f"{info['points'] / area_m2:.4g}") if area_m2 > 0 else None
    info["file"] = str(path)
    info["findings"] = findings
    return info


def key(*parts: object) -> str:
    """Stable identity of a finding across runs (conventions: issues data.key)."""
    return hashlib.sha1("|".join(str(p) for p in parts).encode("utf-8")).hexdigest()[:12]


def to_issues(info: dict) -> dict:
    name = Path(info["file"]).name
    minor = {"large-coordinates", "offset-far-from-data"}
    issues = [
        {
            "id": f"PC-{n:04d}",
            "title": f"{f['rule']}: {f['detail']}"[:120],
            "description": f["detail"],
            "category": "data",
            "severity": "minor" if f["rule"] in minor else "major",
            "status": "open",
            "location": None,
            "elements": [],
            "labels": ["point-cloud"],
            "assigned_to": None,
            "data": {"rule": f["rule"], "key": key("pointcloud_summary", name, f["rule"])},
        }
        for n, f in enumerate(info["findings"], start=1)
    ]
    return {
        "schema": "bim-skills/issues@1",
        "source": "modeling/point-cloud-processing",
        "generated": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "models": [name],
        "issues": issues,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("cloud", type=Path, help=".las or .laz file")
    parser.add_argument("--no-classes", action="store_true", help="skip the per-class count (faster)")
    parser.add_argument(
        "--max-scale",
        type=float,
        default=0.001,
        help="coarse-scale finding above this scale in metres (default 0.001; 0.01 for airborne)",
    )
    parser.add_argument("--format", choices=["table", "json", "issues"], default="table")
    args = parser.parse_args(argv)
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    if not args.cloud.is_file():
        print(f"error: {args.cloud} not found", file=sys.stderr)
        return 2
    try:
        info = summarise(args.cloud, classes=not args.no_classes, max_scale=args.max_scale)
    except (OSError, ValueError, struct.error) as exc:
        print(f"error: cannot read {args.cloud}: {exc}", file=sys.stderr)
        return 2
    if args.format == "json":
        print(json.dumps(info, indent=2))
    elif args.format == "issues":
        print(json.dumps(to_issues(info), indent=2, ensure_ascii=False))
    else:
        crs = info["crs"] or {}
        print(
            f"{info['file']}: LAS {info['version']}, point format {info['point_format']}"
            f"{' (compressed)' if info['compressed'] else ''}, {info['points']:,} points"
        )
        print(f"  CRS: EPSG {crs.get('epsg', '-')} {crs.get('name', '')}, unit {crs.get('linear_unit', '-')}")
        print(f"  bbox min {info['bbox']['min']}, max {info['bbox']['max']}")
        if info["size_m"] is None:
            print("  size and density in metres: not computed (see findings)")
        else:
            print(
                f"  size {[round(s, 3) for s in info['size_m']]} m, {info['points_per_m2']} points per m² "
                "(mean over the bbox)"
            )
        for name, n in info.get("classes", {}).items():
            print(f"  class {name}: {n:,}")
        for f in info["findings"]:
            print(f"  [{f['rule']}] {f['detail']}")
        print(f"{len(info['findings'])} finding(s)")
    return 1 if info["findings"] else 0


if __name__ == "__main__":
    sys.exit(main())
