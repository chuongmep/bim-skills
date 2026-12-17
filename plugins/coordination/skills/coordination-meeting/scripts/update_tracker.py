# /// script
# requires-python = ">=3.10"
# dependencies = []
# ///
"""Update a clash tracker CSV from a new clash run (issues JSON), matched by stable key.

* Issues whose key is not in the tracker are added (``raised`` = run date).
* Tracker rows whose key is gone from the run are marked ``resolved`` (``closed`` = run date).
* Accepted clashes stay accepted: a row with status ``approved``, or ``closed`` with a
  ``decision``, is never reopened while its key keeps appearing.
* A ``resolved`` row (or ``closed`` without a decision) that comes back is reopened (noted
  in ``notes``).
* A status typed by people (``in-progress``) is kept while the run still reports the issue
  as open; only the run saying resolved/closed, or the key disappearing, changes it.
* ``decision``, ``due``, ``assigned_to``, ``area``, ``bcf_guid`` and ``notes`` typed by
  people are kept.
* One line per run is written to a history CSV next to the tracker
  (``<tracker>-history.csv``: date, opened, closed, reopened, open, overdue,
  avg_open_age_days) for opened-vs-closed and age charts; a re-run on the same date
  replaces that date's line. ``--no-history`` skips it.

The key is ``data.key`` (written by clash-detection, clash-triage and the Navisworks
converter); issues without it fall back to their id, with a warning, because ids are
renumbered every run.

Examples::

    uv run scripts/update_tracker.py clash-tracker.csv triaged.json --output clash-tracker.csv
    uv run scripts/update_tracker.py clash-tracker.csv triaged.json --date 2026-12-23 --in-place

Exit codes: 0 tracker written, 2 usage or input error.
"""

from __future__ import annotations

import argparse
import csv
import datetime as dt
import json
import sys
from pathlib import Path
from typing import Any

COLUMNS = [
    "id",
    "key",
    "title",
    "test",
    "area",
    "severity",
    "responsible",
    "assigned_to",
    "status",
    "raised",
    "due",
    "closed",
    "decision",
    "bcf_guid",
    "notes",
]
DONE = {"resolved", "closed", "approved"}
HISTORY_COLUMNS = ["date", "opened", "closed", "reopened", "open", "overdue", "avg_open_age_days"]


class InputError(Exception):
    """Reported on stderr with exit code 2."""


def read_tracker(path: Path) -> list[dict[str, str]]:
    if not path.is_file():
        return []
    with open(path, newline="", encoding="utf-8-sig") as fh:
        reader = csv.DictReader(fh)
        missing = [c for c in ("key", "status") if c not in (reader.fieldnames or [])]
        if missing:
            raise InputError(f"{path}: missing column(s) {missing}; start from templates/clash-tracker.csv")
        return [{c: (row.get(c) or "") for c in COLUMNS} for row in reader]


def read_issues(path: Path) -> list[dict[str, Any]]:
    try:
        doc = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise InputError(f"cannot read {path}: {exc}") from exc
    if not isinstance(doc, dict) or doc.get("schema") != "bim-skills/issues@1":
        raise InputError(f"{path} is not bim-skills/issues@1 JSON")
    return list(doc.get("issues", []))


def issue_key(issue: dict[str, Any]) -> tuple[str, bool]:
    key = (issue.get("data") or {}).get("key")
    return (str(key), True) if key else (str(issue.get("id") or ""), False)


def accepted(row: dict[str, str]) -> bool:
    """A clash the team accepted (false positive, approved as built): never reopened."""
    status = row["status"].lower()
    return status == "approved" or (status == "closed" and bool(row["decision"].strip()))


def update(
    rows: list[dict[str, str]], issues: list[dict[str, Any]], today: str
) -> tuple[list[dict[str, str]], dict[str, int]]:
    by_key = {r["key"]: r for r in rows if r["key"]}
    stats = {"opened": 0, "closed": 0, "reopened": 0}
    seen: set[str] = set()
    unkeyed = 0
    for issue in issues:
        key, stable = issue_key(issue)
        if not key:
            continue
        unkeyed += not stable
        seen.add(key)
        data = issue.get("data") or {}
        status = str(issue.get("status") or "open").lower()
        row = by_key.get(key)
        if row is None:
            row = {c: "" for c in COLUMNS}
            row.update(key=key, raised=today)
            rows.append(row)
            by_key[key] = row
            stats["opened"] += 1
        elif accepted(row):
            status = row["status"]  # the team's decision outlives the clash run
        elif row["status"].lower() in DONE and status not in DONE:
            row["notes"] = "; ".join(x for x in (row["notes"], f"reopened {today}") if x)
            row["closed"] = ""
            stats["reopened"] += 1
        elif status not in DONE and row["status"].strip():
            status = row["status"]  # keep a human status such as in-progress
        row.update(
            id=str(issue.get("id") or row["id"]),
            title=str(issue.get("title") or row["title"]),
            test=str(data.get("test") or row["test"]),
            severity=str(issue.get("severity") or row["severity"]),
            responsible=str(data.get("responsible") or issue.get("assigned_to") or row["responsible"]),
            status=status,
        )
        if not row["area"] and data.get("grid"):
            row["area"] = str(data["grid"])
        if status.lower() in DONE and not row["closed"]:
            row["closed"] = today
            stats["closed"] += 1
    for row in rows:
        if row["key"] and row["key"] not in seen and row["status"].lower() not in DONE:
            row["status"] = "resolved"
            row["closed"] = today
            stats["closed"] += 1
    if unkeyed:
        print(
            f"warning: {unkeyed} issue(s) have no data.key and are matched by id, which changes "
            "between runs; export them with clash-detection/clash-triage keys",
            file=sys.stderr,
        )
    live = [r for r in rows if r["status"].lower() not in DONE]
    stats["open"] = len(live)
    stats["overdue"] = sum(1 for r in live if r["due"] and r["due"] < today)
    ages = []
    for r in live:
        try:
            ages.append((dt.date.fromisoformat(today) - dt.date.fromisoformat(r["raised"])).days)
        except ValueError:
            continue
    stats["avg_open_age_days"] = round(sum(ages) / len(ages), 1) if ages else 0
    return rows, stats


def write_history(path: Path, today: str, stats: dict[str, Any]) -> None:
    """Append (or replace) this run's line in the history CSV."""
    lines: list[dict[str, str]] = []
    if path.is_file():
        with open(path, newline="", encoding="utf-8-sig") as fh:
            lines = [r for r in csv.DictReader(fh) if r.get("date") != today]
    lines.append({"date": today, **{c: str(stats[c]) for c in HISTORY_COLUMNS[1:]}})
    lines.sort(key=lambda r: r.get("date") or "")
    with open(path, "w", newline="", encoding="utf-8") as fh:
        writer = csv.DictWriter(fh, fieldnames=HISTORY_COLUMNS, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(lines)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("tracker", type=Path, help="tracker CSV (created if it does not exist)")
    parser.add_argument("issues", type=Path, help="issues JSON of the new run (bim-skills/issues@1)")
    parser.add_argument("--date", help="run date YYYY-MM-DD (default: today)")
    parser.add_argument("--output", type=Path, help="write the updated tracker here")
    parser.add_argument("--in-place", action="store_true", help="overwrite the tracker")
    parser.add_argument("--history", type=Path, help="history CSV (default: <tracker>-history.csv)")
    parser.add_argument("--no-history", action="store_true", help="do not write the history CSV")
    args = parser.parse_args(argv)
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")

    if not args.output and not args.in_place:
        print("error: give --output FILE or --in-place", file=sys.stderr)
        return 2
    try:
        today = dt.date.fromisoformat(args.date).isoformat() if args.date else dt.date.today().isoformat()
    except ValueError:
        print(f"error: --date must be YYYY-MM-DD, got {args.date!r}", file=sys.stderr)
        return 2
    try:
        rows, stats = update(read_tracker(args.tracker), read_issues(args.issues), today)
    except InputError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    out = args.tracker if args.in_place else args.output
    out.parent.mkdir(parents=True, exist_ok=True)
    with open(out, "w", newline="", encoding="utf-8") as fh:
        writer = csv.DictWriter(fh, fieldnames=COLUMNS)
        writer.writeheader()
        writer.writerows(rows)
    if not args.no_history:
        write_history(args.history or out.with_name(f"{out.stem}-history.csv"), today, stats)
    print(
        f"{today}: {stats['opened']} opened, {stats['closed']} closed, {stats['reopened']} reopened, "
        f"{stats['open']} open, {stats['overdue']} overdue, average open age "
        f"{stats['avg_open_age_days']} days -> {out}"
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
