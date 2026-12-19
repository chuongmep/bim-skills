# /// script
# requires-python = ">=3.10"
# dependencies = []
# ///
"""Check and merge the action log of a meeting series.

Input: one or more CSV files with a header row and the columns ``id``, ``action``,
``owner``, ``due`` (ISO date, YYYY-MM-DD) and ``status`` (open, in progress, done,
dropped; empty means open); other columns are kept. Later files update the rows of
earlier ones with the same ID, so ``actions.csv new-m08.csv`` merges a new meeting into
the log. UTF-8, UTF-16 (BOM) and cp1252 are read; ``,`` ``;`` or tab separators are
detected.

Findings:
  id-conflict      the same ID in two files with a different action text
  duplicate-id     the same ID twice in one file
  missing-id       a row without an ID (a later file cannot update it)
  no-action        no action text, also an update for an ID that is not in the log
  no-owner         an open action without an owner
  team-owner       the owner is a team or company, not a person (``--team-words``)
  no-due-date      an open action without a due date, or a date that is not YYYY-MM-DD
  overdue          an open action whose due date is before ``--today`` (default: today)
  unknown-status   a status that is not one of the values above (checked as open)

``--output`` writes the merged log as UTF-8 CSV with BOM, so Excel shows accents. With an
id-conflict or duplicate-id nothing is written (exit 2), because one of the two actions
would be lost; ``--force`` writes anyway and the later row wins.

Examples::

    uv run scripts/action_log.py actions.csv --today 2027-03-10
    uv run scripts/action_log.py actions.csv new-m08.csv --output actions.csv
    uv run scripts/action_log.py actions.csv --team-words "studio,office" --format json

Exit codes: 0 no findings, 1 findings, 2 usage or read error, or --output refused.
"""

from __future__ import annotations

import argparse
import csv
import io
import json
import re
import sys
import unicodedata
from collections import Counter
from datetime import date
from pathlib import Path

STATUSES = {"open": "open", "": "open", "in progress": "in progress", "in-progress": "in progress",
            "done": "done", "closed": "done", "complete": "done", "completed": "done",
            "dropped": "dropped", "cancelled": "dropped", "canceled": "dropped"}  # fmt: skip
TEAM_WORDS = (
    "team", "department", "dept", "group", "committee", "client", "contractor", "consultant",
    "supplier", "vendor", "company", "ltd", "inc", "gmbh", "all", "everyone", "tbd", "tbc",
)  # fmt: skip
ISO_DATE = re.compile(r"\d{4}-\d{2}-\d{2}")


def decode(data: bytes, path: Path) -> str:
    if data.startswith((b"\xff\xfe", b"\xfe\xff")):
        return data.decode("utf-16")
    for encoding in ("utf-8-sig", "cp1252"):
        try:
            return data.decode(encoding)
        except UnicodeDecodeError:
            continue
    raise ValueError(f"{path}: cannot decode the file (save it as UTF-8 CSV)")


def check_cells(path: Path, reader: csv.DictReader) -> list[tuple[int, dict]]:
    """(line number, row) pairs; a value outside the named columns means shifted cells."""
    rows = []
    for row in reader:
        if any(v for v in row.get(None) or []) or (row.get("") or "").strip():
            raise ValueError(
                f"{path}: line {reader.line_num} has a value outside the named columns; "
                "quote cells that contain the separator"
            )
        rows.append((reader.line_num, {k.strip().lower(): (v or "").strip() for k, v in row.items() if k}))
    return rows


def read_log(path: Path) -> tuple[list[str], list[dict]]:
    text = unicodedata.normalize("NFC", decode(path.read_bytes(), path))
    first = text.splitlines()[0] if text.strip() else ""
    try:
        delimiter = csv.Sniffer().sniff(first, delimiters=",;\t").delimiter
    except csv.Error:
        delimiter = ","
    reader = csv.DictReader(io.StringIO(text, newline=""), delimiter=delimiter)
    fields = [f.strip().lower() for f in reader.fieldnames or []]
    missing = {"id", "action", "owner", "due", "status"} - set(fields)
    if missing:
        need, found = ", ".join(sorted(missing)), ", ".join(fields)
        raise ValueError(f"{path}: missing column(s) {need} (found: {found})")
    rows = []
    for line, row in check_cells(path, reader):
        if any(row.values()):
            rows.append({**row, "_line": line})
    return fields, rows


def same_action(a: str, b: str) -> bool:
    """Equal apart from case, spacing and a final full stop; an empty text is an update."""
    plain = [" ".join(t.split()).rstrip(".").casefold() for t in (a, b)]
    return not all(plain) or plain[0] == plain[1]


def check(rows: list[dict], today: date, team_words: tuple[str, ...]) -> list[dict]:
    findings = []
    team = re.compile(r"\b(?:" + "|".join(map(re.escape, team_words)) + r")\b", re.IGNORECASE)
    for row in rows:
        rid = row.get("id") or f"(no id, line {row['_line']})"
        if not row.get("id"):
            findings.append({"rule": "missing-id", "id": rid, "detail": row.get("action", "")[:60]})
        if not row.get("action"):
            findings.append({"rule": "no-action", "id": rid, "detail": "no action text; is the ID right?"})
        status = STATUSES.get(row.get("status", "").lower())
        if status is None:
            findings.append({"rule": "unknown-status", "id": rid, "detail": row.get("status", "")})
        if status in ("done", "dropped"):
            continue
        owner, due = row.get("owner", ""), row.get("due", "")
        if not owner:
            findings.append({"rule": "no-owner", "id": rid, "detail": row.get("action", "")[:60]})
        elif team.search(owner):
            findings.append({"rule": "team-owner", "id": rid, "detail": f"'{owner}': name one person"})
        if not ISO_DATE.fullmatch(due):
            findings.append({"rule": "no-due-date", "id": rid, "detail": due or "empty"})
        else:
            try:
                when = date.fromisoformat(due)
            except ValueError:
                findings.append({"rule": "no-due-date", "id": rid, "detail": f"invalid date {due}"})
                continue
            if when < today:
                days = (today - when).days
                detail = f"due {due}, {days} day(s) late; {owner}"
                findings.append({"rule": "overdue", "id": rid, "detail": detail})
    return findings


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("logs", nargs="+", type=Path, help="CSV logs; later files update earlier rows")
    parser.add_argument("--today", help="date to judge overdue actions (YYYY-MM-DD; default today)")
    parser.add_argument("--team-words", default="", help="more words that mark a team owner, comma-separated")
    parser.add_argument("--output", type=Path, help="write the merged log to this CSV")
    parser.add_argument("--force", action="store_true", help="write --output although IDs collide")
    parser.add_argument("--format", choices=["table", "json"], default="table")
    args = parser.parse_args(argv)
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    try:
        today = date.fromisoformat(args.today) if args.today else date.today()
    except ValueError:
        print(f"error: --today needs YYYY-MM-DD, got {args.today!r}", file=sys.stderr)
        return 2
    fields: list[str] = []
    merged: dict[str, dict] = {}
    replaced: list[dict] = []  # actions that share an ID with a later, different one
    findings: list[dict] = []
    for n_file, path in enumerate(args.logs):
        if not path.is_file():
            print(f"error: {path} not found", file=sys.stderr)
            return 2
        try:
            file_fields, rows = read_log(path)
        except (OSError, ValueError, csv.Error) as exc:
            print(f"error: {exc}", file=sys.stderr)
            return 2
        fields += [f for f in file_fields if f not in fields]
        for value, n in Counter(r.get("id", "") for r in rows if r.get("id")).items():
            if n > 1:
                findings.append({"rule": "duplicate-id", "id": value, "detail": f"{n} times in {path.name}"})
        for row in rows:
            rid = row.get("id", "")
            key = rid or f"#{n_file}:{row['_line']}"
            old = merged.get(key, {})
            if old and not same_action(old.get("action", ""), row.get("action", "")):
                replaced.append(old)
                if old["_file"] != n_file:
                    detail = f"'{old['action'][:60]}' and '{row['action'][:60]}' ({path.name})"
                    findings.append({"rule": "id-conflict", "id": rid, "detail": detail})
            new = {k: v for k, v in row.items() if v or k not in old}
            merged[key] = {**old, **new, "_file": n_file}
    rows = list(merged.values())
    if not rows:
        print("warning: the log has no actions; nothing was checked", file=sys.stderr)
    team_words = TEAM_WORDS + tuple(w.strip() for w in args.team_words.split(",") if w.strip())
    findings += check(replaced + rows, today, team_words)
    collisions = sorted({f["id"] for f in findings if f["rule"] in ("id-conflict", "duplicate-id")})
    refused = bool(args.output and collisions and not args.force)
    if refused:
        ids = ", ".join(collisions)
        print(f"error: {args.output} not written: {ids} used more than once; give each action its own "
              "ID, or use --force to keep only the later row", file=sys.stderr)  # fmt: skip
    elif args.output:
        with open(args.output, "w", encoding="utf-8-sig", newline="") as fh:
            writer = csv.DictWriter(fh, fieldnames=fields, extrasaction="ignore")
            writer.writeheader()
            writer.writerows(rows)
        print(f"wrote {args.output} ({len(rows)} actions)", file=sys.stderr)
    if args.format == "json":
        print(json.dumps({"actions": len(rows), "findings": findings}, indent=2, ensure_ascii=False))
    else:
        for f in findings:
            print(f"  [{f['rule']}] {f['id']}: {f['detail']}")
        print(f"{len(findings)} finding(s) in {len(rows)} action(s)")
    return 2 if refused else 1 if findings else 0


if __name__ == "__main__":
    sys.exit(main())
