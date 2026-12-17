# /// script
# requires-python = ">=3.10"
# ///
"""Summarise a LAS or LAZ point cloud header: version, point format, point count, bounding
box, scale and offset, CRS (EPSG code, WKT name, linear unit) and, for uncompressed LAS,
the point count per classification code.

Flags:
  no-crs              no GeoTIFF keys or WKT record: the cloud cannot be georeferenced
  non-metre-units     the CRS linear unit is not the metre (feet or US survey feet)
  unit-unknown        an EPSG code but no unit key or WKT unit: check the unit of the code
  large-coordinates   coordinates more than 10 000 units from the origin: link with a
                      stated offset or by shared coordinates, never at the origin
  no-points           the header says the file has no points

Standard library only: it reads the header, the variable length records and (LAS 1.4) the
extended VLRs at the end of the file, which LAZ keeps uncompressed. In a compound WKT the
unit of the horizontal (projected) part is used, not the vertical one. For E57 use
`pdal info` or CloudCompare.

Examples::

    uv run scripts/pointcloud_summary.py level2.las
    uv run scripts/pointcloud_summary.py site.laz --format json

Exit codes: 0 no findings, 1 findings, 2 usage or read error.
"""

from __future__ import annotations

import argparse
import json
import struct
import sys
from collections import Counter
from pathlib import Path

FAR = 10_000.0
LINEAR_UNITS = {9001: "metre", 9002: "foot", 9003: "US survey foot"}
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
UNIT_WORDS = ("UNIT[", "LENGTHUNIT[")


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
    at = max(part.rfind(word) for word in UNIT_WORDS)
    if at < 0:
        return None
    tail = _block(part, at)
    if "US SURVEY FOOT" in tail or "FOOT_US" in tail or "SURVEY FOOT" in tail:
        return "US survey foot"
    if "FOOT" in tail or "FEET" in tail:
        return "foot"
    if "METRE" in tail or "METER" in tail:
        return "metre"
    return None


def _projection_record(crs: dict, record: int, data: bytes) -> None:
    if record == 34735:
        keys = _geokeys(data)
        code = keys.get(3072, keys.get(2048))
        if code and code != 32767:  # 32767 = user-defined, no EPSG code
            crs["epsg"] = code
        else:
            crs["user_defined"] = True
        if 3076 in keys:
            crs["linear_unit"] = LINEAR_UNITS.get(keys[3076], f"EPSG unit {keys[3076]}")
    elif record == 2112:
        wkt = data.split(b"\0", 1)[0].decode("utf-8", "replace")
        crs["wkt"] = wkt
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


def summarise(path: Path, classes: bool) -> dict:
    info = read_header(path)
    if classes and not info["compressed"] and info["points"]:
        info["classes"] = count_classes(path, info)
    findings = []
    if not info["crs"]:
        findings.append({"rule": "no-crs", "detail": "no CRS record; ask the surveyor for the EPSG code"})
    elif info["crs"].get("linear_unit") not in (None, "metre"):
        findings.append({"rule": "non-metre-units", "detail": f"coordinates in {info['crs']['linear_unit']}"})
    elif info["crs"].get("linear_unit") is None and "epsg" in info["crs"]:
        code = info["crs"]["epsg"]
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
    if not info["points"]:
        findings.append({"rule": "no-points", "detail": "the header point count is 0"})
    else:
        reach = max(abs(v) for v in info["bbox"]["min"][:2] + info["bbox"]["max"][:2])
        if reach > FAR:
            findings.append(
                {"rule": "large-coordinates", "detail": f"extents reach {reach:,.0f} units from the origin"}
            )
    size = [hi - lo for hi, lo in zip(info["bbox"]["max"], info["bbox"]["min"], strict=True)]
    area = size[0] * size[1]
    info["size"] = size
    info["points_per_area_unit"] = round(info["points"] / area, 2) if area > 0 else None
    info["file"] = str(path)
    info["findings"] = findings
    return info


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("cloud", type=Path, help=".las or .laz file")
    parser.add_argument("--no-classes", action="store_true", help="skip the per-class count (faster)")
    parser.add_argument("--format", choices=["table", "json"], default="table")
    args = parser.parse_args(argv)
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    if not args.cloud.is_file():
        print(f"error: {args.cloud} not found", file=sys.stderr)
        return 2
    try:
        info = summarise(args.cloud, classes=not args.no_classes)
    except (OSError, ValueError, struct.error) as exc:
        print(f"error: cannot read {args.cloud}: {exc}", file=sys.stderr)
        return 2
    if args.format == "json":
        print(json.dumps(info, indent=2))
    else:
        crs = info["crs"] or {}
        print(
            f"{info['file']}: LAS {info['version']}, point format {info['point_format']}"
            f"{' (compressed)' if info['compressed'] else ''}, {info['points']:,} points"
        )
        print(f"  CRS: EPSG {crs.get('epsg', '-')} {crs.get('name', '')}, unit {crs.get('linear_unit', '-')}")
        print(f"  bbox min {info['bbox']['min']}, max {info['bbox']['max']}")
        print(
            f"  size {[round(s, 3) for s in info['size']]}, {info['points_per_area_unit']} points per unit²"
        )
        for name, n in info.get("classes", {}).items():
            print(f"  class {name}: {n:,}")
        for f in info["findings"]:
            print(f"  [{f['rule']}] {f['detail']}")
        print(f"{len(info['findings'])} finding(s)")
    return 1 if info["findings"] else 0


if __name__ == "__main__":
    sys.exit(main())
