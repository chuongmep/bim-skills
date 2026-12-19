# /// script
# requires-python = ">=3.10"
# ///
"""Check a Revit type catalogue (.txt next to an .rfa) before publishing the family.

Flags:
  no-family          no .rfa with the same name in the same folder
  first-cell         the first header cell is not empty
  bad-header         a header is not Name##TYPE##UNIT
  unknown-unit       a LENGTH, AREA, VOLUME or ANGLE header with a unit Revit does not know
  duplicate-param    the same parameter name twice in the header
  duplicate-type     the same type name on two rows
  column-count       a row with more or fewer values than the header
  not-a-number       a non-numeric value in a numeric column (LENGTH, AREA, NUMBER...),
                     "nan" and "inf" included
  empty-type-name    a row without a type name
  no-types           a header but no type rows
  delimiter          the file is semicolon-separated (Excel with a European list
                     separator); Revit expects commas. The rest is checked as if commas
  decimal-comma      a numeric value written with a decimal comma ("2,5"); use a point

Other parameter types (OTHER, ELECTRICAL_..., HVAC_...) are checked for header syntax only.
Standard library only.

Examples::

    uv run scripts/catalog_check.py Door_Single.txt
    uv run scripts/catalog_check.py Door_Single.txt --format json
    uv run scripts/catalog_check.py Door_Single.txt --format issues > catalogue-issues.json

Exit codes: 0 no findings, 1 findings, 2 usage or read error.
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import io
import json
import math
import re
import sys
import unicodedata
from datetime import datetime, timezone
from pathlib import Path

HEADER = re.compile(r"^(?P<name>[^#]+)##(?P<type>[A-Za-z_]+)##(?P<unit>[A-Za-z_]*)$")
UNITS = {
    "LENGTH": {"FEET", "INCHES", "MILLIMETERS", "CENTIMETERS", "DECIMETERS", "METERS"},
    "AREA": {"SQUARE_FEET", "SQUARE_INCHES", "SQUARE_MILLIMETERS", "SQUARE_CENTIMETERS", "SQUARE_METERS"},
    "VOLUME": {
        "CUBIC_FEET",
        "CUBIC_INCHES",
        "CUBIC_MILLIMETERS",
        "CUBIC_CENTIMETERS",
        "CUBIC_METERS",
        "LITERS",
    },
    "ANGLE": {"DEGREES", "RADIANS"},
}
# MASS is not a documented type-catalogue type; it is kept so a catalogue that uses it is
# still checked for numeric values instead of being rejected.
NUMERIC = set(UNITS) | {"NUMBER", "INTEGER", "SLOPE", "CURRENCY", "MASS"}
DECIMAL_COMMA = re.compile(r"^-?\d+,\d+$")


def is_number(text: str) -> bool:
    """A plain finite number; float() alone also accepts "nan", "inf" and "1_000"."""
    try:
        return math.isfinite(float(text)) and "_" not in text
    except ValueError:
        return False


def read_text(path: Path) -> tuple[str, str]:
    raw = path.read_bytes()
    if raw.startswith((b"\xff\xfe", b"\xfe\xff")):
        text, encoding = raw.decode("utf-16"), "utf-16"
    elif raw.startswith(b"\xef\xbb\xbf"):
        text, encoding = raw[3:].decode("utf-8"), "utf-8-bom"
    else:
        try:
            text, encoding = raw.decode("utf-8"), "utf-8" if any(b > 127 for b in raw) else "ascii"
        except UnicodeDecodeError:
            text, encoding = raw.decode("cp1252"), "ansi"  # strict: undecodable is an input error
    return unicodedata.normalize("NFC", text), encoding


def check(path: Path) -> dict:
    text, encoding = read_text(path)
    findings: list[dict] = []

    def add(rule: str, detail: str) -> None:
        findings.append({"rule": rule, "detail": detail})

    first_line = text.lstrip().split("\n", 1)[0]
    delimiter = ","
    if ";" in first_line and "##" in first_line and first_line.count(";") > first_line.count(","):
        delimiter = ";"
        add("delimiter", "semicolon-separated: save as comma-separated CSV (Revit reads commas only)")
    rows = [r for r in csv.reader(io.StringIO(text), delimiter=delimiter) if any(c.strip() for c in r)]
    if not rows:
        raise ValueError("the file is empty")

    if not path.with_suffix(".rfa").exists():
        add("no-family", f"{path.with_suffix('.rfa').name} not found next to the catalogue")
    header = rows[0]
    if header[0].strip():
        add("first-cell", f"first header cell must be empty, found {header[0]!r}")
    params: list[dict] = []
    seen: set[str] = set()
    for col, cell in enumerate(header[1:], start=1):
        m = HEADER.match(cell.strip())
        if not m:
            add("bad-header", f"column {col + 1}: {cell!r} is not Name##TYPE##UNIT")
            params.append({"name": cell.strip(), "type": None, "unit": None})
            continue
        name, ptype, unit = m["name"].strip(), m["type"].upper(), m["unit"].upper()
        if ptype in UNITS and unit not in UNITS[ptype]:
            add("unknown-unit", f"{name}: {unit or '(none)'} is not a {ptype} unit")
        if name.casefold() in seen:
            add("duplicate-param", name)
        seen.add(name.casefold())
        params.append({"name": name, "type": ptype, "unit": unit})

    types: list[str] = []
    for line, row in enumerate(rows[1:], start=2):
        type_name = row[0].strip()
        if not type_name:
            add("empty-type-name", f"row {line}")
        elif type_name in types:
            add("duplicate-type", f"row {line}: {type_name}")
        types.append(type_name)
        if len(row) != len(header):
            hint = " (a text value with a comma must be in double quotes)" if len(row) > len(header) else ""
            add("column-count", f"row {line}: {len(row)} values, header has {len(header)}{hint}")
        for param, value in zip(params, row[1:], strict=False):  # short rows: see column-count
            value = value.strip()
            if value and param["type"] in NUMERIC and not is_number(value):
                rule = "decimal-comma" if DECIMAL_COMMA.match(value) else "not-a-number"
                add(rule, f"row {line}, {param['name']}: {value!r}")
    if not types:
        add("no-types", "the catalogue has a header but no type rows")
    return {
        "file": str(path),
        "encoding": encoding,
        "parameters": params,
        "types": len(types),
        "findings": findings,
    }


def key(*parts: object) -> str:
    """Stable identity of a finding across runs (conventions: issues data.key)."""
    return hashlib.sha1("|".join(str(p) for p in parts).encode("utf-8")).hexdigest()[:12]


def to_issues(info: dict) -> dict:
    name = Path(info["file"]).name
    minor = {"no-family", "duplicate-type"}
    issues = [
        {
            "id": f"TC-{n:04d}",
            "title": f"{f['rule']}: {f['detail']}"[:120],
            "description": f["detail"],
            "category": "data",
            "severity": "minor" if f["rule"] in minor else "major",
            "status": "open",
            "location": None,
            "elements": [],
            "labels": ["type-catalogue"],
            "assigned_to": None,
            "data": {"rule": f["rule"], "key": key("catalog_check", name, f["rule"], f["detail"])},
        }
        for n, f in enumerate(info["findings"], start=1)
    ]
    return {
        "schema": "bim-skills/issues@1",
        "source": "modeling/revit-families",
        "generated": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "models": [name],
        "issues": issues,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("catalogue", type=Path, help="type catalogue .txt")
    parser.add_argument("--format", choices=["table", "json", "issues"], default="table")
    args = parser.parse_args(argv)
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    if not args.catalogue.is_file():
        print(f"error: {args.catalogue} not found", file=sys.stderr)
        return 2
    try:
        info = check(args.catalogue)
    except (OSError, ValueError, csv.Error) as exc:  # UnicodeDecodeError is a ValueError
        print(f"error: cannot read {args.catalogue}: {exc}", file=sys.stderr)
        return 2
    if info["encoding"] == "utf-8":
        print(
            "warning: UTF-8 without BOM and non-ASCII text; if Revit shows garbled names, "
            "save as UTF-16 (Unicode) or ANSI",
            file=sys.stderr,
        )
    if args.format == "json":
        print(json.dumps(info, indent=2, ensure_ascii=False))
    elif args.format == "issues":
        print(json.dumps(to_issues(info), indent=2, ensure_ascii=False))
    else:
        print(f"{info['file']}: {info['types']} type(s), {len(info['parameters'])} parameter(s)")
        for p in info["parameters"]:
            print(f"  {p['name']}: {p['type']} {p['unit']}")
        for f in info["findings"]:
            print(f"  [{f['rule']}] {f['detail']}")
        print(f"{len(info['findings'])} finding(s)")
    return 1 if info["findings"] else 0


if __name__ == "__main__":
    sys.exit(main())
