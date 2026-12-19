"""Messy-input tests for the hr plugin scripts: missing rows, unknown labels, other delimiters."""

from __future__ import annotations

import csv
import json
from pathlib import Path

import pytest
from conftest import load_script

scorecard = load_script("plugins/hr/skills/recruitment/scripts/scorecard_summary.py")
lint = load_script("plugins/hr/skills/performance-review/scripts/review_comment_lint.py")

FIELDS = "candidate,role,stage,interviewer,competency,must_have,weight,question,evidence,score_1_to_4".split(
    ","
)
PRAISE = "Friendly and helpful with 4 clients in March."


def row(**changes: str) -> dict[str, str]:
    base = dict(
        zip(
            FIELDS,
            ["C1", "Analyst", "I1", "A", "Coordination", "true", "1", "Q1", "Cut backlog 120 to 15", "3"],
            strict=True,
        )
    )
    return {**base, **changes}


def write(path: Path, rows: list[dict[str, str]], delimiter: str = ",") -> Path:
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, list(rows[0]), delimiter=delimiter)
        writer.writeheader()
        writer.writerows(rows)
    return path


def run(module, capsys, path: Path) -> tuple[int, dict]:
    code = module.main([str(path), "--format", "json"])
    return code, json.loads(capsys.readouterr().out)


def by_rule(data: dict, rule: str) -> list[dict]:
    return [f for f in data["findings"] if f["rule"] == rule]


# --- scorecard_summary ---------------------------------------------------------------


@pytest.mark.parametrize(("must", "severity"), [("true", "major"), ("false", "minor")])
def test_competency_without_any_row_is_reported(tmp_path, capsys, must, severity) -> None:
    rows = [
        row(),
        row(competency="Safety", must_have=must, weight="3"),
        row(candidate="C2", score_1_to_4="4"),
    ]
    code, data = run(scorecard, capsys, write(tmp_path / "s.csv", rows))
    found = by_rule(data, "missing-competency")
    assert code == 1 and [(f["candidate"], f["severity"]) for f in found] == [("C2", severity)]
    c1, c2 = data["candidates"]
    assert c1["incomplete"] is False
    assert c2["incomplete"] is True and c2["unscored_competencies"] == ["Safety"]
    assert ("must-have" in c2["incomplete_reason"]) is (must == "true")
    safety = next(c for c in c2["competencies"] if c["competency"] == "Safety")
    assert (safety["n"], safety["weight"], safety["must_have"]) == (0, 3.0, must == "true")


def test_other_roles_and_later_stages_are_not_missing(tmp_path, capsys) -> None:
    rows = [
        row(),
        row(stage="I2", competency="Safety"),
        row(candidate="C2"),
        row(candidate="C3", role="Planner", competency="Scheduling"),
    ]
    assert run(scorecard, capsys, write(tmp_path / "s.csv", rows))[0] == 0


def test_blank_role_is_compared_with_the_only_role_of_the_stage(tmp_path, capsys) -> None:
    rows = [row(), row(competency="Safety"), row(candidate="C2", role="")]
    _, data = run(scorecard, capsys, write(tmp_path / "s.csv", rows))
    assert [f["candidate"] for f in by_rule(data, "missing-competency")] == ["C2"]


def test_blank_must_have_row_marks_candidate_incomplete(tmp_path, capsys) -> None:
    rows = [row(), row(competency="Safety", evidence="", score_1_to_4="")]
    _, data = run(scorecard, capsys, write(tmp_path / "s.csv", rows))
    assert by_rule(data, "unscored")
    assert data["candidates"][0]["incomplete_reason"] == "must-have not scored: Safety"


def test_must_have_applies_to_every_candidate_of_the_round(tmp_path, capsys) -> None:
    rows = [row(), row(candidate="C2", must_have="", score_1_to_4="1")]
    _, data = run(scorecard, capsys, write(tmp_path / "s.csv", rows))
    assert [c["no_hire"] for c in data["candidates"]] == [False, True]


@pytest.mark.parametrize(
    ("column", "value", "rule"),
    [
        ("score_1_to_4", "nan", "score-range"),
        ("score_1_to_4", "inf", "score-range"),
        ("weight", "nan", "bad-weight"),
        ("weight", "inf", "bad-weight"),
        ("candidate", "", "blank-field"),
        ("interviewer", "", "blank-field"),
        ("competency", "", "blank-field"),
    ],
)
def test_unusable_cell_is_a_finding(tmp_path, capsys, column, value, rule) -> None:
    code, data = run(scorecard, capsys, write(tmp_path / "s.csv", [row(**{column: value})]))
    assert code == 1 and by_rule(data, rule)


def test_duplicate_row_is_counted_once(tmp_path, capsys) -> None:
    rows = [row(), row(), row(interviewer="B", score_1_to_4="4")]
    code, data = run(scorecard, capsys, write(tmp_path / "s.csv", rows))
    assert code == 1 and len(by_rule(data, "duplicate-row")) == 1
    assert data["candidates"][0]["competencies"][0]["n"] == 2


@pytest.mark.parametrize("delimiter", [";", "\t"])
def test_scorecard_other_delimiters(tmp_path, capsys, delimiter) -> None:
    path = write(tmp_path / "s.csv", [row(evidence="Led 4 audits, cut rework")], delimiter)
    assert run(scorecard, capsys, path)[0] == 0


# --- review_comment_lint -------------------------------------------------------------


def review(path: Path, rating: str, comment: str = PRAISE, delimiter: str = ",") -> Path:
    return write(path, [{"employee": "E1", "rating": rating, "comment": comment}], delimiter)


@pytest.mark.parametrize(
    "rating",
    ["2", "2.0", "2/5", "2 / 5", "2 out of 5", "2 - Partly meets", "2: Needs work", "Partly meets (2)"],
)
def test_low_rating_forms_are_read(tmp_path, capsys, rating) -> None:
    code, data = run(lint, capsys, review(tmp_path / "r.csv", rating))
    assert code == 1 and [f["rule"] for f in data["findings"]] == ["rating-mismatch"]


@pytest.mark.parametrize(
    "rating", ["Needs improvement", "2/4", "2/10", "0", "7", "3.5", "nan", "inf", "5 - Below", "2-3"]
)
def test_unknown_rating_is_reported(tmp_path, capsys, rating) -> None:
    code, data = run(lint, capsys, review(tmp_path / "r.csv", rating))
    assert code == 1 and [f["rule"] for f in data["findings"]] == ["unknown-rating"]


@pytest.mark.parametrize("rating", ["", "n/a", "Not rated"])
def test_no_rating_is_not_unknown(tmp_path, capsys, rating) -> None:
    assert run(lint, capsys, review(tmp_path / "r.csv", rating))[0] == 0


@pytest.mark.parametrize("delimiter", [";", "\t"])
def test_review_other_delimiters(tmp_path, capsys, delimiter) -> None:
    path = review(tmp_path / "r.csv", "3", "Closed 4 audits, on time", delimiter)
    assert run(lint, capsys, path)[0] == 0


# --- both ----------------------------------------------------------------------------


@pytest.mark.parametrize("module", [scorecard, lint])
def test_unquoted_delimiter_in_text_exits_2(tmp_path, capsys, module) -> None:
    path = tmp_path / "x.csv"
    path.write_text(
        "candidate,interviewer,competency,score_1_to_4,evidence,comment\n"
        "C1,A,Safety,3,e,Closed 4 audits, late\n",
        encoding="utf-8",
    )
    assert module.main([str(path)]) == 2
    assert "x.csv:2" in capsys.readouterr().err


@pytest.mark.parametrize("module", [scorecard, lint])
@pytest.mark.parametrize("raw", [b"\xff\xfea", b"\xef\xbb\xbf\xff\xfe", b"a\x81b"])
def test_undecodable_file_exits_2(tmp_path, capsys, module, raw) -> None:
    path = tmp_path / "x.csv"
    path.write_bytes(raw)
    assert module.main([str(path)]) == 2
    assert "error:" in capsys.readouterr().err
