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
  ids-not-found     with --ids-dir: the named IDS file does not exist there
  duplicate-row     the same Element, Classification and Stage twice
  lod-value         a LOD cell without a VDCForum (formerly BIMForum) value
                    (100, 200, 250, 300, 350, 400, 500)

Columns are matched by the start of the header, ignoring case ("Supplier (actor)" is the
Supplier column). Standard library only; comma, semicolon or tab separated; UTF-8 (with or
without BOM), UTF-16 or cp1252.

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
LOD = re.compile(r"\b(100|200|250|300|350|400|500)\b")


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
    return next((h for h in header if h.strip().casefold().startswith(word.casefold())), None)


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
        row = {k: (v or "").strip() for k, v in row.items() if k}
        if not any(row.values()):
            continue
        rows += 1

        def get(word: str, row: dict = row) -> str:
            return row.get(cols[word], "") if cols[word] else ""

        label = f"row {line} ({get('Element') or '?'}, {get('Stage') or '?'})"
        empty = [w for w in REQUIRED if cols[w] and not get(w)]
        if empty:
            add("empty-required", f"{label}: {', '.join(empty)}")
        ident = (get("Element").casefold(), get("Classification").casefold(), get("Stage").casefold())
        if ident in seen:
            add("duplicate-row", f"{label}: same as row {seen[ident]}")
        seen.setdefault(ident, line)
        props = [p.strip() for p in re.split(r"[,;\n]", get("Property")) if p.strip() and p.strip() != "-"]
        bad = [p for p in props if not PROPERTY.match(p)]
        if bad:
            add("property-name", f"{label}: {', '.join(bad)} (write PropertySet.Property)")
        ids = get("IDS")
        if props and (not ids or ids == "-"):
            add("no-ids", f"{label}: {len(props)} propert(y/ies) but no IDS file")
        elif ids and ids != "-" and ids_dir is not None and not (ids_dir / ids).is_file():
            add("ids-not-found", f"{label}: {ids} not in {ids_dir}")
        lod = get("LOD")
        if cols["LOD"] and lod and lod != "-" and not LOD.search(lod):
            add("lod-value", f"{label}: {lod!r}")
    if not rows:
        raise ValueError("the matrix has no rows")
    return {
        "file": str(path),
        "rows": rows,
        "columns": {k: v for k, v in cols.items() if v},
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
    if args.format == "json":
        print(json.dumps(info, indent=2, ensure_ascii=False))
    else:
        print(f"{info['file']}: {info['rows']} row(s)")
        for f in info["findings"]:
            print(f"  [{f['rule']}] {f['detail']}")
        print(f"{len(info['findings'])} finding(s)")
    return 1 if info["findings"] else 0


if __name__ == "__main__":
    sys.exit(main())
