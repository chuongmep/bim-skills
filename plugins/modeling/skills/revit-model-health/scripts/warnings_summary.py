# /// script
# requires-python = ">=3.10"
# ///
"""Summarise a Revit warnings export (Manage > Warnings > Export, an HTML file).

Counts warnings by message, lists the top messages and the element ids involved, and
compares with an earlier export (--baseline) to show what was fixed and what is new.

Flags:
  over-threshold   more warnings than --max-warnings, or more per 1000 elements than
                   --max-per-1000 (needs --elements)
  increase         more warnings than in the --baseline export
  new-type         a warning message that is not in the --baseline export at all
  type-increase    a message that occurs more often than in the baseline, even when the
                   total did not grow (off with --totals-only)

Without a threshold or a baseline, any warning is a finding. Each message gets a severity
(critical, major, minor): built-in defaults rate duplicate instances, overlapping walls,
unenclosed rooms, several rooms in one region and duplicate marks as major, the rest
minor; --severity-map overrides them with a JSON object
{"message substring": "severity"}. Standard library only. The parser looks for the table
row whose first cell is "Error message" (set another text with --header-text for a localized
Revit), then reads one warning per row: the message in the first cell, element ids
("id 123456") in the other cells.

Examples::

    uv run scripts/warnings_summary.py "Model_Error Report.html"
    uv run scripts/warnings_summary.py after.html --baseline before.html --top 10
    uv run scripts/warnings_summary.py model.html --elements 48000 --max-per-1000 20 --format json
    uv run scripts/warnings_summary.py de.html --header-text "Fehlermeldung"
    uv run scripts/warnings_summary.py after.html --baseline before.html --format issues > issues.json

Exit codes: 0 no findings, 1 findings, 2 usage or read error.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
import unicodedata
from collections import Counter
from datetime import datetime, timezone
from html.parser import HTMLParser
from pathlib import Path

ID = re.compile(r"\bid\s+(\d+)", re.IGNORECASE)
SEVERITIES = ("critical", "major", "minor", "info")
# Warnings that distort quantities, rooms or tags: fix these first. Substring, casefolded.
DEFAULT_SEVERITY = {
    "identical instances in the same place": "major",
    "highlighted walls overlap": "major",
    "room is not in a properly enclosed region": "major",
    "multiple rooms are in the same enclosed region": "major",
    "elements have duplicate": "major",  # "... duplicate 'Mark' values" / "Number" values
}


class _Rows(HTMLParser):
    """Collect the text of every table cell, row by row. Tolerates unclosed tags."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.rows: list[list[str]] = []
        self.title = ""
        self._cell: list[str] | None = None
        self._in_h1 = False

    def handle_starttag(self, tag: str, attrs) -> None:
        if tag == "tr":
            self._close_cell()
            self.rows.append([])
        elif tag in ("td", "th"):
            self._close_cell()
            if not self.rows:
                self.rows.append([])
            self._cell = []
        elif tag == "br" and self._cell is not None:
            self._cell.append("\n")
        elif tag == "h1":
            self._in_h1 = True

    def handle_endtag(self, tag: str) -> None:
        if tag in ("td", "th", "tr", "table"):
            self._close_cell()
        elif tag == "h1":
            self._in_h1 = False

    def handle_data(self, data: str) -> None:
        if self._cell is not None:
            self._cell.append(data)
        elif self._in_h1:
            self.title += data

    def _close_cell(self) -> None:
        if self._cell is not None:
            self.rows[-1].append("".join(self._cell))
            self._cell = None


def read_html(path: Path) -> str:
    raw = path.read_bytes()
    if raw.startswith((b"\xff\xfe", b"\xfe\xff")):
        text = raw.decode("utf-16")
    elif raw.startswith(b"\xef\xbb\xbf"):
        text = raw[3:].decode("utf-8")
    elif len(raw) > 1 and raw[1] == 0:  # UTF-16 LE without BOM
        text = raw.decode("utf-16-le")
    else:
        try:
            text = raw.decode("utf-8")
        except UnicodeDecodeError:
            text = raw.decode("cp1252")  # strict: undecodable bytes are an input error
    return unicodedata.normalize("NFC", text)


HEADER = "Error message"


def parse(path: Path, header: str = HEADER) -> dict:
    parser = _Rows()
    parser.feed(read_html(path))
    parser.close()
    parser._close_cell()
    rows = [[" ".join(c.split()) if i == 0 else c for i, c in enumerate(r)] for r in parser.rows if r]
    key = " ".join(header.split()).casefold()
    start = next((i for i, r in enumerate(rows) if r[0].casefold().startswith(key)), None)
    if start is None:
        raise ValueError(
            f"no '{header}' table: is this a Revit warnings export? For a localized Revit, "
            "pass the first header cell of the table with --header-text"
        )
    warnings = []
    for row in rows[start + 1 :]:
        message = row[0]
        if not message:
            continue
        ids = [int(i) for cell in row[1:] for i in ID.findall(cell)]
        warnings.append({"message": message, "element_ids": ids})
    return {"title": " ".join(parser.title.split()), "warnings": warnings}


def summarise(warnings: list[dict]) -> Counter[str]:
    return Counter(w["message"] for w in warnings)


def severity(message: str, rules: dict[str, str]) -> str:
    text = message.casefold()
    for needle, level in rules.items():
        if needle.casefold() in text:
            return level
    return "minor"


def load_severity_map(path: Path) -> dict[str, str]:
    data = json.loads(read_html(path))
    if not isinstance(data, dict) or any(v not in SEVERITIES for v in data.values()):
        raise ValueError(f"--severity-map must be a JSON object of message substring -> {SEVERITIES}")
    return {unicodedata.normalize("NFC", k): v for k, v in data.items()}


def key(*parts: object) -> str:
    """Stable identity of a finding across runs (conventions: issues data.key)."""
    return hashlib.sha1("|".join(str(p) for p in parts).encode("utf-8")).hexdigest()[:12]


def to_issues(info: dict, warnings: list[dict], rules: dict[str, str]) -> dict:
    """One issue per warning row (message + element ids) and one per model-level finding."""
    model = Path(info["file"]).name
    issues = []
    for w in warnings:
        ids = sorted(w["element_ids"])
        issues.append(
            {
                "title": w["message"][:120],
                "description": f"Revit warning on element id(s) {', '.join(map(str, ids)) or '-'}",
                "category": "model-health",
                "severity": severity(w["message"], rules),
                "elements": [
                    {"guid": None, "ifc_class": None, "name": f"id {i}", "model": model} for i in ids
                ],
                "data": {"element_ids": ids, "key": key("revit-warning", w["message"], *ids)},
            }
        )
    for f in info["findings"]:
        issues.append(
            {
                "title": f"{f['rule']}: {f['detail']}"[:120],
                "description": f["detail"],
                "category": "model-health",
                "severity": "major" if f["rule"] in ("increase", "new-type") else "minor",
                "elements": [],
                "data": {"rule": f["rule"], "key": key(f["rule"], f.get("message", ""))},
            }
        )
    for n, issue in enumerate(issues, start=1):
        issue.update({"id": f"RW-{n:04d}", "status": "open", "location": None})
        issue.update({"labels": ["revit-warnings"], "assigned_to": None})
    return {
        "schema": "bim-skills/issues@1",
        "source": "modeling/revit-model-health",
        "generated": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "models": [model],
        "issues": issues,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("export", type=Path, help="HTML file from Manage > Warnings > Export")
    parser.add_argument("--baseline", type=Path, help="an earlier export to compare with")
    parser.add_argument("--top", type=int, default=20, help="how many messages to list (default 20)")
    parser.add_argument("--elements", type=int, help="model element count, for warnings per 1000")
    parser.add_argument("--max-warnings", type=int, help="finding if the total is above this")
    parser.add_argument("--max-per-1000", type=float, help="finding if warnings per 1000 elements is above")
    parser.add_argument(
        "--header-text",
        default=HEADER,
        help=f"first header cell of the warnings table (default '{HEADER}'; set it for a localized Revit)",
    )
    parser.add_argument(
        "--totals-only",
        action="store_true",
        help="with --baseline, only a higher total is a finding (no new-type / type-increase)",
    )
    parser.add_argument("--severity-map", type=Path, help='JSON {"message substring": "major", ...}')
    parser.add_argument("--format", choices=["table", "json", "issues"], default="table")
    args = parser.parse_args(argv)
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    if args.max_per_1000 is not None and not args.elements:
        print("error: --max-per-1000 needs --elements", file=sys.stderr)
        return 2
    if not args.header_text.strip():
        print("error: --header-text must not be empty", file=sys.stderr)
        return 2
    if args.elements is not None and args.elements <= 0:
        print("error: --elements must be a positive count", file=sys.stderr)
        return 2
    for path in filter(None, (args.export, args.baseline, args.severity_map)):
        if not path.is_file():
            print(f"error: {path} not found", file=sys.stderr)
            return 2
    try:
        # the first match wins, so the user's rules come before the defaults
        custom = load_severity_map(args.severity_map) if args.severity_map else {}
        rules = {**custom, **{k: v for k, v in DEFAULT_SEVERITY.items() if k not in custom}}
        current = parse(args.export, args.header_text)
        baseline = parse(args.baseline, args.header_text) if args.baseline else None
    except (OSError, ValueError, UnicodeDecodeError) as exc:
        print(f"error: cannot read the export: {exc}", file=sys.stderr)
        return 2

    counts = summarise(current["warnings"])
    total = sum(counts.values())
    elements = {i for w in current["warnings"] for i in w["element_ids"]}
    per_1000 = round(total * 1000 / args.elements, 1) if args.elements else None
    top = [
        {
            "message": m,
            "count": n,
            "severity": severity(m, rules),
            "element_ids": [i for w in current["warnings"] if w["message"] == m for i in w["element_ids"]][
                :20
            ],
        }
        for m, n in counts.most_common(args.top)
    ]
    findings: list[dict] = []
    if args.max_warnings is not None and total > args.max_warnings:
        findings.append({"rule": "over-threshold", "detail": f"{total} warnings > {args.max_warnings}"})
    if per_1000 is not None and args.max_per_1000 is not None and per_1000 > args.max_per_1000:
        findings.append(
            {"rule": "over-threshold", "detail": f"{per_1000} per 1000 elements > {args.max_per_1000}"}
        )
    comparison = None
    if baseline is not None:
        before = summarise(baseline["warnings"])
        before_total = sum(before.values())
        changes = {m: counts.get(m, 0) - before.get(m, 0) for m in set(counts) | set(before)}
        comparison = {
            "before": before_total,
            "after": total,
            "fixed": {m: -d for m, d in sorted(changes.items(), key=lambda kv: kv[1]) if d < 0},
            "new_or_more": {m: d for m, d in sorted(changes.items(), key=lambda kv: -kv[1]) if d > 0},
        }
        if total > before_total:
            findings.append({"rule": "increase", "detail": f"{before_total} -> {total} warnings"})
        if not args.totals_only:
            for m, d in comparison["new_or_more"].items():
                rule = "type-increase" if m in before else "new-type"
                detail = f"{'+' if m in before else 'new '}{d} x {m[:100]}"
                findings.append({"rule": rule, "detail": detail, "message": m})
    if args.max_warnings is None and args.max_per_1000 is None and baseline is None and total:
        findings.append({"rule": "over-threshold", "detail": f"{total} warnings (no threshold given)"})

    info = {
        "file": str(args.export),
        "title": current["title"],
        "warnings": total,
        "types": len(counts),
        "elements_involved": len(elements),
        "per_1000_elements": per_1000,
        "top": top,
        "comparison": comparison,
        "findings": findings,
    }
    if args.format == "json":
        print(json.dumps(info, indent=2, ensure_ascii=False))
    elif args.format == "issues":
        print(json.dumps(to_issues(info, current["warnings"], rules), indent=2, ensure_ascii=False))
    else:
        print(f"{info['title'] or info['file']}")
        line = f"{total} warning(s), {len(counts)} type(s), {len(elements)} element(s) involved"
        print(line + (f", {per_1000} per 1000 elements" if per_1000 is not None else ""))
        for t in top:
            print(f"  {t['count']:6d}  {t['severity']:<6}  {t['message'][:100]}")
        if comparison:
            print(f"Baseline {comparison['before']} -> now {comparison['after']}")
            for m, d in comparison["fixed"].items():
                print(f"  fixed {d:5d}  {m[:100]}")
            for m, d in comparison["new_or_more"].items():
                print(f"  more  {d:5d}  {m[:100]}")
        for f in findings:
            print(f"  [{f['rule']}] {f['detail']}")
        print(f"{len(findings)} finding(s)")
    return 1 if findings else 0


if __name__ == "__main__":
    sys.exit(main())
