# /// script
# requires-python = ">=3.10"
# dependencies = []
# ///
"""Parse a BMS point list (CSV) into equipment, space and point type with a naming-convention regex.

The regex is applied to the point name column and must have the named group ``point``;
``equip`` and ``space`` are optional. ``--point-map`` (CSV ``code,point_type``) turns the
point code into a point type, for example ``SAT,Supply_Air_Temperature_Sensor`` (a Brick
class, or the tags you use). ``--equip-map`` (CSV ``code,asset``) can link equipment codes
to asset tags or IFC GlobalIds from the asset register. ``--ignore-case`` matches the regex
and the map codes without regard to case (``ahu01_sat`` finds ``AHU01`` and ``SAT``).

Output: the input rows plus ``equip``, ``space``, ``point``, ``point_type``, ``asset`` and
``status``, to ``-o`` or stdout. The summary goes to stderr. Status values:

  ok              parsed and mapped by every map given
  parsed          parsed, but no ``--point-map`` was given, so the point type is unchecked
  unparsed        the name does not match the pattern
  unknown-point   the point code is not in ``--point-map``
  unknown-equip   the equipment code is not in ``--equip-map``
  duplicate-name  the same point name on more than one row (two objects, one name); with
                  ``--ede`` on more than one row of the same device. BACnet object names are
                  unique within a device only, so a name shared by devices is a warning

``--ede`` reads a BACnet EDE (Engineering Data Exchange) point list: semicolon separated,
header on the ``# keyname;...`` comment line (EDE 2.x layout), point names in
``object-name``; an ``object_type_name`` column is added for the standard object types
(analog-input, binary-output...). Text input may be UTF-8, UTF-16 or cp1252.

Examples::

    uv run scripts/bms_points.py points.csv --pattern "^(?P<equip>AHU\\d+)_(?P<point>[A-Z]+)$"
    uv run scripts/bms_points.py points.csv \\
        --pattern "^(?P<space>L\\d{2}-\\d{3})_(?P<equip>VAV\\d+)_(?P<point>\\w+)$" \\
        --point-map point_types.csv --equip-map assets.csv -o mapping.csv

    uv run scripts/bms_points.py device_1001.csv --ede --pattern "^(?P<equip>AHU\\d+)_(?P<point>\\w+)$"

Exit codes: 0 every point ok or parsed, 1 some points unparsed, unknown or duplicated (or
no rows), 2 usage or input error.
"""

from __future__ import annotations

import argparse
import csv
import io
import re
import sys
import unicodedata
from collections import Counter
from pathlib import Path

GOOD = {"ok", "parsed"}
# BACnet object types (ASHRAE 135 BACnetObjectType enumeration) commonly found in point lists.
OBJECT_TYPES = {
    "0": "analog-input",
    "1": "analog-output",
    "2": "analog-value",
    "3": "binary-input",
    "4": "binary-output",
    "5": "binary-value",
    "8": "device",
    "13": "multi-state-input",
    "14": "multi-state-output",
    "19": "multi-state-value",
}


def read_text_any(path: Path) -> str:
    """UTF-16 with a BOM, UTF-8 with or without a BOM, then cp1252; NFC-normalised."""
    data = path.read_bytes()
    encodings = ["utf-16"] if data.startswith((b"\xff\xfe", b"\xfe\xff")) else ["utf-8-sig", "cp1252"]
    for encoding in encodings:
        try:
            return unicodedata.normalize("NFC", data.decode(encoding))
        except UnicodeError:
            continue
    raise ValueError(f"cannot decode {path}: save it as UTF-8")


def read_ede(text: str) -> tuple[list[dict], list[str]]:
    """Rows of an EDE file: the header is the comment line that starts with '# keyname'."""
    header: list[str] | None = None
    rows = []
    for line in text.splitlines():
        stripped = line.strip()
        if stripped.startswith("#"):
            if stripped.lstrip("#").strip().lower().startswith("keyname"):
                header = [h.strip() for h in stripped.lstrip("#").split(";")]
            continue
        if not stripped or header is None:
            continue
        values = [v.strip() for v in line.split(";")]
        row = dict(zip(header, values, strict=False))
        row["object_type_name"] = OBJECT_TYPES.get(row.get("object-type", ""), "")
        rows.append(row)
    if header is None:
        raise ValueError("no '# keyname;...' header line: not an EDE file")
    return rows, [*header, "object_type_name"]


def read_map(path: Path | None, key: str, value: str, fold: bool = False) -> dict[str, str]:
    if path is None:
        return {}
    reader = csv.DictReader(io.StringIO(read_text_any(path), newline=""))
    rows: dict[str, str] = {}
    for r in reader:
        code, target = (r[key] or "").strip(), (r[value] or "").strip()
        if rows.get(code, target) != target:
            raise ValueError(f"{path}: code {code!r} is mapped to {rows[code]!r} and to {target!r}")
        rows[code] = target
    if fold:
        folded: dict[str, str] = {}
        for code, target in rows.items():
            if code.casefold() in folded and folded[code.casefold()] != target:
                raise ValueError(f"{path}: codes {code!r} differ only by case; drop --ignore-case")
            folded[code.casefold()] = target
        return folded
    return rows


def device_column(columns: list[str]) -> str | None:
    """EDE column with the device instance (``device obj.-instance`` in EDE 2.x)."""
    return next((c for c in columns if c.lower().startswith("device") and "instance" in c.lower()), None)


def parse(
    rows: list[dict],
    name_col: str,
    pattern: re.Pattern,
    points: dict,
    equips: dict,
    fold: bool = False,
    device_col: str | None = None,
) -> list[dict]:
    def key(text: str) -> str:
        return text.casefold() if fold else text

    out = []
    for row in rows:
        name = (row.get(name_col) or "").strip()
        match = pattern.search(name)
        groups = match.groupdict() if match else {}
        rec = {
            **row,
            "equip": groups.get("equip") or "",
            "space": groups.get("space") or "",
            "point": groups.get("point") or "",
        }
        rec["point_type"] = points.get(key(rec["point"]), "")
        rec["asset"] = equips.get(key(rec["equip"]), "")
        if not match:
            rec["status"] = "unparsed"
        elif points and not rec["point_type"]:
            rec["status"] = "unknown-point"
        elif equips and rec["equip"] and not rec["asset"]:
            rec["status"] = "unknown-equip"
        else:
            rec["status"] = "ok" if points else "parsed"
        out.append(rec)

    def identity(rec: dict) -> tuple[str, str]:
        return (rec.get(device_col) or "") if device_col else "", (rec.get(name_col) or "").strip()

    names = Counter(identity(r) for r in out)
    for rec in out:
        if identity(rec)[1] and names[identity(rec)] > 1 and rec["status"] in GOOD:
            rec["status"] = "duplicate-name"
    return out


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("points", type=Path, help="BMS point list CSV")
    parser.add_argument("--pattern", required=True, help="regex with named groups point (and equip, space)")
    parser.add_argument(
        "--name-column", help="column with the point name (default: name, or object-name with --ede)"
    )
    parser.add_argument(
        "--ede", action="store_true", help="the input is a BACnet EDE file (semicolon separated)"
    )
    parser.add_argument("--point-map", type=Path, help="CSV code,point_type")
    parser.add_argument("--equip-map", type=Path, help="CSV code,asset")
    parser.add_argument("-o", "--output", type=Path, help="mapping CSV (default: stdout)")
    parser.add_argument(
        "--ignore-case", action="store_true", help="match the pattern and the map codes regardless of case"
    )
    args = parser.parse_args(argv)
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    try:
        pattern = re.compile(args.pattern, re.IGNORECASE if args.ignore_case else 0)
    except re.error as exc:
        print(f"error: bad --pattern: {exc}", file=sys.stderr)
        return 2
    if "point" not in pattern.groupindex:
        print("error: --pattern needs a named group (?P<point>...)", file=sys.stderr)
        return 2
    try:
        text = read_text_any(args.points)
        if args.ede:
            rows, columns = read_ede(text)
        else:
            reader = csv.DictReader(io.StringIO(text, newline=""))
            rows = list(reader)
            columns = list(reader.fieldnames or [])
        points = read_map(args.point_map, "code", "point_type", args.ignore_case)
        equips = read_map(args.equip_map, "code", "asset", args.ignore_case)
    except (OSError, KeyError, ValueError, csv.Error) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    name_column = args.name_column or ("object-name" if args.ede else "name")
    if name_column not in columns:
        print(f"error: no column {name_column!r} in {args.points}", file=sys.stderr)
        return 2
    device = device_column(columns) if args.ede else None
    if args.ede and device is None:
        print("warning: no device instance column: names are compared over the whole file", file=sys.stderr)
    result = parse(rows, name_column, pattern, points, equips, args.ignore_case, device)
    fields = [*columns, "equip", "space", "point", "point_type", "asset", "status"]
    try:
        handle = args.output.open("w", newline="", encoding="utf-8") if args.output else sys.stdout
    except OSError as exc:
        print(f"error: cannot write {args.output}: {exc}", file=sys.stderr)
        return 2
    try:
        writer = csv.DictWriter(handle, fieldnames=fields, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(result)
    finally:
        if args.output:
            handle.close()
    counts = Counter(r["status"] for r in result)
    print(
        f"{len(result)} point(s): " + ", ".join(f"{k} {v}" for k, v in sorted(counts.items())),
        file=sys.stderr,
    )
    bad = [r for r in result if r["status"] not in GOOD]
    for r in bad[:20]:
        print(f"  {r['status']}: {r[name_column]}", file=sys.stderr)
    if len(bad) > 20:
        print(f"  ... and {len(bad) - 20} more (see the status column)", file=sys.stderr)
    if device:
        devices: dict[str, set] = {}
        for r in result:
            devices.setdefault((r.get(name_column) or "").strip(), set()).add(r.get(device) or "")
        shared = sorted(n for n, d in devices.items() if n and len(d) > 1)
        if shared:
            print(
                f"warning: {len(shared)} name(s) on more than one device, such as {shared[0]}: "
                "use device instance + name as the point key",
                file=sys.stderr,
            )
    if counts.get("parsed"):
        print("note: no --point-map: point types are not checked (status parsed)", file=sys.stderr)
    if not result:
        print("warning: the point list has no rows", file=sys.stderr)
        return 1
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
