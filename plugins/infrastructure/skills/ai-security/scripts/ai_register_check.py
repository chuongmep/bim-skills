# /// script
# requires-python = ">=3.10"
# dependencies = []
# ///
"""Check an AI tool register (CSV, columns of assets/ai-tool-register.csv) before a review.

Flags per tool:

* ``review-overdue``        review_date is past (or missing on a tool in use)
* ``restricted-unapproved`` Restricted data allowed but no affirmative written approval in ``notes``
                            ("not approved", "approval pending" and "requires approval" do not count)
* ``trains-on-confidential`` Confidential or Restricted data in a tool that may train on it
* ``no-dpa``                Confidential or Restricted data without a signed data processing agreement;
                            ``N/A`` is accepted only for a tool whose storage says on-premises
* ``no-owner``              an approved or pilot tool with no owner
* ``no-kill-switch``        an agent with write or send rights and no documented kill switch
                            (``No``, ``unknown``, ``N/A`` and similar count as missing)

Blocked tools are only checked for an overdue review. Exit 0 nothing flagged, 1 flagged,
2 usage or input error.

    uv run ai_register_check.py ai-tool-register.csv
    uv run ai_register_check.py register.csv --as-of 2027-01-31 --format issues -o ai-issues.json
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

SOURCE = "infrastructure/ai_register_check"
REQUIRED = (
    "tool",
    "owner",
    "data_classes_allowed",
    "trains_on_customer_data",
    "dpa_signed",
    "approval_status",
    "review_date",
)
SEVERITY = {
    "review-overdue": "minor",
    "restricted-unapproved": "major",
    "trains-on-confidential": "critical",
    "no-dpa": "major",
    "no-owner": "major",
    "no-kill-switch": "major",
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


def classes(row: dict[str, str]) -> set[str]:
    return {c.strip().lower() for c in re.split(r"[;,/|]", row.get("data_classes_allowed", "")) if c.strip()}


def first_word(value: str) -> str:
    words = value.strip().lower().split()
    return words[0].strip("(),.;:") if words else ""


def is_yes(value: str) -> bool:
    """Yes or signed. ``N/A`` is handled separately and only for an on-premises tool."""
    return first_word(value) in {"yes", "y", "true", "signed"}


def is_no(value: str) -> bool:
    return first_word(value) in {"no", "n", "false", "never"}


def is_not_applicable(value: str) -> bool:
    text = (value or "").strip().lower()
    return text in {"n/a", "na", "n.a.", "not applicable", "not required"} or text.startswith(
        "not applicable"
    )


def is_on_premises(row: dict[str, str]) -> bool:
    """True when the register says the tool runs on the firm's own infrastructure."""
    if (row.get("on_premises") or "").strip().lower() in {"yes", "true", "y", "1"}:
        return True
    blob = " ".join(row.get(key, "") for key in ("data_storage_and_region", "hosting", "deployment")).lower()
    return any(
        marker in blob
        for marker in (
            "on-prem",
            "on prem",
            "onprem",
            "self-host",
            "self host",
            "selfhost",
            "local server",
            "internal build",
            "internal only",
        )
    )


APPROVAL = re.compile(r"\b(approv\w*|authori[sz]\w*|signed[\s-]+off)\b", re.I)
NOT_APPROVAL = re.compile(
    r"\b(?:not|no|never|without|pending|awaiting|waiting|requires?|needs?|missing|lacks?)\b"
    r"[^.;\n]{0,40}\b(?:approv\w*|authori[sz]\w*|signed[\s-]+off)\b"
    r"|\b(?:approv\w*|authori[sz]\w*)\b[^.;\n]{0,25}\b"
    r"(?:pending|required|needed|outstanding|missing|not yet|to be (?:obtained|confirmed|approved))\b",
    re.I,
)


def has_written_approval(notes: str) -> bool:
    """An affirmative approval (not 'not approved', 'approval pending' or 'requires approval')."""
    text = (notes or "").strip()
    return bool(APPROVAL.search(text)) and not bool(NOT_APPROVAL.search(text))


KILL_SWITCH_MISSING = {
    "",
    "none",
    "unknown",
    "-",
    "n/a",
    "na",
    "n.a.",
    "no",
    "false",
    "0",
    "tbd",
    "tbc",
    "missing",
    "untested",
    "not documented",
}


def has_documented_kill_switch(value: str) -> bool:
    text = (value or "").strip().lower()
    if text in KILL_SWITCH_MISSING:
        return False
    if re.match(r"^(?:no|not|none|unknown|missing|untested|tbd|tbc|pending)\b", text):
        return False
    if re.search(r"\b(?:no|none|unknown|n/a|na|false|0|tbd|tbc)\s*$", text):
        return False
    return not re.search(r"\b(?:not tested|untested|no kill switch|not documented|tbd|tbc)\b", text)


def check(rows: list[dict[str, str]], as_of: date) -> list[dict]:
    findings = []

    def flag(row: dict[str, str], check_name: str, text: str) -> None:
        tool = row.get("tool") or "(unnamed)"
        findings.append({"tool": tool, "check": check_name, "severity": SEVERITY[check_name], "text": text})

    for row in rows:
        status = row.get("approval_status", "").lower()
        blocked = status.startswith(("blocked", "rejected", "retired"))
        review = parse_date(row.get("review_date", ""))
        if review and review < as_of:
            flag(row, "review-overdue", f"review was due {review.isoformat()}")
        elif review is None and not blocked:
            flag(row, "review-overdue", "no review_date")
        if blocked:
            continue
        cls = classes(row)
        sensitive = cls & {"confidential", "restricted"}
        if "restricted" in cls and not has_written_approval(row.get("notes", "")):
            flag(
                row,
                "restricted-unapproved",
                "Restricted data allowed; record the affirmative written approval in notes",
            )
        if sensitive and not is_no(row.get("trains_on_customer_data", "")):
            flag(
                row,
                "trains-on-confidential",
                f"{'/'.join(sorted(sensitive))} data allowed but trains_on_customer_data is "
                f"{row.get('trains_on_customer_data') or 'empty'}",
            )
        dpa = row.get("dpa_signed", "")
        if sensitive and not (is_yes(dpa) or (is_on_premises(row) and is_not_applicable(dpa))):
            flag(row, "no-dpa", f"{'/'.join(sorted(sensitive))} data allowed without a signed DPA")
        if status.startswith(("approved", "pilot")) and row.get("owner", "").lower() in (
            "",
            "none",
            "unknown",
            "-",
        ):
            flag(row, "no-owner", f"{status} tool without an owner")
        perms = row.get("agent_permissions", "").lower()
        if re.search(r"write|send|delete|publish", perms) and not has_documented_kill_switch(
            row.get("kill_switch", "")
        ):
            flag(row, "no-kill-switch", f"agent can {perms} but no kill_switch is documented")
    return findings


def to_issues(findings: list[dict]) -> dict:
    issues = []
    for i, f in enumerate(findings, 1):
        key = hashlib.sha1(f"{f['check']}|{f['tool']}".encode()).hexdigest()[:12]
        issues.append(
            {
                "id": f"AIR-{i:04d}",
                "title": f"{f['tool']}: {f['check']}",
                "description": f["text"],
                "category": "other",
                "severity": f["severity"],
                "status": "open",
                "elements": [],
                "labels": ["security", "ai-register", f["check"]],
                "assigned_to": None,
                "data": {"key": key, "tool": f["tool"]},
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
    ap.add_argument("register", type=Path, help="AI tool register (CSV)")
    ap.add_argument("--as-of", help="date to check review dates against (YYYY-MM-DD); default today")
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
        print(f"warning: {args.register} lists no tools", file=sys.stderr)
    findings = check(rows, as_of)
    if args.format == "json":
        text = json.dumps(findings, indent=2, ensure_ascii=False)
    elif args.format == "issues":
        text = json.dumps(to_issues(findings), indent=2, ensure_ascii=False)
    else:
        lines = [f"[{f['severity']}] {f['tool']}: {f['check']} - {f['text']}" for f in findings]
        lines.append(f"\n{len(rows)} tool(s), {len(findings)} finding(s)")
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
