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
* ``individual-grant``   rights granted to the person, not through a role or company
* ``external-admin``     an external member (not ``--internal-domain`` / ``--internal-company``)
                         with admin, Manage or full control rights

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
from datetime import date, datetime, timezone
from pathlib import Path

SOURCE = "infrastructure/cde_access_review"
SEVERITY = {
    "not-in-directory": "major",
    "past-end-date": "major",
    "individual-grant": "minor",
    "external-admin": "major",
}
ADMIN = re.compile(r"\b(admin|administrator|manage|full control|owner)\b", re.I)


class InputError(Exception):
    pass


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
    return [{(k or "").strip().lower(): (v or "").strip() for k, v in row.items()} for row in reader]


def parse_date(value: str) -> date | None:
    try:
        return date.fromisoformat(value[:10]) if value else None
    except ValueError:
        return None


def review(members, directory, as_of: date, domains: set[str], companies: set[str]) -> list[dict]:
    people = {r["email"].lower(): r for r in directory if r.get("email")}
    findings = []

    def flag(m: dict[str, str], name: str, text: str) -> None:
        findings.append(
            {
                "email": m["email"],
                "name": m.get("name", ""),
                "check": name,
                "severity": SEVERITY[name],
                "text": text,
            }
        )

    for m in members:
        email = m.get("email", "").lower()
        if not email:
            continue
        person = people.get(email)
        if person is None:
            flag(m, "not-in-directory", "member is not in the project directory")
        else:
            end = parse_date(person.get("end_date", ""))
            if end and end < as_of:
                flag(m, "past-end-date", f"directory end date {end.isoformat()} has passed")
        via = m.get("granted_via", "").lower()
        if via in ("user", "individual", "person", "member"):
            flag(
                m,
                "individual-grant",
                f"{m.get('permission') or 'rights'} granted to the person; use a role or company",
            )
        company = (m.get("company") or (person or {}).get("company", "")).lower()
        internal = email.rsplit("@", 1)[-1] in domains or (company and company in companies)
        if not internal and ADMIN.search(m.get("permission", "")):
            flag(m, "external-admin", f"external member with {m['permission']!r}")
    return findings


def to_issues(findings: list[dict]) -> dict:
    issues = []
    for i, f in enumerate(findings, 1):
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
                "data": {"key": hashlib.sha1(f"{f['check']}|{f['email'].lower()}".encode()).hexdigest()[:12]},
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
    ap.add_argument("--format", choices=["table", "json", "issues"], default="table")
    ap.add_argument("-o", "--output", type=Path)
    args = ap.parse_args(argv)
    try:
        as_of = date.fromisoformat(args.as_of) if args.as_of else date.today()
        members = read_csv(args.members, ("email", "permission"))
        directory = read_csv(args.directory, ("email", "end_date"))
    except (InputError, ValueError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    if not members:
        print(f"warning: {args.members} lists no members", file=sys.stderr)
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
