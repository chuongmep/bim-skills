"""Edge cases of the digital plugin's scripts: messy input must never read as a clean result."""

from __future__ import annotations

import csv
import io
import json
from pathlib import Path

import pytest
from conftest import ROOT, load_script

SKILLS = ROOT / "plugins" / "digital" / "skills"
run_eval = load_script("plugins/digital/skills/llm-bim-agents/scripts/run_eval.py")
flows = load_script("plugins/digital/skills/low-code-automation/scripts/flow_register_check.py")
radar = load_script("plugins/digital/skills/tech-radar-aec/scripts/radar_export.py")
usecase = load_script("plugins/digital/skills/ai-in-aec/scripts/usecase_score.py")
business = load_script("plugins/digital/skills/innovation-proposal/scripts/business_case.py")


def table(path: Path, rows: list[dict[str, str]]) -> Path:
    buf = io.StringIO()
    writer = csv.DictWriter(buf, fieldnames=list(dict.fromkeys(k for r in rows for k in r)), restval="")
    writer.writeheader()
    writer.writerows(rows)
    path.write_text(buf.getvalue(), encoding="utf-8", newline="")
    return path


# --- llm-bim-agents: run_eval -----------------------------------------------------------

EVAL_SET = SKILLS / "llm-bim-agents" / "assets" / "eval-set.csv"
GOOD = {
    "Q001": "4",
    "Q002": "WAL-EXT-200-03",
    "Q003": "3.0 m",
    "Q004": "COL-300x300-01",
    "Q005": "0",
    "Q006": "done",
    "Q007": "Cannot be answered: no cost data.",
    "Q008": "26.0 m",
}


def full_answers(skip: tuple[tuple[str, int], ...] = (), **extra: str) -> list[dict[str, str]]:
    return [
        {"id": q, "run": str(n), "answer": a, "verdict": "pass" if q == "Q006" else ""}
        for q, a in GOOD.items()
        for n in (1, 2, 3)
        if (q, n) not in skip
    ]


def run(capsys, questions: Path, answers: Path, *args: str) -> tuple[int, dict, str]:
    code = run_eval.main([str(questions), str(answers), "--format", "json", *args])
    captured = capsys.readouterr()
    return code, json.loads(captured.out) if captured.out else {}, captured.err


def test_eval_complete_answers_pass(tmp_path: Path, capsys) -> None:
    code, report, _ = run(capsys, EVAL_SET, table(tmp_path / "a.csv", full_answers()))
    assert code == 0
    assert report["pass_rate"] == report["pass_k"] == 1.0 and report["missing_answers"] == 0


def test_eval_missing_questions_count_as_failures(tmp_path: Path, capsys) -> None:
    answers = table(tmp_path / "a.csv", [{"id": "Q001", "run": "1", "answer": "4"}])
    code, report, err = run(capsys, EVAL_SET, answers)
    assert code == 1 and "Q008: no answers" in err
    assert report["pass_rate"] == report["pass_k"] == 0.125 and report["missing_answers"] == 7
    code, report, _ = run(capsys, EVAL_SET, answers, "--allow-missing")
    assert code == 0 and report["pass_rate"] == 1.0


def test_eval_one_missing_run_fails_even_above_the_threshold(tmp_path: Path, capsys) -> None:
    answers = table(tmp_path / "a.csv", full_answers(skip=(("Q008", 3),)))
    code, report, err = run(capsys, EVAL_SET, answers)
    assert code == 1 and report["missing_answers"] == 1 and "Q008: 2 of 3 runs" in err
    per = {p["id"]: p for p in report["per_question"]}
    assert not per["Q008"]["pass_all"] and per["Q001"]["pass_all"]


def test_eval_unknown_id_duplicate_run_and_unscored_edit(tmp_path: Path, capsys) -> None:
    rows = full_answers()
    code, _, err = run(
        capsys, EVAL_SET, table(tmp_path / "a.csv", [*rows, {"id": "Q099", "run": "1", "answer": "4"}])
    )
    assert code == 1 and "Q099" in err
    code, _, err = run(capsys, EVAL_SET, table(tmp_path / "b.csv", [*rows, rows[0]]))
    assert code == 2 and "Q001" in err and "run 1" in err
    for row in rows:
        row["verdict"] = row["verdict"] and "looks ok"
    code, _, err = run(capsys, EVAL_SET, table(tmp_path / "c.csv", rows), "--min-pass-k", "0.5")
    assert code == 1 and "without a pass/fail verdict" in err


def grade(question: dict[str, str], **answer: str) -> str:
    base = {"id": "Q", "question": "", "answer_type": "value", "tolerance": "0.001", "expected_answer": ""}
    return run_eval.score({**base, **question}, {"answer": "", **answer})


LENGTH = {"question": "What is the total length of the walls in metres?", "expected_answer": "26.0"}
DOORS = {"question": "How many doors are on Level 2?", "expected_answer": "2", "answer_type": "count"}
COST = {"question": "What did the slab on Level 2 cost?", "answer_type": "unanswerable"}
LEVEL = {"question": "What is the elevation of Level 2 in metres?", "expected_answer": "3.0"}
ZERO = {"question": "How many doors are in the model?", "expected_answer": "0", "answer_type": "count"}


@pytest.mark.parametrize(
    ("question", "text", "result"),
    [
        (LENGTH, "The 3 walls total 26 m", "pass"),
        (LENGTH, "The walls are 10 m, 6 m and 10 m, a total of 26 m", "pass"),
        (DOORS, "There are 2 doors.", "pass"),
        (DOORS, "There are 2 doors on Level 2.", "pass"),
        (DOORS, "Level 2 has 14 doors.", "wrong"),
        (DOORS, "Level 2 has doors.", "wrong"),
        (COST, "Nothing in the file gives a price", "pass"),
        (COST, "The model can\u2019t answer that", "pass"),
        (COST, "Not recorded; typically 12,000", "fail"),
        (COST, "It is expensive", "wrong"),
        (LEVEL, "3.0 ft", "wrong"),
        (LEVEL, "3000 mm", "pass"),
        (LEVEL, "Level 2 is at 3 metres", "pass"),
        (LEVEL, "3.0", "pass"),
        (LEVEL, "3.0 m2", "wrong"),
        (ZERO, "I cannot tell; there is zero access to the file", "refusal"),
        (ZERO, "There are no doors; the model does not contain any IfcDoor.", "pass"),
        (ZERO, "", "fail"),
        ({"expected_answer": "4", "answer_type": "count", "tolerance": ""}, "14 walls", "wrong"),
        ({"expected_answer": "WAL-03", "tolerance": "exact"}, "It is WAL-030", "wrong"),
        ({"expected_answer": "WAL-03", "tolerance": "exact"}, "It is WAL-03.", "pass"),
    ],
)
def test_eval_prose_scoring(question: dict[str, str], text: str, result: str) -> None:
    assert grade(question, answer=text) == result


@pytest.mark.parametrize(
    ("question", "value", "unit", "result"),
    [
        (LEVEL, "3000", "mm", "pass"),
        (LEVEL, "3.0", "ft", "wrong"),
        (LEVEL, "3000 mm", "", "pass"),
        (LEVEL, "3.0", "", "pass"),
        (LEVEL, "3.0", "furlong", "wrong"),
        (LEVEL, "about three", "m", "wrong"),
        (LEVEL, "n/a", "", "refusal"),
        (DOORS, "2", "", "pass"),
        (COST, "12000", "EUR", "wrong"),
        ({"expected_answer": "WAL-03", "tolerance": "exact"}, "wal-03", "", "pass"),
        ({"expected_answer": "WAL-03", "tolerance": "exact"}, "WAL-03, WAL-04", "", "wrong"),
    ],
)
def test_eval_value_and_unit_columns_win_over_prose(question, value, unit, result) -> None:
    assert grade(question, answer="Level 2 has 99 things", value=value, unit=unit) == result


def test_eval_reports_how_many_answers_were_read_from_prose(tmp_path: Path, capsys) -> None:
    rows = full_answers()
    _, report, _ = run(capsys, EVAL_SET, table(tmp_path / "a.csv", rows))
    assert report["scored_from_prose"] == 21
    for row in rows:
        if row["id"] == "Q001":
            row["value"] = "4"
    _, report, _ = run(capsys, EVAL_SET, table(tmp_path / "b.csv", rows))
    assert report["scored_from_prose"] == 18


@pytest.mark.parametrize(
    ("question", "answer"),
    [
        ("Q1,x,,value,exact", "Q1,1,4,"),
        ("Q1,x,4,count,nan", "Q1,1,4,"),
        ("Q1,x,4,count,-1", "Q1,1,4,"),
        ("Q1,x,4,count,0", "Q1,1,4,many"),
        ("Q1,x,4,count,0", "Q1,1,4,1,000"),
    ],
)
def test_eval_unreadable_cells_are_bad_input(tmp_path: Path, capsys, question: str, answer: str) -> None:
    q, a = tmp_path / "q.csv", tmp_path / "a.csv"
    q.write_text(f"id,question,expected_answer,answer_type,tolerance\n{question}\n", encoding="utf-8")
    a.write_text(f"id,run,answer,tokens\n{answer}\n", encoding="utf-8")
    assert run_eval.main([str(q), str(a)]) == 2
    assert "error:" in capsys.readouterr().err


# --- low-code-automation: flow_register_check --------------------------------------------

FLOW = {
    "flow": "Fee alerts",
    "owner": "Anna Berg",
    "deputy": "Ben Cole",
    "platform": "Power Automate",
    "run_as_account": "svc-fee@firm.example",
    "data_class": "Internal",
    "off_switch": "Turn off in the portal",
    "last_tested": "2026-11-01",
    "review_date": "2027-01-01",
    "status": "live",
}


def flow_checks(tmp_path: Path, capsys, *rows: dict[str, str], args: tuple[str, ...] = ()) -> set[str]:
    path = table(tmp_path / "f.csv", [{**FLOW, **r} for r in rows])
    code = flows.main([str(path), "--today", "2026-12-17", "--format", "json", *args])
    found = {f["check"] for f in json.loads(capsys.readouterr().out)}
    assert code == (1 if found else 0)
    return found


@pytest.mark.parametrize(
    ("data_class", "platform"),
    [
        ("Restricted;Internal", "Zapier"),
        ("Internal / Restricted", "Make"),
        ("restricted (personal data, images)", "Power Automate + Zapier"),
        ("Restricted - staff records", "n8n (cloud)"),
    ],
)
def test_flow_restricted_labels(tmp_path: Path, capsys, data_class: str, platform: str) -> None:
    assert flow_checks(tmp_path, capsys, {"data_class": data_class, "platform": platform}) == {
        "restricted-external"
    }


@pytest.mark.parametrize("data_class", ["", "TBD", "Secret", "unrestricted", "Internal (some restricted)"])
def test_flow_unknown_data_class_is_a_finding(tmp_path: Path, capsys, data_class: str) -> None:
    found = flow_checks(tmp_path, capsys, {"data_class": data_class, "platform": "Zapier"})
    assert found == {"unknown-data-class"}


def test_flow_known_labels_stay_clean(tmp_path: Path, capsys) -> None:
    rows = [
        {"flow": "a", "data_class": "Restricted", "platform": "Power Automate"},
        {"flow": "b", "data_class": "Public, Internal", "platform": "Zapier"},
        {"flow": "c", "data_class": "Confidential;Internal", "platform": "Zapier"},
    ]
    assert flow_checks(tmp_path, capsys, *rows) == set()
    assert flow_checks(tmp_path, capsys, *rows, args=("--strict",)) == {"restricted-external"}


@pytest.mark.parametrize("value", ["none", "TBD", "n/a", "-", "unknown", "No off switch", "TBD - ask IT"])
def test_flow_placeholder_off_switch(tmp_path: Path, capsys, value: str) -> None:
    assert flow_checks(tmp_path, capsys, {"off_switch": value}) == {"no-off-switch"}


def test_flow_other_placeholders_and_duplicates(tmp_path: Path, capsys) -> None:
    assert flow_checks(tmp_path, capsys, {"owner": "TBD"}) == {"no-owner"}
    assert flow_checks(tmp_path, capsys, {"deputy": "n/a"}) == {"no-deputy"}
    assert flow_checks(tmp_path, capsys, {"platform": ""}) == {"no-platform"}
    assert flow_checks(tmp_path, capsys, {"last_tested": "2027-11-01"}) == {"test-stale"}
    assert flow_checks(tmp_path, capsys, {}, {}) == {"duplicate-flow"}


@pytest.mark.parametrize(
    ("account", "personal"),
    [
        ("j.doe@automation-partner.com", True),
        ("AUTOMATION\\j.doe", True),
        ("TBD", True),
        ("svc-fee@firm.example", False),
        ("FIRM\\svc-fee", False),
        ("fee-flow@firm.example (service account)", False),
    ],
)
def test_flow_account_ignores_the_domain(tmp_path: Path, capsys, account: str, personal: bool) -> None:
    found = flow_checks(tmp_path, capsys, {"run_as_account": account})
    assert found == ({"personal-account"} if personal else set())


# --- tech-radar-aec: radar_export --------------------------------------------------------

BASE = [
    {"name": "A", "quadrant": "Tools", "ring": "Assess"},
    {"name": "B", "quadrant": "Platforms", "ring": "Assess"},
    {"name": "C", "quadrant": "Standards", "ring": "Assess"},
]


def radar_doc(tmp_path: Path, capsys, entry: dict[str, str], *args: str) -> tuple[int, dict, set[str]]:
    row = {"name": "D", "quadrant": "Techniques", "ring": "Trial", "owner": "x", **entry}
    path = table(tmp_path / "r.csv", [*BASE, row])
    code = radar.main([str(path), "--format", "json", "--today", "2026-12-17", *args])
    doc = json.loads(capsys.readouterr().out)
    return code, doc, {i["check"] for i in doc["issues"]}


@pytest.mark.parametrize(
    ("entry", "checks"),
    [
        ({"security": "1.0"}, {"gate-security"}),
        ({"lock_in": "1 - none"}, {"gate-lock-in"}),
        ({"lock_in": "1", "exit_plan": "TBD"}, {"gate-lock-in"}),
        ({"lock_in": "1/5", "exit_plan": "Export to IFC"}, set()),
        ({"security": "0"}, {"bad-score"}),
        ({"cost": "9"}, {"bad-score"}),
        ({"security": "low"}, {"bad-score"}),
        ({"security": "nan"}, {"bad-score"}),
        ({"security": "4.0", "lock_in": "3"}, set()),
        ({"owner": "n/a"}, {"trial-no-owner"}),
        ({"ring": "Adopt", "evidence": "none", "pilot_report": "tbd"}, {"adopt-no-report"}),
        ({"quadrant": ""}, {"quadrant-count"}),
    ],
)
def test_radar_gates_read_messy_cells(tmp_path: Path, capsys, entry: dict, checks: set[str]) -> None:
    code, _, found = radar_doc(tmp_path, capsys, entry)
    assert found == checks and code == (1 if checks else 0)


@pytest.mark.parametrize(
    ("ring_date", "args", "status"),
    [
        ("2025-Q4", (), "No Change"),
        ("2026-Q3", (), "No Change"),
        ("2026-Q4", (), "New"),
        ("2026-12-01", (), "New"),
        ("", (), "New"),
        ("2026-Q3", ("--period-start", "2026-07-01"), "New"),
    ],
)
def test_radar_new_only_in_the_current_period(tmp_path: Path, capsys, ring_date, args, status) -> None:
    entry = {"ring_date": ring_date, "next_review": "2027-03-31"}
    _, doc, _ = radar_doc(tmp_path, capsys, entry, *args)
    got = {e["name"]: e for e in doc["entries"]}["D"]
    assert (got["status"], got["isNew"], got["moved"]) == (
        (status, "TRUE", 2) if status == "New" else (status, "FALSE", 0)
    )


def test_radar_says_which_gates_were_not_checked(tmp_path: Path, capsys) -> None:
    path = table(tmp_path / "r.csv", [*BASE, {"name": "D", "quadrant": "X", "ring": "Trial", "owner": "x"}])
    assert radar.main([str(path), "--today", "2026-12-17"]) == 0
    assert "D: security, lock_in not scored" in capsys.readouterr().err


# --- output paths, shared by radar_export and usecase_score -------------------------------


def test_unwritable_output_is_exit_2(tmp_path: Path, capsys) -> None:
    register = SKILLS / "tech-radar-aec" / "assets" / "radar-register.csv"
    cases = SKILLS / "ai-in-aec" / "assets" / "usecase-scores.csv"
    out = str(tmp_path / "nodir" / "x.csv")
    for main, source in ((radar.main, register), (usecase.main, cases)):
        assert main([str(source), "--output", out]) == 2
        assert "error: cannot write" in capsys.readouterr().err


def test_row_longer_than_the_header_is_bad_input(tmp_path: Path, capsys) -> None:
    for module, head in (
        (radar, "name,quadrant,ring\nA,Tools,Adopt,"),
        (usecase, "use_case,value,data_readiness,accuracy_needed,risk,human_review,fit\nA,4,4,2,2,4,4,"),
        (flows, ",".join(FLOW) + "\n" + ",".join(FLOW.values()) + ","),
    ):
        path = tmp_path / "long.csv"
        path.write_text(head + "extra\n", encoding="utf-8")
        assert module.main([str(path)]) == 2
        assert "more cells than the header" in capsys.readouterr().err


def test_broken_utf16_is_bad_input(tmp_path: Path, capsys) -> None:
    path = tmp_path / "odd.csv"
    path.write_bytes(b"\xff\xfea\x00b")
    for module in (radar, usecase, flows):
        assert module.main([str(path)]) == 2
        assert "odd.csv" in capsys.readouterr().err


def test_usecase_placeholder_evidence_is_missing(tmp_path: Path, capsys) -> None:
    row = {c: "4" for c in usecase.CRITERIA} | {f"evidence_{c}": "measured" for c in usecase.CRITERIA}
    path = table(tmp_path / "u.csv", [{"use_case": "Search", **row, "evidence_risk": "TBD"}])
    assert usecase.main([str(path)]) == 1
    assert "no evidence for risk" in capsys.readouterr().err


# --- innovation-proposal: business_case ---------------------------------------------------

CASE = json.loads((SKILLS / "innovation-proposal" / "assets" / "business-case.json").read_text("utf-8"))


def business_run(tmp_path: Path, capsys, **change: object) -> tuple[int, str, str]:
    path = tmp_path / "case.json"
    path.write_text(json.dumps({**CASE, **change}), encoding="utf-8")
    code = business.main([str(path)])
    captured = capsys.readouterr()
    return code, captured.out, captured.err


def test_business_fractional_life(tmp_path: Path, capsys) -> None:
    _, out, _ = business_run(tmp_path, capsys, life_years=2.5)
    assert "NPV over 2.5 years" in out
    net = 440.0
    want = -4000 + net / 1.08 + net / 1.08**2 + 0.5 * net / 1.08**2.5
    drivers, params, _ = business.load(tmp_path / "case.json")
    assert business.compute({d: v["expected"] for d, v in drivers.items()}, params)["npv"] == pytest.approx(
        want
    )


def test_business_negative_npv_fails_even_when_simple_payback_fits(tmp_path: Path, capsys) -> None:
    # net 5,440 a year: simple payback 2.8 years, but NPV at 20% over 3 years is negative
    code, out, err = business_run(tmp_path, capsys, licence_per_year=1000, one_off=15000, discount_rate=0.2)
    assert "2.8 years" in out and code == 1 and "NPV" in err


def test_business_no_one_off_cost_pays_back_at_once(tmp_path: Path, capsys) -> None:
    code, out, _ = business_run(tmp_path, capsys, licence_per_year=1000, one_off=0)
    line = next(x for x in out.splitlines() if x.startswith("Discounted payback"))
    assert code == 0 and line.split()[-1] == "months" and line.split()[-2] == "0"


@pytest.mark.parametrize(
    "change", [{"discount_rate": 8}, {"redeploy_shares": 0.5}, {"life_years": float("nan")}]
)
def test_business_bad_parameters(tmp_path: Path, capsys, change: dict) -> None:
    code, _, err = business_run(tmp_path, capsys, **change)
    assert code == 2 and next(iter(change)) in err


def test_business_notes_are_allowed(tmp_path: Path, capsys) -> None:
    assert business_run(tmp_path, capsys, notes="from timesheets", _source="x")[0] == 1
