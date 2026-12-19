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
  occupancy    people-hours / (capacity x occupied hours): how well the room size fits the
               group while it is used; intervals of different length weigh by their hours
  utilisation  frequency x occupancy
  peak         90th percentile of count / capacity, weighted by occupied hours

Per type the same figures are averaged over the spaces (each space weighs the same); a space
never occupied or without a capacity has no occupancy or peak and is left out of those two.
A space is counted "used" for the whole interval it is seen in: with long intervals
(sensor bins of 60 min) frequency reads high; use 15 min bins or shorter.

Findings (exit code 1): ``no-capacity`` (space without a positive capacity),
``unknown-space`` (observations for a space not in spaces.csv), ``overlap`` (intervals of
one space that overlap: double counting), ``bad-row`` (unreadable time or count, or a time
with a UTC offset in a file without, or the reverse), ``no-observation`` (a space of spaces.csv
without any usable row: it is missing from the averages; export a row with count 0 for a room
that stayed empty), ``over-available`` (occupied for more hours than available: frequency is
capped at 100 %, so correct --hours-per-day or --available-hours), ``duplicate-space`` (a
space_id twice in spaces.csv; the first row is used).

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
import math
import statistics
import sys
import unicodedata
from collections import Counter, defaultdict
from datetime import datetime, timedelta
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


def p90(values: list[tuple[float, float]]) -> float:
    """Value not exceeded during 90 % of the time, from (value, hours) pairs."""
    total, seen = sum(h for _, h in values), 0.0
    for value, hours in sorted(values):
        seen += hours
        if seen >= 0.9 * total - 1e-9:
            return value
    return 0.0


def mean_of(rows: list[dict], key: str) -> float | None:
    values = [r[key] for r in rows if r[key] is not None]
    return round(statistics.fmean(values), 3) if values else None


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
        if not math.isfinite(cap):
            cap = 0.0
        if s["space_id"] in capacity:
            findings.append({"rule": "duplicate-space", "space": s["space_id"], "detail": "first row used"})
            continue
        capacity[s["space_id"]], kind[s["space_id"]] = cap, s.get("type") or "(no type)"
        if cap <= 0:
            findings.append({"rule": "no-capacity", "space": s["space_id"], "detail": s["capacity"]})
    by_space = defaultdict(list)
    dates_by_space: dict[str, set] = defaultdict(set)
    parsed = []
    for i, o in enumerate(observations, start=2):
        try:
            start, end = parse_datetime(o["start"]), parse_datetime(o["end"])
            count = float(o["count"])
            if (start.tzinfo is None) != (end.tzinfo is None):
                raise ValueError("mixes offset-aware and naive timestamps")
            if end <= start or count < 0 or not math.isfinite(count):
                raise ValueError("end before start, or a negative or non-finite count")
        except (ValueError, TypeError) as exc:
            findings.append({"rule": "bad-row", "space": o["space_id"], "detail": f"line {i}: {exc}"})
            continue
        parsed.append((i, o, start, end, count))
    # Times with and without a UTC offset cannot be compared: keep the kind most rows use.
    kinds = Counter(start.tzinfo is not None for _, _, start, _, _ in parsed)
    aware = kinds.most_common(1)[0][0] if kinds else False
    for i, o, start, end, count in parsed:
        if (start.tzinfo is not None) != aware:
            detail = f"line {i}: {'no UTC offset' if aware else 'a UTC offset'}, unlike most rows"
            findings.append({"rule": "bad-row", "space": o["space_id"], "detail": detail})
            continue
        if o["space_id"] not in capacity:
            findings.append({"rule": "unknown-space", "space": o["space_id"], "detail": f"line {i}"})
            continue
        by_space[o["space_id"]].append((start, end, count))
        last = (end - timedelta(microseconds=1)).date()
        dates_by_space[o["space_id"]].update(
            start.date() + timedelta(days=d) for d in range((last - start.date()).days + 1)
        )
    for space in capacity:
        if space not in by_space:
            findings.append({"rule": "no-observation", "space": space, "detail": "not in the averages"})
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
        occupied = [(c, (e - s).total_seconds() / 3600) for s, e, c in obs if c > 0]
        used = sum(h for _, h in occupied)
        ratios = [(c / cap, h) for c, h in occupied] if cap > 0 else []
        space_hours = available_by_space[space]
        if used > space_hours + 1e-9:
            detail = f"occupied {used:g} h of {space_hours:g} available h; frequency capped at 100 %"
            findings.append({"rule": "over-available", "space": space, "detail": detail})
        frequency = min(1.0, used / space_hours) if space_hours else 0.0
        occupancy = sum(r * h for r, h in ratios) / used if ratios else None
        utilisation = None if cap <= 0 else frequency * (occupancy or 0.0)
        rows[space] = {
            "type": kind[space],
            "capacity": cap,
            "available_hours": round(space_hours, 3),
            "frequency": round(frequency, 3),
            "occupancy": None if occupancy is None else round(occupancy, 3),
            "utilisation": None if utilisation is None else round(utilisation, 3),
            "peak": round(p90(ratios), 3) if ratios else None,
        }
    by_type = defaultdict(list)
    for r in rows.values():
        by_type[r["type"]].append(r)
    types = {
        t: {k: mean_of(rs, k) for k in ("frequency", "occupancy", "utilisation", "peak")}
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
            cells = [r[k] for k in ("frequency", "occupancy", "utilisation", "peak")]
            print(
                f"{t:<20} {r['spaces']:>6} "
                + " ".join("     -" if c is None else f"{c:>6.0%}" for c in cells)
            )
        for f in result["findings"][:20]:
            print(f"  {f['rule']}: {f['space']} {f['detail']}")
        if len(result["findings"]) > 20:
            print(f"  ... and {len(result['findings']) - 20} more (use --format json)")
    if not result["spaces"]:
        print("warning: no usable observation: nothing was analysed", file=sys.stderr)
        return 1
    return 1 if result["findings"] else 0


if __name__ == "__main__":
    sys.exit(main())
