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

With ``--usage`` (one row per user and product, such as an Autodesk seat usage export) it
also lists ``idle`` users: last use older than ``--idle-days`` (or never used).

Dates may be ISO (``2026-12-01``) or slash/dot dates. ``--date-format auto`` (the default)
infers DD/MM or MM/DD from unambiguous dates in the file, such as ``31/12/2026`` or
``12/31/2026``; when every date is ambiguous (``12/01/2026``) it warns and reads DD/MM,
so a US export must be given ``--date-format mdy``. Mixed unambiguous DD/MM and MM/DD
dates are an input error.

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
from datetime import date, datetime, timedelta
from pathlib import Path

REGISTER_REQUIRED = ("vendor", "product", "quantity", "term_end")
USAGE_DEFAULTS = {
    "user": ("user", "email", "user email", "name"),
    "product": ("product", "product name"),
    "last_used": ("last_used", "last used", "last_access", "last access", "last access date"),
}


class InputError(Exception):
    pass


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
    return [{(k or "").strip().lower(): (v or "").strip() for k, v in row.items()} for row in reader]


DATE_FORMATS = {
    "dmy": ("%d/%m/%Y", "%d.%m.%Y"),
    "mdy": ("%m/%d/%Y", "%m.%d.%Y"),
}


def parse_date(value: str, order: str = "dmy") -> date | None:
    v = value.strip()
    if not v:
        return None
    try:
        return date.fromisoformat(v[:10])
    except ValueError:
        pass
    for fmt in DATE_FORMATS.get(order, ()):
        try:
            return datetime.strptime(v[:10], fmt).date()
        except ValueError:
            continue
    return None


def detect_date_order(values: list[str]) -> tuple[str | None, bool]:
    """Infer DD/MM vs MM/DD from unambiguous slash/dot dates.

    Returns (order, ambiguous_only). Raises InputError when both orders are unambiguous
    in the same file.
    """
    dmy = mdy = ambiguous = False
    for value in values:
        v = value.strip()
        if not v:
            continue
        try:
            date.fromisoformat(v[:10])
            continue
        except ValueError:
            pass
        match = re.match(r"^(\d{1,2})[/.](\d{1,2})[/.](\d{2,4})", v)
        if not match:
            continue
        first, second = int(match.group(1)), int(match.group(2))
        if 1 <= first <= 12 and 1 <= second <= 12:
            ambiguous = True
        elif first > 12 and second <= 12:
            dmy = True
        elif second > 12 and first <= 12:
            mdy = True
    if dmy and mdy:
        raise InputError("mixed DD/MM and MM/DD dates; pass --date-format dmy or --date-format mdy")
    if mdy:
        return "mdy", False
    if dmy:
        return "dmy", False
    return None, ambiguous


def resolve_date_order(values: list[str], requested: str, label: str) -> str:
    if requested != "auto":
        return requested
    order, ambiguous = detect_date_order(values)
    if order:
        return order
    if ambiguous:
        print(
            f"warning: {label}: ambiguous slash dates read as DD/MM; use --date-format mdy for a US export",
            file=sys.stderr,
        )
    return "dmy"


def number(value: str) -> float | None:
    try:
        return float(value.replace(",", "")) if value.strip() else None
    except ValueError:
        return None


def check_register(
    rows: list[dict[str, str]], as_of: date, within: int, date_order: str = "dmy"
) -> list[dict]:
    out = []
    horizon = as_of + timedelta(days=within)
    for row in rows:
        line = f"{row.get('vendor', '')} {row.get('product', '')}".strip()
        qty, assigned = number(row.get("quantity", "")), number(row.get("assigned", ""))
        if qty is not None and assigned is not None and assigned > qty:
            out.append(
                {"line": line, "check": "over-assigned", "text": f"{assigned:g} assigned, {qty:g} entitled"}
            )
        for col in sorted(c for c in row if c.startswith("renewal_reminder")):
            d = parse_date(row[col], date_order)
            if d and as_of <= d <= horizon:
                out.append({"line": line, "check": "reminder-due", "text": f"{col} on {d.isoformat()}"})
        end = parse_date(row.get("term_end", ""), date_order)
        notice = number(row.get("notice_period_days", ""))
        if end and notice is not None and row.get("auto_renew", "").lower().startswith(("y", "true")):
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


def check_usage(
    rows: list[dict[str, str]],
    mapping: dict[str, str],
    as_of: date,
    idle_days: int,
    date_order: str = "dmy",
) -> list[dict]:
    cols = usage_columns(rows, mapping)
    out = []
    for row in rows:
        user = row.get(cols["user"] or "", "")
        product = row.get(cols["product"], "") if cols["product"] else ""
        last = parse_date(row.get(cols["last_used"] or "", ""), date_order)
        if last is None or (as_of - last).days > idle_days:
            when = f"last used {last.isoformat()}" if last else "never used (or no date)"
            out.append(
                {
                    "line": f"{user} {product}".strip(),
                    "check": "idle",
                    "text": f"{when}; idle > {idle_days} days",
                }
            )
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
    ap.add_argument(
        "--date-format",
        choices=("auto", "dmy", "mdy"),
        default="auto",
        help="order of slash/dot dates: auto (infer, warn if ambiguous), dmy (DD/MM) or mdy (MM/DD)",
    )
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
        register_order = resolve_date_order(register_dates, args.date_format, "register")
        findings = check_register(register, as_of, args.within, register_order)
        if args.usage:
            usage = read_csv(args.usage)
            if not usage:
                print(f"warning: {args.usage} has no rows", file=sys.stderr)
            else:
                cols = usage_columns(usage, mapping)
                usage_dates = [row.get(cols["last_used"] or "", "") for row in usage]
                usage_order = resolve_date_order(usage_dates, args.date_format, "usage")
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
