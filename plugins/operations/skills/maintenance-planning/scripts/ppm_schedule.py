# /// script
# requires-python = ">=3.10"
# dependencies = []
# ///
"""Build a levelled 52-week planned preventive maintenance (PPM) schedule from a register and a task library.

Inputs:

  register.csv   ``asset``, ``asset_type`` and optionally ``criticality`` (1-5), or the four
                 scores ``safety``, ``service``, ``compliance``, ``cost`` (1-5 each), from
                 which criticality = the highest of the four (never the mean: one severe
                 consequence makes the asset critical)
  last_done.csv  optional (``--last-done``, with ``--start`` = the first day of week 1):
                 ``asset``, ``task``, ``last_done`` (yyyy-mm-dd); the latest date per asset
                 and task counts
  tasks.csv      ``asset_type``, ``task``, ``frequency`` (ISO 8601: ``P1W``, ``P1M``, ``P3M``,
                 ``P1Y``, ``P2Y``...), ``duration_h``, ``trade``, ``statutory`` (yes/no) and
                 optionally ``reference`` (the regulation or standard behind a statutory task)

Each asset gets every task of its type. Months are 52/12 weeks, exact (a ``P1M`` task is
4.33 weeks, so it gets 12 visits a year, not 13). Start weeks are levelled per trade:
tasks are placed longest first, each at the phase (within its period) that keeps that
trade's peak week lowest; a period that does not divide 52 weeks is phased across assets
so the annual total stays close to 52/period. A task with a period over 52 weeks is
planned this year on 52/period of the assets of that type (a P2Y task on every other
asset); the CMMS must alternate the years. Sub-weekly tasks (``P1D``, ``P6D``) are not
planned here: put them on a route.

With a last-done date the first visit falls in a week that ends by last done + frequency, at most
a quarter of the period early, and a task longer than a year is planned only if it falls due this
year. Without one the phase follows the workload alone and can miss a statutory date.

Findings (exit code 1):

  no-task                an asset type in the register without any task
  critical-no-task       an asset with criticality 4 or 5 and no task (a subset of no-task,
                         listed per asset)
  statutory-no-reference a statutory task without a reference
  bad-frequency          a frequency that is not an ISO 8601 duration, or under one week
  bad-duration           a duration that is not a positive number
  bad-criticality        a criticality or score that is not a whole number from 1 to 5 (ignored)
  bad-statutory          a ``statutory`` value other than yes or no (planned as statutory)
  duplicate-asset        an asset twice in the register (only the first row is planned)
  overdue                last done + frequency is before the plan starts (planned in week 1)
  no-last-done           a statutory task of an asset without a date in the last-done file
  bad-last-done          a last-done date that is not yyyy-mm-dd
  unknown-last-done      a last-done row for an asset and task that are not in the plan

Examples::

    uv run scripts/ppm_schedule.py register.csv tasks.csv -o schedule.csv
    uv run scripts/ppm_schedule.py register.csv tasks.csv --format json
    uv run scripts/ppm_schedule.py register.csv tasks.csv --last-done done.csv --start 2027-01-04

Exit codes: 0 no findings, 1 findings, 2 usage or input error.
"""

from __future__ import annotations

import argparse
import calendar
import csv
import io
import json
import math
import re
import statistics
import sys
import unicodedata
from collections import defaultdict
from datetime import date, timedelta
from pathlib import Path

WEEKS = 52
FREQ = re.compile(r"^P(?:(\d+)Y)?(?:(\d+)M)?(?:(\d+)W)?(?:(\d+)D)?$")
SCORES = ("safety", "service", "compliance", "cost")


class InputError(Exception):
    """Unreadable input (exit code 2)."""


def read_csv(path: Path, required: set[str]) -> list[dict]:
    data = path.read_bytes()
    encodings = ["utf-16"] if data.startswith((b"\xff\xfe", b"\xfe\xff")) else ["utf-8-sig", "cp1252"]
    for encoding in encodings:
        try:
            text = unicodedata.normalize("NFC", data.decode(encoding))
            break
        except UnicodeError:
            continue
    else:
        raise InputError(f"cannot decode {path}: save it as UTF-8")
    reader = csv.DictReader(io.StringIO(text, newline=""))
    missing = required - set(reader.fieldnames or [])
    if missing:
        raise InputError(f"missing column(s) {', '.join(sorted(missing))} in {path}")
    return [{k: (v or "").strip() for k, v in r.items() if k} for r in reader]


def period_weeks(text: str) -> float | None:
    """ISO 8601 duration to weeks (months are 52/12 weeks, exact); None if unreadable or < 1 week."""
    match = FREQ.match((text or "").strip().upper())
    if not match or text.strip().upper() == "P":
        return None
    y, m, w, d = (int(g or 0) for g in match.groups())
    weeks = y * WEEKS + m * WEEKS / 12 + w + d / 7
    return weeks if weeks >= 1 else None


def due_date(last_done: date, frequency: str) -> date:
    """Calendar date of last done + an ISO 8601 frequency (31 January + P1M is the last of February)."""
    y, m, w, d = (int(g or 0) for g in FREQ.match(frequency.strip().upper()).groups())
    year, month = divmod(last_done.year * 12 + last_done.month - 1 + y * 12 + m, 12)
    day = min(last_done.day, calendar.monthrange(year, month + 1)[1])
    return date(year, month + 1, day) + timedelta(days=w * 7 + d)


def rank(text: str) -> int | None:
    """A whole score from 1 to 5, also as a spreadsheet writes it (``4.0``, ``4,0``); else None."""
    try:
        value = float((text or "").replace(",", "."))
    except ValueError:
        return None
    return int(value) if value in (1, 2, 3, 4, 5) else None


def criticality(row: dict) -> int | None:
    scores = [s for s in (rank(row.get(k, "")) for k in SCORES) if s is not None]
    return max(scores) if scores else rank(row.get("criticality", ""))


def first_weeks(due: date, period: float, start: date) -> tuple[int, int]:
    """Earliest and latest week index of the first visit: the latest week ends by the due date."""
    latest = max(0, ((due - start).days - 6) // 7)
    return max(0, latest - math.floor(period / 4)), latest


def read_last_done(rows: list[dict]) -> tuple[dict[tuple[str, str], date], list[dict]]:
    out: dict[tuple[str, str], date] = {}
    findings = []
    for r in rows:
        key = (r["asset"], r["task"])
        if not r["last_done"]:
            continue
        try:
            done = date.fromisoformat(r["last_done"])
        except ValueError:
            detail = f"{r['last_done']!r} is not yyyy-mm-dd"
            findings.append({"rule": "bad-last-done", "item": ": ".join(key), "detail": detail})
            continue
        out[key] = max(done, out.get(key, done))
    return out, findings


def schedule(
    register: list[dict],
    tasks: list[dict],
    last_done: dict[tuple[str, str], date] | None = None,
    start: date | None = None,
) -> dict:
    findings = []
    library = defaultdict(list)
    for t in tasks:
        weeks = period_weeks(t["frequency"])
        try:
            hours = float(t["duration_h"].replace(",", "."))
        except ValueError:
            hours = -1
        label = f"{t['asset_type']}: {t['task']}"
        if weeks is None:
            findings.append({"rule": "bad-frequency", "item": label, "detail": t["frequency"]})
            continue
        if not math.isfinite(hours) or hours <= 0:
            findings.append({"rule": "bad-duration", "item": label, "detail": t["duration_h"]})
            continue
        mark = t.get("statutory", "").lower()
        statutory = mark not in ("no", "n", "false", "0", "")
        if statutory and mark not in ("yes", "y", "true", "1"):
            detail = f"{t['statutory']!r} is not yes or no; planned as statutory"
            findings.append({"rule": "bad-statutory", "item": label, "detail": detail})
        if statutory and not t.get("reference"):
            findings.append({"rule": "statutory-no-reference", "item": label, "detail": ""})
        library[t["asset_type"]].append({**t, "weeks": weeks, "hours": hours, "statutory": statutory})

    jobs = []
    assets_by_type = defaultdict(list)
    known_assets = set()
    for a in register:
        if a["asset"] in known_assets:
            findings.append({"rule": "duplicate-asset", "item": a["asset"], "detail": "first row planned"})
            continue
        known_assets.add(a["asset"])
        for column in ("criticality", *SCORES):
            if a.get(column) and rank(a[column]) is None:
                detail = f"{column} {a[column]!r} is not 1-5"
                findings.append({"rule": "bad-criticality", "item": a["asset"], "detail": detail})
        assets_by_type[a["asset_type"]].append(a)
        crit = criticality(a)
        if not library.get(a["asset_type"]) and crit is not None and crit >= 4:
            findings.append({"rule": "critical-no-task", "item": a["asset"], "detail": f"criticality {crit}"})
        for t in library.get(a["asset_type"], []):
            jobs.append({"asset": a["asset"], "criticality": crit, **t})
    for asset_type in sorted(set(assets_by_type) - set(library)):
        n = len(assets_by_type[asset_type])
        findings.append({"rule": "no-task", "item": asset_type, "detail": f"{n} asset(s)"})

    planned = {(j["asset"], j["task"]) for j in jobs}
    for asset, task in sorted(set(last_done or {}) - planned):
        findings.append(
            {"rule": "unknown-last-done", "item": f"{asset}: {task}", "detail": "not in the plan"}
        )

    load: dict[str, list[float]] = defaultdict(lambda: [0.0] * WEEKS)
    visits = []
    seen: dict[tuple, int] = defaultdict(int)
    for job in sorted(jobs, key=lambda j: (-j["hours"], j["weeks"], j["asset"], j["task"])):
        trade = load[job["trade"]]
        period = job["weeks"]
        done = (last_done or {}).get((job["asset"], job["task"]))
        item = f"{job['asset']}: {job['task']}"
        earliest, latest = 0, math.ceil(period) - 1
        if done is not None and start is not None:
            due = due_date(done, job["frequency"])
            earliest, latest = first_weeks(due, period, start)
            if due < start:
                findings.append({"rule": "overdue", "item": item, "detail": f"was due {due.isoformat()}"})
            if latest >= WEEKS:  # due after this plan
                continue
        elif last_done is not None and job["statutory"]:
            findings.append({"rule": "no-last-done", "item": item, "detail": "first visit not checked"})
        if period > WEEKS and done is not None:
            candidates = [[offset] for offset in range(earliest, latest + 1)]
        elif period > WEEKS:  # this year for WEEKS/period of the assets (Bresenham share)
            k = (job["asset_type"], job["task"])
            n, seen[k] = seen[k], seen[k] + 1
            if math.floor((n + 1) * WEEKS / period) == math.floor(n * WEEKS / period):
                continue
            candidates = [[offset] for offset in range(WEEKS)]
        else:
            # Try each phase within the period and keep every visit inside the 52 weeks.
            # floor(offset + k*period) gives a P1M task 12 visits at every phase; a period
            # that does not divide 52 weeks gets 2 visits for some phases and 1 for others,
            # so the total across assets stays close to 52/period.
            candidates = []
            for offset in range(earliest, min(latest, WEEKS - 1) + 1):
                weeks = []
                k = 0
                while True:
                    # The tiny epsilon keeps an exact multiple of the period (for example
                    # 3 x 52/3 weeks for P4M) out of the year: 51.99999999999999 must be 52.
                    w = math.floor(offset + k * period + 1e-9)
                    if w >= WEEKS:
                        break
                    weeks.append(w)
                    k += 1
                if weeks:
                    candidates.append(weeks)
        best, best_peak = 0, None
        for index, weeks in enumerate(candidates):
            peak = max((trade[w] + job["hours"] for w in weeks), default=0.0)
            if best_peak is None or peak < best_peak - 1e-9:
                best, best_peak = index, peak
        for w in candidates[best]:
            trade[w] += job["hours"]
            visits.append(
                {
                    "week": w + 1,
                    "asset": job["asset"],
                    "task": job["task"],
                    "trade": job["trade"],
                    "hours": job["hours"],
                    "statutory": job["statutory"],
                    "criticality": job["criticality"],
                }
            )
    per_trade = {
        t: {
            "hours": round(sum(w), 2),
            "peak_week_h": round(max(w), 2),
            "mean_week_h": round(statistics.fmean(w), 2),
        }
        for t, w in sorted(load.items())
    }
    return {
        "visits": sorted(visits, key=lambda v: (v["week"], v["trade"], v["asset"], v["task"])),
        "per_trade": per_trade,
        "per_week": {t: [round(h, 2) for h in w] for t, w in sorted(load.items())},
        "findings": findings,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument(
        "register", type=Path, help="CSV asset,asset_type[,criticality or safety,service,...]"
    )
    parser.add_argument("tasks", type=Path, help="CSV asset_type,task,frequency,duration_h,trade,statutory")
    parser.add_argument("-o", "--output", type=Path, help="write one row per visit to this CSV")
    parser.add_argument("--last-done", type=Path, help="CSV asset,task,last_done (yyyy-mm-dd); needs --start")
    parser.add_argument("--start", help="first day of week 1, yyyy-mm-dd")
    parser.add_argument("--format", choices=["table", "json"], default="table")
    args = parser.parse_args(argv)
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    try:
        start = date.fromisoformat(args.start) if args.start else None
    except ValueError:
        print(f"error: --start {args.start!r} is not yyyy-mm-dd", file=sys.stderr)
        return 2
    if args.last_done and start is None:
        print("error: --last-done needs --start (the first day of week 1)", file=sys.stderr)
        return 2
    try:
        done_rows = read_csv(args.last_done, {"asset", "task", "last_done"}) if args.last_done else None
        register = read_csv(args.register, {"asset", "asset_type"})
        tasks = read_csv(args.tasks, {"asset_type", "task", "frequency", "duration_h", "trade", "statutory"})
    except (OSError, csv.Error, InputError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    if not register or not tasks:
        print("warning: the register or the task library has no rows: nothing was planned", file=sys.stderr)
        return 1
    last_done, bad_dates = read_last_done(done_rows) if done_rows is not None else (None, [])
    result = schedule(register, tasks, last_done, start)
    result["findings"] += bad_dates
    if last_done is None and any(v["statutory"] for v in result["visits"]):
        print(
            "note: statutory tasks are planned without knowing when they were last done: pass --last-done "
            "and --start, or check each first visit against the certificate",
            file=sys.stderr,
        )
    if args.output:
        fields = ["week", "asset", "task", "trade", "hours", "statutory", "criticality"]
        try:
            with args.output.open("w", newline="", encoding="utf-8") as fh:
                writer = csv.DictWriter(fh, fieldnames=fields)
                writer.writeheader()
                writer.writerows(result["visits"])
        except OSError as exc:
            print(f"error: cannot write {args.output}: {exc}", file=sys.stderr)
            return 2
    if args.format == "json":
        print(json.dumps(result, indent=2, ensure_ascii=False))
    else:
        print(f"{len(result['visits'])} visit(s) in {WEEKS} weeks")
        for trade, s in result["per_trade"].items():
            print(
                f"  {trade}: {s['hours']:g} h/year, mean {s['mean_week_h']:g} h/week, "
                f"peak {s['peak_week_h']:g}"
            )
        for f in result["findings"]:
            print(f"  {f['rule']}: {f['item']} {f['detail']}".rstrip())
    return 1 if result["findings"] else 0


if __name__ == "__main__":
    sys.exit(main())
