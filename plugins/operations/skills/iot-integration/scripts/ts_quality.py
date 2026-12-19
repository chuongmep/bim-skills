# /// script
# requires-python = ">=3.10"
# dependencies = []
# ///
"""Check building timeseries (BMS trends, meters, IoT sensors) for the faults that break analytics.

Input: a long CSV with one reading per row: ``point_id``, ``timestamp``, ``value`` (column
names configurable). Timestamps are ISO 8601 (``2026-03-29T01:00:00+01:00`` or ``...Z``) or
Unix epoch numbers (read as UTC; seconds, or milli-, micro- or nanoseconds by their size; a
number outside 1973-2128 such as ``20260113`` is unreadable, not a date). Optional
``--ranges`` CSV ``point_id,min,max`` gives the physical range of each point.

Checks per point (rule names):

  bad-timestamp    timestamps that cannot be read (other date orders are never guessed); those
                   rows are left out of the other checks
  no-offset        timestamps without a UTC offset: repeat or skip an hour at DST changes
  duplicate-time   the same timestamp twice (a DST fall-back hour, or double logging)
  gap              a step longer than ``--gap-factor`` x the expected interval
  late-start       no reading for that long at the start of the period
  stopped          no reading for that long until the end of the period (a dead sensor)
  no-readings      a point of ``--ranges`` that is not in the file
  flatline         the same value for at least ``--flatline-hours`` (a stuck sensor, or a
                   gateway repeating the last value); points with only 0/1 values are
                   skipped, and points whose id matches ``--steady`` (setpoints, modes)
  out-of-range     a value outside the ``--ranges`` min-max
  non-numeric      values that are not numbers (``null``, ``nan``, text)

The period runs from the first to the last reading of the whole file; give ``--from`` and
``--to`` when every point may have stopped, or when one wrong date stretches it.
``complete_pct`` is the readings in the period / the readings expected at the interval (not
meaningful for change-of-value logs).

The expected interval is ``--interval`` seconds or, if not given, the median step (for a point
with one reading: the median of the other points). The
logging method is reported: ``interval`` when the steps are regular (coefficient of
variation below 0.1), else ``irregular`` (change of value, or a broken trend): resample
before averaging it.

Examples::

    uv run scripts/ts_quality.py trends.csv
    uv run scripts/ts_quality.py trends.csv --ranges ranges.csv --interval 300 --format issues
    uv run scripts/ts_quality.py trends.csv --from 2026-01-01T00:00Z --to 2026-02-01T00:00Z --steady "_SP$"

Exit codes: 0 no findings, 1 findings (or no rows), 2 usage or input error.
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import io
import json
import math
import re
import statistics
import sys
import unicodedata
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path

SOURCE = "operations/iot-integration"
SEVERITY = {
    "bad-timestamp": "major",
    "late-start": "minor",
    "stopped": "major",
    "no-readings": "major",
    "no-offset": "major",
    "duplicate-time": "minor",
    "gap": "major",
    "flatline": "major",
    "out-of-range": "major",
    "non-numeric": "minor",
}


class InputError(Exception):
    """Unreadable input (exit code 2)."""


def read_text_any(path: Path) -> str:
    data = path.read_bytes()
    encodings = ["utf-16"] if data.startswith((b"\xff\xfe", b"\xfe\xff")) else ["utf-8-sig", "cp1252"]
    for encoding in encodings:
        try:
            return unicodedata.normalize("NFC", data.decode(encoding))
        except UnicodeError:
            continue
    raise InputError(f"cannot decode {path}: save it as UTF-8")


def parse_time(text: str) -> tuple[float, bool] | None:
    """(epoch seconds, has offset) or None. A naive time is read as UTC to order it."""
    text = (text or "").strip()
    if not text:
        return None
    try:
        number = float(text)
    except ValueError:
        pass
    else:
        while math.isfinite(number) and number > 1e11:  # milli-, micro-, nanoseconds
            number /= 1000
        return (number, True) if 1e8 <= number < 5e9 else None  # 1973 to 2128
    try:
        dt = datetime.fromisoformat(text.replace("Z", "+00:00").replace(" ", "T", 1))
    except ValueError:
        return None
    aware = dt.tzinfo is not None
    return (dt if aware else dt.replace(tzinfo=timezone.utc)).timestamp(), aware


def parse_value(text: str) -> float | None:
    try:
        value = float((text or "").strip())
    except ValueError:
        return None
    return value if math.isfinite(value) else None


def median_step(readings: list) -> float | None:
    times = sorted({r[0] for r in readings})
    return (
        statistics.median(b - a for a, b in zip(times, times[1:], strict=False)) if len(times) > 1 else None
    )


def check_point(
    readings: list,
    interval: float | None,
    gap_factor: float,
    flat_hours: float | None,
    rng,
    period: tuple[float, float] | None = None,
    bad_times: list[str] | None = None,
    fallback: float | None = None,
) -> dict:
    """readings: (epoch, has_offset, value or None, raw). ``flat_hours`` None skips the flatline check."""
    findings = []
    if bad_times:
        detail = f"{len(bad_times)} unreadable timestamp(s) left out, such as {bad_times[0]!r}"
        findings.append(("bad-timestamp", detail))
    naive = sum(1 for r in readings if not r[1])
    if naive:
        findings.append(("no-offset", f"{naive} timestamp(s) without a UTC offset"))
    times = sorted(r[0] for r in readings)
    dup = len(times) - len(set(times))
    if dup:
        findings.append(("duplicate-time", f"{dup} repeated timestamp(s)"))
    steps = [b - a for a, b in zip(times, times[1:], strict=False) if b > a]
    expected = interval or (statistics.median(steps) if steps else fallback)
    complete = None
    logging = "unknown"
    if len(steps) >= 3:
        mean = statistics.fmean(steps)
        cv = statistics.pstdev(steps) / mean if mean else 0
        logging = "interval" if cv < 0.1 else "irregular"
    if expected:
        gaps = [s for s in steps if s > gap_factor * expected]
        if gaps:
            findings.append(("gap", f"{len(gaps)} gap(s), longest {max(gaps) / 3600:.1f} h"))
    if expected and times and period:
        late, silent = times[0] - period[0], period[1] - times[-1]
        if late > gap_factor * expected:
            findings.append(("late-start", f"first reading {late / 3600:.1f} h after the period starts"))
        if silent > gap_factor * expected:
            findings.append(("stopped", f"no reading in the last {silent / 3600:.1f} h of the period"))
        inside = len({t for t in times if period[0] <= t <= period[1]})
        due = math.floor((period[1] - period[0]) / expected + 1e-6) + 1
        complete = round(min(100.0, 100.0 * inside / due), 1)
    bad = [r[3] for r in readings if r[2] is None]
    if bad:
        findings.append(("non-numeric", f"{len(bad)} value(s) such as {bad[0]!r}"))
    series = sorted((r[0], r[2]) for r in readings if r[2] is not None)
    values = {v for _, v in series}
    if series and flat_hours is not None and not values <= {0.0, 1.0}:
        longest, start = 0.0, 0
        for i in range(1, len(series) + 1):
            if i == len(series) or series[i][1] != series[start][1]:
                longest = max(longest, series[i - 1][0] - series[start][0])
                start = i
        if longest >= flat_hours * 3600:
            findings.append(("flatline", f"same value for {longest / 3600:.1f} h"))
    if rng is not None and series:
        low, high = rng
        out = [v for _, v in series if (low is not None and v < low) or (high is not None and v > high)]
        if out:
            findings.append(("out-of-range", f"{len(out)} value(s) outside {low}..{high}, e.g. {out[0]:g}"))
    return {
        "readings": len(readings),
        "interval_s": round(expected, 1) if expected else None,
        "logging": logging,
        "complete_pct": complete,
        "findings": [{"rule": r, "detail": d} for r, d in findings],
    }


def read_ranges(path: Path) -> dict:
    reader = csv.DictReader(io.StringIO(read_text_any(path), newline=""))
    if not {"point_id", "min", "max"} <= set(reader.fieldnames or []):
        raise InputError(f"{path} needs the columns point_id,min,max")
    out: dict[str, tuple] = {}
    for r in reader:
        point = (r["point_id"] or "").strip()
        low, high = parse_value(r["min"]), parse_value(r["max"])
        for text, value in ((r["min"], low), (r["max"], high)):
            if (text or "").strip() and value is None:
                raise InputError(f"{path}: {point}: {text!r} is not a number")
        if low is not None and high is not None and low > high:
            raise InputError(f"{path}: {point}: min {low:g} is above max {high:g}")
        if out.get(point, (low, high)) != (low, high):
            raise InputError(f"{path}: {point} has two different ranges")
        out[point] = (low, high)
    return out


def to_issues(result: dict, source_name: str) -> dict:
    issues = []
    for point, info in result["points"].items():
        for f in info["findings"]:
            key = hashlib.sha1(f"{f['rule']}|{point}".encode()).hexdigest()[:12]
            issues.append(
                {
                    "id": f"TS-{len(issues) + 1:04d}",
                    "title": f"{f['rule']}: {point}",
                    "description": f["detail"],
                    "category": "data",
                    "severity": SEVERITY[f["rule"]],
                    "status": "open",
                    "elements": [],
                    "labels": ["IoT"],
                    "assigned_to": None,
                    "data": {"key": key, "point_id": point, "rule": f["rule"]},
                }
            )
    return {
        "schema": "bim-skills/issues@1",
        "source": SOURCE,
        "generated": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "models": [source_name],
        "issues": issues,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("readings", type=Path, help="CSV point_id,timestamp,value")
    parser.add_argument("--point-column", default="point_id")
    parser.add_argument("--time-column", default="timestamp")
    parser.add_argument("--value-column", default="value")
    parser.add_argument("--ranges", type=Path, help="CSV point_id,min,max")
    parser.add_argument("--interval", type=float, help="expected seconds between readings (default: median)")
    parser.add_argument(
        "--gap-factor", type=float, default=3.0, help="gap = step > factor x interval (default 3)"
    )
    parser.add_argument(
        "--from", dest="start", help="start of the period (default: first reading of the file)"
    )
    parser.add_argument("--to", dest="end", help="end of the period (default: last reading of the file)")
    parser.add_argument(
        "--steady", metavar="REGEX", help="point ids that may stay constant (setpoints, modes): no flatline"
    )
    parser.add_argument("--flatline-hours", type=float, default=6.0, help="stuck-value duration (default 6)")
    parser.add_argument("--format", choices=["table", "json", "issues"], default="table")
    args = parser.parse_args(argv)
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    if args.gap_factor <= 1 or args.flatline_hours <= 0 or (args.interval is not None and args.interval <= 0):
        print("error: --gap-factor must be > 1, --flatline-hours and --interval > 0", file=sys.stderr)
        return 2
    bounds = []
    for option, text in (("--from", args.start), ("--to", args.end)):
        parsed = parse_time(text) if text else None
        if text and parsed is None:
            print(f"error: {option} {text!r} is not an ISO 8601 time", file=sys.stderr)
            return 2
        bounds.append(parsed[0] if parsed else None)
    try:
        steady = re.compile(args.steady) if args.steady else None
    except re.error as exc:
        print(f"error: bad --steady: {exc}", file=sys.stderr)
        return 2
    try:
        reader = csv.DictReader(io.StringIO(read_text_any(args.readings), newline=""))
        rows = list(reader)
        cols = [args.point_column, args.time_column, args.value_column]
        missing = [c for c in cols if c not in (reader.fieldnames or [])]
        if missing:
            raise InputError(f"missing column(s) {', '.join(missing)} in {args.readings}")
        ranges = read_ranges(args.ranges) if args.ranges else {}
    except (OSError, csv.Error, InputError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    by_point: dict[str, list] = defaultdict(list)
    bad_times: dict[str, list[str]] = defaultdict(list)
    for row in rows:
        point = (row[args.point_column] or "").strip()
        parsed = parse_time(row[args.time_column])
        if parsed is None:
            bad_times[point].append(row[args.time_column] or "")
            continue
        raw = row[args.value_column]
        by_point[point].append((parsed[0], parsed[1], parse_value(raw), raw))
    times = [r[0] for readings in by_point.values() for r in readings]
    period = None
    if times:
        period = (
            bounds[0] if bounds[0] is not None else min(times),
            bounds[1] if bounds[1] is not None else max(times),
        )
        if period[0] > period[1]:
            print("error: the period ends before it starts (--from, --to)", file=sys.stderr)
            return 2
    medians = [s for s in map(median_step, by_point.values()) if s]
    fallback = statistics.median(medians) if medians else None
    names = sorted({*by_point, *bad_times})
    constant = {p for p in names if steady and steady.search(p)}
    if steady:
        print(f"note: {len(constant)} point(s) match --steady: no flatline check", file=sys.stderr)
    result = {
        "file": str(args.readings),
        "points": {
            p: check_point(
                by_point.get(p, []),
                args.interval,
                args.gap_factor,
                None if p in constant else args.flatline_hours,
                ranges.get(p),
                period,
                bad_times.get(p),
                fallback,
            )
            for p in names
        },
    }
    for p in sorted(set(ranges) - set(names)):
        result["points"][p] = check_point([], None, args.gap_factor, None, None)
        result["points"][p]["findings"].append(
            {"rule": "no-readings", "detail": "in --ranges, but the file has no row for it"}
        )
    n = sum(len(i["findings"]) for i in result["points"].values())
    if args.format == "issues":
        print(json.dumps(to_issues(result, args.readings.name), indent=2, ensure_ascii=False))
    elif args.format == "json":
        print(json.dumps(result, indent=2, ensure_ascii=False))
    else:
        print(f"{args.readings}: {len(result['points'])} point(s), {len(rows)} reading(s), {n} finding(s)")
        for p, info in result["points"].items():
            interval = f"{info['interval_s']:g} s" if info["interval_s"] else "-"
            complete = "" if info["complete_pct"] is None else f", {info['complete_pct']:g} % complete"
            print(f"  {p}: {info['readings']} readings, {info['logging']}, interval {interval}{complete}")
            for f in info["findings"]:
                print(f"    {f['rule']}: {f['detail']}")
    if not by_point:
        print("warning: no readable rows: nothing was checked", file=sys.stderr)
        return 1
    return 1 if n else 0


if __name__ == "__main__":
    sys.exit(main())
