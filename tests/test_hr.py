"""Tests for the hr plugin scripts (synthetic scorecards and review comments)."""

from __future__ import annotations

import csv
import json
from pathlib import Path

import pytest
from conftest import ROOT, load_script

scorecard = load_script("plugins/hr/skills/recruitment/scripts/scorecard_summary.py")
lint = load_script("plugins/hr/skills/performance-review/scripts/review_comment_lint.py")

HEADER = [
    "candidate",
    "role",
    "stage",
    "interviewer",
    "competency",
    "must_have",
    "weight",
    "question",
    "evidence",
    "score_1_to_4",
    "submitted_at",
    "panel_at",
    "recommendation",
]


def write(path: Path, rows: list[list[str]], encoding: str = "utf-8") -> Path:
    with path.open("w", encoding=encoding, newline="") as handle:
        csv.writer(handle).writerows(rows)
    return path


def row(
    cand="C1",
    who="A",
    comp="Coordination",
    score="3",
    evidence="Cut clashes 120 to 15 in 4 weeks",
    must="false",
    weight="1",
    question="Q1",
    submitted="",
    panel="",
    rec="",
    stage="I1",
) -> list[str]:
    return [
        cand,
        "BIM Coordinator",
        stage,
        who,
        comp,
        must,
        weight,
        question,
        evidence,
        score,
        submitted,
        panel,
        rec,
    ]


def summary_json(capsys, path: Path) -> tuple[int, dict]:
    code = scorecard.main([str(path), "--format", "json"])
    return code, json.loads(capsys.readouterr().out)


def rules(data: dict) -> list[str]:
    return sorted(f["rule"] for f in data["findings"])


def test_clean_scorecard_passes(tmp_path, capsys) -> None:
    path = write(tmp_path / "s.csv", [HEADER, row(), row(who="B", score="4")])
    code, data = summary_json(capsys, path)
    assert code == 0 and data["findings"] == []
    comp = data["candidates"][0]["competencies"][0]
    assert (comp["n"], comp["mean"], comp["min"], comp["max"]) == (2, 3.5, 3, 4)


def test_must_have_one_is_no_hire_whatever_the_average(tmp_path, capsys) -> None:
    rows = [
        HEADER,
        row(comp="Standards", must="true", score="1", evidence="No example given when asked twice"),
        row(comp="Coordination", score="4", weight="5"),
    ]
    code, data = summary_json(capsys, write(tmp_path / "s.csv", rows))
    cand = data["candidates"][0]
    assert cand["no_hire"] is True and "Standards" in cand["no_hire_reason"]
    assert cand["weighted_mean"] == pytest.approx((1 * 1 + 4 * 5) / 6, abs=0.01)


def test_evidence_with_no_score_flags_and_marks_candidate_incomplete(tmp_path, capsys) -> None:
    rows = [
        HEADER,
        row(
            comp="Coordination",
            must="true",
            score="",
            evidence="Ran weekly clash meetings; cut open clashes from 120 to 15 in 4 weeks",
            rec="hire",
        ),
    ]
    code, data = summary_json(capsys, write(tmp_path / "s.csv", rows))
    cand = data["candidates"][0]
    assert code == 1 and "no-score" in rules(data)
    assert cand["unscored_competencies"] == ["Coordination"]
    assert cand["incomplete"] is True and "must-have not scored" in cand["incomplete_reason"]
    assert cand["no_hire"] is False  # no 1 was recorded; incomplete is reported separately
    assert cand["recommendations"] == {"A": "hire"}


def test_same_interviewer_two_questions_is_not_rater_spread(tmp_path, capsys) -> None:
    rows = [
        HEADER,
        row(
            who="A",
            comp="Coordination",
            question="Q1",
            score="1",
            evidence="No example of resolving a clash when asked twice in 2026",
        ),
        row(
            who="A",
            comp="Coordination",
            question="Q2",
            score="3",
            evidence="Ran weekly clash meetings in 2026 and cut open clashes from 120 to 15",
        ),
    ]
    code, data = summary_json(capsys, write(tmp_path / "s.csv", rows))
    assert code == 0 and rules(data) == []
    comp = data["candidates"][0]["competencies"][0]
    assert (comp["n"], comp["mean"], comp["min"], comp["max"]) == (2, 2.0, 1, 3)


@pytest.mark.parametrize(
    ("bad", "rule"),
    [
        (row(score="5"), "score-range"),
        (row(score="2.5"), "score-range"),
        (row(score="3", evidence=""), "no-evidence"),
        (row(evidence="Seems a good culture fit, confident"), "vague-evidence"),
        (row(score="", evidence=""), "unscored"),
        (row(submitted="2026-12-01T16:00", panel="2026-12-01T15:00"), "late-score"),
        (row(submitted="yesterday", panel="2026-12-01T15:00"), "bad-timestamp"),
        (row(weight="-1"), "bad-weight"),
        (row(must="maybe"), "bad-must-have"),
    ],
)
def test_each_check_fires(tmp_path, capsys, bad, rule) -> None:
    code, data = summary_json(capsys, write(tmp_path / "s.csv", [HEADER, bad]))
    assert code == 1 and rule in rules(data)


def test_nice_to_have_is_not_vague(tmp_path, capsys) -> None:
    path = write(
        tmp_path / "s.csv", [HEADER, row(evidence="Covered the nice-to-have Dynamo item with 2 scripts")]
    )
    assert summary_json(capsys, path)[1]["findings"] == []


def test_rater_spread_and_question_mismatch(tmp_path, capsys) -> None:
    rows = [
        HEADER,
        row(who="A", score="1", evidence="No example"),
        row(who="B", score="3"),
        row(cand="C2", question="Q2"),
    ]
    code, data = summary_json(capsys, write(tmp_path / "s.csv", rows))
    assert code == 1 and rules(data) == ["question-mismatch", "rater-spread"]


def test_z_suffix_and_on_time_score(tmp_path, capsys) -> None:
    path = write(
        tmp_path / "s.csv", [HEADER, row(submitted="2026-12-01T10:00Z", panel="2026-12-01T15:00:00+00:00")]
    )
    assert summary_json(capsys, path)[0] == 0


def test_issues_format_has_stable_keys(tmp_path, capsys) -> None:
    path = write(tmp_path / "s.csv", [HEADER, row(score="9")])
    keys = []
    for _ in range(2):
        assert scorecard.main([str(path), "--format", "issues"]) == 1
        doc = json.loads(capsys.readouterr().out)
        assert doc["schema"] == "bim-skills/issues@1"
        keys.append(doc["issues"][0]["data"]["key"])
    assert keys[0] == keys[1] and len(keys[0]) == 12


@pytest.mark.parametrize("encoding", ["utf-8-sig", "utf-16", "cp1252"])
def test_encodings(tmp_path, capsys, encoding) -> None:
    path = write(tmp_path / "s.csv", [HEADER, row(who="Zoë Müller")], encoding=encoding)
    code, data = summary_json(capsys, path)
    assert code == 0 and data["candidates"][0]["candidate"] == "C1"


def test_missing_column_and_missing_file_exit_2(tmp_path, capsys) -> None:
    path = write(tmp_path / "s.csv", [["candidate", "score_1_to_4"], ["C1", "3"]])
    assert scorecard.main([str(path)]) == 2
    assert scorecard.main([str(tmp_path / "nope.csv")]) == 2
    assert "error:" in capsys.readouterr().err


def test_template_runs(capsys) -> None:
    template = ROOT / "plugins/hr/skills/recruitment/assets/interview-scorecard.csv"
    assert scorecard.main([str(template), "--format", "csv"]) == 1  # the template has one unscored row
    assert capsys.readouterr().out.startswith("candidate,stage,competency")


# --- review_comment_lint -------------------------------------------------------------


def lint_json(capsys, path: Path) -> tuple[int, dict]:
    code = lint.main([str(path), "--format", "json"])
    return code, json.loads(capsys.readouterr().out)


def test_good_comment_passes(tmp_path, capsys) -> None:
    path = write(
        tmp_path / "r.csv",
        [
            ["employee", "rating", "comment"],
            ["E1", "3", "Delivered 11 of 12 monthly reports on time in 2026; next: own the QA step."],
        ],
    )
    assert lint_json(capsys, path) == (0, {"comments": 1, "findings": []})


@pytest.mark.parametrize(
    ("rating", "comment", "rule"),
    [
        ("3", "He is lazy and has an attitude problem in 3 projects.", "personality-label"),
        ("3", "Not a team player.", "personality-label"),
        ("3", "Reliable colleague who supports the team.", "no-specifics"),
        ("2", "Needs to improve communication.", "vague-phrase"),
        ("below expectations", "Friendly and helpful with 4 clients in March.", "rating-mismatch"),
    ],
)
def test_lint_rules(tmp_path, capsys, rating, comment, rule) -> None:
    path = write(tmp_path / "r.csv", [["employee", "rating", "comment"], ["E1", rating, comment]])
    code, data = lint_json(capsys, path)
    assert code == 1 and rule in {f["rule"] for f in data["findings"]}


def test_length_gap_within_same_rating(tmp_path, capsys) -> None:
    long = "Delivered the 2026 model audits for 6 projects, trained 4 staff and cut rework by 20 percent " * 2
    rows = [
        ["employee", "rating", "comment"],
        ["E1", "3", long],
        ["E2", "3", long],
        ["E3", "3", "Fine in 2026."],
    ]
    code, data = lint_json(capsys, write(tmp_path / "r.csv", rows))
    assert [f["id"] for f in data["findings"] if f["rule"] == "length-gap"] == ["E3"]


def test_markdown_paragraphs(tmp_path, capsys) -> None:
    path = tmp_path / "c.md"
    path.write_text("Closed 30 RFIs in Q3.\n\nGreat job, keep it up.\n", encoding="utf-8")
    code, data = lint_json(capsys, path)
    assert code == 1 and {f["id"] for f in data["findings"]} == {"paragraph 2"}


def test_blank_comment_is_a_finding(tmp_path, capsys) -> None:
    path = write(
        tmp_path / "r.csv",
        [
            ["employee", "rating", "comment"],
            ["E1", "1", ""],
            ["E2", "3", "Delivered 11 of 12 monthly reports on time in 2026; next: own the QA step."],
        ],
    )
    code, data = lint_json(capsys, path)
    assert code == 1 and data["comments"] == 2
    assert [(f["rule"], f["id"]) for f in data["findings"]] == [("empty-comment", "E1")]


def test_markdown_headings_are_not_linted_as_comments(tmp_path, capsys) -> None:
    path = tmp_path / "c.md"
    path.write_text(
        "# Review comments\n\nClosed 30 RFIs in Q3 and delivered 4 audits.\n",
        encoding="utf-8",
    )
    code, data = lint_json(capsys, path)
    assert code == 0 and data == {"comments": 1, "findings": []}


def test_lint_bad_input(tmp_path, capsys) -> None:
    path = write(tmp_path / "r.csv", [["employee", "rating"], ["E1", "3"]])
    assert lint.main([str(path)]) == 2
    empty = tmp_path / "e.md"
    empty.write_text("\n\n", encoding="utf-8")
    assert lint.main([str(empty)]) == 2
    assert "error:" in capsys.readouterr().err
