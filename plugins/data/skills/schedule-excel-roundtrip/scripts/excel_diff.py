# /// script
# requires-python = ">=3.10"
# dependencies = ["openpyxl>=3.1"]
# ///
"""Dry run of an Excel round trip: diff the exported workbook against the edited one.

Rows are matched by the key column (default ``UniqueId``) on every sheet the two
workbooks share. Reports, per sheet:

* changes: key, parameter, old value, new value (what an import would write);
* edits to read-only columns (``--read-only NAME``, which also matches ``NAME [unit]``, or a
  header ending in ``[RO]``);
* duplicate or empty keys in the edited workbook;
* repeated headers and cells without a header: those columns cannot be matched, so they are
  not compared;
* sheets with the key column that were renamed, deleted or added: matched by sheet name, so
  their rows are not compared;
* rows added in the edited workbook (keys that were not exported) and rows deleted;
* text that came back as a number (``'001'`` -> ``1``): Excel converts numeric-looking text
  and drops leading zeros, so Marks, room numbers and codes would be written back wrong.

Sheets without the key column (a parameter-identity sheet, notes) are skipped with a note on
stderr. Nothing is written to Revit; feed the change list to the import tool after review.
``--format csv`` is that change list, so it is refused (exit 1, nothing on stdout) while any
problem is open: a clean-looking CSV must never hide a read-only edit or a deleted row.

Examples::

    uv run scripts/excel_diff.py exported.xlsx edited.xlsx
    uv run scripts/excel_diff.py exported.xlsx edited.xlsx --read-only Family --read-only Area --format csv

Limits: cells are read with ``data_only=True``, i.e. the values Excel cached when it last
saved. A workbook written by a script and never opened in Excel has no cached values, so its
formula cells read as empty (shown as cleared values). Only ``.xlsx``/``.xlsm`` are read
(not ``.xls`` or ``.csv``). Data types and allowed values are not validated, and nothing is
written to Revit.

Exit codes: 0 no differences, 1 changes or problems found, 2 usage or input error.
"""

from __future__ import annotations

import argparse
import csv
import io
import json
import math
import re
import sys
from pathlib import Path
from typing import Any


class InputError(Exception):
    """Reported on stderr with exit code 2."""


class NoKeyColumn(InputError):
    """The sheet has no key column (skipped unless no sheet has one)."""


def base_name(column: str) -> str:
    """Parameter name without unit and flags: ``Area [m2] [RO]`` -> ``Area``."""
    return column.split(" [", 1)[0].split("[", 1)[0].strip()


def is_read_only(column: str, read_only: set[str]) -> bool:
    if column.upper().replace(" ", "").endswith("[RO]"):
        return True
    names = {r.strip().casefold() for r in read_only}
    return column.casefold() in names or base_name(column).casefold() in names


def load(path: Path) -> dict[str, list[list[Any]]]:
    from openpyxl import load_workbook

    if not path.is_file():
        raise InputError(f"{path} not found")
    try:
        wb = load_workbook(path, read_only=True, data_only=True)
    except Exception as exc:  # openpyxl raises several error types for non-xlsx files
        raise InputError(f"cannot read {path}: {exc}") from exc
    try:
        return {ws.title: [list(r) for r in ws.iter_rows(values_only=True)] for ws in wb.worksheets}
    finally:
        wb.close()


def norm(value: Any) -> Any:
    if value is None:
        return None
    if isinstance(value, str):
        value = value.strip()
        return value or None
    return value


def same(a: Any, b: Any) -> bool:
    a, b = norm(a), norm(b)
    if isinstance(a, (int, float)) and isinstance(b, (int, float)) and not isinstance(a, bool):
        return math.isclose(float(a), float(b), rel_tol=1e-9, abs_tol=1e-9)
    return a == b


NUMERIC_TEXT = re.compile(r"^[+-]?\d+([.,]\d+)?$")


def text_became_number(before: Any, after: Any) -> bool:
    """'001' exported as text, 1 returned as a number: Excel converted it."""
    return (
        isinstance(before, str)
        and bool(NUMERIC_TEXT.match(before.strip()))
        and isinstance(after, (int, float))
        and not isinstance(after, bool)
    )


NO_HEADER = "(no header, column "


def header_labels(rows: list[list[Any]], header_row: int) -> list[str]:
    """Header texts; a column that holds data under an empty header is named by its letter."""
    from openpyxl.utils import get_column_letter

    body = rows[header_row:]
    labels = [str(h).strip() if h is not None else "" for h in rows[header_row - 1]]
    width = max([len(labels), *(len(row) for row in body)])
    labels += [""] * (width - len(labels))
    for i, label in enumerate(labels):
        if not label and any(i < len(row) and norm(row[i]) is not None for row in body):
            labels[i] = f"{NO_HEADER}{get_column_letter(i + 1)})"
    return labels


def has_key(rows: list[list[Any]], key: str, header_row: int) -> bool:
    return len(rows) >= header_row and key in header_labels(rows, header_row)


def table(rows: list[list[Any]], key: str, header_row: int, sheet: str) -> tuple[list[str], dict, list[dict]]:
    if len(rows) < header_row:
        return [], {}, []
    header = header_labels(rows, header_row)
    if key not in header:
        raise NoKeyColumn(f"sheet {sheet!r} has no key column {key!r} in row {header_row}")
    k = header.index(key)
    records: dict[str, dict[str, Any]] = {}
    problems: list[dict] = []
    repeated = {h for h in header if h and header.count(h) > 1}
    for name in sorted(repeated):
        problems.append(
            {
                "sheet": sheet,
                "key": "",
                "parameter": name,
                "problem": f"header used by {header.count(name)} columns; they were not compared",
            }
        )
    for n, row in enumerate(rows[header_row:], start=header_row + 1):
        if all(norm(v) is None for v in row):
            continue
        ident = norm(row[k] if k < len(row) else None)
        if ident is None:
            problems.append({"sheet": sheet, "key": "", "parameter": key, "problem": f"row {n} has no key"})
            continue
        ident = str(ident)
        if ident in records:
            problems.append(
                {"sheet": sheet, "key": ident, "parameter": key, "problem": f"duplicate key (row {n})"}
            )
            continue
        records[ident] = {h: (row[i] if i < len(row) else None) for i, h in enumerate(header) if h}
    return header, records, problems


def compare(
    old: dict[str, list[list[Any]]],
    new: dict[str, list[list[Any]]],
    key: str,
    read_only: set[str],
    header_row: int,
) -> tuple[list[dict], list[dict]]:
    changes: list[dict] = []
    problems: list[dict] = []
    shared = [s for s in old if s in new]
    if not shared:
        raise InputError("the two workbooks share no sheet name")
    compared = 0
    for sheet in old:
        if sheet not in new and has_key(old[sheet], key, header_row):
            text = "sheet missing (renamed or deleted); its rows were not compared"
            problems.append({"sheet": sheet, "key": "", "parameter": key, "problem": text})
    for sheet in new:
        if sheet not in old and has_key(new[sheet], key, header_row):
            text = "sheet not in export (renamed or added); its rows were not compared"
            problems.append({"sheet": sheet, "key": "", "parameter": key, "problem": text})
    for sheet in shared:
        try:
            header_a, a, probs_a = table(old[sheet], key, header_row, sheet)
        except NoKeyColumn as exc:
            print(f"note: {exc}; sheet skipped", file=sys.stderr)
            continue
        header_b, b, probs_b = table(new[sheet], key, header_row, sheet)
        compared += 1
        problems += [p | {"problem": "exported: " + p["problem"]} for p in probs_a] + probs_b
        for col in sorted(set(header_a) - set(header_b) - {""}):
            problems.append({"sheet": sheet, "key": "", "parameter": col, "problem": "column removed"})
        for col in sorted(set(header_b) - set(header_a) - {""}):
            problems.append(
                {"sheet": sheet, "key": "", "parameter": col, "problem": "column added (not imported)"}
            )
        for ident in sorted(set(b) - set(a)):
            problems.append({"sheet": sheet, "key": ident, "parameter": key, "problem": "row not in export"})
        for ident in sorted(set(a) - set(b)):
            problems.append({"sheet": sheet, "key": ident, "parameter": key, "problem": "row deleted"})
        columns = [
            h
            for h in header_a
            if h and h != key and h in header_b and header_a.count(h) == header_b.count(h) == 1
        ]
        for ident in sorted(set(a) & set(b)):
            for col in columns:
                before, after = a[ident].get(col), b[ident].get(col)
                if same(before, after):
                    continue
                if col.startswith(NO_HEADER):
                    problems.append(
                        {
                            "sheet": sheet,
                            "key": ident,
                            "parameter": col,
                            "problem": f"edited, but the column has no header: {before!r} -> {after!r}",
                        }
                    )
                    continue
                if text_became_number(before, after):
                    problems.append(
                        {
                            "sheet": sheet,
                            "key": ident,
                            "parameter": col,
                            "problem": f"text became a number: {before!r} -> {after!r} "
                            "(format the column as Text in Excel and re-enter)",
                        }
                    )
                    continue
                if is_read_only(col, read_only):
                    problems.append(
                        {
                            "sheet": sheet,
                            "key": ident,
                            "parameter": col,
                            "problem": f"read-only edited: {before!r} -> {after!r}",
                        }
                    )
                    continue
                changes.append(
                    {"sheet": sheet, "key": ident, "parameter": col, "old": norm(before), "new": norm(after)}
                )
    if not compared:
        raise InputError(f"no shared sheet has the key column {key!r} in row {header_row}")
    return changes, problems


def render(changes: list[dict], problems: list[dict], fmt: str) -> str:
    if fmt == "json":
        return json.dumps({"changes": changes, "problems": problems}, indent=2, default=str)
    if fmt == "csv":
        buf = io.StringIO()
        writer = csv.DictWriter(
            buf, fieldnames=["sheet", "key", "parameter", "old", "new"], lineterminator="\n"
        )
        writer.writeheader()
        writer.writerows(changes)
        return buf.getvalue()
    lines = [f"{len(changes)} change(s), {len(problems)} problem(s)"]
    counts: dict[tuple[str, str], int] = {}
    for c in changes:
        counts[(c["sheet"], c["parameter"])] = counts.get((c["sheet"], c["parameter"]), 0) + 1
    lines += [f"  {sheet} / {param}: {n}" for (sheet, param), n in sorted(counts.items())]
    if changes:
        lines += ["", "Changes:"] + [
            f"  {c['sheet']}  {c['key']}  {c['parameter']}: {c['old']!r} -> {c['new']!r}" for c in changes
        ]
    if problems:
        lines += ["", "Problems:"] + [
            f"  {p['sheet']}  {p['key']}  {p['parameter']}: {p['problem']}" for p in problems
        ]
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description=__doc__.splitlines()[0],
        epilog="Example: excel_diff.py exported.xlsx edited.xlsx --read-only Family --format csv. "
        "Exit codes: 0 no differences, 1 changes or problems, 2 bad input.",
    )
    parser.add_argument("exported", type=Path, help="workbook as exported from Revit")
    parser.add_argument("edited", type=Path, help="workbook after editing")
    parser.add_argument("--key", default="UniqueId", help="key column header (default UniqueId)")
    parser.add_argument("--read-only", action="append", default=[], metavar="COLUMN", help="repeatable")
    parser.add_argument("--header-row", type=int, default=1, help="row number of the headers (default 1)")
    parser.add_argument("--format", choices=["table", "csv", "json"], default="table")
    args = parser.parse_args(argv)
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")

    if args.header_row < 1:
        print("error: --header-row must be 1 or more", file=sys.stderr)
        return 2
    try:
        changes, problems = compare(
            load(args.exported), load(args.edited), args.key, set(args.read_only), args.header_row
        )
    except InputError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    if args.format == "csv" and problems:
        print(
            f"error: {len(problems)} problem(s) (such as read-only edits, duplicate keys or headers,"
            " deleted rows or sheets); no CSV written. Review them with --format table, fix the workbook,"
            " then re-run.",
            file=sys.stderr,
        )
        return 1
    print(render(changes, problems, args.format))
    return 1 if changes or problems else 0


if __name__ == "__main__":
    sys.exit(main())
