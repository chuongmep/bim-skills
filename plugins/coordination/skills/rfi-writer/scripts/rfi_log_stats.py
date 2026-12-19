# /// script
# requires-python = ">=3.10"
# dependencies = []
# ///
"""Statistics for an RFI log CSV: overdue RFIs, response time per addressee, change rate.

Reads the columns of assets/rfi-log.csv (``id``, ``addressed_to``, ``date_raised``,
``required_by``, ``response_period_days``, ``date_answered``, ``status``); other columns are
ignored. Dates are ISO ``YYYY-MM-DD``.

An RFI is *open* when its status is Open (or empty) and it has no ``date_answered``. It is
*overdue* when today is past ``required_by`` or past ``date_raised`` + ``response_period_days``
(the earlier of the two when both are set). Draft and Void rows are not counted.

Reported as problems (exit 1): a status outside the table in SKILL.md (``Sent``, ``Awaiting
response``; the RFI counts as open until it has an answer date), an answer dated before the
RFI was raised (left out of the response times), a repeated id, and a row without id or
``date_raised``. Reported as notes: answered or closed RFIs without ``date_answered``, open
ones that have it, and open ones with no due date (they can never be overdue).

Examples::

    uv run scripts/rfi_log_stats.py rfi-log.csv
    uv run scripts/rfi_log_stats.py rfi-log.csv --today 2026-12-17 --format json

Exit codes: 0 no overdue RFI, 1 an overdue RFI or a log problem, 2 usage or input error.
"""

from __future__ import annotations

import argparse
import csv
import datetime as dt
import io
import json
import re
import statistics
import sys
import unicodedata
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any

REQUIRED = ("id", "date_raised", "status")
NOT_COUNTED = {"draft", "void"}
CHANGE = "closed - change"
ANSWERED = {"answered", "closed", CHANGE}
OPEN = {"", "open"}


class InputError(Exception):
    """Reported on stderr with exit code 2."""


def read_text(path: Path) -> str:
    """UTF-8 (with or without BOM), UTF-16 with BOM, else cp1252; NFC-normalised."""
    try:
        raw = path.read_bytes()
    except OSError as exc:
        raise InputError(f"cannot read {path}: {exc}") from exc
    if raw.startswith((b"\xff\xfe", b"\xfe\xff")):
        text = raw.decode("utf-16")
    else:
        try:
            text = raw.decode("utf-8-sig")
        except UnicodeDecodeError:
            try:
                text = raw.decode("cp1252")
            except UnicodeDecodeError as exc:
                raise InputError(f"{path}: cannot decode as UTF-8, UTF-16 or cp1252") from exc
    return unicodedata.normalize("NFC", text)


def parse_date(value: str, where: str) -> dt.date | None:
    value = (value or "").strip()
    if not value:
        return None
    try:
        return dt.date.fromisoformat(value)
    except ValueError as exc:
        raise InputError(f"{where}: {value!r} is not a YYYY-MM-DD date") from exc


def read_log(path: Path) -> list[dict[str, str]]:
    reader = csv.DictReader(io.StringIO(read_text(path)))
    fields = [f.strip().lower() for f in reader.fieldnames or []]
    missing = [c for c in REQUIRED if c not in fields]
    if missing:
        raise InputError(f"{path}: missing column(s) {missing}; start from assets/rfi-log.csv")
    rows = []
    for raw in reader:
        row = {k.strip().lower(): (v or "").strip() for k, v in raw.items() if k}
        if any(row.values()):
            rows.append(row | {"_line": str(reader.line_num)})
    return rows


def analyse(rows: list[dict[str, str]], today: dt.date) -> dict[str, Any]:
    open_rfis: list[dict[str, Any]] = []
    overdue: list[dict[str, Any]] = []
    response_days: dict[str, list[int]] = defaultdict(list)
    answered = changes = counted = 0
    problems: list[str] = []
    no_answer_date: list[str] = []
    open_with_answer: list[str] = []
    no_due: list[str] = []
    for rid, n in Counter(r["id"] for r in rows if r["id"]).items():
        if n > 1:
            problems.append(f"id {rid} is used on {n} rows")
    for row in rows:
        where = f"line {row['_line']} ({row['id'] or 'no id'})"
        if not row["id"]:
            problems.append(f"{where}: row has no id")
        # "Closed - change", with any dash and spacing
        status = re.sub(r"\s*[-\u2010-\u2015]\s*", " - ", " ".join(row["status"].lower().split()))
        if status in NOT_COUNTED:
            continue
        counted += 1
        raised = parse_date(row.get("date_raised", ""), where)
        answered_on = parse_date(row.get("date_answered", ""), where)
        required = parse_date(row.get("required_by", ""), where)
        period = row.get("response_period_days", "")
        due = required
        if period:
            try:
                by_period = raised + dt.timedelta(days=int(period)) if raised else None
            except ValueError as exc:
                raise InputError(f"{where}: response_period_days {period!r} is not a whole number") from exc
            if int(period) < 0:
                raise InputError(f"{where}: response_period_days {period!r} is negative")
            if by_period and (due is None or by_period < due):
                due = by_period
        who = row.get("addressed_to") or "(not set)"
        if raised is None:
            problems.append(f"{where}: no date_raised")
        if status not in ANSWERED | OPEN:
            problems.append(
                f"{where}: unknown status {row['status']!r}" + ("" if answered_on else ", counted as open")
            )
        if answered_on and raised and answered_on < raised:
            problems.append(f"{where}: date_answered {answered_on} is before date_raised {raised}")
        elif answered_on and raised:
            response_days[who].append((answered_on - raised).days)
            answered += 1
            changes += status == CHANGE
        if answered_on is None and status in ANSWERED:
            no_answer_date.append(row["id"])
        if answered_on and status in OPEN:
            open_with_answer.append(row["id"])
        if answered_on is None and status not in ANSWERED:
            age = (today - raised).days if raised else None
            item = {
                "id": row["id"],
                "addressed_to": who,
                "days_open": age,
                "due": due.isoformat() if due else None,
            }
            open_rfis.append(item)
            if due is None:
                no_due.append(row["id"])
            if due and today > due:
                overdue.append(item | {"days_late": (today - due).days})
    per_addressee = {
        who: {
            "answered": len(days),
            "mean_days": round(statistics.mean(days), 1),
            "median_days": statistics.median(days),
            "max_days": max(days),
        }
        for who, days in sorted(response_days.items())
    }
    notes = [
        f"{text}: {', '.join(ids)}"
        for ids, text in (
            (no_answer_date, "answered or closed without date_answered, not in the response times"),
            (open_with_answer, "status open but date_answered is set, not counted as open"),
            (no_due, "open without required_by or response period, can never be overdue"),
        )
        if ids
    ]
    return {
        "today": today.isoformat(),
        "rfis": counted,
        "open": len(open_rfis),
        "answered": answered,
        "overdue": sorted(overdue, key=lambda i: -i["days_late"]),
        "open_rfis": open_rfis,
        "change_rate_percent": round(100 * changes / answered, 1) if answered else None,
        "response_by_addressee": per_addressee,
        "problems": problems,
        "notes": notes,
    }


def to_table(result: dict[str, Any]) -> str:
    lines = [
        f"RFI log on {result['today']}: {result['rfis']} RFIs, {result['open']} open, "
        f"{len(result['overdue'])} overdue, {result['answered']} answered",
    ]
    if result["change_rate_percent"] is not None:
        lines.append(f"Answers that led to a change: {result['change_rate_percent']}%")
    if result["overdue"]:
        lines += ["", "Overdue:"]
        lines += [
            f"  {i['id']:<16} {i['addressed_to']:<28} due {i['due']}  {i['days_late']} day(s) late"
            for i in result["overdue"]
        ]
    if result["response_by_addressee"]:
        lines += ["", f"  {'Addressee':<28} {'answered':>8} {'mean d':>7} {'median d':>9} {'max d':>6}"]
        for who, s in result["response_by_addressee"].items():
            lines.append(
                f"  {who:<28} {s['answered']:>8} {s['mean_days']:>7} {s['median_days']:>9} {s['max_days']:>6}"
            )
    if result["problems"]:
        lines += ["", "Log problems (correct the log):", *(f"  {p}" for p in result["problems"])]
    if result["notes"]:
        lines += ["", "Notes:", *(f"  {n}" for n in result["notes"])]
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument("log", type=Path, help="RFI log CSV (columns as assets/rfi-log.csv)")
    parser.add_argument("--today", help="reference date YYYY-MM-DD (default: today)")
    parser.add_argument("--format", choices=["table", "json"], default="table")
    args = parser.parse_args(argv)
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    try:
        today = parse_date(args.today, "--today") if args.today else dt.date.today()
        if not args.log.is_file():
            raise InputError(f"{args.log} not found")
        rows = read_log(args.log)
        if not rows:
            raise InputError(f"{args.log} has no RFI rows")
        result = analyse(rows, today)
    except InputError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    print(json.dumps(result, indent=2, ensure_ascii=False) if args.format == "json" else to_table(result))
    return 1 if result["overdue"] or result["problems"] else 0


if __name__ == "__main__":
    sys.exit(main())
