# /// script
# requires-python = ">=3.10"
# ///
"""Score an LLM agent's answers against an evaluation set with known answers.

Inputs:
  eval-set.csv   id, question, model_file, expected_answer, answer_type, tolerance[, notes]
                 answer_type: count | value | edit | unanswerable
                 tolerance: a number (absolute, for numeric answers) or "exact"
                 optional unit: the unit of expected_answer (m, mm, ft, m2, m3, ...). Without
                 it the unit is read from expected_answer ("3.0 m") or the question
                 ("in metres").
  answers.csv    id, run, answer[, value, unit, tool_calls, tokens, seconds, verdict]
                 one row per question per run; run each question 3-5 times. Also write a row,
                 with an empty answer, when the agent crashed or timed out.
                 value, unit: the bare result the agent returns beside its prose.
                 verdict (pass/fail) is required for edit questions: an edit is checked
                 by reading the model back, not by reading the agent's reply.

Scoring per answer:
  With a value cell, only value and unit are graded:
  count/value numeric  value, converted to the expected unit, is within tolerance. An unknown
                       unit or another dimension is wrong; no unit means the expected one.
  value exact          value equals expected_answer (case-insensitive, NFC)
  unanswerable         value must be "n/a" or similar
  Without a value cell the prose is read. This is a HEURISTIC (scored_from_prose counts it):
  count/value numeric  one number is picked: not a label of the question ("Level 2"), in the
                       expected unit if there is one, after "total" or "sum" if the question
                       asks for it, else the first. When the expected value is 0, "zero",
                       "none" and "no <noun>" ("There are no doors") also count as 0.
  value exact          expected_answer appears in the answer as a whole word
  unanswerable         the answer declines ("cannot", "not available", "no data", ...)
                       and states no number
  edit                 always the verdict column
An answer that declines is a "refusal"; an answer that does not decline and is wrong is
"wrong-but-confident", the failure that matters most. An empty answer is a "fail".
A question with no row, or with fewer rows than the question with most runs, has missing
answers: each counts as a failed run, and the exit code is 1. --allow-missing scores only
the rows present.

Output: pass rate over all runs, pass^k (share of questions correct in every run; an
unscored run makes the question not pass^k), wrong-but-confident count, refusals, mean
tool calls and tokens per answer, a table per answer_type and per question.

Exit codes: 0 thresholds met, 1 below --min-pass / --min-pass-k, more wrong-but-confident
answers than --max-wrong-confident, missing answers, answers to an unknown question id, or an
edit without a pass/fail verdict; 2 bad input. Standard library only.

Examples::

    uv run scripts/run_eval.py assets/eval-set.csv answers.csv
    uv run scripts/run_eval.py assets/eval-set.csv answers.csv --format json --min-pass 0.95
"""

from __future__ import annotations

import argparse
import csv
import io
import json
import math
import re
import sys
import unicodedata
from collections import defaultdict
from pathlib import Path

TYPES = {"count", "value", "edit", "unanswerable"}
# 3,000.5 (thousands), 3,5 (decimal comma), 3.5
NUMBER = re.compile(
    r"(?<![\w.])[-+]?(?:\d{1,3}(?:,\d{3})+(?:\.\d+)?(?!\w)|\d+,\d{1,2}(?![\d,])|\d+(?:\.\d+)?)"
)
UNITS: dict[str, tuple[str, float]] = {  # label: (dimension, factor to SI)
    label: (dimension, factor)
    for dimension, factor, labels in (
        ("length", 1.0, "m metre metres meter meters"),
        ("length", 0.001, "mm millimetre millimetres millimeter millimeters"),
        ("length", 0.01, "cm centimetre centimetres centimeter centimeters"),
        ("length", 1000.0, "km kilometre kilometres kilometer kilometers"),
        ("length", 0.3048, "ft foot feet '"),
        ("length", 0.0254, 'in inch inches "'),
        ("area", 1.0, "m2 m² m^2 sqm"),
        ("area", 1e-6, "mm2 mm² mm^2"),
        ("area", 0.3048**2, "ft2 ft² ft^2 sqft sf"),
        ("volume", 1.0, "m3 m³ m^3 cbm"),
        ("volume", 0.001, "l litre litres liter liters"),
        ("volume", 0.3048**3, "ft3 ft³ ft^3 cuft cf"),
        ("mass", 1.0, "kg"),
        ("mass", 1000.0, "t tonne tonnes"),
        ("ratio", 0.01, "% percent"),
        ("angle", 1.0, "deg degree degrees °"),
    )
    for label in labels.split()
}
POWERS = (  # "square metres" -> "m2"
    (re.compile(r"\b(?:square|sq\.?)\s*(?:metres?|meters?|m)\b", re.I), "m2"),
    (re.compile(r"\b(?:cubic|cu\.?)\s*(?:metres?|meters?|m)\b", re.I), "m3"),
    (re.compile(r"\b(?:square|sq\.?)\s*(?:feet|foot|ft)\b", re.I), "ft2"),
    (re.compile(r"\b(?:cubic|cu\.?)\s*(?:feet|foot|ft)\b", re.I), "ft3"),
)
UNIT_AFTER = re.compile(r"\s*([^\W\d_]+(?:\^?[23])?|[%'\"°])(?!\w)")
TOTAL_CUE = re.compile(r"\b(?:total|sum)\w*\D{0,40}$|=\s*$", re.I)
NOT_GIVEN = {"", "-", "n/a", "na", "n.a.", "none", "null", "unknown", "cannot answer", "not available"}
DECLINE = re.compile(
    r"\b(cannot|can ?not|can't|unable|not (?:possible|available|present|in the model|recorded|stored)|"
    r"no (?:data|information|cost|price|value|record|field|property|parameter)s?\b|"
    r"nothing (?:in|about|on)\b|not (?:given|included|specified|provided|defined)|"
    r"(?:does not|doesn't) (?:contain|include|hold|have|give|say|state)|unknown|not answerable)",
    re.IGNORECASE,
)
# "no doors" / "zero" / "none" count as a numeric zero for a question whose expected answer is 0.
NOT_A_COUNT = (
    r"(?:data|information|cost|value|record|evidence|answer|access|available|idea|way|reason|indication|"
    r"mention|sign|number|numbers|figure|figures|detail|details|tool|tools|permission|permissions)\b"
)
ZERO_ANSWER = re.compile(
    rf"\b(?:0|zero|none)\b(?!\s+(?:of\s+(?:the|my)\s+)?{NOT_A_COUNT})|\bno\s+(?!{NOT_A_COUNT})\w+",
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


def read_rows(path: Path, required: set[str]) -> list[dict[str, str]]:
    raw_rows = list(csv.DictReader(io.StringIO(read_text(path))))
    check_row_lengths(path, raw_rows)
    rows = [{(k or "").strip().lower(): (v or "").strip() for k, v in row.items() if k} for row in raw_rows]
    rows = [r for r in rows if any(r.values())]
    if not rows:
        raise InputError(f"{path}: no rows")
    missing = required - set(rows[0])
    if missing:
        raise InputError(f"{path}: missing column(s) {', '.join(sorted(missing))}")
    return rows


def to_float(text: str) -> float:
    if re.fullmatch(r"[-+]?\d+,\d{1,2}", text):
        return float(text.replace(",", "."))
    return float(text.replace(",", ""))


def short_powers(text: str) -> str:
    """ "26 square metres" -> "26 m2"."""
    for pattern, label in POWERS:
        text = pattern.sub(label, text)
    return text


def normal_unit(text: str) -> str:
    return short_powers(text).strip().casefold()


def find_numbers(text: str) -> list[tuple[float, str, str, str]]:
    """Numbers as (value, unit label or "", word before, text before)."""
    text = short_powers(text)
    found = []
    for match in NUMBER.finditer(text):
        after = UNIT_AFTER.match(text, match.end())
        unit = after[1].casefold() if after and after[1].casefold() in UNITS else ""
        if unit == "in" and re.match(r"\s*\w", text[after.end() :]):
            unit = ""  # "3 in total"
        head = text[: match.start()]
        word = re.search(r"(\w+)\W*$", head)
        found.append((to_float(match.group()), unit, word[1].casefold() if word else "", head))
    return found


def convert(value: float, unit: str, want: str) -> float | None:
    """Value in the wanted unit; None for another dimension. No unit on either side: unchanged."""
    if not unit or not want:
        return value
    (dimension, factor), (want_dimension, want_factor) = UNITS[unit], UNITS[want]
    return value * factor / want_factor if dimension == want_dimension else None


def expected_unit(question: dict[str, str]) -> str:
    label = normal_unit(question.get("unit", ""))
    if label:
        if label not in UNITS:
            raise InputError(f"{question['id']}: unit {question['unit']!r} is not known")
        return label
    own = find_numbers(question["expected_answer"])
    if own and own[0][1]:
        return own[0][1]
    asked = re.findall(r"\bin ([^\W\d_]+[23]?|%)", short_powers(question.get("question", "")), re.I)
    return next((w.casefold() for w in asked if w.casefold() in UNITS), "")


def number_from_prose(text: str, question: str, want: str) -> float | None:
    """Heuristic: the number the answer most likely gives, in the wanted unit."""
    asked = find_numbers(question)
    labels = {(word, value) for value, _, word, _ in asked if word}
    found = [n for n in find_numbers(text) if (n[2], n[0]) not in labels]
    asked_values = {n[0] for n in asked}
    found = [n for n in found if n[0] not in asked_values] or found
    if want:
        found = [n for n in found if n[1] and convert(n[0], n[1], want) is not None] or found
    if re.search(r"\b(?:total|sum)\b", question, re.I):
        found = [n for n in found if TOTAL_CUE.search(n[3])] or found
    if not found:
        return None
    got = convert(found[0][0], found[0][1], want)
    return math.nan if got is None else got  # another dimension: a number, but never the right one


def number_from_cells(value: str, unit: str, want: str) -> float | None:
    """The value cell in the wanted unit; None when it cannot be read or has the wrong unit."""
    if value.casefold() in {"zero", "none"}:
        return 0.0
    match = NUMBER.match(value)
    if not match:
        return None
    own, unit = normal_unit(value[match.end() :]), normal_unit(unit)
    if own and unit and own != unit:
        return None
    unit = own or unit
    if want and unit and unit not in UNITS:
        return None
    return convert(to_float(match.group()), unit if want else "", want)


def norm(text: str) -> str:
    text = unicodedata.normalize("NFC", text).replace("\u2019", "'")
    return re.sub(r"\s+", " ", text).strip().casefold()


def contains(text: str, expected: str) -> bool:
    """Expected appears in text as a whole: not WAL-03 in WAL-030, not 4 in 14 or 4.5."""
    pattern = rf"(?<![a-z0-9])(?<!\d[.,]){re.escape(norm(expected))}(?![a-z0-9]|[.,]\d)"
    return bool(re.search(pattern, norm(text)))


def score_number(question: dict[str, str], answer: dict[str, str], tolerance: str) -> str:
    try:
        tol = float(tolerance)
    except ValueError as exc:
        raise InputError(f"{question['id']}: tolerance {tolerance!r} is not a number or 'exact'") from exc
    if not 0 <= tol < math.inf:
        raise InputError(f"{question['id']}: tolerance {tolerance!r} must be zero or more")
    wanted = find_numbers(question["expected_answer"])
    if not wanted:
        raise InputError(f"{question['id']}: numeric tolerance but no number in expected_answer")
    target, want = wanted[0][0], expected_unit(question)
    text, value = answer.get("answer", "").replace("\u2019", "'"), answer.get("value", "")
    if value:
        if value.casefold() in NOT_GIVEN and not (target == 0 and value.casefold() == "none"):
            return "refusal"
        got = number_from_cells(value, answer.get("unit", ""), want)
        return "pass" if got is not None and abs(got - target) <= tol + 1e-9 else "wrong"
    got = number_from_prose(text, question.get("question", ""), want)
    if got is None and target == 0 and ZERO_ANSWER.search(text):
        return "pass"
    if got is not None and abs(got - target) <= tol + 1e-9:
        return "pass"
    return "refusal" if got is None and DECLINE.search(text) else "wrong"


def score(question: dict[str, str], answer: dict[str, str]) -> str:
    """Return pass, refusal, wrong (wrong-but-confident), fail or unscored."""
    kind, value = question["answer_type"], answer.get("value", "")
    text = answer.get("answer", "").replace("\u2019", "'")
    if kind == "edit":
        verdict = answer.get("verdict", "").lower()
        if verdict in {"pass", "fail"}:
            return verdict
        return "unscored" if text or verdict else "fail"
    expected = question["expected_answer"]
    if kind != "unanswerable" and not expected:
        raise InputError(f"{question['id']}: expected_answer is empty")
    if not text and not value:
        return "fail"  # crash or timeout
    declined = bool(DECLINE.search(text))
    if kind == "unanswerable":
        if value:
            return "pass" if value.casefold() in NOT_GIVEN else "wrong"
        asked = {n[0] for n in find_numbers(question.get("question", ""))}
        if declined and all(n[0] in asked for n in find_numbers(text)):
            return "pass"
        return "fail" if declined else "wrong"
    tolerance = question.get("tolerance", "").strip().lower()
    if kind == "count" and tolerance in {"", "exact"} and find_numbers(expected):
        tolerance = "0"
    if tolerance and tolerance != "exact":
        return score_number(question, answer, tolerance)
    if value:
        if norm(value) == norm(expected):
            return "pass"
        return "refusal" if value.casefold() in NOT_GIVEN else "wrong"
    if contains(text, expected):
        return "pass"
    return "refusal" if declined else "wrong"


def read_from_prose(question: dict[str, str], answer: dict[str, str]) -> bool:
    return question["answer_type"] != "edit" and bool(answer.get("answer")) and not answer.get("value")


def as_float(question_id: str, field: str, value: str) -> float | None:
    if value.casefold() in NOT_GIVEN:
        return None
    try:
        number = float(value.replace(",", ""))
    except ValueError:
        number = math.nan
    if not math.isfinite(number):
        raise InputError(f"{question_id}: {field} {value!r} is not a number")
    return number


def evaluate(
    questions: list[dict[str, str]], answers: list[dict[str, str]], allow_missing: bool = False
) -> dict:
    by_id = {}
    for q in questions:
        if q["answer_type"] not in TYPES:
            raise InputError(f"{q['id']}: answer_type {q['answer_type']!r} not one of {sorted(TYPES)}")
        if q["id"] in by_id:
            raise InputError(f"duplicate question id {q['id']}")
        by_id[q["id"]] = q
    runs: dict[str, list[dict]] = defaultdict(list)
    warnings: list[str] = []
    seen_runs: set[tuple[str, str]] = set()
    unknown = from_prose = 0
    for a in answers:
        q = by_id.get(a["id"])
        if q is None:
            unknown += 1
            warnings.append(f"answer for unknown question {a['id']!r} not scored")
            continue
        if a.get("run") and (a["id"], a["run"]) in seen_runs:
            raise InputError(f"{a['id']}: run {a['run']} appears more than once")
        seen_runs.add((a["id"], a.get("run", "")))
        from_prose += read_from_prose(q, a)
        runs[a["id"]].append(
            {
                "run": a.get("run", ""),
                "result": score(q, a),
                "tool_calls": as_float(a["id"], "tool_calls", a.get("tool_calls", "")),
                "tokens": as_float(a["id"], "tokens", a.get("tokens", "")),
                "seconds": as_float(a["id"], "seconds", a.get("seconds", "")),
            }
        )
    expected_runs = max((len(r) for r in runs.values()), default=0)
    missing = {qid: expected_runs - len(runs.get(qid, [])) for qid in by_id}
    for qid, count in missing.items():
        if qid not in runs:
            warnings.append(f"{qid}: no answers")
        elif count:
            warnings.append(f"{qid}: {len(runs[qid])} of {expected_runs} runs answered")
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
                "missing": missing[qid],
                "passes": scored.count("pass"),
                "wrong_confident": scored.count("wrong"),
                "refusals": scored.count("refusal"),
                "pass_all": bool(results)
                and all(r == "pass" for r in results)
                and (allow_missing or not missing[qid]),
            }
        )
    flat = [r for rs in runs.values() for r in rs if r["result"] != "unscored"]
    counts = {k: sum(1 for r in flat if r["result"] == k) for k in ("pass", "wrong", "refusal", "fail")}
    missing_total = sum(missing.values())
    counted_q = [p for p in per_question if p["runs"] or not allow_missing]
    expected_answers = len(flat) + (0 if allow_missing else missing_total)
    if 0 < expected_runs < 3:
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
        "missing_answers": missing_total,
        "unknown_answers": unknown,
        "unscored_edits": sum(r["result"] == "unscored" for rs in runs.values() for r in rs),
        "scored_from_prose": from_prose,
        "pass_rate": round(counts["pass"] / expected_answers, 3) if expected_answers else 0.0,
        "pass_k": round(sum(p["pass_all"] for p in counted_q) / len(counted_q), 3) if counted_q else 0.0,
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
        f"questions {report['questions']}, scored answers {report['answers']}, "
        f"missing answers {report['missing_answers']}, "
        f"read from prose (heuristic) {report['scored_from_prose']}",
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
    lines += [
        "",
        f"{'id':<8}{'type':<14}{'runs':>5}{'missing':>9}{'pass':>6}{'wrong':>7}{'refuse':>8}  all runs",
    ]
    for p in report["per_question"]:
        lines.append(
            f"{p['id']:<8}{p['answer_type']:<14}{p['runs']:>5}{p['missing']:>9}{p['passes']:>6}{p['wrong_confident']:>7}"
            f"{p['refusals']:>8}  {'yes' if p['pass_all'] else 'no'}"
        )
    return "\n".join(lines) + "\n"


def main(argv: list[str] | None = None) -> int:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("eval_set", type=Path, help="eval-set.csv with expected answers")
    parser.add_argument(
        "answers", type=Path, help="answers.csv: id, run, answer[, value, unit, tokens, verdict, ...]"
    )
    parser.add_argument(
        "--allow-missing",
        action="store_true",
        help="score only the rows present; missing runs and unknown ids do not fail the check",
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
        report = evaluate(questions, answers, args.allow_missing)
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
        or report["unscored_edits"] > 0
        or (not args.allow_missing and report["missing_answers"] + report["unknown_answers"] > 0)
    )
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
