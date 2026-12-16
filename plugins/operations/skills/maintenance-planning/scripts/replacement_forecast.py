# /// script
# requires-python = ">=3.10"
# dependencies = []
# ///
"""Forecast lifecycle replacement costs per year from an asset register CSV.

Each asset is replaced when its life runs out (install year + expected life) and again
every life after that, within the forecast window. Costs are in today's money escalated
by ``--escalation`` per year (compound). Columns (names configurable):

  asset             asset tag or id
  install_date      ISO date (2024-05-01) or a year (2024)
  expected_life     years (a number, or an ISO 8601 duration such as P20Y)
  replacement_cost  cost in today's money

Rows with missing or unreadable values are listed and left out (exit code 1).
An asset already past its life is due in the first forecast year ("overdue").

Examples::

    uv run scripts/replacement_forecast.py assets.csv --start-year 2027 --years 30 --escalation 0.03
    uv run scripts/replacement_forecast.py assets.csv --format json --detail details.csv

Exit codes: 0 all rows used, 1 some rows skipped, 2 usage or input error.
"""

from __future__ import annotations

import argparse
import csv
import json
import re
import sys
from collections import defaultdict
from datetime import date
from pathlib import Path

_ISO_YEARS = re.compile(r"^P(?:(\d+(?:\.\d+)?)Y)?(?:(\d+(?:\.\d+)?)M)?$")


def year_of(value: str) -> int | None:
    value = (value or "").strip()
    match = re.match(r"^(\d{4})", value)
    return int(match.group(1)) if match else None


def life_years(value: str) -> float | None:
    value = (value or "").strip().upper()
    try:
        return float(value) if value else None
    except ValueError:
        match = _ISO_YEARS.match(value)
        if not match or value == "P":
            return None
        return float(match.group(1) or 0) + float(match.group(2) or 0) / 12


def forecast(rows: list[dict], cols: dict[str, str], start: int, years: int, escalation: float) -> dict:
    per_year: dict[int, float] = defaultdict(float)
    events, skipped = [], []
    end = start + years - 1
    for row in rows:
        asset = row.get(cols["asset"], "")
        installed = year_of(row.get(cols["install"], ""))
        life = life_years(row.get(cols["life"], ""))
        try:
            cost = float(str(row.get(cols["cost"], "")).replace(",", ""))
        except ValueError:
            cost = None
        if installed is None or not life or life <= 0 or cost is None:
            skipped.append({"asset": asset, "reason": "missing or unreadable install date, life or cost"})
            continue
        due = installed + life
        while due <= end:
            year = max(start, round(due))
            escalated = cost * (1 + escalation) ** (year - start)
            per_year[year] += escalated
            events.append(
                {"asset": asset, "year": year, "cost": round(escalated, 2), "overdue": round(due) < start}
            )
            due = max(due, start) + life
    return {
        "start_year": start,
        "end_year": end,
        "escalation": escalation,
        "per_year": {y: round(per_year.get(y, 0.0), 2) for y in range(start, end + 1)},
        "total": round(sum(per_year.values()), 2),
        "events": sorted(events, key=lambda e: (e["year"], e["asset"])),
        "skipped": skipped,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("register", type=Path, help="asset register CSV")
    parser.add_argument("--start-year", type=int, default=date.today().year)
    parser.add_argument("--years", type=int, default=30, help="forecast length (default 30)")
    parser.add_argument("--escalation", type=float, default=0.0, help="yearly cost escalation, e.g. 0.03")
    parser.add_argument("--asset-column", default="asset")
    parser.add_argument("--install-column", default="install_date")
    parser.add_argument("--life-column", default="expected_life")
    parser.add_argument("--cost-column", default="replacement_cost")
    parser.add_argument("--detail", type=Path, help="write one row per replacement event to this CSV")
    parser.add_argument("--format", choices=["table", "json"], default="table")
    args = parser.parse_args(argv)
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    if args.years < 1 or args.escalation <= -1:
        print("error: --years must be >= 1 and --escalation > -1", file=sys.stderr)
        return 2
    cols = {
        "asset": args.asset_column,
        "install": args.install_column,
        "life": args.life_column,
        "cost": args.cost_column,
    }
    try:
        with args.register.open(encoding="utf-8-sig", newline="") as fh:
            reader = csv.DictReader(fh)
            rows = list(reader)
            missing = [c for c in cols.values() if c not in (reader.fieldnames or [])]
    except (OSError, csv.Error) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    if missing:
        print(f"error: missing column(s) {', '.join(missing)} in {args.register}", file=sys.stderr)
        return 2
    result = forecast(rows, cols, args.start_year, args.years, args.escalation)
    if args.detail:
        with args.detail.open("w", newline="", encoding="utf-8") as fh:
            writer = csv.DictWriter(fh, fieldnames=["asset", "year", "cost", "overdue"])
            writer.writeheader()
            writer.writerows(result["events"])
    if args.format == "json":
        print(json.dumps(result, indent=2, ensure_ascii=False))
    else:
        print(
            f"Replacement forecast {result['start_year']}-{result['end_year']}, "
            f"escalation {args.escalation:.1%}"
        )
        for year, cost in result["per_year"].items():
            if cost:
                print(f"  {year}: {cost:,.2f}")
        print(f"  total: {result['total']:,.2f}")
        overdue = sum(1 for e in result["events"] if e["overdue"])
        if overdue:
            print(f"  {overdue} asset(s) overdue, counted in {result['start_year']}")
    for s in result["skipped"]:
        print(f"skipped: {s['asset']}: {s['reason']}", file=sys.stderr)
    return 1 if result["skipped"] else 0


if __name__ == "__main__":
    sys.exit(main())
