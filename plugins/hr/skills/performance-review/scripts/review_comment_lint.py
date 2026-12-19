# /// script
# requires-python = ">=3.10"
# ///
"""Lint performance review comments before they are shared or calibrated.

Input: a CSV with columns ``employee``, ``rating`` (optional) and ``comment``, or a text /
Markdown file where each blank-line-separated paragraph is one comment. Markdown heading
lines are ignored rather than linted as comments.

Checks (each one finding):
  empty-comment       a CSV row for an employee has no comment at all
  personality-label   labels about the person ("lazy", "attitude", "abrasive",
                      "not a team player", "emotional"...) instead of behaviour and results
  no-specifics        no number or date anywhere in the comment: likely no example
  vague-phrase        stock phrases with nothing to act on ("needs to improve",
                      "room for improvement", "great job") and no number or date
  rating-mismatch     a low rating (1-2, "below", "partly") with no development point in
                      the comment, or a top rating (5, "outstanding") with only gaps
  unknown-rating      a rating the script cannot read: rating-mismatch and length-gap were not
                      checked for that row
  length-gap          a comment under a third of the median length of comments with the
                      same rating (3 or more comments): unequal effort across people

Ratings may be 1-5 (also "2/5", "2 - Partly meets", "Partly meets (2)") or the words of the
default scale (below expectations, partly meets, meets, exceeds, outstanding); empty, "n/a"
or "not rated" means no rating. The CSV delimiter may be a comma, semicolon or tab.
The word lists are English heuristics: they catch the common faults, not subtle bias, and a
clean run does not prove a review is fair or accurate.
Standard library only.

Examples::

    uv run scripts/review_comment_lint.py reviews.csv
    uv run scripts/review_comment_lint.py comments.md --format json

Exit codes: 0 no findings, 1 findings, 2 usage or read error.
"""

from __future__ import annotations

import argparse
import csv
import io
import json
import re
import statistics
import sys
import unicodedata
from pathlib import Path

LABELS = re.compile(
    r"\b(lazy|attitude( problem)?|abrasive|emotional|aggressive|bossy|arrogant|"
    r"immature|hysterical|shrill|moody|negative person|not a team player|lacks? passion|"
    r"lacks? drive|unprofessional|sloppy|careless|dramatic|high[- ]maintenance|"
    r"too (soft|nice|quiet|loud)|no common sense)\b",
    re.IGNORECASE,
)
VAGUE = re.compile(
    r"\b(needs? to improve|room for improvement|could (do|be) better|good job|great job|"
    r"great work|keep it up|works hard|team player|go[- ]getter|rock ?star|solid performer)\b",
    re.IGNORECASE,
)
DEVELOPMENT = re.compile(
    r"\b(improve|gap|missed|below|not yet|needs?|late|errors?|target|develop|should|must|"
    r"fell short|did not|didn't|struggl\w*|behind)\b",
    re.IGNORECASE,
)
MONTHS = re.compile(r"\b(jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]*\b|\bQ[1-4]\b", re.IGNORECASE)
WORD_RATINGS = {
    "below expectations": 1,
    "below": 1,
    "partly meets": 2,
    "partly": 2,
    "meets": 3,
    "meets expectations": 3,
    "exceeds": 4,
    "exceeds expectations": 4,
    "outstanding": 5,
}
NO_RATING = {"", "n/a", "not rated"}


class InputError(Exception):
    pass


def read_text(path: Path) -> str:
    raw = path.read_bytes()
    try:
        if raw.startswith((b"\xff\xfe", b"\xfe\xff")):
            text = raw.decode("utf-16")
        elif raw.startswith(b"\xef\xbb\xbf"):
            text = raw[3:].decode("utf-8")
        else:
            try:
                text = raw.decode("utf-8")
            except UnicodeDecodeError:
                text = raw.decode("cp1252")
    except UnicodeDecodeError as exc:
        raise InputError(f"{path}: not UTF-8, UTF-16 or cp1252 text") from exc
    return unicodedata.normalize("NFC", text)


def read_csv(text: str) -> csv.DictReader:
    """Open comma, semicolon or tab separated text, whichever the header row uses most."""
    header = text.lstrip().split("\n", 1)[0]
    return csv.DictReader(io.StringIO(text), delimiter=max(",;\t", key=header.count))


def check_cells(path: Path, line: int, row: dict) -> None:
    """DictReader keeps surplus cells under the key None: text was split at a delimiter."""
    if any(cell.strip() for cell in row.get(None) or []):
        raise InputError(f"{path}:{line}: more cells than the header; quote text that contains the delimiter")


def load(path: Path) -> list[dict]:
    if not path.is_file():
        raise InputError(f"{path}: file not found")
    text = read_text(path)
    if path.suffix.lower() == ".csv":
        reader = read_csv(text)
        header = [(h or "").strip().lower() for h in (reader.fieldnames or [])]
        if "comment" not in header:
            raise InputError(f"{path}: CSV needs a 'comment' column")
        reader.fieldnames = header
        items = []
        for line, row in enumerate(reader, start=2):
            check_cells(path, line, row)
            employee = (row.get("employee") or "").strip()
            rating = (row.get("rating") or "").strip()
            comment = (row.get("comment") or "").strip()
            if not comment and not employee and not rating:
                continue
            items.append(
                {
                    "id": employee or f"row {line}",
                    "rating": rating,
                    "comment": comment,
                }
            )
        return items
    items = []
    for i, block in enumerate(re.split(r"\n\s*\n", text), 1):
        lines = [
            line for line in block.splitlines() if line.strip() and not re.match(r"^\s{0,3}#{1,6}\s", line)
        ]
        comment = "\n".join(lines).strip()
        if comment:
            items.append({"id": f"paragraph {i}", "rating": "", "comment": comment})
    return items


def rating_level(value: str) -> int | None:
    """Level 1-5, or None when there is no rating or it cannot be read."""
    value = value.strip().lower()
    if value in WORD_RATINGS:
        return WORD_RATINGS[value]
    if match := re.fullmatch(r"([1-5])(?:\.0+)?(?:\s*(?:/|out of)\s*5)?", value):
        return int(match[1])
    # A digit with its label: "2 - partly meets", "2: partly meets", "partly meets (2)".
    if match := re.fullmatch(r"([1-5])\s*[-\u2013:.]?\s*\(?([a-z][a-z ]*)\)?", value):
        level, label = int(match[1]), match[2].strip()
    elif match := re.fullmatch(r"([a-z][a-z ]*?)\s*\(([1-5])\)", value):
        level, label = int(match[2]), match[1]
    else:
        return None
    return level if WORD_RATINGS.get(label, level) == level else None


def has_specifics(comment: str) -> bool:
    return bool(re.search(r"\d", comment) or MONTHS.search(comment))


def lint(items: list[dict]) -> list[dict]:
    findings: list[dict] = []

    def add(rule: str, item: dict, detail: str) -> None:
        findings.append({"rule": rule, "id": item["id"], "detail": detail})

    for item in items:
        comment = item["comment"]
        level = rating_level(item["rating"])
        if level is None and item["rating"].lower() not in NO_RATING:
            add(
                "unknown-rating",
                item,
                f"rating {item['rating']!r} is not on the 1-5 scale: rating checks skipped",
            )
        if not comment:
            add("empty-comment", item, "no comment: write the result, evidence and a development point")
            continue
        labels = sorted({m.group(0).lower() for m in LABELS.finditer(comment)})
        if labels:
            add("personality-label", item, f"describe behaviour and results instead of: {', '.join(labels)}")
        specific = has_specifics(comment)
        if not specific:
            add("no-specifics", item, "no number or date: add an example with when, what and the result")
            vague = sorted({m.group(0).lower() for m in VAGUE.finditer(comment)})
            if vague:
                add("vague-phrase", item, f"say what exactly and by when: {', '.join(vague)}")
        if level is not None and level <= 2 and not DEVELOPMENT.search(comment):
            add(
                "rating-mismatch",
                item,
                f"rating {item['rating']!r} but no gap or development point in the comment",
            )
        if (
            level == 5
            and DEVELOPMENT.search(comment)
            and not re.search(r"\b(exceed\w*|outstanding|led|delivered|ahead)\b", comment, re.IGNORECASE)
        ):
            add("rating-mismatch", item, f"rating {item['rating']!r} but the comment only describes gaps")
    by_rating: dict[int, list[dict]] = {}
    for item in items:
        level = rating_level(item["rating"])
        if level is not None:
            by_rating.setdefault(level, []).append(item)
    for level, group in by_rating.items():
        if len(group) < 3:
            continue
        median = statistics.median(len(i["comment"].split()) for i in group)
        for item in group:
            words = len(item["comment"].split())
            if words < median / 3:
                add("length-gap", item, f"{words} words against a median of {median:g} for rating {level}")
    return findings


def main(argv: list[str] | None = None) -> int:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("path", type=Path, help="CSV (employee,rating,comment) or text/Markdown file")
    parser.add_argument("--format", choices=("table", "json"), default="table")
    args = parser.parse_args(argv)
    try:
        items = load(args.path)
    except (InputError, csv.Error) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    if not items:
        print("warning: no comments found; nothing was checked", file=sys.stderr)
        return 2
    findings = lint(items)
    if args.format == "json":
        print(json.dumps({"comments": len(items), "findings": findings}, indent=2, ensure_ascii=False))
    elif findings:
        print(f"{len(items)} comment(s), {len(findings)} finding(s):")
        for f in findings:
            print(f"  {f['id']}: {f['rule']}: {f['detail']}")
    else:
        print(f"{len(items)} comment(s), no findings.")
    return 1 if findings else 0


if __name__ == "__main__":
    sys.exit(main())
