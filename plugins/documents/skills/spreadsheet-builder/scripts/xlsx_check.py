# /// script
# requires-python = ">=3.10"
# dependencies = ["openpyxl>=3.1"]
# ///
"""Check an Excel workbook (.xlsx/.xlsm) for the mistakes that break spreadsheets.

Findings:
  error-value            cells showing #REF!, #DIV/0!, #VALUE!, #N/A, #NAME?, #NUM!, #NULL!,
                         or a newer error (#SPILL!, #CALC!, #FIELD!, #BLOCKED!, #CONNECT!,
                         #BUSY!, #UNKNOWN!, #PYTHON!, #GETTING_DATA)
  broken-reference       formulas that contain #REF!
  broken-name            a defined name that points at #REF!
  external-link          formulas that point to another workbook, or a stored external link
  very-hidden-sheet      a sheet only VBA can show (hidden sheets are noted on stderr)
  constant-in-formulas   a typed number in a column or row that is otherwise formulas
  inconsistent-formula   a formula that differs from the pattern of its column or its row
                         (formulas copied down or across)
  hardcoded-constant     a number other than 0 or 1 used in arithmetic or a comparison inside
                         a formula (=A2*1.1): put assumptions in a labelled input cell.
                         Function arguments such as ROUND(x,2) and text in quotes are ignored.
                         A formula copied down or across is reported once, with its cell
                         range. --allow-constants 12,100,1000 accepts conversion factors
  not-calculated         no formula cell has a cached value (the workbook was written by a
                         library such as openpyxl and never recalculated): error values cannot
                         be checked. Recalculate first, or pass --structure-only to accept a
                         check of the formulas alone (still warned on stderr)

Array and dynamic-array formulas are checked like ordinary formulas. The script has no
calculation engine: it cannot find circular references or check that a result is right.
It does not read .xls, .xlsb or .ods, nor conditional formats, data validation or pivots. An unknown --sheet
name is an input error (exit 2).

Cached values exist only after the workbook was saved by Excel or LibreOffice, or
recalculated. Without them a formula such as =A2/0 shows no error here.

Examples::

    uv run scripts/xlsx_check.py budget.xlsx
    uv run scripts/xlsx_check.py model.xlsx --sheet Calc --format json

Exit codes: 0 no findings, 1 findings, 2 usage or read error.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from collections import Counter, defaultdict
from pathlib import Path

# Classic errors plus those of dynamic arrays, data types, linked data and Python in Excel
# (Microsoft support pages, last verified: 2026-12-17).
ERRORS = {
    "#REF!", "#DIV/0!", "#VALUE!", "#N/A", "#NAME?", "#NUM!", "#NULL!",
    "#SPILL!", "#CALC!", "#FIELD!", "#BLOCKED!", "#CONNECT!", "#BUSY!", "#UNKNOWN!", "#PYTHON!",
    "#GETTING_DATA",
}  # fmt: skip
# A sheet prefix (Sheet!, 'Sheet name'!) is matched first and kept as is, so sheet names such
# as FY2024 or Q1 are not read as cells. A cell reference must not touch a name character on
# either side, so defined names such as RATE2024 and functions such as LOG10( are left alone.
REF = re.compile(
    r"(?P<sheet>'(?:[^']|'')+'!|[\w.]+!)"
    r"|(?<![\w.$])(?P<abs_col>\$?)(?P<col>[A-Z]{1,3})(?P<abs_row>\$?)(?P<row>\d+)(?![\w(!\[])"
)
STRING = re.compile(r'"[^"]*"')
EXTERNAL = re.compile(r"\[[^\]]+\.xls[xmb]?\]|\[\d+\]", re.IGNORECASE)
SHEET_PREFIX = re.compile(r"'(?:[^']|'')+'!|[\w.]+!")
NUMBER = re.compile(r"(?<![\w.$:])\d+(?:\.\d+)?(?:E[+-]?\d+)?%?(?![\w.(:!])", re.IGNORECASE)
OPERATORS = "+-*/^<>="
MIN_PATTERN = 3  # formulas needed in a column before a pattern is trusted


def col_index(letters: str) -> int:
    n = 0
    for ch in letters:
        n = n * 26 + ord(ch) - 64
    return n


def relative(formula: str, row: int, col: int) -> str:
    """Rewrite A1 references relative to the cell (like R1C1), so copied formulas compare equal."""
    body = STRING.sub('""', formula)

    def repl(m: re.Match) -> str:
        if m.group("sheet"):
            return m.group("sheet")
        c = m["col"] if m["abs_col"] else f"C[{col_index(m['col']) - col}]"
        r = m["row"] if m["abs_row"] else f"R[{int(m['row']) - row}]"
        return f"{r}{c}"

    return REF.sub(repl, body)


def hardcoded_constants(formula: str) -> list[str]:
    """Numbers used as an operand of an arithmetic or comparison operator (not 0 or 1)."""
    body = SHEET_PREFIX.sub("S!", STRING.sub('""', formula))
    found = []
    for m in NUMBER.finditer(body):
        before = body[: m.start()].rstrip()[-1:]
        after = body[m.end() :].lstrip()[:1]
        if not (before and before in OPERATORS) and not (after and after in OPERATORS):
            continue
        if before == "-" and body[: m.start()].rstrip()[:-1].rstrip()[-1:] in ("", "(", ","):
            if not (after and after in OPERATORS):
                continue  # a negative function argument such as ROUND(x,-2)
        try:
            value = float(m.group().rstrip("%"))
        except ValueError:
            continue
        if value not in (0.0, 1.0):
            found.append(m.group())
    return found


class SheetError(ValueError):
    """An unknown --sheet name."""


def formula_text(value) -> str | None:
    """The formula of a cell, also for openpyxl ArrayFormula objects; None for values."""
    text = getattr(value, "text", value)  # ArrayFormula keeps the formula in .text
    if isinstance(text, str) and text.startswith("="):
        return text
    return None


def block_findings(groups: dict, axis: str) -> list[tuple[str, object, str]]:
    """Compare each formula with the dominant pattern of its column or row."""
    out = []
    pos = (lambda c: c.row) if axis == "column" else (lambda c: c.column)
    for entries in groups.values():
        formulas = [pattern for _, pattern in entries if pattern is not None]
        if len(formulas) < MIN_PATTERN:
            continue
        common, count = Counter(formulas).most_common(1)[0]
        if count < MIN_PATTERN or count < len(formulas) / 2:
            continue
        where = [pos(c) for c, p in entries if p == common]
        first, last = min(where), max(where)
        for cell, pattern in entries:
            if not first <= pos(cell) <= last:
                continue  # headers, inputs or totals outside the formula block
            if pattern is None:
                detail = f"typed value {cell.value} among formulas ({axis})"
                out.append(("constant-in-formulas", cell, detail))
            elif pattern != common:
                detail = f"{formula_text(cell.value)} ({axis} pattern differs)"
                out.append(("inconsistent-formula", cell, detail))
    return out


def check(
    path: Path,
    sheets: list[str] | None,
    stats: dict | None = None,
    allowed: set[float] | None = None,
) -> list[dict]:
    from openpyxl import load_workbook

    wb_f = load_workbook(path, data_only=False)
    wb_v = load_workbook(path, data_only=True)
    findings: list[dict] = []
    seen: set[tuple[str, str, str]] = set()
    unknown = [s for s in sheets or [] if s not in wb_f.sheetnames]
    if unknown:
        raise SheetError(f"no sheet named {', '.join(unknown)} (sheets: {', '.join(wb_f.sheetnames)})")

    def add(rule: str, sheet: str, where: str, detail: str) -> None:
        if (rule, sheet, where) not in seen:
            seen.add((rule, sheet, where))
            findings.append({"rule": rule, "sheet": sheet, "cell": where, "detail": detail})

    # workbook-level: defined names pointing at #REF!, links to other files, very hidden sheets
    names = list(wb_f.defined_names.items())
    for ws in wb_f.worksheets:
        names += [(f"{ws.title}!{k}", v) for k, v in ws.defined_names.items()]
    for name, dn in names:
        if "#REF!" in (dn.attr_text or ""):
            add("broken-name", "*", name, f"defined name {name} = {dn.attr_text}")
    for link in getattr(wb_f, "_external_links", []):
        target = getattr(getattr(link, "file_link", None), "Target", None) or "another workbook"
        add("external-link", "*", "*", f"workbook keeps a link to {target}")
    for ws in wb_f.worksheets:
        if ws.sheet_state == "veryHidden":
            add("very-hidden-sheet", "*", "*", f"sheet {ws.title} is very hidden (only VBA can show it)")
        elif ws.sheet_state == "hidden":
            print(f"note: sheet {ws.title} is hidden", file=sys.stderr)

    n_formulas = n_cached = 0
    for ws in wb_f.worksheets:
        if sheets and ws.title not in sheets:
            continue
        values = wb_v[ws.title]
        columns: dict[int, list] = defaultdict(list)
        rows: dict[int, list] = defaultdict(list)
        constant_groups: dict[str, list] = defaultdict(list)
        for row in ws.iter_rows():
            for cell in row:
                v = formula_text(cell.value)
                cached = values[cell.coordinate].value
                if isinstance(cached, str) and cached.strip().upper() in ERRORS:
                    add("error-value", ws.title, cell.coordinate, cached)
                if v is not None:
                    n_formulas += 1
                    if cached is not None:
                        n_cached += 1
                    if "#REF!" in v:
                        add("broken-reference", ws.title, cell.coordinate, v)
                    if EXTERNAL.search(v):
                        add("external-link", ws.title, cell.coordinate, v)
                    pattern = relative(v[1:], cell.row, cell.column)
                    constants = [
                        c for c in hardcoded_constants(v[1:]) if not allowed or number(c) not in allowed
                    ]
                    if constants:
                        constant_groups[pattern].append((cell, v, constants))
                    columns[cell.column].append((cell, pattern))
                    rows[cell.row].append((cell, pattern))
                elif isinstance(cell.value, (int, float)) and not isinstance(cell.value, bool):
                    columns[cell.column].append((cell, None))
                    rows[cell.row].append((cell, None))
        # one finding per copied formula: =A2*2 ... =A7*2 (or across a row) is one assumption
        for group in constant_groups.values():
            first, formula, constants = group[0]
            where = first.coordinate if len(group) == 1 else f"{first.coordinate}:{group[-1][0].coordinate}"
            copies = f", {len(group)} cells" if len(group) > 1 else ""
            detail = f"{formula} (constants: {', '.join(constants)}{copies})"
            add("hardcoded-constant", ws.title, where, detail)
        for rule, cell, detail in block_findings(columns, "column") + block_findings(rows, "row"):
            add(rule, ws.title, cell.coordinate, detail)
    if stats is not None:
        stats.update(formulas=n_formulas, cached=n_cached)
    return findings


def number(text: str) -> float | None:
    try:
        value = float(text.rstrip("%"))
    except ValueError:
        return None
    return value / 100 if text.endswith("%") else value


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("workbook", type=Path)
    parser.add_argument("--sheet", action="append", help="check only this sheet (repeatable)")
    parser.add_argument("--format", choices=["table", "json"], default="table")
    parser.add_argument(
        "--allow-constants",
        default="",
        metavar="LIST",
        help="numbers accepted inside formulas, comma-separated (e.g. 12,100,1000,365)",
    )
    parser.add_argument(
        "--structure-only",
        action="store_true",
        help="accept a workbook without cached values: check formulas only, not error values",
    )
    args = parser.parse_args(argv)
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    if not args.workbook.is_file() or args.workbook.suffix.lower() not in (".xlsx", ".xlsm"):
        print(f"error: {args.workbook} is not an existing .xlsx/.xlsm file", file=sys.stderr)
        return 2
    stats: dict = {}
    try:
        allowed = {float(x) for x in args.allow_constants.split(",") if x.strip()}
    except ValueError:
        print(f"error: --allow-constants needs numbers, got {args.allow_constants!r}", file=sys.stderr)
        return 2
    try:
        findings = check(args.workbook, args.sheet, stats, allowed)
    except SheetError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    except Exception as exc:  # zip, XML or openpyxl errors
        print(f"error: cannot read {args.workbook}: {exc}", file=sys.stderr)
        return 2
    formulas, cached = stats.get("formulas", 0), stats.get("cached", 0)
    if formulas and not cached:
        msg = (
            f"{formulas} formula(s) have no cached values; error values (#DIV/0!, #REF!, ...) "
            "were not checked. Recalculate (open and save in Excel or LibreOffice) and run again"
        )
        print(f"warning: {msg}", file=sys.stderr)
        if not args.structure_only:
            findings.insert(0, {"rule": "not-calculated", "sheet": "*", "cell": "*", "detail": msg})
    elif formulas and cached < formulas:
        print(
            f"warning: {formulas - cached} of {formulas} formula(s) have no cached value "
            "(empty results, or not recalculated); their error values were not checked",
            file=sys.stderr,
        )
    if args.format == "json":
        print(json.dumps({"file": str(args.workbook), "findings": findings}, indent=2))
    else:
        for f in findings:
            print(f"  [{f['rule']}] {f['sheet']}!{f['cell']}: {f['detail']}")
        print(f"{len(findings)} finding(s) in {args.workbook}")
    return 1 if findings else 0


if __name__ == "__main__":
    sys.exit(main())
