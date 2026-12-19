# /// script
# requires-python = ">=3.10"
# ///
"""Summarise interview scorecards per candidate and check them for process faults.

Input: one or more CSV files in the shape of ``assets/interview-scorecard.csv``, one row
per interviewer x competency x question. Required columns: ``candidate``, ``interviewer``,
``competency``, ``evidence``, ``score_1_to_4``. Optional: ``role``, ``stage``,
``must_have`` (true/false), ``weight`` (number, default 1), ``question``,
``submitted_at`` and ``panel_at`` (ISO 8601 date-times), ``recommendation``.

Summary per candidate: per competency the number of scores, mean, min and max; a
weighted mean over competencies; a no-hire flag when any must-have competency got a 1
from any interviewer (no averaging across must-haves); an ``incomplete`` flag when a
competency (in particular a must-have) has no score; each interviewer's recommendation.
A competency counts as must-have for every candidate in the same role and stage when any row
of that round marks it so. The delimiter may be a comma, semicolon or tab.

Checks (each one finding):
  score-range        score is not a whole number from 1 to 4
  no-evidence        a score with no evidence written down
  no-score           evidence written down but no score: the row was not scored
  vague-evidence     evidence made of impressions ("seems", "culture fit", "gut feel"...)
  missing-competency no row at all for a competency that other candidates in the same role
                     and stage were scored on
  duplicate-row      same candidate, stage, interviewer, competency and question again: only
                     the first row counts
  blank-field        candidate, interviewer or competency is empty; a row without candidate or
                     competency is not counted
  unscored           a row with neither score nor evidence (interview not written up)
  rater-spread       interviewers' mean scores differ by 2 or more on one competency: calibrate
  question-mismatch  candidates in the same role and stage were asked different questions
  late-score         submitted_at is after panel_at: scored after the group discussion
  bad-timestamp      submitted_at or panel_at is not an ISO 8601 date or date-time
  bad-weight         weight is not a positive number
  bad-must-have      must_have is not true/false/yes/no/1/0

The word list for vague evidence is a heuristic in English; it does not detect subtle bias
and a clean run does not prove the process was fair. Standard library only.

Examples::

    uv run scripts/scorecard_summary.py scores.csv
    uv run scripts/scorecard_summary.py round1/*.csv --format json
    uv run scripts/scorecard_summary.py scores.csv --format issues > issues.json

Exit codes: 0 no findings, 1 findings, 2 usage or read error.
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import io
import json
import math
import re
import sys
import unicodedata
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path

REQUIRED = ("candidate", "interviewer", "competency", "evidence", "score_1_to_4")
TRUE = {"true", "yes", "y", "1", "x"}
FALSE = {"false", "no", "n", "0", ""}
VAGUE = re.compile(
    r"\b(seems?|seemed|felt like|gut( feel(ing)?)?|culture fit|good fit|not a fit|nice(?!-to)|likeable|"
    r"likable|good vibes?|vibe|confident|energetic|personality|impressive|great guy|great girl|"
    r"lovely|polished|charisma(tic)?)\b",
    re.IGNORECASE,
)
SEVERITY = {
    "score-range": "major",
    "no-evidence": "major",
    "no-score": "major",
    "late-score": "major",
    "missing-competency": "major",  # minor when it is not a must-have
    "duplicate-row": "major",
    "blank-field": "major",
    "vague-evidence": "minor",
    "rater-spread": "minor",
    "question-mismatch": "minor",
    "unscored": "minor",
    "bad-timestamp": "minor",
    "bad-weight": "minor",
    "bad-must-have": "minor",
}


class InputError(Exception):
    pass


def nfc(value: str | None) -> str:
    return unicodedata.normalize("NFC", (value or "").strip())


def read_text(path: Path) -> str:
    raw = path.read_bytes()
    try:
        if raw.startswith((b"\xff\xfe", b"\xfe\xff")):
            return raw.decode("utf-16")
        if raw.startswith(b"\xef\xbb\xbf"):
            return raw[3:].decode("utf-8")
        try:
            return raw.decode("utf-8")
        except UnicodeDecodeError:
            return raw.decode("cp1252")
    except UnicodeDecodeError as exc:
        raise InputError(f"{path}: not UTF-8, UTF-16 or cp1252 text") from exc


def read_csv(text: str) -> csv.DictReader:
    """Open comma, semicolon or tab separated text, whichever the header row uses most."""
    header = text.lstrip().split("\n", 1)[0]
    return csv.DictReader(io.StringIO(text), delimiter=max(",;\t", key=header.count))


def check_cells(path: Path, line: int, row: dict) -> None:
    """DictReader keeps surplus cells under the key None: text was split at a delimiter."""
    if any(cell.strip() for cell in row.get(None) or []):
        raise InputError(f"{path}:{line}: more cells than the header; quote text that contains the delimiter")


def load_rows(paths: list[Path]) -> list[dict]:
    rows: list[dict] = []
    for path in paths:
        if not path.is_file():
            raise InputError(f"{path}: file not found")
        reader = read_csv(read_text(path))
        header = [nfc(h).lower() for h in (reader.fieldnames or [])]
        missing = [c for c in REQUIRED if c not in header]
        if missing:
            raise InputError(f"{path}: missing column(s) {', '.join(missing)}")
        reader.fieldnames = header
        for line, row in enumerate(reader, start=2):
            check_cells(path, line, row)
            clean = {k: nfc(v if isinstance(v, str) else "") for k, v in row.items() if k}
            if not any(clean.values()):
                continue
            clean["_where"] = f"{path.name}:{line}"
            rows.append(clean)
    return rows


def parse_time(value: str) -> datetime | None:
    value = value.strip()
    if value.endswith(("Z", "z")):
        value = value[:-1] + "+00:00"
    parsed = datetime.fromisoformat(value)
    return parsed if parsed.tzinfo else parsed.replace(tzinfo=timezone.utc)


def key(*parts: str) -> str:
    return hashlib.sha1("|".join(parts).encode("utf-8")).hexdigest()[:12]


def analyse(rows: list[dict]) -> tuple[list[dict], list[dict]]:
    findings: list[dict] = []

    def add(rule: str, row: dict | None, detail: str, *ids: str, severity: str = "") -> None:
        findings.append(
            {
                "rule": rule,
                "severity": severity or SEVERITY[rule],
                "where": row["_where"] if row else "",
                "candidate": row.get("candidate", "") if row else "",
                "detail": detail,
                "key": key(rule, *ids),
            }
        )

    scores: dict[tuple, list[tuple[str, int]]] = defaultdict(list)
    rater_scores: dict[tuple, dict[str, list[int]]] = defaultdict(lambda: defaultdict(list))
    meta: dict[tuple, dict] = {}
    questions: dict[tuple, dict[str, set[str]]] = defaultdict(lambda: defaultdict(set))
    recommendations: dict[str, dict[str, str]] = defaultdict(dict)
    roles: dict[tuple, set[str]] = defaultdict(set)  # stage -> roles seen in it
    for row in rows:
        if row.get("role"):
            roles[row.get("stage", "")].add(row["role"])
    asked: dict[tuple, dict[str, dict]] = defaultdict(dict)  # (role, stage) -> competency -> meta
    rounds: dict[tuple, set[str]] = defaultdict(set)  # (role, stage) -> candidates
    seen: set[tuple] = set()
    for row in rows:
        cand, who, comp = row["candidate"], row["interviewer"], row["competency"]
        stage, role = row.get("stage", ""), row.get("role", "")
        ident = (cand, stage, comp, who, row.get("question", ""))
        raw_score, evidence = row["score_1_to_4"], row["evidence"]
        blank = [col for col in ("candidate", "interviewer", "competency") if not row[col]]
        if blank:
            add("blank-field", row, f"empty: {', '.join(blank)}", row["_where"])
            if not cand or not comp:
                continue
        if row.get("question"):
            if (role, *ident) in seen:
                add("duplicate-row", row, f"{who} / {comp}: repeated row, not counted", role, *ident)
                continue
            seen.add((role, *ident))
        if row.get("recommendation"):
            recommendations[cand][who] = row["recommendation"]
        weight = 1.0
        if row.get("weight"):
            try:
                weight = float(row["weight"])
                if not math.isfinite(weight) or weight <= 0:
                    raise ValueError
            except ValueError:
                add("bad-weight", row, f"{comp}: weight {row['weight']!r} is not a positive number", *ident)
                weight = 1.0
        must = row.get("must_have", "").lower()
        if must not in TRUE | FALSE:
            add("bad-must-have", row, f"{comp}: must_have {row['must_have']!r} is not true/false", *ident)
        group = (cand, stage, comp)
        if not role and len(roles[stage]) == 1:
            role = next(iter(roles[stage]))
        rounds[(role, stage)].add(cand)
        for info in (
            meta.setdefault(group, {"role": role, "weight": weight, "must_have": False}),
            asked[(role, stage)].setdefault(comp, {"role": role, "weight": weight, "must_have": False}),
        ):
            info["must_have"] = info["must_have"] or must in TRUE
            if row.get("weight"):
                info["weight"] = weight
        if not raw_score and not evidence:
            add("unscored", row, f"{who} / {comp}: no score and no evidence", *ident)
            continue
        if not raw_score:
            add("no-score", row, f"{who} / {comp}: evidence recorded but score is empty", *ident)
        score = None
        if raw_score:
            try:
                number = float(raw_score)
            except ValueError:
                number = None
            if number not in (1, 2, 3, 4):
                add("score-range", row, f"{who} / {comp}: score {raw_score!r} is not 1, 2, 3 or 4", *ident)
            else:
                score = int(number)
        if score is not None and not evidence:
            add("no-evidence", row, f"{who} / {comp}: score {score} with no evidence", *ident)
        if evidence:
            hits = sorted({m.group(0).lower() for m in VAGUE.finditer(evidence)})
            if hits:
                add("vague-evidence", row, f"{who} / {comp}: impression words {', '.join(hits)}", *ident)
        times = {}
        for col in ("submitted_at", "panel_at"):
            if row.get(col):
                try:
                    times[col] = parse_time(row[col])
                except ValueError:
                    add("bad-timestamp", row, f"{col} {row[col]!r} is not ISO 8601", *ident, col)
        if len(times) == 2 and times["submitted_at"] > times["panel_at"]:
            add(
                "late-score",
                row,
                f"{who} / {comp}: scored {row['submitted_at']}, panel met {row['panel_at']}",
                *ident,
            )
        if score is not None:
            scores[group].append((who, score))
            rater_scores[group][who].append(score)
        if row.get("question"):
            questions[(role, stage, comp)][cand].add(row["question"].casefold())

    for (cand, stage, comp), by_rater in rater_scores.items():
        # Compare each interviewer's mean for the competency, so one interviewer scoring
        # several questions differently is not reported as disagreement between raters.
        means = {who: round(sum(vals) / len(vals), 2) for who, vals in by_rater.items() if vals}
        if len(means) > 1 and max(means.values()) - min(means.values()) >= 2:
            detail = ", ".join(f"{who}={value:g}" for who, value in sorted(means.items()))
            add(
                "rater-spread",
                {"_where": "", "candidate": cand},
                f"{comp} ({stage or 'all stages'}): {detail}",
                cand,
                stage,
                comp,
            )
    for (role, stage, comp), per_cand in questions.items():
        sets = {frozenset(q) for q in per_cand.values()}
        if len(per_cand) > 1 and len(sets) > 1:
            names = ", ".join(sorted(per_cand))
            add(
                "question-mismatch",
                None,
                f"{role or 'role?'} / {stage or 'stage?'} / {comp}: questions differ between {names}",
                role,
                stage,
                comp,
            )

    for (role, stage), comps_asked in asked.items():
        for comp, info in comps_asked.items():
            for cand in sorted(rounds[(role, stage)]):
                if (cand, stage, comp) in meta:
                    meta[(cand, stage, comp)]["must_have"] |= info["must_have"]
                    continue
                meta[(cand, stage, comp)] = dict(info)
                label = "must-have " if info["must_have"] else ""
                add(
                    "missing-competency",
                    {"_where": "", "candidate": cand},
                    f"{cand}: no row for {label}{comp} ({stage or 'all stages'}); other candidates have one",
                    cand,
                    role,
                    stage,
                    comp,
                    severity="major" if info["must_have"] else "minor",
                )

    summary: list[dict] = []
    for cand in sorted({c for c, _, _ in meta}):
        comps = []
        for (c, stage, comp), info in sorted(meta.items()):
            if c != cand:
                continue
            values = [s for _, s in scores.get((c, stage, comp), [])]
            comps.append(
                {
                    "stage": stage,
                    "competency": comp,
                    "must_have": info["must_have"],
                    "weight": info["weight"],
                    "n": len(values),
                    "mean": round(sum(values) / len(values), 2) if values else None,
                    "min": min(values) if values else None,
                    "max": max(values) if values else None,
                }
            )
        scored = [c for c in comps if c["mean"] is not None]
        total_w = sum(c["weight"] for c in scored)
        weighted = round(sum(c["weight"] * c["mean"] for c in scored) / total_w, 2) if total_w else None
        failed = [c["competency"] for c in comps if c["must_have"] and c["min"] == 1]
        unscored = [c["competency"] for c in comps if c["n"] == 0]
        must_unscored = [c["competency"] for c in comps if c["must_have"] and c["n"] == 0]
        incomplete_reason = ""
        if must_unscored:
            incomplete_reason = f"must-have not scored: {', '.join(must_unscored)}"
        elif unscored:
            incomplete_reason = f"competencies not scored: {', '.join(unscored)}"
        summary.append(
            {
                "candidate": cand,
                "role": next((i["role"] for (c, _, _), i in meta.items() if c == cand and i["role"]), ""),
                "weighted_mean": weighted,
                "no_hire": bool(failed),
                "no_hire_reason": f"must-have scored 1: {', '.join(failed)}" if failed else "",
                "incomplete": bool(unscored),
                "incomplete_reason": incomplete_reason,
                "unscored_competencies": unscored,
                "recommendations": dict(sorted(recommendations.get(cand, {}).items())),
                "competencies": comps,
            }
        )
    return summary, findings


def issues_doc(findings: list[dict], paths: list[Path]) -> dict:
    return {
        "schema": "bim-skills/issues@1",
        "source": "hr/recruitment/scorecard_summary",
        "generated": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "models": [p.name for p in paths],
        "issues": [
            {
                "id": f"SC-{i:04d}",
                "title": f"{f['rule']}: {f['candidate'] or 'scorecards'}",
                "description": f["detail"],
                "category": "data",
                "severity": f["severity"],
                "status": "open",
                "elements": [],
                "labels": ["HR", "recruitment"],
                "assigned_to": None,
                "data": {
                    "key": f["key"],
                    "rule": f["rule"],
                    "where": f["where"],
                    "candidate": f["candidate"],
                },
            }
            for i, f in enumerate(findings, start=1)
        ],
    }


def print_table(summary: list[dict], findings: list[dict]) -> None:
    for cand in summary:
        flag = f"  NO HIRE ({cand['no_hire_reason']})" if cand["no_hire"] else ""
        if cand["incomplete"]:
            flag += f"  INCOMPLETE ({cand['incomplete_reason']})"
        print(f"{cand['candidate']}  {cand['role']}  weighted mean {cand['weighted_mean']}{flag}")
        for c in cand["competencies"]:
            must = " [must]" if c["must_have"] else ""
            stats = f"mean {c['mean']} min {c['min']} max {c['max']} n {c['n']}" if c["n"] else "not scored"
            stage = f"{c['stage']}: " if c["stage"] else ""
            print(f"  {stage}{c['competency']}{must}  w{c['weight']:g}  {stats}")
        for who, rec in cand["recommendations"].items():
            print(f"  recommendation {who}: {rec}")
    print()
    if findings:
        print(f"{len(findings)} finding(s):")
        for f in findings:
            where = f" ({f['where']})" if f["where"] else ""
            print(f"  [{f['severity']}] {f['rule']}{where}: {f['detail']}")
    else:
        print("No findings.")


def main(argv: list[str] | None = None) -> int:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("paths", nargs="+", type=Path, help="scorecard CSV file(s)")
    parser.add_argument("--format", choices=("table", "json", "csv", "issues"), default="table")
    args = parser.parse_args(argv)
    try:
        rows = load_rows(args.paths)
    except (InputError, csv.Error) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    if not rows:
        print("error: no scorecard rows found", file=sys.stderr)
        return 2
    summary, findings = analyse(rows)
    if args.format == "json":
        print(json.dumps({"candidates": summary, "findings": findings}, indent=2, ensure_ascii=False))
    elif args.format == "issues":
        print(json.dumps(issues_doc(findings, args.paths), indent=2, ensure_ascii=False))
    elif args.format == "csv":
        writer = csv.writer(sys.stdout, lineterminator="\n")
        writer.writerow(
            [
                "candidate",
                "stage",
                "competency",
                "must_have",
                "weight",
                "n",
                "mean",
                "min",
                "max",
                "no_hire",
                "incomplete",
            ]
        )
        for cand in summary:
            for c in cand["competencies"]:
                writer.writerow(
                    [
                        cand["candidate"],
                        c["stage"],
                        c["competency"],
                        c["must_have"],
                        c["weight"],
                        c["n"],
                        c["mean"],
                        c["min"],
                        c["max"],
                        cand["no_hire"],
                        cand["incomplete"],
                    ]
                )
    else:
        print_table(summary, findings)
    return 1 if findings else 0


if __name__ == "__main__":
    sys.exit(main())
