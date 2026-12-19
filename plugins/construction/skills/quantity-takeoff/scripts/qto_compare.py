# /// script
# requires-python = ">=3.10"
# dependencies = []
# ///
"""Compare two quantity takeoff CSVs (two model revisions) item by item.

Both files come from ``qto_from_ifc.py --csv`` (or any CSV with key columns and numeric
quantity columns). Rows are matched on ``--key`` (default ``class,type,storey``); every
numeric column except the key and the ``count_missing`` / ``missing_*`` columns is
compared: old value, new value, change and percent change. A change above
``--tolerance`` percent (default 3) is flagged ``over-tolerance``; rows only in one file
are ``new`` or ``removed``. The output is sorted by the size of the percent change, so the
items a quantity surveyor must explain come first.

Numbers use a decimal point (the format ``qto_from_ifc.py`` writes). A cell in a quantity
column that has text but is not a number (``12,5``, ``n/a``) stops the run and is named;
columns without any number are left out, with a warning. Elements counted in
``count_missing`` / ``missing_*`` are warned about: both totals are short by them. Text files may be
UTF-8 (with or without BOM), UTF-16 with BOM, or cp1252.

Examples::

    uv run scripts/qto_compare.py qto-rev1.csv qto-rev2.csv
    uv run scripts/qto_compare.py qto-rev1.csv qto-rev2.csv --key class,type --tolerance 5 --format csv

Exit codes: 0 no item over tolerance, new or removed; 1 some are; 2 usage or input error.
"""

from __future__ import annotations

import argparse
import csv
import io
import json
import math
import re
import sys
import unicodedata
from pathlib import Path


def read_text(path: Path) -> str:
    """UTF-8 (BOM or not), UTF-16 with BOM, else cp1252; NFC. ValueError when undecodable."""
    raw = path.read_bytes()
    if raw[:2] in (b"\xff\xfe", b"\xfe\xff"):
        text = raw.decode("utf-16")
    else:
        try:
            text = raw.decode("utf-8-sig")
        except UnicodeDecodeError:
            try:
                text = raw.decode("cp1252")
            except UnicodeDecodeError as exc:
                raise ValueError(f"{path}: cannot decode as UTF-8, UTF-16 or cp1252") from exc
    return unicodedata.normalize("NFC", text)


GROUP_COLUMNS = {"class", "type", "storey", "qto"}  # text columns of qto_from_ifc.py


def number(text: str | None) -> float | None:
    """A finite float or None for an empty cell; ValueError for any other text."""
    text = (text or "").strip()
    if not text:
        return None
    value = float(text)
    if not math.isfinite(value):
        raise ValueError(text)
    return value


def is_quantity(column: str, rows: list[dict]) -> bool:
    """A column with an SI suffix, or with at least one cell made of digits (12,5 included)."""
    return (
        column == "count"
        or re.search(r"_(m|m2|m3|kg)$", column) is not None
        or any(re.fullmatch(r"[-+]?\d[\d.,\s]*([eE][-+]?\d+)?", (r.get(column) or "").strip()) for r in rows)
    )


def load(path: Path, key: list[str]) -> tuple[dict[tuple, dict[str, float]], list[str]]:
    rows = list(csv.DictReader(io.StringIO(read_text(path), newline="")))
    if not rows:
        raise ValueError(f"{path} has no rows")
    missing = [k for k in key if k not in rows[0]]
    if missing:
        raise ValueError(f"{path} has no column {', '.join(missing)} (columns: {', '.join(rows[0])})")
    columns = [
        c for c in rows[0] if c and c not in key and c != "count_missing" and not c.startswith("missing_")
    ]
    columns = [c for c in columns if c not in GROUP_COLUMNS]
    text = [c for c in columns if not is_quantity(c, rows)]
    if text:
        print(f"warning: {path}: no numbers in {', '.join(text)}: not compared", file=sys.stderr)
        columns = [c for c in columns if c not in text]
    for c in (c for c in rows[0] if c and (c == "count_missing" or c.startswith("missing_"))):
        short = sum(number(row.get(c)) or 0 for row in rows)
        if short:
            print(
                f"warning: {path}: {c}: {short:g} element(s) without quantities, totals are short",
                file=sys.stderr,
            )
    table: dict[tuple, dict[str, float]] = {}
    for n, row in enumerate(rows, start=2):
        item = tuple((row.get(k) or "").strip() for k in key)
        values = table.setdefault(item, {})
        for c in columns:
            try:
                v = number(row.get(c))
            except ValueError as exc:
                raise ValueError(f"{path} line {n}, column {c}: {row[c]!r} is not a number") from exc
            if v is not None:
                values[c] = values.get(c, 0.0) + v
    return table, columns


def compare(old: dict, new: dict, key: list[str], tolerance: float) -> list[dict]:
    changes = []
    for item in sorted(set(old) | set(new)):
        before, after = old.get(item, {}), new.get(item, {})
        status = "new" if item not in old else "removed" if item not in new else "changed"
        for column in sorted(set(before) | set(after)):
            v0, v1 = before.get(column, 0.0), after.get(column, 0.0)
            if status == "changed" and abs(v1 - v0) <= 1e-9 * max(1.0, abs(v0)):
                continue
            percent = round(100.0 * (v1 - v0) / v0, 2) if v0 else None
            flag = ""
            if status == "changed" and (percent is None or abs(percent) > tolerance):
                flag = "over-tolerance"
            changes.append(
                dict(zip(key, item, strict=True))
                | {
                    "quantity": column,
                    "before": v0,
                    "after": v1,
                    "change": round(v1 - v0, 6),
                    "percent": percent,
                    "status": status,
                    "flag": flag,
                }
            )
    return sorted(changes, key=lambda c: -(abs(c["percent"]) if c["percent"] is not None else math.inf))


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("old", type=Path, help="takeoff CSV of the earlier revision")
    parser.add_argument("new", type=Path, help="takeoff CSV of the later revision")
    parser.add_argument("--key", default="class,type,storey", help="columns that identify an item")
    parser.add_argument("--tolerance", type=float, default=3.0, help="percent change to flag (default 3)")
    parser.add_argument("--format", choices=["table", "json", "csv"], default="table")
    try:
        args = parser.parse_args(argv)
    except SystemExit as exc:
        return int(exc.code or 0)
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    key = [k.strip() for k in args.key.split(",") if k.strip()]
    for p in (args.old, args.new):
        if not p.is_file():
            print(f"error: {p} not found", file=sys.stderr)
            return 2
    if not key or args.tolerance < 0:
        print("error: --key needs at least one column and --tolerance must be >= 0", file=sys.stderr)
        return 2
    try:
        old, old_cols = load(args.old, key)
        new, new_cols = load(args.new, key)
    except (OSError, ValueError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    if set(old_cols) != set(new_cols):
        print(
            f"warning: quantity columns differ: {sorted(set(old_cols) ^ set(new_cols))} "
            "(exported with other settings?)",
            file=sys.stderr,
        )
    changes = compare(old, new, key, args.tolerance)
    flagged = [c for c in changes if c["flag"] or c["status"] != "changed"]
    fields = [*key, "quantity", "before", "after", "change", "percent", "status", "flag"]
    if args.format == "json":
        print(json.dumps({"key": key, "tolerance": args.tolerance, "changes": changes}, indent=2))
    elif args.format == "csv":
        writer = csv.DictWriter(sys.stdout, fieldnames=fields, lineterminator="\n")
        writer.writeheader()
        writer.writerows(changes)
    else:
        print(" | ".join(fields))
        for c in changes:
            print(" | ".join("" if c[f] is None else str(c[f]) for f in fields))
        print(f"{len(flagged)} item(s) new, removed or over {args.tolerance} %")
    return 1 if flagged else 0


if __name__ == "__main__":
    sys.exit(main())
