# /// script
# requires-python = ">=3.10"
# dependencies = []
# ///
"""Check an AI tool register (CSV, columns of assets/ai-tool-register.csv) before a review.

Flags per tool:

* ``review-overdue``        review_date is past (or missing on a tool in use)
* ``bad-date``              review_date has text that is not a readable, unambiguous date
* ``unknown-class``         data_classes_allowed is empty or holds a label other than Public, Internal,
                            Confidential, Restricted or All ("Confidential (client)" is Confidential)
* ``restricted-unapproved`` Restricted data allowed but no affirmative written approval in ``notes``
                            ("not approved", "approval denied", "approval pending" and "requires
                            approval" do not count)
* ``trains-on-confidential`` Confidential or Restricted data in a tool that may train on it (anything
                            but a plain ``No``, with or without a remark such as "(per contract)")
* ``no-dpa``                Confidential or Restricted data without a signed data processing agreement;
                            ``N/A`` is accepted only for a tool whose storage says on-premises
* ``no-owner``              a tool with no owner (``TBD`` and similar count as none), unless it is
                            only requested or under evaluation
* ``no-kill-switch``        an agent that can write, send, edit, post, execute or administer and has
                            no documented kill switch (``No``, ``unknown``, ``N/A`` count as missing)
* ``unknown-permission``    agent_permissions has text that is neither a read nor a write right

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
from datetime import date, datetime, timedelta, timezone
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
    "bad-date": "major",
    "unknown-class": "major",
    "restricted-unapproved": "major",
    "trains-on-confidential": "critical",
    "no-dpa": "major",
    "no-owner": "major",
    "no-kill-switch": "major",
    "unknown-permission": "minor",
}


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
    return clean_rows(reader, path)


CLASSES = {"public", "internal", "confidential", "restricted"}


def classes(row: dict[str, str]) -> tuple[set[str], list[str]]:
    """The firm's data classes a tool may hold, and the labels that name none of them."""
    known: set[str] = set()
    unknown: list[str] = []
    for label in re.split(r"[;,/|]", row.get("data_classes_allowed", "")):
        if label.strip().lower() in BLANK:
            continue
        words = set(re.findall(r"[a-z]+", label.lower()))
        if words & {"no", "not", "non", "never", "except", "excluding", "without", "unless"}:
            unknown.append(label.strip())
        elif words & CLASSES:
            known |= words & CLASSES
        elif words & {"all", "any", "everything"}:
            known |= CLASSES
        else:
            unknown.append(label.strip())
    return known, unknown


def first_word(value: str) -> str:
    words = value.strip().lower().split()
    return words[0].strip("(),.;:") if words else ""


def is_yes(value: str) -> bool:
    """Yes or signed. ``N/A`` is handled separately and only for an on-premises tool."""
    open_point = re.search(r"\b(?:not|pending|awaiting|draft|expired|unsigned)\b", value, re.I)
    return first_word(value) in {"yes", "y", "true", "signed"} and not open_point


def is_no(value: str) -> bool:
    """A plain No, with at most a remark after punctuation; "No opt-out" is not a No."""
    text = value.strip().lower()
    if re.search(r"\b(?:unless|except|but|by default|trains)\b", text):
        return False
    return bool(re.match(r"(?:no|n|false|never)(?:$|\s*[(,;:.-]|\s+training(?:\s+on\b|$))", text))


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
    r"\b(?:not|no|never|without|pending|awaiting|waiting|requires?|needs?|missing|lacks?|"
    r"denied|denies|refused|refuses|rejected|rejects|declined|declines)\b"
    r"[^.;\n]{0,40}\b(?:approv\w*|authori[sz]\w*|signed[\s-]+off)\b"
    r"|\b(?:approv\w*|authori[sz]\w*)\b[^.;\n]{0,25}\b"
    r"(?:pending|required|needed|outstanding|missing|not yet|to be (?:obtained|confirmed|approved)|"
    r"denied|refused|rejected|declined|withdrawn|revoked|expired)\b",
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


WRITE_RIGHTS = re.compile(
    r"write|send|delete|publish|"
    r"\b(?:edit|post|full|admin|modif|execut|creat|updat|upload|control|manag|approv)"
)
READ_RIGHTS = re.compile(r"\b(?:read|view|search|list|chat|summar|no\b)")


def check(rows: list[dict[str, str]], as_of: date, order: str | None = None) -> list[dict]:
    findings = []

    def flag(row: dict[str, str], check_name: str, text: str) -> None:
        tool = row.get("tool") or "(unnamed)"
        findings.append({"tool": tool, "check": check_name, "severity": SEVERITY[check_name], "text": text})

    for row in rows:
        status = row.get("approval_status", "").lower()
        blocked = status.startswith(("blocked", "rejected", "retired"))
        try:
            review = parse_date(row.get("review_date", ""), order)
        except ValueError as exc:
            flag(row, "bad-date", f"review_date {exc}")
        else:
            if review and review < as_of:
                flag(row, "review-overdue", f"review was due {review.isoformat()}")
            elif review is None and not blocked:
                flag(row, "review-overdue", "no review_date")
        if blocked:
            continue
        cls, unknown = classes(row)
        if unknown:
            flag(
                row,
                "unknown-class",
                f"unknown data class {'; '.join(unknown)!r}: use the firm's four classes",
            )
        elif not cls and row.get("data_classes_allowed", "").lower() != "none":
            flag(row, "unknown-class", "no data class recorded (write None when it gets no firm data)")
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
        not_in_use = status.startswith(("request", "propos", "evaluat", "under ", "pending"))
        if not not_in_use and row.get("owner", "").lower() in PLACEHOLDER:
            flag(row, "no-owner", f"{status or 'tool in use'}: no named owner")
        perms = row.get("agent_permissions", "").lower()
        if WRITE_RIGHTS.search(perms):
            if not has_documented_kill_switch(row.get("kill_switch", "")):
                flag(row, "no-kill-switch", f"agent can {perms} but no kill_switch is documented")
        elif perms not in BLANK and not READ_RIGHTS.search(perms):
            flag(row, "unknown-permission", f"agent_permissions {perms!r}: say read, write or send")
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
    add_date_format(ap)
    ap.add_argument("--format", choices=["table", "json", "issues"], default="table")
    ap.add_argument("-o", "--output", type=Path)
    args = ap.parse_args(argv)
    try:
        as_of = date.fromisoformat(args.as_of) if args.as_of else date.today()
        rows = read_csv(args.register)
        order = date_order([r["review_date"] for r in rows], args.date_format)
    except (InputError, ValueError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    if not rows:
        print(f"warning: {args.register} lists no tools", file=sys.stderr)
    findings = check(rows, as_of, order)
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
