# /// script
# requires-python = ">=3.10"
# dependencies = []
# ///
"""Quarterly CDE access review: compare a platform member export with the project directory.

``members.csv``: ``email`` and ``permission`` (optional ``name``, ``company``,
``granted_via`` = user, role or company). ``directory.csv``: ``email``, ``company``,
``role``, ``end_date``. Flags:

* ``not-in-directory``   a member the project directory does not list
* ``past-end-date``      a member whose directory end date has passed
* ``bad-date``           a member whose end date has text that is not a readable, unambiguous date
* ``duplicate-entry``    a member the directory lists more than once with different end dates
* ``no-email``           a member row without an e-mail address (it cannot be compared)
* ``individual-grant``   rights granted to the person, not through a role or company
* ``unknown-grant``      ``granted_via`` has text that is none of user, role, company, group
* ``external-admin``     an external member (not ``--internal-domain`` / ``--internal-company``)
                         with admin, manage, control or owner rights

Exit 0 nothing flagged, 1 flagged, 2 usage or input error.

    uv run cde_access_review.py members.csv directory.csv
    uv run cde_access_review.py members.csv directory.csv --internal-domain example.com --format issues
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import io
import json
import re
import sys
import unicodedata
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

SOURCE = "infrastructure/cde_access_review"
SEVERITY = {
    "not-in-directory": "major",
    "past-end-date": "major",
    "bad-date": "major",
    "duplicate-entry": "minor",
    "no-email": "major",
    "individual-grant": "minor",
    "unknown-grant": "minor",
    "external-admin": "major",
}
ADMIN = re.compile(r"\badmin\w*|\bmanag\w*|\bcontrol\b|\bowner\w*", re.I)


class InputError(Exception):
    pass


# --- shared CSV and date helpers: identical in every CSV script of this plugin ---------------

BLANK = {"", "-", "n/a", "na", "n.a.", "none"}
PLACEHOLDER = BLANK | {"tbd", "tbc", "unknown", "unassigned", "?"}
MONTHS = "january february march april may june july august september october november december".split()
YEAR_FIRST = re.compile(r"(\d{4})([-/.])(\d{1,2})\2(\d{1,2})(?!\d)|(\d{4})(\d\d)(\d\d)(?!\d)")
YEAR_LAST = re.compile(r"(\d{1,2})([-/.])(\d{1,2})\2(\d{4}|\d{2})(?!\d)")
DAY_MONTH = re.compile(r"(\d{1,2})[ -]([a-z]{3,9})\.?,?[ -](\d{4}|\d{2})(?!\d)", re.I)
MONTH_DAY = re.compile(r"([a-z]{3,9})\.? (\d{1,2}),? (\d{4})(?!\d)", re.I)
WEEKDAY = re.compile(r"(?:mon|tue|wed|thu|fri|sat|sun)[a-z]*,? +", re.I)
CLOCK = re.compile(
    r"(?:[T ,]+(\d{1,2}):(\d\d)(?::(\d\d)(?:\.\d+)?)?\s*([ap]\.?m\.?)?)?"
    r"\s*(z|utc|gmt|[+-]\d\d(?::?\d\d)?)?",
    re.I,
)


class AmbiguousDate(ValueError):
    pass


def clean_rows(reader: csv.DictReader, path: Path) -> list[dict[str, str]]:
    """Rows with lower-case headers and stripped cells; empty rows dropped."""
    rows = []
    for row in reader:
        extra = row.pop(None, None) or []
        if any(cell.strip() for cell in extra):
            raise InputError(
                f"{path} line {reader.line_num}: more cells than the header; quote cells that contain commas"
            )
        cells = {(k or "").strip().lower(): (v or "").strip() for k, v in row.items()}
        if any(cells.values()):
            rows.append(cells)
    return rows


def date_order(values: list[str], requested: str) -> str | None:
    """``dmy`` or ``mdy`` as requested or as the unambiguous dates show; None when nothing shows it."""
    if requested != "auto":
        return requested
    orders = set()
    for value in values:
        m = YEAR_LAST.match(WEEKDAY.sub("", value.strip(), count=1))
        if m:
            first, second = int(m[1]), int(m[3])
            if first > 12 >= second:
                orders.add("dmy")
            elif second > 12 >= first:
                orders.add("mdy")
    if len(orders) > 1:
        raise InputError("mixed DD/MM and MM/DD dates; pass --date-format dmy or --date-format mdy")
    return orders.pop() if orders else None


def month_number(name: str) -> int:
    key = name.lower()
    for number_, full in enumerate(MONTHS, 1):
        if key in (full, full[:3]) or (key == "sept" and number_ == 9):
            return number_
    raise ValueError(name)


def parse_offset(text: str) -> timezone:
    digits = text[1:].replace(":", "").ljust(4, "0")
    offset = timedelta(hours=int(digits[:2]), minutes=int(digits[2:]))
    return timezone(-offset if text[0] == "-" else offset)


def parse_moment(value: str, order: str | None = None) -> datetime | None:
    """A date or date-time; None for an empty cell, ValueError for text that cannot be read."""
    text = re.sub(r"\s+", " ", value).strip()
    if text.lower() in BLANK:
        return None
    body = WEEKDAY.sub("", text, count=1)
    try:
        if m := YEAR_FIRST.match(body):
            year, month, day = (int(g) for g in (m.group(1, 3, 4) if m[1] else m.group(5, 6, 7)))
        elif m := YEAR_LAST.match(body):
            first, second, year = int(m[1]), int(m[3]), int(m[4])
            if order is None and first != second and first <= 12 and second <= 12:
                raise AmbiguousDate(f"{value!r} is ambiguous (DD/MM or MM/DD): pass --date-format dmy or mdy")
            month_first = order == "mdy" or (order is None and second > 12)
            day, month = (second, first) if month_first else (first, second)
        elif m := DAY_MONTH.match(body):
            day, month, year = int(m[1]), month_number(m[2]), int(m[3])
        elif m := MONTH_DAY.match(body):
            month, day, year = month_number(m[1]), int(m[2]), int(m[3])
        else:
            raise ValueError(value)
        clock = CLOCK.fullmatch(body, m.end())
        if clock is None:
            raise ValueError(value)
        hour, minute, sec = (int(g or 0) for g in clock.group(1, 2, 3))
        if clock[4]:
            if not 1 <= hour <= 12:
                raise ValueError(value)
            hour = hour % 12 + (12 if clock[4][0] in "pP" else 0)
        zone = None
        if clock[5]:
            zone = parse_offset(clock[5]) if clock[5][0] in "+-" else timezone.utc
        return datetime(year + 2000 if year < 100 else year, month, day, hour, minute, sec, tzinfo=zone)
    except AmbiguousDate:
        raise
    except ValueError:
        raise ValueError(f"{value!r} is not a date this script can read (use YYYY-MM-DD)") from None


def parse_date(value: str, order: str | None = None) -> date | None:
    moment = parse_moment(value, order)
    return moment.date() if moment else None


def add_date_format(ap: argparse.ArgumentParser) -> None:
    ap.add_argument(
        "--date-format",
        choices=("auto", "dmy", "mdy"),
        default="auto",
        help="order of slash/dot dates: dmy (DD/MM), mdy (MM/DD) or auto (infer from dates "
        "such as 31/12/2026; never guesses when every date is ambiguous)",
    )


# --- end of shared helpers -------------------------------------------------------------------


def read_csv(path: Path, required: tuple[str, ...]) -> list[dict[str, str]]:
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
    missing = [c for c in required if c not in header]
    if missing:
        raise InputError(f"{path} lacks column(s): {', '.join(missing)}")
    return clean_rows(reader, path)


def review(
    members, directory, as_of: date, domains: set[str], companies: set[str], order: str | None = None
) -> list[dict]:
    people: dict[str, list[dict[str, str]]] = {}
    for r in directory:
        if r["email"]:
            people.setdefault(r["email"].lower(), []).append(r)
    findings = []

    def flag(m: dict[str, str], name: str, text: str) -> None:
        findings.append(
            {
                "email": m["email"] or "(no email)",
                "name": m.get("name", ""),
                "check": name,
                "severity": SEVERITY[name],
                "text": text,
            }
        )

    for m in members:
        email = m.get("email", "").lower()
        entries = people.get(email, [])
        person = entries[0] if entries else None
        if not email:
            flag(m, "no-email", f"{m.get('name') or 'row'} has no e-mail: look this member up by hand")
        elif person is None:
            flag(m, "not-in-directory", "member is not in the project directory")
        try:
            ends = [parse_date(entry["end_date"], order) for entry in entries]
        except ValueError as exc:
            flag(m, "bad-date", f"directory end date {exc}")
        else:
            if len(set(ends)) > 1:
                shown = ", ".join(str(e or "none") for e in ends)
                flag(m, "duplicate-entry", f"listed {len(ends)} times in the directory, end dates {shown}")
            if ends and all(e and e < as_of for e in ends):
                flag(m, "past-end-date", f"directory end date {max(ends).isoformat()} has passed")
        via = m.get("granted_via", "").lower()
        if via.split("(")[0].strip() in ("user", "individual", "person", "member", "direct"):
            flag(
                m,
                "individual-grant",
                f"{m.get('permission') or 'rights'} granted to the person; use a role or company",
            )
        elif via not in BLANK and not re.search(r"\b(?:role|company|group|team|project)s?\b", via):
            flag(m, "unknown-grant", f"granted_via {via!r}: use user, role, company or group")
        company = (m.get("company") or (person or {}).get("company", "")).lower()
        internal = email.rsplit("@", 1)[-1] in domains or (company and company in companies)
        if not internal and ADMIN.search(m.get("permission", "")):
            flag(m, "external-admin", f"external member with {m['permission']!r}")
    return findings


def to_issues(findings: list[dict]) -> dict:
    issues = []
    for i, f in enumerate(findings, 1):
        who = f["name"] if f["check"] == "no-email" else f["email"]
        issues.append(
            {
                "id": f"CDE-{i:04d}",
                "title": f"{f['email']}: {f['check']}",
                "description": f["text"],
                "category": "other",
                "severity": f["severity"],
                "status": "open",
                "elements": [],
                "labels": ["cde", "access-review", f["check"]],
                "assigned_to": None,
                "data": {"key": hashlib.sha1(f"{f['check']}|{who.lower()}".encode()).hexdigest()[:12]},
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
    ap.add_argument("members", type=Path, help="platform member export (CSV)")
    ap.add_argument("directory", type=Path, help="project directory (CSV)")
    ap.add_argument("--as-of", help="date to check end dates against (YYYY-MM-DD); default today")
    ap.add_argument(
        "--internal-domain", action="append", default=[], help="e-mail domain of your firm (repeatable)"
    )
    ap.add_argument(
        "--internal-company", action="append", default=[], help="company name of your firm (repeatable)"
    )
    add_date_format(ap)
    ap.add_argument("--format", choices=["table", "json", "issues"], default="table")
    ap.add_argument("-o", "--output", type=Path)
    args = ap.parse_args(argv)
    try:
        as_of = date.fromisoformat(args.as_of) if args.as_of else date.today()
        members = read_csv(args.members, ("email", "permission"))
        directory = read_csv(args.directory, ("email", "end_date"))
        order = date_order([r["end_date"] for r in directory], args.date_format)
    except (InputError, ValueError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    if not members:
        print(f"warning: {args.members} lists no members", file=sys.stderr)
    nameless = sum(1 for r in directory if not r["email"])
    if nameless:
        print(f"warning: {args.directory}: {nameless} row(s) without an e-mail ignored", file=sys.stderr)
    if not (args.internal_domain or args.internal_company):
        print(
            "warning: no --internal-domain or --internal-company: every admin counts as external",
            file=sys.stderr,
        )
    findings = review(
        members,
        directory,
        as_of,
        {d.lower().lstrip("@") for d in args.internal_domain},
        {c.lower() for c in args.internal_company},
        order,
    )
    if args.format == "json":
        text = json.dumps(findings, indent=2, ensure_ascii=False)
    elif args.format == "issues":
        text = json.dumps(to_issues(findings), indent=2, ensure_ascii=False)
    else:
        lines = [f"[{f['severity']}] {f['email']}: {f['check']} - {f['text']}" for f in findings]
        lines.append(f"\n{len(members)} member(s), {len(findings)} finding(s)")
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
