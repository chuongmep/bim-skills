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

Findings (exit code 1):

  no-task                an asset type in the register without any task
  critical-no-task       an asset with criticality 4 or 5 and no task (a subset of no-task,
                         listed per asset)
  statutory-no-reference a statutory task without a reference
  bad-frequency          a frequency that is not an ISO 8601 duration, or under one week
  bad-duration           a duration that is not a positive number

Examples::

    uv run scripts/ppm_schedule.py register.csv tasks.csv -o schedule.csv
    uv run scripts/ppm_schedule.py register.csv tasks.csv --format json

Exit codes: 0 no findings, 1 findings, 2 usage or input error.
"""

from __future__ import annotations

import argparse
import csv
import io
import json
import math
import re
import statistics
import sys
import unicodedata
from collections import defaultdict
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


def criticality(row: dict) -> int | None:
    scores = [int(row[s]) for s in SCORES if row.get(s, "").isdigit()]
    if scores:
        return max(scores)
    value = row.get("criticality", "")
    return int(value) if value.isdigit() else None


def schedule(register: list[dict], tasks: list[dict]) -> dict:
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
        if hours <= 0:
            findings.append({"rule": "bad-duration", "item": label, "detail": t["duration_h"]})
            continue
        statutory = t.get("statutory", "").lower() in ("yes", "y", "true", "1")
        if statutory and not t.get("reference"):
            findings.append({"rule": "statutory-no-reference", "item": label, "detail": ""})
        library[t["asset_type"]].append({**t, "weeks": weeks, "hours": hours, "statutory": statutory})

    jobs = []
    assets_by_type = defaultdict(list)
    for a in register:
        assets_by_type[a["asset_type"]].append(a)
        crit = criticality(a)
        if not library.get(a["asset_type"]) and crit is not None and crit >= 4:
            findings.append({"rule": "critical-no-task", "item": a["asset"], "detail": f"criticality {crit}"})
        for t in library.get(a["asset_type"], []):
            jobs.append({"asset": a["asset"], "criticality": crit, **t})
    for asset_type in sorted(set(assets_by_type) - set(library)):
        n = len(assets_by_type[asset_type])
        findings.append({"rule": "no-task", "item": asset_type, "detail": f"{n} asset(s)"})

    load: dict[str, list[float]] = defaultdict(lambda: [0.0] * WEEKS)
    visits = []
    seen: dict[tuple, int] = defaultdict(int)
    for job in sorted(jobs, key=lambda j: (-j["hours"], j["weeks"], j["asset"], j["task"])):
        trade = load[job["trade"]]
        period = job["weeks"]
        if period > WEEKS:  # this year for WEEKS/period of the assets (Bresenham share)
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
            for offset in range(min(math.ceil(period), WEEKS)):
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
    parser.add_argument("--format", choices=["table", "json"], default="table")
    args = parser.parse_args(argv)
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    try:
        register = read_csv(args.register, {"asset", "asset_type"})
        tasks = read_csv(args.tasks, {"asset_type", "task", "frequency", "duration_h", "trade", "statutory"})
    except (OSError, csv.Error, InputError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    if not register or not tasks:
        print("warning: the register or the task library has no rows: nothing was planned", file=sys.stderr)
        return 1
    result = schedule(register, tasks)
    if args.output:
        fields = ["week", "asset", "task", "trade", "hours", "statutory", "criticality"]
        with args.output.open("w", newline="", encoding="utf-8") as fh:
            writer = csv.DictWriter(fh, fieldnames=fields)
            writer.writeheader()
            writer.writerows(result["visits"])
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
