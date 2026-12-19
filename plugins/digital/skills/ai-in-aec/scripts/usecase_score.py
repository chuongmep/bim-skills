# /// script
# requires-python = ">=3.10"
# ///
"""Rank AI use cases with the firm's scoring table and decision rules.

Input CSV, one row per use case:
  use_case, value, data_readiness, accuracy_needed, risk, human_review, fit
  and one evidence column per score: evidence_value, evidence_data_readiness, ...

Scores are 1-5. For value, data_readiness, human_review and fit, 5 is good. For
accuracy_needed and risk, 5 means a very high accuracy is needed or a bad output does
serious harm (5 is hard).

Decision rules (defaults, change with --reject-risk / --reject-review):
  reject     risk >= 4 and human_review <= 2 (harmful output nobody can check cheaply)
  pilot      value >= 4, data_readiness >= 3, human_review >= 3, not rejected
  assess     everything else
Rank within each decision by value x data_readiness, then by lower risk.

Exit codes: 0 ranked with full evidence, 1 a score has no evidence line ("TBD", "none" and
similar count as no evidence), 2 bad input (missing column, score outside 1-5, a row longer
than the header) or an output path that cannot be written. Standard library only.

Examples::

    uv run scripts/usecase_score.py usecases.csv
    uv run scripts/usecase_score.py usecases.csv --format csv --output ranked.csv
"""

from __future__ import annotations

import argparse
import csv
import io
import json
import sys
import unicodedata
from pathlib import Path

CRITERIA = ["value", "data_readiness", "accuracy_needed", "risk", "human_review", "fit"]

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


def score_rows(
    rows: list[dict[str, str]], reject_risk: int, reject_review: int
) -> tuple[list[dict], list[str]]:
    ranked, missing = [], []
    for row in rows:
        name = row.get("use_case", "")
        if not name:
            raise InputError("a row without use_case")
        scores = {}
        for c in CRITERIA:
            try:
                value = int(row.get(c, ""))
            except ValueError as exc:
                raise InputError(f"{name}: {c} {row.get(c, '')!r} is not a whole number 1-5") from exc
            if not 1 <= value <= 5:
                raise InputError(f"{name}: {c} {value} is outside 1-5")
            scores[c] = value
            if row.get(f"evidence_{c}", "").strip().casefold() in BLANK:
                missing.append(f"{name}: no evidence for {c}")
        if scores["risk"] >= reject_risk and scores["human_review"] <= reject_review:
            decision = "reject"
        elif scores["value"] >= 4 and scores["data_readiness"] >= 3 and scores["human_review"] >= 3:
            decision = "pilot"
        else:
            decision = "assess"
        ranked.append(
            {
                "use_case": name,
                **scores,
                "priority": scores["value"] * scores["data_readiness"],
                "decision": decision,
            }
        )
    order = {"pilot": 0, "assess": 1, "reject": 2}
    ranked.sort(key=lambda r: (order[r["decision"]], -r["priority"], r["risk"], r["use_case"]))
    return ranked, missing


def main(argv: list[str] | None = None) -> int:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("csv", type=Path, help="use cases with scores and evidence")
    parser.add_argument("--format", choices=["table", "csv", "json"], default="table")
    parser.add_argument("--output", type=Path)
    parser.add_argument("--reject-risk", type=int, default=4, help="reject when risk >= this (default 4) ...")
    parser.add_argument(
        "--reject-review", type=int, default=2, help="... and human_review <= this (default 2)"
    )
    args = parser.parse_args(argv)
    try:
        raw_rows = list(csv.DictReader(io.StringIO(read_text(args.csv))))
        check_row_lengths(args.csv, raw_rows)
        rows = [{(k or "").strip().lower(): (v or "").strip() for k, v in r.items() if k} for r in raw_rows]
        rows = [r for r in rows if any(r.values())]
        if not rows:
            raise InputError(f"{args.csv}: no use cases")
        absent = {"use_case", *CRITERIA} - set(rows[0])
        if absent:
            raise InputError(f"{args.csv}: missing column(s) {', '.join(sorted(absent))}")
        ranked, missing = score_rows(rows, args.reject_risk, args.reject_review)
    except InputError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    columns = ["use_case", *CRITERIA, "priority", "decision"]
    if args.format == "json":
        text = (
            json.dumps({"ranked": ranked, "missing_evidence": missing}, indent=2, ensure_ascii=False) + "\n"
        )
    elif args.format == "csv":
        buf = io.StringIO()
        writer = csv.DictWriter(buf, fieldnames=columns, lineterminator="\n")
        writer.writeheader()
        writer.writerows(ranked)
        text = buf.getvalue()
    else:
        width = max(len(r["use_case"]) for r in ranked) + 2
        lines = [f"{'use case':<{width}}val data acc risk rev fit  prio  decision"]
        for r in ranked:
            lines.append(
                f"{r['use_case']:<{width}}{r['value']:>3}{r['data_readiness']:>5}{r['accuracy_needed']:>4}"
                f"{r['risk']:>5}{r['human_review']:>4}{r['fit']:>4}{r['priority']:>6}  {r['decision']}"
            )
        text = "\n".join(lines) + "\n"
    if args.output:
        try:
            args.output.write_text(text, encoding="utf-8", newline="")
        except OSError as exc:
            print(f"error: cannot write {args.output}: {exc.strerror or exc}", file=sys.stderr)
            return 2
    else:
        sys.stdout.write(text)
    for line in missing:
        print(f"warning: {line}", file=sys.stderr)
    return 1 if missing else 0


if __name__ == "__main__":
    sys.exit(main())
