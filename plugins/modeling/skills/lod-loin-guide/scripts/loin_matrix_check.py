# /// script
# requires-python = ">=3.10"
# ///
"""Check a LOD/LOIN matrix CSV (the layout of assets/loin-matrix.csv) before it goes into
the BEP or is turned into IDS files.

Flags:
  missing-column    a required column is absent (Element, Stage, Purpose, Supplier,
                    Receiver); rows are not checked for it
  empty-required    a row with an empty Element, Stage, Purpose, Supplier or Receiver
  property-name     a property not written as PropertySet.Property (for example
                    Pset_DoorCommon.FireRating)
  no-ids            a row that requires properties but names no IDS file
  ids-not-found     with --ids-dir: a named IDS file does not exist there
  duplicate-row     the same Element, Classification and Stage twice
  lod-value         a LOD cell without a VDCForum (formerly BIMForum) value
                    (100, 200, 250, 300, 350, 400, 500)
  column-count      a row with more values than the header: a text with the delimiter needs
                    double quotes, or the values sit in the wrong columns

Columns are matched by the start of the header, ignoring case ("Supplier (actor)" is the
Supplier column); the property column is any header with "propert" in it. Without a
Property, IDS or LOD column the checks for it are skipped, with a warning on stderr and
in `not_checked`. An IDS cell can name several files (comma, semicolon or line break).

Standard library only; comma, semicolon or tab separated; UTF-8 (with or without BOM),
UTF-16 or cp1252.

Examples::

    uv run scripts/loin_matrix_check.py loin-matrix.csv
    uv run scripts/loin_matrix_check.py loin-matrix.csv --ids-dir ids/ --format json

Exit codes: 0 no findings, 1 findings, 2 usage or read error.
"""

from __future__ import annotations

import argparse
import csv
import io
import json
import re
import sys
import unicodedata
from pathlib import Path

REQUIRED = ("Element", "Stage", "Purpose", "Supplier", "Receiver")
OPTIONAL = ("Classification", "LOD", "Property", "IDS")
PROPERTY = re.compile(r"^[A-Za-z][A-Za-z0-9_]*\.[A-Za-z][A-Za-z0-9_]*$")
LOD = re.compile(r"(?<!\d)(100|200|250|300|350|400|500)(?!\d)")  # also "LOD300"


def read_text(path: Path) -> str:
    raw = path.read_bytes()
    if raw.startswith((b"\xff\xfe", b"\xfe\xff")):
        text = raw.decode("utf-16")
    elif raw.startswith(b"\xef\xbb\xbf"):
        text = raw[3:].decode("utf-8")
    else:
        try:
            text = raw.decode("utf-8")
        except UnicodeDecodeError:
            text = raw.decode("cp1252")
    return unicodedata.normalize("NFC", text)


def column(header: list[str], word: str) -> str | None:
    found = next((h for h in header if h.strip().casefold().startswith(word.casefold())), None)
    if found is None and word == "Property":  # "Properties (examples)", "Required properties"
        found = next((h for h in header if "propert" in h.casefold()), None)
    return found


def split_cell(text: str) -> list[str]:
    return [p.strip() for p in re.split(r"[,;\n]", text) if p.strip() and p.strip() != "-"]


def check(path: Path, ids_dir: Path | None) -> dict:
    text = read_text(path)
    try:
        dialect = csv.Sniffer().sniff(text.split("\n", 1)[0], delimiters=",;\t")
    except csv.Error:
        dialect = csv.excel
    reader = csv.DictReader(io.StringIO(text), dialect=dialect)
    header = list(reader.fieldnames or [])
    cols = {w: column(header, w) for w in REQUIRED + OPTIONAL}
    if sum(1 for w in REQUIRED if cols[w]) < 2:
        raise ValueError(f"not a LOIN matrix: expected columns {', '.join(REQUIRED)}, found {header}")
    findings: list[dict] = []

    def add(rule: str, detail: str) -> None:
        findings.append({"rule": rule, "detail": detail})

    for w in REQUIRED:
        if not cols[w]:
            add("missing-column", w)
    seen: dict[tuple[str, str, str], int] = {}
    rows = 0
    for line, row in enumerate(reader, start=2):
        extra = [v for v in row.get(None) or [] if v.strip()]
        row = {k: (v or "").strip() for k, v in row.items() if k}
        if not any(row.values()):
            continue
        rows += 1

        def get(word: str, row: dict = row) -> str:
            return row.get(cols[word], "") if cols[word] else ""

        label = f"row {line} ({get('Element') or '?'}, {get('Stage') or '?'})"
        if extra:
            add(
                "column-count",
                f"{label}: {len(extra)} value(s) after the last column; quote text with commas",
            )
        empty = [w for w in REQUIRED if cols[w] and not get(w)]
        if empty:
            add("empty-required", f"{label}: {', '.join(empty)}")
        ident = (get("Element").casefold(), get("Classification").casefold(), get("Stage").casefold())
        if ident in seen:
            add("duplicate-row", f"{label}: same as row {seen[ident]}")
        seen.setdefault(ident, line)
        props = split_cell(get("Property"))
        bad = [p for p in props if not PROPERTY.match(p)]
        if bad:
            add("property-name", f"{label}: {', '.join(bad)} (write PropertySet.Property)")
        ids = get("IDS")
        if props and not split_cell(ids):
            add("no-ids", f"{label}: {len(props)} propert(y/ies) but no IDS file")
        elif ids_dir is not None and not (ids_dir / ids).is_file():  # a file name may hold a comma
            lost = [f for f in split_cell(ids) if not (ids_dir / f).is_file()]
            if lost:
                add("ids-not-found", f"{label}: {', '.join(lost)} not in {ids_dir}")
        lod = get("LOD")
        if cols["LOD"] and lod and lod != "-" and not LOD.search(lod):
            add("lod-value", f"{label}: {lod!r}")
    if not rows:
        raise ValueError("the matrix has no rows")
    return {
        "file": str(path),
        "rows": rows,
        "columns": {k: v for k, v in cols.items() if v},
        "not_checked": [w for w in ("Property", "IDS", "LOD") if not cols[w]],
        "findings": findings,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("matrix", type=Path, help="LOIN matrix .csv")
    parser.add_argument("--ids-dir", type=Path, help="folder that holds the IDS files named in the matrix")
    parser.add_argument("--format", choices=["table", "json"], default="table")
    args = parser.parse_args(argv)
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    if not args.matrix.is_file():
        print(f"error: {args.matrix} not found", file=sys.stderr)
        return 2
    if args.ids_dir is not None and not args.ids_dir.is_dir():
        print(f"error: {args.ids_dir} is not a folder", file=sys.stderr)
        return 2
    try:
        info = check(args.matrix, args.ids_dir)
    except (OSError, ValueError, csv.Error) as exc:
        print(f"error: cannot read {args.matrix}: {exc}", file=sys.stderr)
        return 2
    for w in info["not_checked"]:
        print(f"warning: no {w} column found; {w} values not checked", file=sys.stderr)
    if args.format == "json":
        print(json.dumps(info, indent=2, ensure_ascii=False))
    else:
        print(f"{info['file']}: {info['rows']} row(s)")
        if info["not_checked"]:
            print(f"  not checked (no column): {', '.join(info['not_checked'])}")
        for f in info["findings"]:
            print(f"  [{f['rule']}] {f['detail']}")
        print(f"{len(info['findings'])} finding(s)")
    return 1 if info["findings"] else 0


if __name__ == "__main__":
    sys.exit(main())
