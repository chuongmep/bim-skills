# /// script
# requires-python = ">=3.10"
# ///
"""Check a certification credit tracker CSV: totals per system, gaps and overdue items.

The tracker has the columns of ``assets/credit-tracker.csv`` (at least ``system``,
``version``, ``credit_code``, ``credit_name``, ``status``). Findings:

* ``bad-status``: status is not Yes, Maybe or No;
* ``prerequisite-not-yes``: a prerequisite (``points_available`` = ``required``) is not Yes;
* ``yes-incomplete``: a Yes credit without an owner, evidence or due date;
* ``points-over-available``: ``points_targeted`` is above ``points_available`` (``6``, ``1-3``,
  ``1-4 of 1-7``: the upper value of the row's own range; ``required`` is 0). Only the available
  points count in the totals;
* ``bad-points``, ``bad-date``: a cell whose text is not a number, range or YYYY-MM-DD date;
* ``overdue``: a due date (YYYY-MM-DD) before ``--today`` on a Yes or Maybe credit;
* ``stale-check``: ``last_checked`` older than ``--stale-months`` (default 12): the guide or
  the addenda may have changed;
* ``evidence-missing``: ``evidence_path`` does not exist under ``--evidence-dir``;
* ``below-target``: the Yes points of a system and version are under ``--target-points``,
  or under the LEED level given with ``--target-level`` (Certified 40, Silver 50, Gold 60,
  Platinum 80; LEED v4, v4.1 and v5 use the same thresholds; Platinum in v5 also has
  credit minimums this script does not check).

Points come from ``points_targeted`` (a number; empty counts 0). The script does not
score credits: thresholds and credit rules come from the reference guide.

Examples::

    uv run scripts/credit_tracker_check.py tracker.csv
    uv run scripts/credit_tracker_check.py tracker.csv --target-level gold --evidence-dir ./evidence
    uv run scripts/credit_tracker_check.py tracker.csv --today 2027-03-01 --format json

Exit codes: 0 no findings, 1 findings, 2 usage or input error.
"""

from __future__ import annotations

import argparse
import csv
import io
import json
import math
import re
import sys
import unicodedata
from collections import defaultdict
from datetime import date
from pathlib import Path

REQUIRED = {"system", "version", "credit_code", "credit_name", "status"}
LEED_LEVELS = {"certified": 40, "silver": 50, "gold": 60, "platinum": 80}


def read_text(path: Path) -> str:
    raw = path.read_bytes()
    if raw.startswith((b"\xff\xfe", b"\xfe\xff")):
        text = raw.decode("utf-16")
    else:
        try:
            text = raw.decode("utf-8-sig")
        except UnicodeDecodeError:
            try:
                text = raw.decode("cp1252")
            except UnicodeDecodeError:
                raise ValueError(f"{path.name}: cannot decode (use UTF-8)") from None
    return unicodedata.normalize("NFC", text)


def parse_date(text: str) -> date | None:
    try:
        return date.fromisoformat(text.strip()) if text and text.strip() else None
    except ValueError:
        return None


def max_points(text: str) -> float | None:
    """Upper value of ``6``, ``1-3`` or ``1-4 of 1-7`` (here 4), 0 for ``required``."""
    if text.lower() == "required":
        return 0.0
    num = r"\d+(?:\.\d+)?"
    m = re.fullmatch(rf"(?:up to\s+|{num}\s*(?:-|\u2013|to)\s*)?({num})(?:\s+of\s+.*)?", text, re.I)
    return float(m.group(1)) if m else None


def months_between(a: date, b: date) -> int:
    return (b.year - a.year) * 12 + (b.month - a.month)


def check(rows: list[dict], args: argparse.Namespace) -> dict:
    findings: dict[str, list[str]] = defaultdict(list)
    totals: dict[str, dict[str, float]] = defaultdict(lambda: {"yes": 0.0, "maybe": 0.0, "credits": 0})
    for n, raw in enumerate(rows, start=2):
        row = {k: (v or "").strip() for k, v in raw.items() if k}

        def get(key: str, row: dict = row) -> str:
            return row.get(key, "")

        label = f"line {n} {get('system')} {get('credit_code') or get('credit_name')}".strip()
        status = get("status").lower()
        if status not in {"yes", "maybe", "no"}:
            findings["bad-status"].append(f"{label}: {get('status')!r}")
        key = f"{get('system')} {get('version')}".strip()
        points_text = get("points_targeted")
        try:
            points = float(points_text) if points_text else 0.0
            if not math.isfinite(points) or points < 0:
                raise ValueError
        except ValueError:
            findings["bad-points"].append(f"{label}: {points_text!r}")
            points = 0.0
        available_text = get("points_available")
        available = max_points(available_text) if available_text else None
        if available_text and available is None:
            findings["bad-points"].append(f"{label}: points_available {available_text!r}")
        if available is not None and points > available:
            findings["points-over-available"].append(f"{label}: {points:g} of {available:g}")
            points = available
        totals[key]["credits"] += 1
        if status in ("yes", "maybe"):
            totals[key][status] += points
        if get("points_available").lower() == "required" and status != "yes":
            findings["prerequisite-not-yes"].append(label)
        if status == "yes":
            missing = [c for c in ("owner", "evidence", "due") if not get(c)]
            if missing:
                findings["yes-incomplete"].append(f"{label}: no {', '.join(missing)}")
        due = parse_date(get("due"))
        if get("due") and due is None:
            findings["bad-date"].append(f"{label}: due {get('due')!r}")
        if due and due < args.today and status in ("yes", "maybe"):
            findings["overdue"].append(f"{label}: due {due.isoformat()}")
        checked = parse_date(get("last_checked"))
        if get("last_checked") and checked is None:
            findings["bad-date"].append(f"{label}: last_checked {get('last_checked')!r}")
        if checked and months_between(checked, args.today) > args.stale_months:
            findings["stale-check"].append(f"{label}: last checked {checked.isoformat()}")
        if (
            args.evidence_dir
            and get("evidence_path")
            and not (args.evidence_dir / get("evidence_path")).exists()
        ):
            findings["evidence-missing"].append(f"{label}: {get('evidence_path')}")
    target = args.target_points or (LEED_LEVELS[args.target_level] if args.target_level else None)
    if args.target_level and not any(key.upper().startswith("LEED") for key in totals):
        print("warning: --target-level not checked, the tracker has no LEED rows", file=sys.stderr)
    if target is not None:
        for key, t in totals.items():
            if args.target_level and not key.upper().startswith("LEED"):
                continue
            if t["yes"] < target:
                findings["below-target"].append(
                    f"{key}: Yes {t['yes']:g} (+ Maybe {t['maybe']:g}) < target {target:g}"
                )
    return {
        "today": args.today.isoformat(),
        "target_points": target,
        "totals": {
            k: {kk: (round(vv, 2) if isinstance(vv, float) else vv) for kk, vv in v.items()}
            for k, v in totals.items()
        },
        "findings": [{"rule": r, "detail": v} for r, v in sorted(findings.items())],
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("tracker", type=Path, help="credit tracker CSV")
    parser.add_argument("--target-level", choices=sorted(LEED_LEVELS), help="LEED level aimed for")
    parser.add_argument("--target-points", type=float, help="points aimed for (any system)")
    parser.add_argument("--evidence-dir", type=Path, help="folder the evidence_path column is relative to")
    parser.add_argument("--today", type=date.fromisoformat, default=date.today(), help="YYYY-MM-DD")
    parser.add_argument("--stale-months", type=int, default=12)
    parser.add_argument("--format", choices=["table", "json"], default="table")
    args = parser.parse_args(argv)
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    try:
        if not args.tracker.is_file():
            raise ValueError(f"{args.tracker} not found")
        if args.evidence_dir and not args.evidence_dir.is_dir():
            raise ValueError(f"{args.evidence_dir} is not a folder")
        rows = list(csv.DictReader(io.StringIO(read_text(args.tracker))))
        if not rows:
            raise ValueError(f"{args.tracker.name} has no rows")
        missing = REQUIRED - set(rows[0])
        if missing:
            raise ValueError(f"tracker misses the columns {', '.join(sorted(missing))}")
        result = check(rows, args)
    except (OSError, ValueError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    if args.format == "json":
        print(json.dumps(result, indent=2))
    else:
        for key, t in result["totals"].items():
            print(f"{key}: Yes {t['yes']:g}, Maybe {t['maybe']:g} points over {t['credits']} rows")
        for f in result["findings"]:
            print(f"  [{f['rule']}] {len(f['detail'])}: {'; '.join(f['detail'][:8])}")
    return 1 if result["findings"] else 0


if __name__ == "__main__":
    sys.exit(main())
