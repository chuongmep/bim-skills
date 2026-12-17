# /// script
# requires-python = ">=3.10"
# dependencies = []
# ///
"""Check an IT risk register (CSV, columns of assets/risk-register.csv) before a review.

Flags per risk:

* ``bad-score``      likelihood or impact not a whole number from 1 to 5
* ``wrong-rating``   rating is not likelihood x impact
* ``bad-date``       due_date is present but not a YYYY-MM-DD date (so overdue could be missed)
* ``high-no-owner``  rating 15 or more without an owner, an action or a due date
* ``overdue``        an open risk whose due date has passed
* ``stale``          last_reviewed older than ``--max-age`` days (default 90) or missing

Closed risks (status starting "closed") are only
checked for arithmetic. Exit 0 nothing flagged, 1 flagged, 2 usage or input error.

    uv run risk_register_check.py risk-register.csv
    uv run risk_register_check.py risk-register.csv --as-of 2027-01-31 --format issues -o risks.json
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import io
import json
import sys
import unicodedata
from datetime import date, datetime, timezone
from pathlib import Path

SOURCE = "infrastructure/risk_register_check"
REQUIRED = (
    "id",
    "risk",
    "likelihood_1_5",
    "impact_1_5",
    "rating",
    "owner",
    "actions",
    "due_date",
    "status",
    "last_reviewed",
)
SEVERITY = {
    "bad-score": "major",
    "wrong-rating": "major",
    "bad-date": "major",
    "high-no-owner": "major",
    "overdue": "minor",
    "stale": "minor",
}


class InputError(Exception):
    pass


def read_csv(path: Path) -> list[dict[str, str]]:
    try:
        data = path.read_bytes()
    except OSError as exc:
        raise InputError(f"cannot read {path}: {exc}") from exc
    if data.startswith(b"\xef\xbb\xbf"):
        text = data[3:].decode("utf-8")
    elif data.startswith((b"\xff\xfe", b"\xfe\xff")):
        text = data.decode("utf-16")
    else:
        try:
            text = data.decode("utf-8")
        except UnicodeDecodeError:
            text = data.decode("cp1252")
    reader = csv.DictReader(io.StringIO(unicodedata.normalize("NFC", text)))
    header = {(f or "").strip().lower() for f in reader.fieldnames or []}
    missing = [c for c in REQUIRED if c not in header]
    if missing:
        raise InputError(f"{path} lacks column(s): {', '.join(missing)}")
    return [{(k or "").strip().lower(): (v or "").strip() for k, v in row.items()} for row in reader]


def parse_date(value: str) -> date | None:
    try:
        return date.fromisoformat(value[:10]) if value else None
    except ValueError:
        return None


def score(value: str) -> int | None:
    try:
        n = float(value)
    except ValueError:
        return None
    return int(n) if n.is_integer() and 1 <= n <= 5 else None


def check(rows: list[dict[str, str]], as_of: date, max_age: int) -> list[dict]:
    findings = []

    def flag(row: dict[str, str], name: str, text: str) -> None:
        findings.append(
            {
                "id": row.get("id") or "?",
                "risk": row.get("risk", ""),
                "check": name,
                "severity": SEVERITY[name],
                "text": text,
            }
        )

    for row in rows:
        likelihood, impact = score(row["likelihood_1_5"]), score(row["impact_1_5"])
        if likelihood is None or impact is None:
            flag(
                row,
                "bad-score",
                f"likelihood {row['likelihood_1_5']!r}, impact {row['impact_1_5']!r}: use 1-5",
            )
            continue
        expected = likelihood * impact
        try:
            rating = float(row["rating"])
        except ValueError:
            rating = None
        if rating != expected:
            flag(
                row,
                "wrong-rating",
                f"rating {row['rating'] or 'empty'} but {likelihood} x {impact} = {expected}",
            )
        if row["status"].lower().startswith("closed"):
            continue
        if expected >= 15:
            gaps = [c for c in ("owner", "actions", "due_date") if not row.get(c)]
            if gaps:
                flag(row, "high-no-owner", f"rating {expected} without {', '.join(gaps)}")
        due_raw = row["due_date"]
        due = parse_date(due_raw)
        if due_raw and due is None:
            flag(row, "bad-date", f"due_date {due_raw!r} is not YYYY-MM-DD; overdue cannot be checked")
        if due and due < as_of:
            flag(row, "overdue", f"due {due.isoformat()}, status {row['status'] or 'empty'}")
        reviewed = parse_date(row["last_reviewed"])
        if reviewed is None:
            flag(row, "stale", "no last_reviewed date")
        elif (as_of - reviewed).days > max_age:
            flag(row, "stale", f"last reviewed {reviewed.isoformat()} ({(as_of - reviewed).days} days ago)")
    return findings


def to_issues(findings: list[dict]) -> dict:
    issues = []
    for i, f in enumerate(findings, 1):
        issues.append(
            {
                "id": f"RR-{i:04d}",
                "title": f"{f['id']} {f['risk']}: {f['check']}"[:200],
                "description": f["text"],
                "category": "other",
                "severity": f["severity"],
                "status": "open",
                "elements": [],
                "labels": ["governance", "risk-register", f["check"]],
                "assigned_to": None,
                "data": {
                    "key": hashlib.sha1(f"{f['check']}|{f['id']}".encode()).hexdigest()[:12],
                    "risk_id": f["id"],
                },
            }
        )
    return {
        "schema": "bim-skills/issues@1",
        "source": SOURCE,
        "generated": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "models": [],
        "issues": issues,
    }


def main(argv: list[str] | None = None) -> int:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("register", type=Path, help="risk register (CSV)")
    ap.add_argument("--as-of", help="date to check against (YYYY-MM-DD); default today")
    ap.add_argument("--max-age", type=int, default=90, help="days since last review before a risk is stale")
    ap.add_argument("--format", choices=["table", "json", "issues"], default="table")
    ap.add_argument("-o", "--output", type=Path)
    args = ap.parse_args(argv)
    try:
        as_of = date.fromisoformat(args.as_of) if args.as_of else date.today()
        rows = read_csv(args.register)
    except (InputError, ValueError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    if not rows:
        print(f"warning: {args.register} lists no risks", file=sys.stderr)
    findings = check(rows, as_of, args.max_age)
    if args.format == "json":
        text = json.dumps(findings, indent=2, ensure_ascii=False)
    elif args.format == "issues":
        text = json.dumps(to_issues(findings), indent=2, ensure_ascii=False)
    else:
        lines = [
            f"[{f['severity']}] {f['id']} {f['risk'][:50]}: {f['check']} - {f['text']}" for f in findings
        ]
        lines.append(f"\n{len(rows)} risk(s), {len(findings)} finding(s)")
        text = "\n".join(lines)
    if args.output:
        try:
            args.output.write_text(text + "\n", encoding="utf-8")
        except OSError as exc:
            print(f"error: cannot write {args.output}: {exc}", file=sys.stderr)
            return 2
    else:
        print(text)
    return 1 if findings else 0


if __name__ == "__main__":
    sys.exit(main())
