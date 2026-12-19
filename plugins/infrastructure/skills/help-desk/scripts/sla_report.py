# /// script
# requires-python = ">=3.10"
# dependencies = []
# ///
"""Weekly service desk numbers from a ticket export (CSV).

Needs the columns ``id, priority, category, created, first_response, resolved``; uses
``reopened`` (yes/no or a count), ``csat`` (1-5) and ``summary`` when present. Times are ISO,
``1 Dec 2026 09:00`` or slash/dot dates; ``--date-format auto`` infers DD/MM or MM/DD from
unambiguous dates in the file and stops (exit 2) when every slash date is ambiguous. A time
without a zone is in ``--tz``, by default this machine's zone. Reports, per
priority, the share of tickets within the first response and resolution targets, the open
backlog by age, top categories, reopen rate, average CSAT and problem candidates (categories
with ``--repeat`` or more tickets in the last ``--window`` days).

SLA percentages count every ticket that should have been answered or resolved by
``--as-of``: a ticket with no first response counts as a first-response breach
(``unanswered``), and an open ticket past its resolution target counts against the
resolution percentage (``open_past_target``). An unanswered ticket still inside its target
counts neither way. Tickets created after ``--as-of`` are
excluded from the SLA percentages and the backlog.

Targets are clock hours ``first:resolution`` per priority (defaults P1 0.25:8, P2 1:24,
P3 8:72, P4 16:240); override with ``--sla P2=2:48``. Clock hours, not business hours, and
no paused time: a trend for the weekly review, not contract reporting.

A ticket that cannot be counted (unreadable or missing time, response or resolution before
creation, repeated id) and a ``csat`` outside 1-5 are listed under "NOT COUNTED".

Exit 0 report written, 1 report written but something was not counted, 2 usage or input error.

    uv run sla_report.py tickets.csv
    uv run sla_report.py tickets.csv --format json --as-of 2026-12-18 --sla P1=0.5:8
"""

from __future__ import annotations

import argparse
import csv
import io
import json
import re
import statistics
import sys
import unicodedata
from collections import Counter
from datetime import date, datetime, timedelta, timezone, tzinfo
from pathlib import Path
from zoneinfo import ZoneInfo

REQUIRED = ("id", "priority", "category", "created", "first_response", "resolved")
DEFAULT_SLA = {"P1": (0.25, 8.0), "P2": (1.0, 24.0), "P3": (8.0, 72.0), "P4": (16.0, 240.0)}
AGE_BUCKETS = ((1, "< 1 day"), (3, "1-3 days"), (7, "3-7 days"), (30, "7-30 days"), (None, "> 30 days"))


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
    text = unicodedata.normalize("NFC", text)
    try:
        dialect = csv.Sniffer().sniff(text.split("\n", 1)[0], delimiters=",;\t")
    except csv.Error:
        dialect = csv.excel
    reader = csv.DictReader(io.StringIO(text), dialect=dialect)
    if not reader.fieldnames:
        raise InputError(f"{path} has no header row")
    missing = [c for c in REQUIRED if c not in {(f or "").strip().lower() for f in reader.fieldnames}]
    if missing:
        raise InputError(f"{path} lacks column(s): {', '.join(missing)}")
    return clean_rows(reader, path)


def parse_zone(text: str | None) -> tzinfo | None:
    """``+08:00``, ``UTC`` or a name such as ``Europe/Paris``; None means this machine's zone."""
    if not text:
        return None
    if text.upper() in ("UTC", "Z"):
        return timezone.utc
    try:
        return parse_offset(text) if re.fullmatch(r"[+-]\d\d(?::?\d\d)?", text) else ZoneInfo(text)
    except (OSError, ValueError, KeyError) as exc:
        raise InputError(f"--tz {text!r}: unknown time zone; use an offset such as +08:00") from exc


def to_utc(moment: datetime | None, zone: tzinfo | None) -> datetime | None:
    """A time without a zone is in ``zone`` (this machine's when None)."""
    if moment is None:
        return None
    if moment.tzinfo is None and zone is not None:
        moment = moment.replace(tzinfo=zone)
    return moment.astimezone(timezone.utc)


def parse_sla(items: list[str]) -> dict[str, tuple[float, float]]:
    sla = dict(DEFAULT_SLA)
    for item in items:
        try:
            prio, hours = item.split("=", 1)
            first, resolve = (float(x) for x in hours.split(":", 1))
        except ValueError as exc:
            raise InputError(f"--sla {item!r}: use P2=1:24 (first response:resolution hours)") from exc
        sla[prio.strip().upper()] = (first, resolve)
    return sla


def was_reopened(value: str) -> bool:
    v = value.lower()
    if v in ("yes", "y", "true"):
        return True
    if v in BLANK or v in ("no", "n", "false"):
        return False
    return float(v) > 0


def hours(a: datetime, b: datetime) -> float:
    return (b - a).total_seconds() / 3600


def report(
    rows: list[dict[str, str]],
    sla: dict,
    as_of: datetime,
    window: int,
    repeat: int,
    order: str | None = None,
    zone: tzinfo | None = None,
) -> dict:
    tickets, bad, ignored = [], [], []
    seen: set[str] = set()
    shown_as_of = as_of.isoformat(timespec="minutes")
    as_of = to_utc(as_of, zone)
    for row in rows:
        ticket = row["id"] or "?"
        try:
            t = {
                k: to_utc(parse_moment(row[k], order), zone)
                for k in ("created", "first_response", "resolved")
            }
        except AmbiguousDate as exc:
            raise InputError(f"ticket {ticket}: {exc}") from exc
        except ValueError as exc:
            bad.append(f"{ticket}: {exc}")
            continue
        if t["created"] is None:
            bad.append(f"{ticket}: no created time")
            continue
        early = [k for k in ("first_response", "resolved") if t[k] and t[k] < t["created"]]
        if early:
            bad.append(f"{ticket}: {', '.join(early)} is before created")
            continue
        if row["id"] and row["id"].lower() in seen:
            bad.append(f"{ticket}: duplicate id, first row kept")
            continue
        seen.add(row["id"].lower())
        tickets.append({**row, **t, "priority": row["priority"].upper() or "?"})

    per_priority = {}
    for prio in sorted({t["priority"] for t in tickets}):
        group = [t for t in tickets if t["priority"] == prio]
        target = sla.get(prio)
        eligible = [t for t in group if t["created"] <= as_of]
        responded = [t for t in eligible if t["first_response"]]
        resolved = [t for t in eligible if t["resolved"]]
        res_hours = [hours(t["created"], t["resolved"]) for t in resolved]
        entry = {
            "tickets": len(group),
            "eligible": len(eligible),
            "resolved": len(resolved),
            "unanswered": sum(1 for t in eligible if t["first_response"] is None),
            "open_past_target": None,
            "median_resolution_h": round(statistics.median(res_hours), 1) if res_hours else None,
            "target_h": {"first_response": target[0], "resolution": target[1]} if target else None,
        }
        if target:
            # An unanswered ticket still inside its first-response target is not due yet.
            late = [t for t in eligible if not t["first_response"] and hours(t["created"], as_of) > target[0]]
            response_due = len(responded) + len(late)
            ok_first = sum(1 for t in responded if hours(t["created"], t["first_response"]) <= target[0])
            # A ticket counts against resolution once it is resolved or its resolution target has passed.
            open_past = [
                t for t in eligible if t["resolved"] is None and hours(t["created"], as_of) > target[1]
            ]
            resolution_due = len(resolved) + len(open_past)
            ok_res = sum(1 for h in res_hours if h <= target[1])
            entry["first_response_within_pct"] = (
                round(100 * ok_first / response_due, 1) if response_due else None
            )
            entry["resolution_within_pct"] = (
                round(100 * ok_res / resolution_due, 1) if resolution_due else None
            )
            entry["open_past_target"] = len(open_past)
        per_priority[prio] = entry

    backlog = Counter()
    for t in tickets:
        if t["resolved"] is None and t["created"] <= as_of:
            age = (as_of - t["created"]).total_seconds() / 86400
            label = next(lbl for limit, lbl in AGE_BUCKETS if limit is None or age < limit)
            backlog[label] += 1
    resolved_all = [t for t in tickets if t["resolved"]]
    reopened = 0
    for t in resolved_all:
        try:
            reopened += was_reopened(t.get("reopened", ""))
        except ValueError:
            ignored.append(f"{t['id'] or '?'}: reopened {t['reopened']!r} is not yes, no or a count")
    scores = []
    for t in tickets:
        csat = t.get("csat", "")
        if csat.lower() in BLANK:
            continue
        try:
            if not 1 <= float(csat) <= 5:
                raise ValueError(csat)
            scores.append(float(csat))
        except ValueError:
            ignored.append(f"{t['id'] or '?'}: csat {csat!r} is not 1-5")
    since = as_of - timedelta(days=window)
    recent = Counter(t["category"] or "(none)" for t in tickets if t["created"] >= since)
    return {
        "as_of": shown_as_of,
        "tickets": len(tickets),
        "created_after_as_of": sum(1 for t in tickets if t["created"] > as_of),
        "skipped_rows": bad,
        "ignored_values": ignored,
        "per_priority": per_priority,
        "unknown_priorities": sorted(p for p in per_priority if p not in sla),
        "backlog_by_age": {lbl: backlog.get(lbl, 0) for _, lbl in AGE_BUCKETS},
        "top_categories": Counter(t["category"] or "(none)" for t in tickets).most_common(5),
        "reopen_rate_pct": round(100 * reopened / len(resolved_all), 1) if resolved_all else None,
        "csat_average": round(statistics.mean(scores), 2) if scores else None,
        "csat_responses": len(scores),
        "problem_candidates": [
            {"category": c, "tickets": n, "days": window} for c, n in recent.most_common() if n >= repeat
        ],
    }


def to_table(r: dict) -> str:
    out = [
        f"Tickets: {r['tickets']} (as of {r['as_of']})",
        "",
        "Priority  Tickets  Unanswered  Open > target  1st resp in SLA  Resolved in SLA  Median h",
    ]
    for prio, e in r["per_priority"].items():
        first = e.get("first_response_within_pct")
        res = e.get("resolution_within_pct")
        open_past = "-" if e.get("open_past_target") is None else str(e["open_past_target"])
        out.append(
            f"{prio:<9} {e['tickets']:>7}  {e.get('unanswered', 0):>10}  {open_past:>13}  "
            f"{'-' if first is None else f'{first}%':>15}  {'-' if res is None else f'{res}%':>15}  "
            f"{'-' if e['median_resolution_h'] is None else e['median_resolution_h']:>8}"
        )
    unanswered = sum(e.get("unanswered", 0) for e in r["per_priority"].values())
    open_past = sum(e.get("open_past_target") or 0 for e in r["per_priority"].values())
    out += [
        "",
        f"Unanswered tickets: {unanswered}; open past resolution target: {open_past}",
        "Open backlog by age: " + ", ".join(f"{k}: {v}" for k, v in r["backlog_by_age"].items()),
    ]
    out.append("Top categories: " + ", ".join(f"{c} ({n})" for c, n in r["top_categories"]))
    out.append(f"Reopen rate: {r['reopen_rate_pct'] if r['reopen_rate_pct'] is not None else '-'}%")
    out.append(
        f"CSAT: {r['csat_average'] if r['csat_average'] is not None else '-'} "
        f"({r['csat_responses']} responses)"
    )
    cands = r["problem_candidates"]
    out.append(
        "Problem candidates: "
        + (", ".join(f"{c['category']} ({c['tickets']} in {c['days']} days)" for c in cands) or "none")
    )
    if r["skipped_rows"] or r["ignored_values"]:
        out.append(
            f"NOT COUNTED: {len(r['skipped_rows'])} ticket(s), {len(r['ignored_values'])} cell(s): "
            + "; ".join(r["skipped_rows"] + r["ignored_values"])
        )
    if r["unknown_priorities"]:
        out.append("No SLA target for: " + ", ".join(r["unknown_priorities"]))
    return "\n".join(out)


def main(argv: list[str] | None = None) -> int:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("tickets", type=Path, help="ticket export (CSV)")
    ap.add_argument("--format", choices=["table", "json"], default="table")
    ap.add_argument("--as-of", help="report date (YYYY-MM-DD or date-time); default now")
    add_date_format(ap)
    ap.add_argument(
        "--tz",
        help="zone of times that have none: an offset (+08:00; write --tz=-05:00 for a negative one), "
        "UTC or a name such as Europe/Paris; default this machine's zone",
    )
    ap.add_argument("--sla", action="append", default=[], help="P2=1:24 first response:resolution hours")
    ap.add_argument("--window", type=int, default=30, help="days for problem candidates (default 30)")
    ap.add_argument(
        "--repeat", type=int, default=3, help="tickets per category that make a problem candidate"
    )
    ap.add_argument("-o", "--output", type=Path)
    args = ap.parse_args(argv)
    try:
        sla = parse_sla(args.sla)
        zone = parse_zone(args.tz)
        if args.as_of:
            as_of = parse_moment(args.as_of)
            if as_of is None:
                raise InputError(f"--as-of {args.as_of!r} is not a date")
            if re.fullmatch(r"\d{4}-\d{2}-\d{2}", args.as_of.strip()):
                # A report "as of 2026-12-18" includes tickets raised during that day.
                as_of = as_of.replace(hour=23, minute=59, second=59)
        else:
            as_of = datetime.now(zone).replace(tzinfo=None)
        rows = read_csv(args.tickets)
        times = [r[c] for r in rows for c in ("created", "first_response", "resolved")]
        order = date_order(times, args.date_format)
        r = report(rows, sla, as_of, args.window, args.repeat, order, zone)
    except (InputError, ValueError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    if not rows:
        print(f"warning: {args.tickets} has no tickets", file=sys.stderr)
    for line in r["skipped_rows"]:
        print(f"warning: skipped {line}", file=sys.stderr)
    for line in r["ignored_values"]:
        print(f"warning: ignored {line}", file=sys.stderr)
    if r["created_after_as_of"]:
        print(
            f"warning: {r['created_after_as_of']} ticket(s) created after the report time are not in the "
            "SLA numbers or the backlog (check --as-of and --tz)",
            file=sys.stderr,
        )
    for prio in r["unknown_priorities"]:
        print(
            f"warning: no SLA target for priority {prio!r}; add --sla {prio}=first:resolution",
            file=sys.stderr,
        )
    text = json.dumps(r, indent=2, ensure_ascii=False) if args.format == "json" else to_table(r)
    if args.output:
        try:
            args.output.write_text(text + "\n", encoding="utf-8")
        except OSError as exc:
            print(f"error: cannot write {args.output}: {exc}", file=sys.stderr)
            return 2
    else:
        print(text)
    return 1 if r["skipped_rows"] or r["ignored_values"] else 0


if __name__ == "__main__":
    sys.exit(main())
