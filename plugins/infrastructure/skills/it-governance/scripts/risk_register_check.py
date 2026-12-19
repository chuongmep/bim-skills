# /// script
# requires-python = ">=3.10"
# dependencies = []
# ///
"""Check an IT risk register (CSV, columns of assets/risk-register.csv) before a review.

Flags per risk:

* ``bad-score``      likelihood or impact not a whole number from 1 to 5
* ``wrong-rating``   rating is not likelihood x impact
* ``bad-date``       due_date or last_reviewed has text that is not a readable, unambiguous date,
                     or last_reviewed is in the future
* ``duplicate-id``   two rows use the same id
* ``high-no-owner``  rating 15 or more without an owner, an action or a due date
                     (``TBD``, ``none``, ``n/a``, ``-`` and ``unknown`` count as missing)
* ``overdue``        an open risk whose due date has passed
* ``stale``          last_reviewed older than ``--max-age`` days (default 90) or missing

Closed risks (status starting "closed") are only
checked for arithmetic. Exit 0 nothing flagged, 1 flagged, 2 usage or input error.

    uv run risk_register_check.py risk-register.csv
    uv run risk_register_check.py risk-register.csv --as-of 2027-01-31 --format issues -o risks.json
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import io
import json
import re
import sys
import unicodedata
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

SOURCE = "infrastructure/risk_register_check"
REQUIRED = (
    "id",
    "risk",
    "likelihood_1_5",
    "impact_1_5",
    "rating",
    "owner",
    "actions",
    "due_date",
    "status",
    "last_reviewed",
)
SEVERITY = {
    "bad-score": "major",
    "wrong-rating": "major",
    "bad-date": "major",
    "duplicate-id": "major",
    "high-no-owner": "major",
    "overdue": "minor",
    "stale": "minor",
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
    header = {(f or "").strip().lower() for f in reader.fieldnames or []}
    missing = [c for c in REQUIRED if c not in header]
    if missing:
        raise InputError(f"{path} lacks column(s): {', '.join(missing)}")
    return clean_rows(reader, path)


def score(value: str) -> int | None:
    try:
        n = float(value)
    except ValueError:
        return None
    return int(n) if n.is_integer() and 1 <= n <= 5 else None


def check(rows: list[dict[str, str]], as_of: date, max_age: int, order: str | None = None) -> list[dict]:
    findings = []

    def flag(row: dict[str, str], name: str, text: str) -> None:
        findings.append(
            {
                "id": row.get("id") or "?",
                "risk": row.get("risk", ""),
                "check": name,
                "severity": SEVERITY[name],
                "text": text,
            }
        )

    def read_date(row: dict[str, str], column: str) -> tuple[date | None, bool]:
        try:
            return parse_date(row[column], order), True
        except ValueError as exc:
            flag(row, "bad-date", f"{column} {exc}")
            return None, False

    seen: set[str] = set()
    for row in rows:
        if row["id"] and row["id"].lower() in seen:
            flag(row, "duplicate-id", f"id {row['id']} is used by more than one risk")
        seen.add(row["id"].lower())
        likelihood, impact = score(row["likelihood_1_5"]), score(row["impact_1_5"])
        if likelihood is None or impact is None:
            flag(
                row,
                "bad-score",
                f"likelihood {row['likelihood_1_5']!r}, impact {row['impact_1_5']!r}: use 1-5",
            )
            expected = 0
        else:
            expected = likelihood * impact
            try:
                rating = float(row["rating"])
            except ValueError:
                rating = None
            if rating != expected:
                flag(
                    row,
                    "wrong-rating",
                    f"rating {row['rating'] or 'empty'} but {likelihood} x {impact} = {expected}",
                )
        if row["status"].lower().startswith("closed"):
            continue
        if expected >= 15:
            gaps = [c for c in ("owner", "actions", "due_date") if row[c].lower() in PLACEHOLDER]
            if gaps:
                flag(row, "high-no-owner", f"rating {expected} without {', '.join(gaps)}")
        due, _ = read_date(row, "due_date")
        if due and due < as_of:
            flag(row, "overdue", f"due {due.isoformat()}, status {row['status'] or 'empty'}")
        reviewed, readable = read_date(row, "last_reviewed")
        if reviewed is None:
            if readable:
                flag(row, "stale", "no last_reviewed date")
        elif reviewed > as_of:
            flag(row, "bad-date", f"last_reviewed {reviewed.isoformat()} is in the future")
        elif (as_of - reviewed).days > max_age:
            flag(row, "stale", f"last reviewed {reviewed.isoformat()} ({(as_of - reviewed).days} days ago)")
    return findings


def to_issues(findings: list[dict]) -> dict:
    issues = []
    for i, f in enumerate(findings, 1):
        issues.append(
            {
                "id": f"RR-{i:04d}",
                "title": f"{f['id']} {f['risk']}: {f['check']}"[:200],
                "description": f["text"],
                "category": "other",
                "severity": f["severity"],
                "status": "open",
                "elements": [],
                "labels": ["governance", "risk-register", f["check"]],
                "assigned_to": None,
                "data": {
                    "key": hashlib.sha1(f"{f['check']}|{f['id']}".encode()).hexdigest()[:12],
                    "risk_id": f["id"],
                },
            }
        )
    return {
        "schema": "bim-skills/issues@1",
        "source": SOURCE,
        "generated": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "models": [],
        "issues": issues,
    }


def main(argv: list[str] | None = None) -> int:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("register", type=Path, help="risk register (CSV)")
    ap.add_argument("--as-of", help="date to check against (YYYY-MM-DD); default today")
    ap.add_argument("--max-age", type=int, default=90, help="days since last review before a risk is stale")
    add_date_format(ap)
    ap.add_argument("--format", choices=["table", "json", "issues"], default="table")
    ap.add_argument("-o", "--output", type=Path)
    args = ap.parse_args(argv)
    try:
        as_of = date.fromisoformat(args.as_of) if args.as_of else date.today()
        rows = read_csv(args.register)
        dates = [r[c] for r in rows for c in ("due_date", "last_reviewed")]
        order = date_order(dates, args.date_format)
    except (InputError, ValueError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    if not rows:
        print(f"warning: {args.register} lists no risks", file=sys.stderr)
    findings = check(rows, as_of, args.max_age, order)
    if args.format == "json":
        text = json.dumps(findings, indent=2, ensure_ascii=False)
    elif args.format == "issues":
        text = json.dumps(to_issues(findings), indent=2, ensure_ascii=False)
    else:
        lines = [
            f"[{f['severity']}] {f['id']} {f['risk'][:50]}: {f['check']} - {f['text']}" for f in findings
        ]
        lines.append(f"\n{len(rows)} risk(s), {len(findings)} finding(s)")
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
