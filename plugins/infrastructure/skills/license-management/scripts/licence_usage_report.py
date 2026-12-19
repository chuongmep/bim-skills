# /// script
# requires-python = ">=3.10"
# dependencies = []
# ///
"""Monthly licence check from the licence register (CSV) and, optionally, a usage export.

From the register (columns of assets/licence-register.csv) it flags:

* ``over-assigned``   more seats assigned than the contract quantity
* ``reminder-due``    a renewal reminder date falls within ``--within`` days
* ``notice-closing``  an auto-renewing line whose notice deadline (term_end minus
                      notice_period_days) falls within ``--within`` days or has passed
                      before term_end
* ``term-passed``     term_end is in the past: the line was renewed or ended, but not updated
* ``unreadable-date`` / ``unreadable-value``  a cell with text that is not a date, number or yes/no

With ``--usage`` (such as an Autodesk seat usage export) it also lists ``idle`` users: last use
older than ``--idle-days`` (or never used). The latest row per user and product decides. A last
use that cannot be read is ``unreadable-date``, never ``idle``.

Dates may be ISO (``2026-12-01``), ``1 Dec 2026`` or slash/dot dates. ``--date-format auto`` (the
default) infers DD/MM or MM/DD per file from unambiguous dates such as ``31/12/2026``; when every
slash date is ambiguous (``12/01/2026``) each one is reported as unreadable instead of guessed:
pass ``--date-format dmy`` or ``mdy``. Mixed DD/MM and MM/DD dates are an input error.

Exit 0 nothing to act on, 1 something to act on, 2 usage or input error.

    uv run licence_usage_report.py licence-register.csv
    uv run licence_usage_report.py licence-register.csv --usage seat-usage.csv --idle-days 45
    uv run licence_usage_report.py reg.csv --usage export.csv --usage-columns "user=Email"
"""

from __future__ import annotations

import argparse
import csv
import io
import json
import re
import sys
import unicodedata
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

REGISTER_REQUIRED = ("vendor", "product", "quantity", "term_end")
USAGE_DEFAULTS = {
    "user": ("user", "email", "user email", "name"),
    "product": ("product", "product name"),
    "last_used": ("last_used", "last used", "last_access", "last access", "last access date"),
}


class InputError(Exception):
    pass


# --- shared CSV and date helpers: identical in every CSV script of this plugin ---------------

BLANK = {"", "-", "n/a", "na", "n.a.", "none"}
PLACEHOLDER = BLANK | {"tbd", "tbc", "unknown", "unassigned", "?"}
MONTHS = "january february march april may june july august september october november december".split()
YEAR_FIRST = re.compile(r"(\d{4})([-/.])(\d{1,2})\2(\d{1,2})(?!\d)|(\d{4})(\d\d)(\d\d)(?!\d)")
YEAR_LAST = re.compile(r"(\d{1,2})([-/.])(\d{1,2})\2(\d{4}|\d{2})(?!\d)")
DAY_MONTH = re.compile(r"(\d{1,2})[ -]([a-z]{3,9})\.?,?[ -](\d{4}|\d{2})(?!\d)", re.I)
MONTH_DAY = re.compile(r"([a-z]{3,9})\.? (\d{1,2}),? (\d{4})(?!\d)", re.I)
WEEKDAY = re.compile(r"(?:mon|tue|wed|thu|fri|sat|sun)[a-z]*,? +", re.I)
CLOCK = re.compile(
    r"(?:[T ,]+(\d{1,2}):(\d\d)(?::(\d\d)(?:\.\d+)?)?\s*([ap]\.?m\.?)?)?"
    r"\s*(z|utc|gmt|[+-]\d\d(?::?\d\d)?)?",
    re.I,
)


class AmbiguousDate(ValueError):
    pass


def clean_rows(reader: csv.DictReader, path: Path) -> list[dict[str, str]]:
    """Rows with lower-case headers and stripped cells; empty rows dropped."""
    rows = []
    for row in reader:
        extra = row.pop(None, None) or []
        if any(cell.strip() for cell in extra):
            raise InputError(
                f"{path} line {reader.line_num}: more cells than the header; quote cells that contain commas"
            )
        cells = {(k or "").strip().lower(): (v or "").strip() for k, v in row.items()}
        if any(cells.values()):
            rows.append(cells)
    return rows


def date_order(values: list[str], requested: str) -> str | None:
    """``dmy`` or ``mdy`` as requested or as the unambiguous dates show; None when nothing shows it."""
    if requested != "auto":
        return requested
    orders = set()
    for value in values:
        m = YEAR_LAST.match(WEEKDAY.sub("", value.strip(), count=1))
        if m:
            first, second = int(m[1]), int(m[3])
            if first > 12 >= second:
                orders.add("dmy")
            elif second > 12 >= first:
                orders.add("mdy")
    if len(orders) > 1:
        raise InputError("mixed DD/MM and MM/DD dates; pass --date-format dmy or --date-format mdy")
    return orders.pop() if orders else None


def month_number(name: str) -> int:
    key = name.lower()
    for number_, full in enumerate(MONTHS, 1):
        if key in (full, full[:3]) or (key == "sept" and number_ == 9):
            return number_
    raise ValueError(name)


def parse_offset(text: str) -> timezone:
    digits = text[1:].replace(":", "").ljust(4, "0")
    offset = timedelta(hours=int(digits[:2]), minutes=int(digits[2:]))
    return timezone(-offset if text[0] == "-" else offset)


def parse_moment(value: str, order: str | None = None) -> datetime | None:
    """A date or date-time; None for an empty cell, ValueError for text that cannot be read."""
    text = re.sub(r"\s+", " ", value).strip()
    if text.lower() in BLANK:
        return None
    body = WEEKDAY.sub("", text, count=1)
    try:
        if m := YEAR_FIRST.match(body):
            year, month, day = (int(g) for g in (m.group(1, 3, 4) if m[1] else m.group(5, 6, 7)))
        elif m := YEAR_LAST.match(body):
            first, second, year = int(m[1]), int(m[3]), int(m[4])
            if order is None and first != second and first <= 12 and second <= 12:
                raise AmbiguousDate(f"{value!r} is ambiguous (DD/MM or MM/DD): pass --date-format dmy or mdy")
            month_first = order == "mdy" or (order is None and second > 12)
            day, month = (second, first) if month_first else (first, second)
        elif m := DAY_MONTH.match(body):
            day, month, year = int(m[1]), month_number(m[2]), int(m[3])
        elif m := MONTH_DAY.match(body):
            month, day, year = month_number(m[1]), int(m[2]), int(m[3])
        else:
            raise ValueError(value)
        clock = CLOCK.fullmatch(body, m.end())
        if clock is None:
            raise ValueError(value)
        hour, minute, sec = (int(g or 0) for g in clock.group(1, 2, 3))
        if clock[4]:
            if not 1 <= hour <= 12:
                raise ValueError(value)
            hour = hour % 12 + (12 if clock[4][0] in "pP" else 0)
        zone = None
        if clock[5]:
            zone = parse_offset(clock[5]) if clock[5][0] in "+-" else timezone.utc
        return datetime(year + 2000 if year < 100 else year, month, day, hour, minute, sec, tzinfo=zone)
    except AmbiguousDate:
        raise
    except ValueError:
        raise ValueError(f"{value!r} is not a date this script can read (use YYYY-MM-DD)") from None


def parse_date(value: str, order: str | None = None) -> date | None:
    moment = parse_moment(value, order)
    return moment.date() if moment else None


def add_date_format(ap: argparse.ArgumentParser) -> None:
    ap.add_argument(
        "--date-format",
        choices=("auto", "dmy", "mdy"),
        default="auto",
        help="order of slash/dot dates: dmy (DD/MM), mdy (MM/DD) or auto (infer from dates "
        "such as 31/12/2026; never guesses when every date is ambiguous)",
    )


# --- end of shared helpers -------------------------------------------------------------------


def read_csv(path: Path) -> list[dict[str, str]]:
    try:
        data = path.read_bytes()
    except OSError as exc:
        raise InputError(f"cannot read {path}: {exc}") from exc
    if data.startswith(b"\xef\xbb\xbf"):
        text = data[3:].decode("utf-8")
    elif data.startswith((b"\xff\xfe", b"\xfe\xff")):
        text = data.decode("utf-16")
    else:
        try:
            text = data.decode("utf-8")
        except UnicodeDecodeError:
            text = data.decode("cp1252")
    reader = csv.DictReader(io.StringIO(unicodedata.normalize("NFC", text)))
    if not reader.fieldnames:
        raise InputError(f"{path} has no header row")
    return clean_rows(reader, path)


def number(value: str, unit: str) -> float | None:
    """A number, optionally followed by ``unit`` (a regex); None when empty, ValueError when unreadable."""
    if value.lower() in BLANK:
        return None
    m = re.fullmatch(rf"(\d{{1,3}}(?:,\d{{3}})+|\d+)(\.\d+)?\s*(?:{unit})?", value, re.I)
    if not m:
        raise ValueError(f"{value!r} is not a number")
    return float(m[1].replace(",", "") + (m[2] or ""))


SEATS = "seats?|users?|licen[cs]es?|tokens?"


def yes_no(value: str) -> bool:
    word = re.split(r"[\s(,;:]", value.lower(), maxsplit=1)[0]
    if word in {"yes", "y", "true", "1", "auto"}:
        return True
    if word in BLANK or word in {"no", "n", "false", "0"}:
        return False
    raise ValueError(f"{value!r} is not yes or no")


def check_register(
    rows: list[dict[str, str]], as_of: date, within: int, order: str | None = None
) -> list[dict]:
    out = []
    horizon = as_of + timedelta(days=within)

    def read(row: dict[str, str], line: str, column: str, convert, check: str = "unreadable-value"):
        try:
            return convert(row.get(column, ""))
        except ValueError as exc:
            out.append({"line": line, "check": check, "text": f"{column}: {exc}; not checked"})
            return None

    def as_date(value: str) -> date | None:
        return parse_date(value, order)

    for row in rows:
        line = f"{row.get('vendor', '')} {row.get('product', '')}".strip()
        qty = read(row, line, "quantity", lambda v: number(v, SEATS))
        assigned = read(row, line, "assigned", lambda v: number(v, SEATS))
        if qty is not None and assigned is not None and assigned > qty:
            out.append(
                {"line": line, "check": "over-assigned", "text": f"{assigned:g} assigned, {qty:g} entitled"}
            )
        for col in sorted(c for c in row if c.startswith("renewal_reminder")):
            d = read(row, line, col, as_date, "unreadable-date")
            if d and as_of <= d <= horizon:
                out.append({"line": line, "check": "reminder-due", "text": f"{col} on {d.isoformat()}"})
        end = read(row, line, "term_end", as_date, "unreadable-date")
        notice = read(row, line, "notice_period_days", lambda v: number(v, "days?"))
        renews = read(row, line, "auto_renew", yes_no)
        if end and end < as_of:
            text = f"term_end {end.isoformat()} has passed; update the line or retire it"
            out.append({"line": line, "check": "term-passed", "text": text})
        if end and notice is not None and renews:
            deadline = end - timedelta(days=notice)
            if deadline <= horizon and as_of <= end:
                state = "passed" if deadline < as_of else "closes"
                out.append(
                    {
                        "line": line,
                        "check": "notice-closing",
                        "text": f"notice deadline {state} {deadline.isoformat()} "
                        f"(term ends {end.isoformat()}, auto-renews)",
                    }
                )
    return out


def parse_mapping(text: str | None) -> dict[str, str]:
    mapping: dict[str, str] = {}
    for part in (text or "").split(","):
        if not part.strip():
            continue
        if "=" not in part:
            raise InputError(f"--usage-columns {part!r}: use field=Column Name")
        field, column = part.split("=", 1)
        field = field.strip().lower()
        if field not in USAGE_DEFAULTS:
            raise InputError(f"--usage-columns: unknown field {field!r} (user, product, last_used)")
        mapping[field] = column.strip().strip('"').lower()
    return mapping


def usage_columns(rows: list[dict[str, str]], mapping: dict[str, str]) -> dict[str, str | None]:
    header = set(rows[0]) if rows else set()
    cols: dict[str, str | None] = {}
    for field, names in USAGE_DEFAULTS.items():
        chosen = mapping.get(field) or next((n for n in names if n in header), None)
        if field != "product" and (chosen is None or chosen not in header):
            raise InputError(
                f"usage file has no {field} column (found: {', '.join(sorted(header))}); use --usage-columns"
            )
        cols[field] = chosen
    return cols


NEVER_USED = {"never", "never used", "not used", "no usage"}


def check_usage(
    rows: list[dict[str, str]],
    mapping: dict[str, str],
    as_of: date,
    idle_days: int,
    order: str | None = None,
) -> list[dict]:
    cols = usage_columns(rows, mapping)
    last_used: dict[tuple[str, str], tuple[str, date | None]] = {}
    unreadable: dict[tuple[str, str], str] = {}
    for row in rows:
        user = row.get(cols["user"] or "", "")
        product = row.get(cols["product"], "") if cols["product"] else ""
        key = (user.lower(), product.lower())
        line, best = last_used.get(key, (f"{user} {product}".strip(), None))
        cell = row.get(cols["last_used"] or "", "")
        try:
            last = None if cell.lower() in NEVER_USED else parse_date(cell, order)
        except ValueError as exc:
            unreadable[key], last = str(exc), None
        last_used[key] = (line, max(filter(None, (best, last)), default=None))
    out = []
    for key, (line, last) in last_used.items():
        if last and (as_of - last).days <= idle_days:
            continue
        if key in unreadable:
            text = f"last use {unreadable[key]}; check before reclaiming the seat"
            out.append({"line": line, "check": "unreadable-date", "text": text})
            continue
        when = f"last used {last.isoformat()}" if last else "never used (or no date)"
        out.append({"line": line, "check": "idle", "text": f"{when}; idle > {idle_days} days"})
    return out


def main(argv: list[str] | None = None) -> int:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("register", type=Path, help="licence register (CSV)")
    ap.add_argument("--usage", type=Path, help="usage export (CSV), one row per user and product")
    ap.add_argument(
        "--usage-columns", help='map fields to export columns: "user=Email,last_used=Last access"'
    )
    ap.add_argument("--idle-days", type=int, default=45)
    ap.add_argument("--within", type=int, default=30, help="days ahead for reminders and notice deadlines")
    add_date_format(ap)
    ap.add_argument("--as-of", help="date to report on (YYYY-MM-DD); default today")
    ap.add_argument("--format", choices=["table", "json"], default="table")
    ap.add_argument("-o", "--output", type=Path)
    args = ap.parse_args(argv)
    try:
        as_of = date.fromisoformat(args.as_of) if args.as_of else date.today()
        mapping = parse_mapping(args.usage_columns)
        register = read_csv(args.register)
        missing = [c for c in REGISTER_REQUIRED if register and c not in register[0]]
        if missing:
            raise InputError(f"{args.register} lacks column(s): {', '.join(missing)}")
        register_dates = [
            row.get(col, "")
            for row in register
            for col in row
            if col in {"term_start", "term_end"} or col.startswith("renewal_reminder")
        ]
        register_order = date_order(register_dates, args.date_format)
        findings = check_register(register, as_of, args.within, register_order)
        if args.usage:
            usage = read_csv(args.usage)
            if not usage:
                print(f"warning: {args.usage} has no rows", file=sys.stderr)
            else:
                cols = usage_columns(usage, mapping)
                usage_dates = [row.get(cols["last_used"] or "", "") for row in usage]
                usage_order = date_order(usage_dates, args.date_format)
                findings += check_usage(usage, mapping, as_of, args.idle_days, usage_order)
    except (InputError, ValueError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    if not register:
        print(f"warning: {args.register} has no licence lines", file=sys.stderr)
    if args.format == "json":
        text = json.dumps({"as_of": as_of.isoformat(), "findings": findings}, indent=2, ensure_ascii=False)
    else:
        lines = [f"{f['check']:<15} {f['line']}: {f['text']}" for f in findings]
        lines.append(
            f"\n{len(register)} licence line(s), {len(findings)} item(s) to act on "
            f"(as of {as_of.isoformat()})"
        )
        text = "\n".join(lines)
    if args.output:
        try:
            args.output.write_text(text + "\n", encoding="utf-8")
        except OSError as exc:
            print(f"error: cannot write {args.output}: {exc}", file=sys.stderr)
            return 2
    else:
        print(text)
    return 1 if findings else 0


if __name__ == "__main__":
    sys.exit(main())
