# /// script
# requires-python = ">=3.10"
# ///
"""Check a low-code flow register (assets/flow-register.csv) for ownership and risk gaps.

Rows with status "retired" are skipped. Checks:
  no-owner          owner is empty
  no-deputy         deputy empty or the same as owner
  duplicate-flow    the same flow name twice
  personal-account  run_as_account empty, or does not look like a service account or
                    managed identity (no "svc", "service", "automation", "managed identity",
                    "app registration" or "sp-"), or contains the owner's name; the
                    domain (after @ or before a backslash) is ignored
  no-off-switch     off_switch is empty or starts with "no", "none", "not", "TBD", ...
  review-overdue    review_date before --today (or empty)
  test-stale        last_tested empty, in the future or older than --test-months (default 12)
  no-platform       platform is empty, so restricted-external cannot be checked
  unknown-data-class  data_class is empty or has a label other than Public, Internal,
                    Confidential, Restricted (several labels: separate with ; , / or |)
  restricted-external  a data_class label is Restricted (or Confidential with --strict) on a
                    platform outside the firm tenant (Zapier, Make, n8n cloud, IFTTT)
"TBD", "n/a", "none" and similar placeholders count as empty.

Formats: table (default), json, issues (bim-skills/issues@1, stable data.key per flow and
check). Exit 0 no findings, 1 findings, 2 bad input. Standard library only.

Examples::

    uv run scripts/flow_register_check.py assets/flow-register.csv
    uv run scripts/flow_register_check.py register.csv --format issues --today 2027-01-31
"""

from __future__ import annotations

import argparse
import csv
import datetime as dt
import hashlib
import io
import json
import re
import sys
import unicodedata
from pathlib import Path

REQUIRED = {
    "flow",
    "owner",
    "deputy",
    "platform",
    "run_as_account",
    "data_class",
    "off_switch",
    "last_tested",
    "review_date",
    "status",
}
SERVICE = re.compile(r"svc|service|automation|managed identity|app registration|\bsp-|serviceprincipal", re.I)
EXTERNAL = re.compile(r"zapier|\bmake\b|make\.com|n8n[\s.(-]*cloud|ifttt", re.I)
CLASSES = {"public", "internal", "confidential", "restricted"}  # the table in ai-security
NO_OFF_SWITCH = re.compile(r"(?:no|not|none|unknown|missing|pending|tbd|tbc|todo|n/a)\b", re.I)
# Placeholders people type instead of leaving a cell empty.
BLANK = {
    "",
    "-",
    "--",
    "\u2013",
    "?",
    "none",
    "n/a",
    "na",
    "n.a.",
    "nil",
    "tbd",
    "tbc",
    "todo",
    "unknown",
    "missing",
}
SEVERITY = {
    "no-owner": "major",
    "no-deputy": "minor",
    "personal-account": "major",
    "duplicate-flow": "minor",
    "no-off-switch": "minor",
    "review-overdue": "minor",
    "test-stale": "minor",
    "no-platform": "major",
    "unknown-data-class": "major",
    "restricted-external": "critical",
}


class InputError(Exception):
    pass


def read_text(path: Path) -> str:
    try:
        raw = path.read_bytes()
    except OSError as exc:
        raise InputError(f"cannot read {path}: {exc.strerror or exc}") from exc
    if raw.startswith((b"\xff\xfe", b"\xfe\xff")):
        try:
            text = raw.decode("utf-16")
        except UnicodeDecodeError as exc:
            raise InputError(f"{path}: broken UTF-16 text") from exc
    else:
        try:
            text = raw.decode("utf-8-sig")
        except UnicodeDecodeError:
            try:
                text = raw.decode("cp1252")
            except UnicodeDecodeError as exc:
                raise InputError(f"{path}: not UTF-8, UTF-16 or cp1252 text") from exc
    return unicodedata.normalize("NFC", text)


def check_row_lengths(path: Path, rows: list[dict]) -> None:
    """csv.DictReader puts surplus cells under None: an unquoted comma has shifted the columns."""
    for number, row in enumerate(rows, start=1):
        if any((cell or "").strip() for cell in row.get(None) or []):
            raise InputError(f"{path}: row {number} has more cells than the header (quote text with commas)")


def date_of(flow: str, field: str, value: str) -> dt.date | None:
    if not value:
        return None
    try:
        return dt.date.fromisoformat(value)
    except ValueError as exc:
        raise InputError(f"{flow}: {field} {value!r} is not YYYY-MM-DD") from exc


def filled(value: str | None) -> str:
    """The cell text, or "" when it is empty or only a placeholder such as "TBD"."""
    text = (value or "").strip()
    return "" if text.casefold() in BLANK else text


def data_labels(value: str) -> tuple[set[str], list[str]]:
    """Known class labels in a data_class cell, and the parts that are not a known label."""
    known: set[str] = set()
    unknown: list[str] = []
    for part in re.split(r"[;,/|]", re.sub(r"\([^)]*\)", " ", value)):
        word = re.match(r"\s*([^\W\d_]+)", part)
        if word and word[1].casefold() in CLASSES:
            known.add(word[1].casefold())
        elif part.strip():
            unknown.append(part.strip())
    for note in re.findall(r"\(([^)]*)\)", value):  # "Internal (some restricted)"
        if any(re.search(rf"\b{c}\b", note, re.I) for c in {"confidential", "restricted"} - known):
            unknown.append(f"({note})")
    return known, unknown


def check(rows: list[dict[str, str]], today: dt.date, test_months: int, strict: bool) -> list[dict]:
    findings: list[dict] = []
    seen: set[str] = set()
    for row in rows:
        flow = row.get("flow", "")
        if not flow:
            raise InputError("a row without a flow name")
        if row.get("status", "").lower() == "retired":
            continue

        def add(name: str, message: str, flow: str = flow) -> None:
            findings.append({"check": name, "flow": flow, "message": message})

        if flow.casefold() in seen:
            add("duplicate-flow", "the flow name appears more than once; merge the rows or rename one")
        seen.add(flow.casefold())
        owner, deputy = filled(row.get("owner")), filled(row.get("deputy"))
        # The domain says who hosts the account, not whether it is a service account.
        account = re.sub(r"@\S+|^[^\s\\]+\\", "", filled(row.get("run_as_account")))
        if not owner:
            add("no-owner", "no named owner; retire the flow or assign one")
        if not deputy or deputy.casefold() == owner.casefold():
            add("no-deputy", "needs a deputy different from the owner")
        owner_words = [
            w
            for w in re.split(r"\W+", owner.casefold())
            if len(w) > 2 and w not in {"bim", "coordinator", "manager", "lead"}
        ]
        if not account or not SERVICE.search(account) or any(w in account.casefold() for w in owner_words):
            add(
                "personal-account",
                f"run_as_account {row.get('run_as_account', '')!r} looks personal; "
                "the flow stops when that person leaves",
            )
        if not filled(row.get("off_switch")) or NO_OFF_SWITCH.match(row["off_switch"]):
            add("no-off-switch", "write down how to turn the flow off")
        review = date_of(flow, "review_date", row.get("review_date", ""))
        if review is None or review < today:
            add("review-overdue", f"review_date {row.get('review_date') or 'missing'} (today {today})")
        tested = date_of(flow, "last_tested", row.get("last_tested", ""))
        if tested and tested > today:
            add("test-stale", f"last_tested {tested} is after today ({today}); correct the date")
        elif tested is None or (today - tested).days > test_months * 30.44:
            add(
                "test-stale",
                f"last_tested {row.get('last_tested') or 'missing'}; "
                f"re-test at least every {test_months} months",
            )
        labels, unknown = data_labels(filled(row.get("data_class")))
        if unknown or not labels:
            add(
                "unknown-data-class",
                f"data_class {row.get('data_class', '')!r} is not only Public, Internal, Confidential or "
                "Restricted; the external-platform check may miss it",
            )
        if not filled(row.get("platform")):
            add("no-platform", "name the platform; the external-platform check needs it")
        sensitive = labels & ({"restricted", "confidential"} if strict else {"restricted"})
        if sensitive and EXTERNAL.search(row.get("platform", "")):
            add(
                "restricted-external",
                f"{row.get('data_class')} data on {row.get('platform')} leaves the firm tenant",
            )
    return findings


def main(argv: list[str] | None = None) -> int:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("register", type=Path)
    parser.add_argument("--format", choices=["table", "json", "issues"], default="table")
    parser.add_argument("--today", help="YYYY-MM-DD (default: today)")
    parser.add_argument("--test-months", type=int, default=12)
    parser.add_argument(
        "--strict", action="store_true", help="also flag Confidential data on external platforms"
    )
    args = parser.parse_args(argv)
    try:
        today = dt.date.fromisoformat(args.today) if args.today else dt.date.today()
        raw_rows = list(csv.DictReader(io.StringIO(read_text(args.register))))
        check_row_lengths(args.register, raw_rows)
        rows = [{(k or "").strip().lower(): (v or "").strip() for k, v in r.items() if k} for r in raw_rows]
        rows = [r for r in rows if any(r.values())]
        if not rows:
            raise InputError(f"{args.register}: no flows")
        missing = REQUIRED - set(rows[0])
        if missing:
            raise InputError(f"{args.register}: missing column(s) {', '.join(sorted(missing))}")
        findings = check(rows, today, args.test_months, args.strict)
    except ValueError:
        print(f"error: --today {args.today!r} is not YYYY-MM-DD", file=sys.stderr)
        return 2
    except InputError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    if args.format == "json":
        print(json.dumps(findings, indent=2, ensure_ascii=False))
    elif args.format == "issues":
        doc = {
            "schema": "bim-skills/issues@1",
            "source": "digital/low-code-automation",
            "generated": dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
            "models": [args.register.name],
            "issues": [
                {
                    "id": f"FL-{i:04d}",
                    "title": f"{f['check']}: {f['flow']}",
                    "description": f["message"],
                    "category": "data",
                    "severity": SEVERITY[f["check"]],
                    "status": "open",
                    "elements": [],
                    "labels": ["automation"],
                    "assigned_to": None,
                    "data": {
                        "key": hashlib.sha1(f"{f['check']}|{f['flow'].casefold()}".encode()).hexdigest()[:12],
                        "check": f["check"],
                        "flow": f["flow"],
                    },
                }
                for i, f in enumerate(findings, start=1)
            ],
        }
        print(json.dumps(doc, indent=2, ensure_ascii=False))
    else:
        print(f"{len(rows)} flow(s), {len(findings)} finding(s)")
        for f in findings:
            print(f"  {f['check']:<20} {f['flow']}: {f['message']}")
    return 1 if findings else 0


if __name__ == "__main__":
    sys.exit(main())
