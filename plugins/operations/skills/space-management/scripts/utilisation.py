# /// script
# requires-python = ">=3.10"
# dependencies = []
# ///
"""Space utilisation from occupancy observations or sensor counts, per space and space type.

Inputs:

  observations.csv  ``space_id``, ``start``, ``end`` (ISO 8601 date-times) and ``count``
                    (people seen in the space over that interval; 0 = observed empty)
  spaces.csv        ``space_id``, ``capacity`` (seats or workstations) and optionally
                    ``type`` (meeting room, open desk...)

Per space, over the available hours (``--available-hours``, default: that space's observed
dates x ``--hours-per-day``, 10 h; a space observed on fewer dates is not diluted by the
other spaces' dates):

  frequency    share of the available hours with anyone present (count > 0)
  occupancy    mean count / capacity while occupied (how well the room size fits the group)
  utilisation  frequency x occupancy
  peak         90th percentile of count / capacity over the occupied intervals

Per type the same figures are averaged over the spaces (each space weighs the same).
A space is counted "used" for the whole interval it is seen in: with long intervals
(sensor bins of 60 min) frequency reads high; use 15 min bins or shorter.

Findings (exit code 1): ``no-capacity`` (space without a positive capacity),
``unknown-space`` (observations for a space not in spaces.csv), ``overlap`` (intervals of
one space that overlap: double counting), ``bad-row`` (unreadable time or count).

Examples::

    uv run scripts/utilisation.py observations.csv spaces.csv
    uv run scripts/utilisation.py sensors.csv spaces.csv --available-hours 2200 --format json

Exit codes: 0 no findings, 1 findings (or no usable rows), 2 usage or input error.
"""

from __future__ import annotations

import argparse
import csv
import io
import json
import statistics
import sys
import unicodedata
from collections import defaultdict
from datetime import datetime
from pathlib import Path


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


def parse_datetime(value: str) -> datetime:
    """ISO 8601 date-time, including the ``Z`` UTC suffix on Python 3.10."""
    if value.endswith(("Z", "z")):
        value = value[:-1] + "+00:00"
    return datetime.fromisoformat(value)


def p90(values: list[float]) -> float:
    if len(values) == 1:
        return values[0]
    return statistics.quantiles(values, n=10, method="inclusive")[-1]


def analyse(
    observations: list[dict], spaces: list[dict], available: float | None, hours_per_day: float
) -> dict:
    findings = []
    capacity, kind = {}, {}
    for s in spaces:
        try:
            cap = float(s["capacity"])
        except ValueError:
            cap = 0.0
        capacity[s["space_id"]], kind[s["space_id"]] = cap, s.get("type") or "(no type)"
        if cap <= 0:
            findings.append({"rule": "no-capacity", "space": s["space_id"], "detail": s["capacity"]})
    by_space = defaultdict(list)
    dates_by_space: dict[str, set] = defaultdict(set)
    for i, o in enumerate(observations, start=2):
        try:
            start, end = parse_datetime(o["start"]), parse_datetime(o["end"])
            count = float(o["count"])
            if (start.tzinfo is None) != (end.tzinfo is None):
                raise ValueError("mixes offset-aware and naive timestamps")
            if end <= start or count < 0:
                raise ValueError("end before start or negative count")
        except (ValueError, TypeError):
            findings.append({"rule": "bad-row", "space": o.get("space_id", ""), "detail": f"line {i}"})
            continue
        if o["space_id"] not in capacity:
            findings.append({"rule": "unknown-space", "space": o["space_id"], "detail": f"line {i}"})
            continue
        by_space[o["space_id"]].append((start, end, count))
        dates_by_space[o["space_id"]].add(start.date())
    available_by_space = {
        space: (available if available is not None else len(dates_by_space[space]) * hours_per_day)
        for space in by_space
    }
    hours = available if available is not None else max(available_by_space.values(), default=0.0)
    rows = {}
    for space, obs in sorted(by_space.items()):
        obs.sort()
        if any(b[0] < a[1] for a, b in zip(obs, obs[1:], strict=False)):
            findings.append({"rule": "overlap", "space": space, "detail": "overlapping intervals"})
        cap = capacity[space]
        occupied = [(e - s).total_seconds() / 3600 for s, e, c in obs if c > 0]
        ratios = [c / cap for _, _, c in obs if c > 0] if cap > 0 else []
        space_hours = available_by_space[space]
        frequency = min(1.0, sum(occupied) / space_hours) if space_hours else 0.0
        occupancy = statistics.fmean(ratios) if ratios else 0.0
        rows[space] = {
            "type": kind[space],
            "capacity": cap,
            "available_hours": round(space_hours, 3),
            "frequency": round(frequency, 3),
            "occupancy": round(occupancy, 3),
            "utilisation": round(frequency * occupancy, 3),
            "peak": round(p90(ratios), 3) if ratios else 0.0,
        }
    by_type = defaultdict(list)
    for r in rows.values():
        by_type[r["type"]].append(r)
    types = {
        t: {
            k: round(statistics.fmean(r[k] for r in rs), 3)
            for k in ("frequency", "occupancy", "utilisation", "peak")
        }
        | {"spaces": len(rs)}
        for t, rs in sorted(by_type.items())
    }
    return {"available_hours": hours, "spaces": rows, "types": types, "findings": findings}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("observations", type=Path, help="CSV space_id,start,end,count")
    parser.add_argument("spaces", type=Path, help="CSV space_id,capacity[,type]")
    parser.add_argument("--available-hours", type=float, help="hours the spaces were available in the period")
    parser.add_argument("--hours-per-day", type=float, default=10.0, help="per observed date (default 10)")
    parser.add_argument("--format", choices=["table", "json"], default="table")
    args = parser.parse_args(argv)
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    if (args.available_hours is not None and args.available_hours <= 0) or not 0 < args.hours_per_day <= 24:
        print("error: --available-hours must be > 0 and --hours-per-day 0-24", file=sys.stderr)
        return 2
    try:
        observations = read_csv(args.observations, {"space_id", "start", "end", "count"})
        spaces = read_csv(args.spaces, {"space_id", "capacity"})
    except (OSError, csv.Error, InputError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    result = analyse(observations, spaces, args.available_hours, args.hours_per_day)
    if args.format == "json":
        print(json.dumps(result, indent=2, ensure_ascii=False))
    else:
        print(f"available hours: {result['available_hours']:g}")
        print(f"{'type':<20} {'spaces':>6} {'freq':>6} {'occ':>6} {'util':>6} {'P90':>6}")
        for t, r in result["types"].items():
            print(
                f"{t:<20} {r['spaces']:>6} {r['frequency']:>6.0%} {r['occupancy']:>6.0%} "
                f"{r['utilisation']:>6.0%} {r['peak']:>6.0%}"
            )
        for f in result["findings"][:20]:
            print(f"  {f['rule']}: {f['space']} {f['detail']}")
    if not result["spaces"]:
        print("warning: no usable observation: nothing was analysed", file=sys.stderr)
        return 1
    return 1 if result["findings"] else 0


if __name__ == "__main__":
    sys.exit(main())
