# /// script
# requires-python = ">=3.10"
# dependencies = []
# ///
"""Update a clash tracker CSV from a new clash run (issues JSON), matched by stable key.

* Issues whose key is not in the tracker are added (``raised`` = run date).
* Tracker rows whose key is gone from the run are marked ``resolved`` (``closed`` = run date),
  but only for tests that ran: the tests listed in the run's ``coverage`` block (written
  by clash-detection, kept by clash-triage) or given with ``--tests``. Without either, every
  missing key is closed and the tests with no issue in the run are named in a warning.
* Rows whose ``notes`` start with ``example row`` (template rows) are dropped.
* Accepted clashes stay accepted: a row with status ``approved``, or ``closed`` with a
  ``decision``, is not reopened while its key keeps appearing. The exception is a group that
  gained clashes since it was accepted (its key stays the same): ``member_keys`` holds the
  accepted members, and a new member reopens the row.
* A ``resolved`` row (or ``closed`` without a decision) that comes back is reopened (noted
  in ``notes``).
* A status typed by people (``in-progress``) is kept while the run still reports the issue
  as open; only the run saying resolved/closed, or the key disappearing, changes it.
* ``decision``, ``due``, ``assigned_to``, ``area``, ``bcf_guid`` and ``notes`` typed by
  people are kept, and so are extra columns.
* Dates that are not YYYY-MM-DD and status labels outside the list (counted as open) are
  named; the tracker is still written, with exit code 1. Two rows with one key are an input
  error.
* One line per run is written to a history CSV next to the tracker
  (``<tracker>-history.csv``: date, opened, closed, reopened, open, overdue,
  avg_open_age_days, models, tests) for opened-vs-closed and age charts; a re-run on the
  same date replaces that date's line. ``--no-history`` skips it. A run with fewer models
  or tests than the previous line is warned about: its "closed" count is not comparable.

The key is ``data.key`` (written by clash-detection, clash-triage and the Navisworks
converter); issues without it fall back to their id, with a warning, because ids are
renumbered every run.

Examples::

    uv run scripts/update_tracker.py clash-tracker.csv triaged.json --output clash-tracker.csv
    uv run scripts/update_tracker.py clash-tracker.csv triaged.json --date 2026-12-23 --in-place

Exit codes: 0 tracker written, 1 tracker written but it has dates or status labels to correct,
2 usage or input error (nothing written).
"""

from __future__ import annotations

import argparse
import csv
import datetime as dt
import io
import json
import sys
import unicodedata
from collections import Counter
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
    "member_keys",
]
DONE = {"resolved", "closed", "approved"}
STATUSES = {"", "open", "in-progress"} | DONE
DATES = ("raised", "due", "closed")
HISTORY_COLUMNS = [
    "date",
    "opened",
    "closed",
    "reopened",
    "open",
    "overdue",
    "avg_open_age_days",
    "models",
    "tests",
]
EXAMPLE_NOTE = "example row"


class InputError(Exception):
    """Reported on stderr with exit code 2."""


def read_text(path: Path) -> str:
    """UTF-8 (with or without BOM), UTF-16 with BOM, else cp1252; NFC-normalised."""
    try:
        raw = path.read_bytes()
    except OSError as exc:
        raise InputError(f"cannot read {path}: {exc}") from exc
    if raw.startswith((b"\xff\xfe", b"\xfe\xff")):
        text = raw.decode("utf-16")
    else:
        try:
            text = raw.decode("utf-8-sig")
        except UnicodeDecodeError:
            try:
                text = raw.decode("cp1252")
            except UnicodeDecodeError as exc:
                raise InputError(f"{path}: cannot decode as UTF-8, UTF-16 or cp1252") from exc
    return unicodedata.normalize("NFC", text)


def read_tracker(path: Path) -> list[dict[str, str]]:
    if not path.is_file():
        return []
    reader = csv.DictReader(io.StringIO(read_text(path)))
    missing = [c for c in ("key", "status") if c not in (reader.fieldnames or [])]
    if missing:
        raise InputError(f"{path}: missing column(s) {missing}; start from assets/clash-tracker.csv")
    columns = [*COLUMNS, *(c for c in reader.fieldnames or [] if c and c not in COLUMNS)]
    rows = [{c: (row.get(c) or "") for c in columns} for row in reader]
    for row in rows:
        row["key"], row["status"] = row["key"].strip(), row["status"].strip()
    examples = [r for r in rows if r["notes"].strip().lower().startswith(EXAMPLE_NOTE)]
    if examples:
        print(f"warning: dropped {len(examples)} example row(s) from {path}", file=sys.stderr)
    rows = [r for r in rows if r not in examples]
    repeated = [k for k, n in Counter(r["key"] for r in rows if r["key"]).items() if n > 1]
    if repeated:
        raise InputError(
            f"{path}: key(s) on more than one row: {', '.join(map(repr, repeated))}; merge those rows"
        )
    return rows


def parse_date(value: str) -> dt.date | None:
    try:
        return dt.date.fromisoformat(value.strip())
    except ValueError:
        return None


def row_problems(rows: list[dict[str, str]]) -> list[str]:
    """Cells the script cannot interpret: dates and status labels."""
    found = []
    for row in rows:
        name = row["id"] or row["key"] or row["title"]
        for column in DATES:
            if row[column].strip() and parse_date(row[column]) is None:
                found.append(f"{name}: {column} {row[column]!r} is not YYYY-MM-DD; left out of the counts")
        if row["status"].lower() not in STATUSES:
            found.append(f"{name}: unknown status {row['status']!r} counted as open")
    return found


def read_run(path: Path) -> dict[str, Any]:
    try:
        doc = json.loads(read_text(path))
    except ValueError as exc:
        raise InputError(f"cannot read {path}: {exc}") from exc
    if not isinstance(doc, dict) or doc.get("schema") != "bim-skills/issues@1":
        raise InputError(f"{path} is not bim-skills/issues@1 JSON")
    return doc


def read_issues(path: Path) -> list[dict[str, Any]]:
    return list(read_run(path).get("issues", []))


def issue_key(issue: dict[str, Any]) -> tuple[str, bool]:
    key = (issue.get("data") or {}).get("key")
    return (str(key), True) if key else (str(issue.get("id") or ""), False)


def issue_tests(issue: dict[str, Any]) -> list[str]:
    """Clash test names of an issue (a grouped issue can carry several)."""
    data = issue.get("data") or {}
    if isinstance(data.get("tests"), list):
        return [str(t).strip() for t in data["tests"] if str(t).strip()]
    return [t.strip() for t in str(data.get("test") or "").split(";") if t.strip()]


def split_list(text: str) -> set[str]:
    return {t.strip() for t in text.split(";") if t.strip()}


def accepted(row: dict[str, str]) -> bool:
    """A clash the team accepted (false positive, approved as built): never reopened."""
    status = row["status"].lower()
    return status == "approved" or (status == "closed" and bool(row["decision"].strip()))


def update(
    rows: list[dict[str, str]],
    issues: list[dict[str, Any]],
    today: str,
    tests_ran: set[str] | None = None,
) -> tuple[list[dict[str, str]], dict[str, int]]:
    """Merge one run into the tracker. ``tests_ran``: only rows of these tests may close."""
    by_key = {r["key"]: r for r in rows if r["key"]}
    stats = {"opened": 0, "closed": 0, "reopened": 0}
    seen: set[str] = set()
    unkeyed = 0
    repeated: list[str] = []
    unknown_members: list[str] = []
    joined_groups: list[str] = []
    for issue in issues:
        key, stable = issue_key(issue)
        if not key:
            continue
        unkeyed += not stable
        if key in seen:
            repeated.append(key)
        seen.add(key)
        data = issue.get("data") or {}
        members = {str(k) for k in data.get("member_keys") or []}
        status = str(issue.get("status") or "open").lower()
        row = by_key.get(key)
        if row is None:
            row = {c: "" for c in (rows[0] if rows else COLUMNS)}
            row.update(key=key, raised=today)
            rows.append(row)
            by_key[key] = row
            stats["opened"] += 1
        elif accepted(row):
            known = split_list(row["member_keys"])
            if known and members - known:
                # The group keeps its key when clashes join it; nobody decided on the new ones.
                note = f"reopened {today}: {len(members - known)} new clash(es) after {row['status']}"
                row["notes"] = "; ".join(x for x in (row["notes"], note) if x)
                row["closed"] = ""
                stats["reopened"] += 1
                joined_groups.append(f"{issue.get('id') or key} (was {row['status']})")
            else:
                status = row["status"]  # the team's decision outlives the clash run
                if known:
                    members = known  # what was accepted, also when some members are gone now
                elif len(members) > 1:
                    unknown_members.append(str(issue.get("id") or key))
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
        if members:
            row["member_keys"] = ";".join(sorted(members))
        if not row["area"] and (data.get("area") or data.get("grid")):
            row["area"] = str(data.get("area") or data["grid"])
        if status.lower() in DONE and not row["closed"]:
            row["closed"] = today
            stats["closed"] += 1
    run_tests = {t for i in issues for t in issue_tests(i)}
    not_run: set[str] = set()
    silent: set[str] = set()
    unverifiable: list[str] = []
    for row in rows:
        if not (row["key"] and row["key"] not in seen and row["status"].lower() not in DONE):
            continue
        row_tests = split_list(row["test"])
        if tests_ran is not None:
            if not row_tests:
                # With coverage known, a row without a test cannot be proven fixed.
                unverifiable.append(row["key"])
                continue
            if not row_tests <= tests_ran:
                not_run |= row_tests - tests_ran
                continue  # one of its tests did not run: absence proves nothing
        elif row_tests and not row_tests <= run_tests:
            silent.update(row_tests - run_tests)
        row["status"] = "resolved"
        row["closed"] = today
        stats["closed"] += 1
    if tests_ran is not None and not tests_ran:
        print(
            "warning: coverage lists no tests that ran; no rows were closed",
            file=sys.stderr,
        )
    if not_run:
        print(
            f"warning: rows of {len(not_run)} test(s) not run this time were kept open: "
            + ", ".join(f"'{t}'" for t in sorted(not_run)),
            file=sys.stderr,
        )
    if unverifiable:
        print(
            f"warning: {len(unverifiable)} row(s) have no test name and were kept open "
            "while coverage is known",
            file=sys.stderr,
        )
    if silent:
        print(
            "warning: closed rows of test(s) with no issue in this run: "
            + ", ".join(f"'{t}'" for t in sorted(silent))
            + ". If those tests did not run, restore the rows and pass --tests with the tests that ran",
            file=sys.stderr,
        )
    if joined_groups:
        print(
            f"warning: new clashes joined {len(joined_groups)} accepted group(s), reopened: "
            + ", ".join(joined_groups),
            file=sys.stderr,
        )
    if unknown_members:
        print(
            f"warning: {len(unknown_members)} accepted group(s) have no member_keys in the tracker, so "
            "the script cannot tell whether clashes joined since; check them by hand (today's members "
            "are now recorded): " + ", ".join(unknown_members),
            file=sys.stderr,
        )
    if repeated:
        print(
            f"warning: {len(repeated)} key(s) appear more than once in the run and share one row: "
            + ", ".join(sorted(set(repeated))),
            file=sys.stderr,
        )
    if unkeyed:
        print(
            f"warning: {unkeyed} issue(s) have no data.key and are matched by id, which changes "
            "between runs; export them with clash-detection/clash-triage keys",
            file=sys.stderr,
        )
    live = [r for r in rows if r["status"].lower() not in DONE]
    stats["open"] = len(live)
    now = dt.date.fromisoformat(today)
    stats["overdue"] = sum(1 for r in live if (due := parse_date(r["due"])) and due < now)
    ages = [(now - raised).days for r in live if (raised := parse_date(r["raised"]))]
    stats["avg_open_age_days"] = round(sum(ages) / len(ages), 1) if ages else 0
    return rows, stats


def write_history(path: Path, today: str, stats: dict[str, Any]) -> None:
    """Append (or replace) this run's line in the history CSV; warn when the run shrank."""
    lines: list[dict[str, str]] = []
    if path.is_file():
        with open(path, newline="", encoding="utf-8-sig") as fh:
            lines = [r for r in csv.DictReader(fh) if r.get("date") != today]
    earlier = [r for r in lines if (r.get("date") or "") < today]
    if earlier:
        last = max(earlier, key=lambda r: r.get("date") or "")
        for column, label in (("models", "models"), ("tests", "tests")):
            try:
                before = int(last.get(column) or 0)
            except ValueError:
                continue
            if before and stats[column] < before:
                print(
                    f"warning: fewer {label} than on {last['date']} ({stats[column]} < {before}): "
                    "closed counts are not comparable, and clashes of the missing ones were closed",
                    file=sys.stderr,
                )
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
    parser.add_argument(
        "--tests",
        nargs="+",
        metavar="NAME",
        help="clash tests that ran (default: the run's coverage block); rows of other tests stay open",
    )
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
        doc = read_run(args.issues)
        # A test that tested no element (no geometry, empty set) proves nothing either.
        coverage = [
            c.get("test") for c in doc.get("coverage") or [] if isinstance(c, dict) and c.get("tested") != 0
        ]
        coverage_present = "coverage" in doc and doc.get("coverage") is not None
        if args.tests:
            tests_ran = {t.strip() for t in args.tests}
        elif coverage_present:
            # A present-but-empty coverage list means no test ran, not "coverage unknown".
            tests_ran = {str(t).strip() for t in coverage if t}
        else:
            tests_ran = None
        rows, stats = update(read_tracker(args.tracker), list(doc.get("issues", [])), today, tests_ran)
    except InputError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    problems = row_problems(rows)
    for problem in problems:
        print(f"warning: {problem}", file=sys.stderr)
    out = args.tracker if args.in_place else args.output
    out.parent.mkdir(parents=True, exist_ok=True)
    with open(out, "w", newline="", encoding="utf-8") as fh:
        writer = csv.DictWriter(fh, fieldnames=list(rows[0]) if rows else COLUMNS)
        writer.writeheader()
        writer.writerows(rows)
    stats["models"] = len(doc.get("models") or [])
    stats["tests"] = (
        len(tests_ran)
        if tests_ran is not None
        else len({t for i in doc.get("issues", []) for t in issue_tests(i)})
    )
    if not args.no_history:
        write_history(args.history or out.with_name(f"{out.stem}-history.csv"), today, stats)
    print(
        f"{today}: {stats['opened']} opened, {stats['closed']} closed, {stats['reopened']} reopened, "
        f"{stats['open']} open, {stats['overdue']} overdue, average open age "
        f"{stats['avg_open_age_days']} days -> {out}"
    )
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
