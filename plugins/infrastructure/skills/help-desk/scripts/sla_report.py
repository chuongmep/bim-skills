# /// script
# requires-python = ">=3.10"
# dependencies = []
# ///
"""Weekly service desk numbers from a ticket export (CSV).

Needs the columns ``id, priority, category, created, first_response, resolved``; uses
``reopened`` (yes/no or a count), ``csat`` (1-5) and ``summary`` when present. Times are
ISO dates or date-times. Reports, per priority, the share of tickets within the first
response and resolution targets, the open backlog by age, top categories, reopen rate,
average CSAT and problem candidates (categories with ``--repeat`` or more tickets in the
last ``--window`` days).

SLA percentages count every ticket that should have been answered or resolved by
``--as-of``: a ticket with no first response counts as a first-response breach
(``unanswered``), and an open ticket past its resolution target counts against the
resolution percentage (``open_past_target``). Tickets created after ``--as-of`` are
excluded from the SLA percentages and the backlog.

Targets are clock hours ``first:resolution`` per priority (defaults P1 0.25:8, P2 1:24,
P3 8:72, P4 16:240); override with ``--sla P2=2:48``. Clock hours, not business hours, and
no paused time: a trend for the weekly review, not contract reporting.

Exit 0 report written, 2 usage or input error.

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
from datetime import datetime, timedelta, timezone
from pathlib import Path

REQUIRED = ("id", "priority", "category", "created", "first_response", "resolved")
DEFAULT_SLA = {"P1": (0.25, 8.0), "P2": (1.0, 24.0), "P3": (8.0, 72.0), "P4": (16.0, 240.0)}
AGE_BUCKETS = ((1, "< 1 day"), (3, "1-3 days"), (7, "3-7 days"), (30, "7-30 days"), (None, "> 30 days"))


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
    text = unicodedata.normalize("NFC", text)
    try:
        dialect = csv.Sniffer().sniff(text.split("\n", 1)[0], delimiters=",;\t")
    except csv.Error:
        dialect = csv.excel
    reader = csv.DictReader(io.StringIO(text), dialect=dialect)
    if not reader.fieldnames:
        raise InputError(f"{path} has no header row")
    rows = []
    for row in reader:
        rows.append({(k or "").strip().lower(): (v or "").strip() for k, v in row.items()})
    missing = [c for c in REQUIRED if c not in {(f or "").strip().lower() for f in reader.fieldnames}]
    if missing:
        raise InputError(f"{path} lacks column(s): {', '.join(missing)}")
    return rows


def parse_time(value: str) -> datetime | None:
    if not value:
        return None
    v = value.strip().replace("Z", "+00:00")
    for fmt in (None, "%Y-%m-%d %H:%M", "%d/%m/%Y %H:%M", "%d/%m/%Y"):
        try:
            t = datetime.fromisoformat(v) if fmt is None else datetime.strptime(v, fmt)
        except ValueError:
            continue
        return t.astimezone(timezone.utc).replace(tzinfo=None) if t.tzinfo else t
    raise ValueError(value)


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


def truthy(value: str) -> bool:
    v = value.strip().lower()
    if v in ("yes", "y", "true"):
        return True
    try:
        return float(v) > 0
    except ValueError:
        return False


def hours(a: datetime, b: datetime) -> float:
    return (b - a).total_seconds() / 3600


def report(rows: list[dict[str, str]], sla: dict, as_of: datetime, window: int, repeat: int) -> dict:
    tickets, bad = [], []
    for row in rows:
        try:
            t = {k: parse_time(row.get(k, "")) for k in ("created", "first_response", "resolved")}
        except ValueError as exc:
            bad.append(f"{row.get('id', '?')}: unreadable time {exc}")
            continue
        if t["created"] is None:
            bad.append(f"{row.get('id', '?')}: no created time")
            continue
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
            ok_first = sum(1 for t in responded if hours(t["created"], t["first_response"]) <= target[0])
            # A ticket counts against resolution once it is resolved or its resolution target has passed.
            open_past = [
                t for t in eligible if t["resolved"] is None and hours(t["created"], as_of) > target[1]
            ]
            resolution_due = len(resolved) + len(open_past)
            ok_res = sum(1 for h in res_hours if h <= target[1])
            entry["first_response_within_pct"] = (
                round(100 * ok_first / len(eligible), 1) if eligible else None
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
    reopened = sum(1 for t in resolved_all if truthy(t.get("reopened", "")))
    scores = []
    for t in tickets:
        try:
            scores.append(float(t.get("csat", "")))
        except ValueError:
            pass
    since = as_of - timedelta(days=window)
    recent = Counter(t["category"] or "(none)" for t in tickets if t["created"] >= since)
    return {
        "as_of": as_of.isoformat(timespec="minutes"),
        "tickets": len(tickets),
        "skipped_rows": bad,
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
    if r["unknown_priorities"]:
        out.append("No SLA target for: " + ", ".join(r["unknown_priorities"]))
    return "\n".join(out)


def main(argv: list[str] | None = None) -> int:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("tickets", type=Path, help="ticket export (CSV)")
    ap.add_argument("--format", choices=["table", "json"], default="table")
    ap.add_argument("--as-of", help="report date (YYYY-MM-DD or date-time); default now (UTC)")
    ap.add_argument("--sla", action="append", default=[], help="P2=1:24 first response:resolution hours")
    ap.add_argument("--window", type=int, default=30, help="days for problem candidates (default 30)")
    ap.add_argument(
        "--repeat", type=int, default=3, help="tickets per category that make a problem candidate"
    )
    ap.add_argument("-o", "--output", type=Path)
    args = ap.parse_args(argv)
    try:
        sla = parse_sla(args.sla)
        if args.as_of:
            as_of = parse_time(args.as_of)
            if re.fullmatch(r"\d{4}-\d{2}-\d{2}", args.as_of.strip()):
                # A report "as of 2026-12-18" includes tickets raised during that day.
                as_of = as_of.replace(hour=23, minute=59, second=59)
        else:
            as_of = datetime.now(timezone.utc).replace(tzinfo=None)
        rows = read_csv(args.tickets)
    except (InputError, ValueError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    if not rows:
        print(f"warning: {args.tickets} has no tickets", file=sys.stderr)
    r = report(rows, sla, as_of, args.window, args.repeat)
    for line in r["skipped_rows"]:
        print(f"warning: skipped {line}", file=sys.stderr)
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
    return 0


if __name__ == "__main__":
    sys.exit(main())
