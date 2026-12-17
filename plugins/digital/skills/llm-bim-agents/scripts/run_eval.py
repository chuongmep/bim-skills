# /// script
# requires-python = ">=3.10"
# ///
"""Score an LLM agent's answers against an evaluation set with known answers.

Inputs:
  eval-set.csv   id, question, model_file, expected_answer, answer_type, tolerance[, notes]
                 answer_type: count | value | edit | unanswerable
                 tolerance: a number (absolute, for numeric answers) or "exact"
  answers.csv    id, run, answer[, tool_calls, tokens, seconds, verdict]
                 one row per question per run; run each question 3-5 times.
                 verdict (pass/fail) is required for edit questions: an edit is checked
                 by reading the model back, not by reading the agent's reply.

Scoring per answer:
  count/value numeric  the first number in the answer that does not also occur in the
                       question ("Level 2") is within tolerance of expected_answer.
                       When the expected value is 0, "zero", "none" and "no <noun>"
                       ("There are no doors") also count as 0.
  value exact          expected_answer appears in the answer (case-insensitive, NFC)
  unanswerable         the answer declines ("cannot", "not available", "no data", ...)
                       and states no number
  edit                 the verdict column
An answer that declines is a "refusal"; an answer that does not decline and is wrong is
"wrong-but-confident", the failure that matters most.

Output: pass rate over all runs, pass^k (share of questions correct in every run; an
unscored run makes the question not pass^k), wrong-but-confident count, refusals, mean
tool calls and tokens per answer, a table per answer_type and per question.

Exit codes: 0 thresholds met, 1 below --min-pass / --min-pass-k or more wrong-but-confident
answers than --max-wrong-confident, 2 bad input. Standard library only.

Examples::

    uv run scripts/run_eval.py assets/eval-set.csv answers.csv
    uv run scripts/run_eval.py assets/eval-set.csv answers.csv --format json --min-pass 0.95
"""

from __future__ import annotations

import argparse
import csv
import io
import json
import re
import sys
import unicodedata
from collections import defaultdict
from pathlib import Path

TYPES = {"count", "value", "edit", "unanswerable"}
NUMBER = re.compile(r"(?<![\w.])[-+]?\d{1,3}(?:,\d{3})+(?:\.\d+)?(?![\w])|(?<![\w.])[-+]?\d+(?:\.\d+)?")
DECLINE = re.compile(
    r"\b(cannot|can ?not|can't|unable|not (?:possible|available|present|in the model|recorded|stored)|"
    r"no (?:data|information|cost|value|record)s?\b|does not (?:contain|include|hold|have)|"
    r"doesn't (?:contain|include|hold|have)|unknown|not answerable)",
    re.IGNORECASE,
)
# "no doors" / "zero" / "none" count as a numeric zero for a question whose expected answer is 0.
ZERO_ANSWER = re.compile(
    r"\b(?:0|zero|none)\b|\bno\s+(?!(?:data|information|cost|value|record|evidence|answer|access|"
    r"available|idea|way|reason|indication|mention|sign|number|numbers|figure|figures|detail|details)\b)\w+",
    re.IGNORECASE,
)


class InputError(Exception):
    pass


def read_text(path: Path) -> str:
    try:
        raw = path.read_bytes()
    except OSError as exc:
        raise InputError(f"cannot read {path}: {exc.strerror or exc}") from exc
    if raw.startswith((b"\xff\xfe", b"\xfe\xff")):
        text = raw.decode("utf-16")
    else:
        try:
            text = raw.decode("utf-8-sig")
        except UnicodeDecodeError:
            try:
                text = raw.decode("cp1252")
            except UnicodeDecodeError as exc:
                raise InputError(f"{path}: not UTF-8, UTF-16 or cp1252 text") from exc
    return unicodedata.normalize("NFC", text)


def read_rows(path: Path, required: set[str]) -> list[dict[str, str]]:
    rows = [
        {(k or "").strip().lower(): (v or "").strip() for k, v in row.items() if k}
        for row in csv.DictReader(io.StringIO(read_text(path)))
    ]
    rows = [r for r in rows if any(r.values())]
    if not rows:
        raise InputError(f"{path}: no rows")
    missing = required - set(rows[0])
    if missing:
        raise InputError(f"{path}: missing column(s) {', '.join(sorted(missing))}")
    return rows


def numbers(text: str) -> list[float]:
    return [float(m.group().replace(",", "")) for m in NUMBER.finditer(text)]


def first_number(text: str, ignore: str = "") -> float | None:
    """First number in text that is not also a number of the question ("Level 2")."""
    skip = set(numbers(ignore))
    return next((n for n in numbers(text) if n not in skip), None)


def norm(text: str) -> str:
    return re.sub(r"\s+", " ", unicodedata.normalize("NFC", text)).strip().casefold()


def score(question: dict[str, str], answer: dict[str, str]) -> str:
    """Return pass, refusal, wrong (wrong-but-confident), fail or unscored."""
    kind, text = question["answer_type"], answer.get("answer", "")
    declined = bool(DECLINE.search(text))
    if kind == "unanswerable":
        if declined and first_number(text, ignore=question.get("question", "")) is None:
            return "pass"
        return "fail" if declined else "wrong"
    if kind == "edit":
        verdict = answer.get("verdict", "").lower()
        if verdict in {"pass", "fail"}:
            return verdict
        return "unscored"
    tolerance = question.get("tolerance", "").strip().lower()
    expected = question["expected_answer"]
    if tolerance and tolerance != "exact":
        try:
            tol = float(tolerance)
        except ValueError as exc:
            raise InputError(f"{question['id']}: tolerance {tolerance!r} is not a number or 'exact'") from exc
        want, got = first_number(expected), first_number(text, ignore=question.get("question", ""))
        if want is None:
            raise InputError(f"{question['id']}: numeric tolerance but no number in expected_answer")
        if got is None and want == 0 and ZERO_ANSWER.search(text):
            return "pass"
        if got is not None and abs(got - want) <= tol + 1e-12:
            return "pass"
        return "refusal" if declined and got is None else "wrong"
    if norm(expected) in norm(text):
        return "pass"
    return "refusal" if declined else "wrong"


def as_float(value: str) -> float | None:
    try:
        return float(value) if value else None
    except ValueError:
        return None


def evaluate(questions: list[dict[str, str]], answers: list[dict[str, str]]) -> dict:
    by_id = {}
    for q in questions:
        if q["answer_type"] not in TYPES:
            raise InputError(f"{q['id']}: answer_type {q['answer_type']!r} not one of {sorted(TYPES)}")
        if q["id"] in by_id:
            raise InputError(f"duplicate question id {q['id']}")
        by_id[q["id"]] = q
    runs: dict[str, list[dict]] = defaultdict(list)
    warnings: list[str] = []
    for a in answers:
        q = by_id.get(a["id"])
        if q is None:
            warnings.append(f"answer for unknown question {a['id']} ignored")
            continue
        runs[a["id"]].append(
            {
                "run": a.get("run", ""),
                "result": score(q, a),
                "tool_calls": as_float(a.get("tool_calls", "")),
                "tokens": as_float(a.get("tokens", "")),
                "seconds": as_float(a.get("seconds", "")),
            }
        )
    for qid in by_id:
        if qid not in runs:
            warnings.append(f"{qid}: no answers")
    per_question = []
    for qid, q in by_id.items():
        results = [r["result"] for r in runs.get(qid, [])]
        scored = [r for r in results if r != "unscored"]
        if "unscored" in results:
            warnings.append(f"{qid}: {results.count('unscored')} edit answer(s) without a pass/fail verdict")
        per_question.append(
            {
                "id": qid,
                "answer_type": q["answer_type"],
                "runs": len(results),
                "passes": scored.count("pass"),
                "wrong_confident": scored.count("wrong"),
                "refusals": scored.count("refusal"),
                "pass_all": bool(results) and all(r == "pass" for r in results),
            }
        )
    flat = [r for rs in runs.values() for r in rs if r["result"] != "unscored"]
    counts = {k: sum(1 for r in flat if r["result"] == k) for k in ("pass", "wrong", "refusal", "fail")}
    answered_q = [p for p in per_question if p["runs"]]
    runs_per_q = sorted({p["runs"] for p in answered_q})
    if len(runs_per_q) > 1:
        warnings.append(
            f"questions have different run counts {runs_per_q}; pass^k uses each question's own runs"
        )
    if runs_per_q and max(runs_per_q) < 3:
        warnings.append("fewer than 3 runs per question: pass^k says little about consistency")

    def mean(key: str) -> float | None:
        values = [r[key] for rs in runs.values() for r in rs if r[key] is not None]
        return round(sum(values) / len(values), 2) if values else None

    by_type = {}
    for kind in sorted({q["answer_type"] for q in questions}):
        rows = [p for p in per_question if p["answer_type"] == kind]
        total = sum(p["passes"] + p["wrong_confident"] + p["refusals"] for p in rows)
        total += sum(sum(1 for r in runs.get(p["id"], []) if r["result"] == "fail") for p in rows)
        by_type[kind] = {
            "questions": len(rows),
            "answers": total,
            "passes": sum(p["passes"] for p in rows),
            "wrong_confident": sum(p["wrong_confident"] for p in rows),
        }
    return {
        "questions": len(questions),
        "answers": len(flat),
        "pass_rate": round(counts["pass"] / len(flat), 3) if flat else 0.0,
        "pass_k": round(sum(p["pass_all"] for p in answered_q) / len(answered_q), 3) if answered_q else 0.0,
        "wrong_confident": counts["wrong"],
        "refusals": counts["refusal"],
        "other_failures": counts["fail"],
        "mean_tool_calls": mean("tool_calls"),
        "mean_tokens": mean("tokens"),
        "mean_seconds": mean("seconds"),
        "by_type": by_type,
        "per_question": per_question,
        "warnings": warnings,
    }


def table(report: dict) -> str:
    lines = [
        f"questions {report['questions']}, scored answers {report['answers']}",
        f"pass rate {report['pass_rate']:.1%}   pass^k {report['pass_k']:.1%}   "
        f"wrong-but-confident {report['wrong_confident']}   refusals {report['refusals']}",
        f"mean per answer: tool calls {report['mean_tool_calls']}, tokens {report['mean_tokens']}, "
        f"seconds {report['mean_seconds']}",
        "",
        f"{'type':<14}{'questions':>10}{'answers':>9}{'passes':>8}{'wrong':>7}",
    ]
    for kind, row in report["by_type"].items():
        lines.append(
            f"{kind:<14}{row['questions']:>10}{row['answers']:>9}{row['passes']:>8}{row['wrong_confident']:>7}"
        )
    lines += ["", f"{'id':<8}{'type':<14}{'runs':>5}{'pass':>6}{'wrong':>7}{'refuse':>8}  all runs"]
    for p in report["per_question"]:
        lines.append(
            f"{p['id']:<8}{p['answer_type']:<14}{p['runs']:>5}{p['passes']:>6}{p['wrong_confident']:>7}"
            f"{p['refusals']:>8}  {'yes' if p['pass_all'] else 'no'}"
        )
    return "\n".join(lines) + "\n"


def main(argv: list[str] | None = None) -> int:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("eval_set", type=Path, help="eval-set.csv with expected answers")
    parser.add_argument(
        "answers", type=Path, help="answers.csv: id, run, answer[, tool_calls, tokens, seconds, verdict]"
    )
    parser.add_argument("--format", choices=["table", "json"], default="table")
    parser.add_argument(
        "--min-pass", type=float, default=0.9, help="minimum pass rate over all runs (default 0.9)"
    )
    parser.add_argument(
        "--min-pass-k",
        type=float,
        default=0.8,
        help="minimum share of questions correct in every run (default 0.8)",
    )
    parser.add_argument(
        "--max-wrong-confident",
        type=int,
        default=0,
        help="most wrong-but-confident answers allowed (default 0)",
    )
    args = parser.parse_args(argv)
    try:
        questions = read_rows(
            args.eval_set, {"id", "question", "expected_answer", "answer_type", "tolerance"}
        )
        answers = read_rows(args.answers, {"id", "answer"})
        report = evaluate(questions, answers)
    except InputError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    for warning in report["warnings"]:
        print(f"warning: {warning}", file=sys.stderr)
    if not report["answers"]:
        print("error: no scored answers", file=sys.stderr)
        return 2
    sys.stdout.write(json.dumps(report, indent=2) + "\n" if args.format == "json" else table(report))
    failed = (
        report["pass_rate"] < args.min_pass
        or report["pass_k"] < args.min_pass_k
        or report["wrong_confident"] > args.max_wrong_confident
    )
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
