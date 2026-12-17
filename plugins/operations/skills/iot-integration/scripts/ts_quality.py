# /// script
# requires-python = ">=3.10"
# dependencies = []
# ///
"""Check building timeseries (BMS trends, meters, IoT sensors) for the faults that break analytics.

Input: a long CSV with one reading per row: ``point_id``, ``timestamp``, ``value`` (column
names configurable). Timestamps are ISO 8601 (``2026-03-29T01:00:00+01:00`` or ``...Z``) or
Unix epoch seconds (read as UTC). Optional ``--ranges`` CSV ``point_id,min,max`` gives the
physical range of each point.

Checks per point (rule names):

  no-offset        timestamps without a UTC offset: repeat or skip an hour at DST changes
  duplicate-time   the same timestamp twice (a DST fall-back hour, or double logging)
  gap              a step longer than ``--gap-factor`` x the expected interval
  flatline         the same value for at least ``--flatline-hours`` (a stuck sensor, or a
                   gateway repeating the last value); points with only 0/1 values are skipped
  out-of-range     a value outside the ``--ranges`` min-max
  non-numeric      values that are not numbers (``null``, ``nan``, text)

The expected interval is ``--interval`` seconds or, if not given, the median step. The
logging method is reported: ``interval`` when the steps are regular (coefficient of
variation below 0.1), else ``irregular`` (change of value, or a broken trend): resample
before averaging it.

Examples::

    uv run scripts/ts_quality.py trends.csv
    uv run scripts/ts_quality.py trends.csv --ranges ranges.csv --interval 300 --format issues

Exit codes: 0 no findings, 1 findings (or no rows), 2 usage or input error.
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import io
import json
import math
import statistics
import sys
import unicodedata
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path

SOURCE = "operations/iot-integration"
SEVERITY = {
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
        return float(text), True
    except ValueError:
        pass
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


def check_point(readings: list, interval: float | None, gap_factor: float, flat_hours: float, rng) -> dict:
    """readings: (epoch, has_offset, value or None, raw)."""
    findings = []
    naive = sum(1 for r in readings if not r[1])
    if naive:
        findings.append(("no-offset", f"{naive} timestamp(s) without a UTC offset"))
    times = sorted(r[0] for r in readings)
    dup = len(times) - len(set(times))
    if dup:
        findings.append(("duplicate-time", f"{dup} repeated timestamp(s)"))
    steps = [b - a for a, b in zip(times, times[1:], strict=False) if b > a]
    expected = interval or (statistics.median(steps) if steps else None)
    logging = "unknown"
    if len(steps) >= 3:
        mean = statistics.fmean(steps)
        cv = statistics.pstdev(steps) / mean if mean else 0
        logging = "interval" if cv < 0.1 else "irregular"
    if expected:
        gaps = [s for s in steps if s > gap_factor * expected]
        if gaps:
            findings.append(("gap", f"{len(gaps)} gap(s), longest {max(gaps) / 3600:.1f} h"))
    bad = [r[3] for r in readings if r[2] is None]
    if bad:
        findings.append(("non-numeric", f"{len(bad)} value(s) such as {bad[0]!r}"))
    series = sorted((r[0], r[2]) for r in readings if r[2] is not None)
    values = {v for _, v in series}
    if series and not values <= {0.0, 1.0}:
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
        "findings": [{"rule": r, "detail": d} for r, d in findings],
    }


def read_ranges(path: Path) -> dict:
    reader = csv.DictReader(io.StringIO(read_text_any(path), newline=""))
    if not {"point_id", "min", "max"} <= set(reader.fieldnames or []):
        raise InputError(f"{path} needs the columns point_id,min,max")
    return {r["point_id"].strip(): (parse_value(r["min"]), parse_value(r["max"])) for r in reader}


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
    parser.add_argument("--flatline-hours", type=float, default=6.0, help="stuck-value duration (default 6)")
    parser.add_argument("--format", choices=["table", "json", "issues"], default="table")
    args = parser.parse_args(argv)
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    if args.gap_factor <= 1 or args.flatline_hours <= 0 or (args.interval is not None and args.interval <= 0):
        print("error: --gap-factor must be > 1, --flatline-hours and --interval > 0", file=sys.stderr)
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
    unreadable = 0
    for row in rows:
        parsed = parse_time(row[args.time_column])
        if parsed is None:
            unreadable += 1
            continue
        raw = row[args.value_column]
        by_point[row[args.point_column].strip()].append((parsed[0], parsed[1], parse_value(raw), raw))
    if unreadable:
        print(f"warning: {unreadable} row(s) with an unreadable timestamp were left out", file=sys.stderr)
    for point in sorted(set(ranges) - set(by_point)):
        print(f"warning: range given for {point}, which has no readings", file=sys.stderr)
    result = {
        "file": str(args.readings),
        "points": {
            p: check_point(r, args.interval, args.gap_factor, args.flatline_hours, ranges.get(p))
            for p, r in sorted(by_point.items())
        },
    }
    n = sum(len(i["findings"]) for i in result["points"].values())
    if args.format == "issues":
        print(json.dumps(to_issues(result, args.readings.name), indent=2, ensure_ascii=False))
    elif args.format == "json":
        print(json.dumps(result, indent=2, ensure_ascii=False))
    else:
        print(f"{args.readings}: {len(result['points'])} point(s), {len(rows)} reading(s), {n} finding(s)")
        for p, info in result["points"].items():
            interval = f"{info['interval_s']:g} s" if info["interval_s"] else "-"
            print(f"  {p}: {info['readings']} readings, {info['logging']}, interval {interval}")
            for f in info["findings"]:
                print(f"    {f['rule']}: {f['detail']}")
    if not by_point:
        print("warning: no readable rows: nothing was checked", file=sys.stderr)
        return 1
    return 1 if n else 0


if __name__ == "__main__":
    sys.exit(main())
