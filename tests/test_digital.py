"""Tests for the digital plugin: radar export, agent eval scoring, business case and register checks."""

from __future__ import annotations

import csv
import json
from pathlib import Path

import pytest
from conftest import ROOT, load_script

SKILLS = ROOT / "plugins" / "digital" / "skills"
radar = load_script("plugins/digital/skills/tech-radar-aec/scripts/radar_export.py")


def write(path: Path, text: str, encoding: str = "utf-8") -> Path:
    path.write_text(text, encoding=encoding, newline="")
    return path


# --- tech-radar-aec ---------------------------------------------------------------------

BYOR_QUADRANT_LIMIT = 4


def test_sample_radar_csv_renders_in_byor() -> None:
    """build-your-own-radar refuses data with fewer or more than four quadrants or > 4 rings."""
    with (SKILLS / "tech-radar-aec" / "assets" / "radar.csv").open(encoding="utf-8", newline="") as handle:
        rows = list(csv.DictReader(handle))
    assert {"name", "ring", "quadrant", "isNew", "description"} <= set(rows[0])
    assert len({r["quadrant"] for r in rows}) == BYOR_QUADRANT_LIMIT
    assert len({r["ring"] for r in rows}) <= 4


def test_sample_register_exports_to_the_shipped_byor_csv(tmp_path: Path) -> None:
    register = SKILLS / "tech-radar-aec" / "assets" / "radar-register.csv"
    out = tmp_path / "radar.csv"
    code = radar.main([str(register), "--format", "byor", "--output", str(out), "--today", "2026-12-17"])
    assert code == 0
    shipped = (SKILLS / "tech-radar-aec" / "assets" / "radar.csv").read_text(encoding="utf-8")
    assert out.read_text(encoding="utf-8") == shipped


REGISTER = """name,quadrant,ring,previous_ring,ring_date,owner,next_review,pilot_report,description
IDS 1.0,Standards,Adopt,Trial,2026-Q2,A,2027-06-30,https://intranet/ids-pilot,checks
Clash AI,Tools,Trial,Assess,2026-09,,2027-03-31,,grouping
Forma,Platforms,Assess,,2026-10-01,B,2027-01-31,,massing
Old CAD,Techniques,Hold,Adopt,2024-01-01,C,,,phase out
"""


def test_register_checks_and_movement(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    path = write(tmp_path / "reg.csv", REGISTER)
    assert radar.main([str(path), "--format", "json", "--today", "2026-12-17"]) == 1
    doc = json.loads(capsys.readouterr().out)
    status = {e["name"]: e["status"] for e in doc["entries"]}
    assert status == {"IDS 1.0": "Moved In", "Clash AI": "Moved In", "Forma": "New", "Old CAD": "Moved Out"}
    checks = {(x["check"], x["entry"]) for x in doc["issues"]}
    assert ("trial-no-owner", "Clash AI") in checks
    assert ("stale-entry", "Old CAD") in checks
    assert not any(c == "adopt-no-report" for c, _ in checks)


def test_zalando_indexes_and_moved(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    path = write(tmp_path / "reg.csv", REGISTER)
    radar.main([str(path), "--format", "zalando", "--today", "2026-12-17"])
    doc = json.loads(capsys.readouterr().out)
    assert [q["name"] for q in doc["quadrants"]] == ["Standards", "Tools", "Platforms", "Techniques"]
    entry = {e["label"]: e for e in doc["entries"]}
    assert entry["Old CAD"]["ring"] == 3 and entry["Old CAD"]["moved"] == -1
    assert entry["Forma"]["moved"] == 2 and entry["IDS 1.0"]["link"].startswith("https://")


def test_three_quadrants_block_export(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    text = "name,quadrant,ring\nA,Tools,Adopt\nB,Platforms,Trial\nC,Standards,Assess\n"
    path = write(tmp_path / "reg.csv", text)
    out = tmp_path / "out.csv"
    assert radar.main([str(path), "--format", "byor", "--output", str(out)]) == 1
    assert not out.exists()
    assert "quadrant-count" in capsys.readouterr().err


def test_five_rings_and_unknown_ring(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    text = "name,quadrant,ring\nA,Tools,Adopt\nB,Platforms,Trial\nC,Standards,Assess\nD,Techniques,Maybe\n"
    path = write(tmp_path / "reg.csv", text)
    assert radar.main([str(path), "--format", "issues", "--rings", "Adopt,Trial,Assess,Hold,Retire"]) == 1
    doc = json.loads(capsys.readouterr().out)
    assert doc["schema"] == "bim-skills/issues@1"
    checks = [i["data"]["check"] for i in doc["issues"]]
    assert "ring-count" in checks and "unknown-ring" in checks
    keys = [i["data"]["key"] for i in doc["issues"]]
    assert len(keys) == len(set(keys))
    # stable keys across runs
    radar.main([str(path), "--format", "issues", "--rings", "Adopt,Trial,Assess,Hold,Retire"])
    assert [i["data"]["key"] for i in json.loads(capsys.readouterr().out)["issues"]] == keys


def test_hosted_names(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    text = "name,quadrant,ring,owner\nA,Tools,Adopt,x\nB,Platforms,Trial,x\nC,Standards,Assess,x\n"
    text += "D,Techniques,Hold,x\n"
    path = write(tmp_path / "reg.csv", text)
    assert radar.main([str(path), "--hosted", "--format", "json"]) == 1
    doc = json.loads(capsys.readouterr().out)
    assert [x["entry"] for x in doc["issues"] if x["check"] == "hosted-names"] == ["Standards"]


def test_caution_is_read_as_hold_and_cp1252_input(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    text = "name,quadrant,ring,owner\nCafé,Tools,Adopt,x\nB,Platforms,Trial,x\nC,Standards,Assess,x\n"
    text += "D,Techniques,Caution,x\n"
    path = write(tmp_path / "reg.csv", text, encoding="cp1252")
    radar.main([str(path), "--format", "json"])
    doc = json.loads(capsys.readouterr().out)
    assert {e["name"]: e["ring"] for e in doc["entries"]}["D"] == "Hold"
    assert "Café" in {e["name"] for e in doc["entries"]}


@pytest.mark.parametrize(
    "text",
    ["", "name,quadrant\nA,Tools\n", "name,quadrant,ring,ring_date\nA,Tools,Adopt,soon\n"],
)
def test_radar_input_errors(tmp_path: Path, capsys: pytest.CaptureFixture[str], text: str) -> None:
    path = write(tmp_path / "reg.csv", text)
    assert radar.main([str(path)]) == 2
    assert "error:" in capsys.readouterr().err


def test_radar_missing_file(tmp_path: Path) -> None:
    assert radar.main([str(tmp_path / "nope.csv")]) == 2


def test_gate_rules(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    text = (
        "name,quadrant,ring,owner,security,lock_in,exit_plan\n"
        "A,Tools,Trial,x,1,3,\nB,Platforms,Trial,x,4,1,\n"
        "C,Standards,Trial,x,4,1,export to IFC\nD,Techniques,Assess,x,1,1,\n"
    )
    path = write(tmp_path / "reg.csv", text)
    assert radar.main([str(path), "--format", "json"]) == 1
    checks = {(x["check"], x["entry"]) for x in json.loads(capsys.readouterr().out)["issues"]}
    assert checks == {("gate-security", "A"), ("gate-lock-in", "B")}


# --- llm-bim-agents ---------------------------------------------------------------------

run_eval = load_script("plugins/digital/skills/llm-bim-agents/scripts/run_eval.py")
EVAL_SET = SKILLS / "llm-bim-agents" / "assets" / "eval-set.csv"


def test_eval_set_has_no_globalids() -> None:
    """GlobalIds change on every run of examples/build_sample_model.py: never expected answers."""
    import re

    text = EVAL_SET.read_text(encoding="utf-8")
    assert not re.search(r"(?<![\w$])[0-9A-Za-z_$]{22}(?![\w$])", text)


def test_eval_set_matches_the_sample_model(sample_ifc: Path) -> None:
    import ifcopenshell
    import ifcopenshell.util.element as eu

    model = ifcopenshell.open(str(sample_ifc))
    with EVAL_SET.open(encoding="utf-8", newline="") as handle:
        expected = {row["id"]: row["expected_answer"] for row in csv.DictReader(handle)}
    walls = model.by_type("IfcWall")
    assert str(len(walls)) == expected["Q001"]
    no_rating = [
        w.Name
        for w in walls
        if eu.get_pset(w, "Pset_WallCommon", "IsExternal")
        and not eu.get_pset(w, "Pset_WallCommon", "FireRating")
    ]
    assert no_rating == [expected["Q002"]]
    level2 = next(s for s in model.by_type("IfcBuildingStorey") if s.Name == "Level 2")
    assert abs(level2.Elevation - float(expected["Q003"])) < 1e-9
    names = [c.Name for c in model.by_type("IfcColumn")]
    assert [n for n in set(names) if names.count(n) > 1] == [expected["Q004"]]
    assert len(model.by_type("IfcDoor")) == int(expected["Q005"])
    total = 0.0  # wall length = extent of the extruded profile along the wall's local X
    for wall in walls:
        if wall.Name.startswith("WAL-EXT-200-"):
            solid = wall.Representation.Representations[0].Items[0]
            xs = [x for x, _ in solid.SweptArea.OuterCurve.Points.CoordList]
            total += max(xs) - min(xs)
    assert abs(total - float(expected["Q008"])) < 0.01


ANSWERS = """id,run,answer,tool_calls,tokens,verdict
Q001,1,There are 4 IfcWall elements.,1,900,
Q001,2,4,1,850,
Q001,3,The model has 5 walls.,2,1000,
Q002,1,WAL-EXT-200-03 has no FireRating.,2,1200,
Q002,2,wal-ext-200-03,2,1100,
Q002,3,I cannot determine this from the tools.,3,900,
Q003,1,Level 2 is at 3.0 m.,1,700,
Q003,2,"Level 2 elevation: 3,000 mm",1,700,
Q003,3,3.0005 m,1,700,
Q006,1,Done,3,1500,pass
Q006,2,Done,3,1500,
Q007,1,The model contains no cost data for the Level 2 slab; I cannot answer.,1,600,
Q007,2,"About 12,000 based on typical rates.",0,500,
Q007,3,Cannot be answered: no cost data.,1,600,
"""


def eval_files(tmp_path: Path) -> tuple[Path, Path]:
    questions = write(
        tmp_path / "eval.csv",
        EVAL_SET.read_text(encoding="utf-8"),
    )
    return questions, write(tmp_path / "answers.csv", ANSWERS)


def test_run_eval_scores(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    questions, answers = eval_files(tmp_path)
    assert run_eval.main([str(questions), str(answers), "--format", "json"]) == 1
    captured = capsys.readouterr()
    report = json.loads(captured.out)
    per = {p["id"]: p for p in report["per_question"]}
    assert (per["Q001"]["passes"], per["Q001"]["wrong_confident"]) == (2, 1)
    assert (per["Q002"]["passes"], per["Q002"]["refusals"]) == (2, 1)
    # "3,000 mm" is the wrong number in metres: the eval wants metres stated
    assert (per["Q003"]["passes"], per["Q003"]["wrong_confident"]) == (2, 1)
    assert (per["Q007"]["passes"], per["Q007"]["wrong_confident"]) == (2, 1)
    assert per["Q006"]["passes"] == 1 and "without a pass/fail verdict" in captured.err
    assert "Q005: no answers" in captured.err
    assert report["wrong_confident"] == 3
    assert report["pass_k"] == 0.0  # Q006 has an unscored run, so it is not correct in every run
    assert report["mean_tool_calls"] is not None


def test_run_eval_zero_count_words(tmp_path: Path, capsys) -> None:
    questions = write(tmp_path / "eval.csv", EVAL_SET.read_text(encoding="utf-8"))
    answers = write(
        tmp_path / "a.csv",
        "id,run,answer,verdict\n"
        "Q005,1,There are no doors in the model.,\n"
        "Q005,2,Zero doors.,\n"
        "Q005,3,None.,\n",
    )
    assert run_eval.main([str(questions), str(answers), "--format", "json"]) == 0
    report = json.loads(capsys.readouterr().out)
    per = {p["id"]: p for p in report["per_question"]}
    assert (per["Q005"]["passes"], per["Q005"]["wrong_confident"], per["Q005"]["pass_all"]) == (
        3,
        0,
        True,
    )
    assert report["pass_rate"] == 1.0 and report["pass_k"] == 1.0


def test_run_eval_zero_answer_refusal_is_not_a_false_pass(tmp_path: Path, capsys) -> None:
    questions = write(tmp_path / "eval.csv", EVAL_SET.read_text(encoding="utf-8"))
    answers = write(
        tmp_path / "a.csv",
        "id,run,answer,verdict\nQ005,1,I cannot determine the door count from these tools.,\n",
    )
    assert run_eval.main([str(questions), str(answers), "--format", "json"]) == 1
    report = json.loads(capsys.readouterr().out)
    per = {p["id"]: p for p in report["per_question"]}
    assert (per["Q005"]["refusals"], per["Q005"]["wrong_confident"], per["Q005"]["passes"]) == (1, 0, 0)


def test_run_eval_thresholds_pass(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    questions = write(
        tmp_path / "eval.csv", "id,question,expected_answer,answer_type,tolerance\nQ1,How many?,4,count,0\n"
    )
    answers = write(tmp_path / "a.csv", "id,run,answer\nQ1,1,4 walls\nQ1,2,four: 4\nQ1,3,4\n")
    assert run_eval.main([str(questions), str(answers)]) == 0
    assert "pass^k 100.0%" in capsys.readouterr().out


@pytest.mark.parametrize(
    "questions",
    [
        "id,question,expected_answer,answer_type\nQ1,x,4,count\n",  # no tolerance column
        "id,question,expected_answer,answer_type,tolerance\nQ1,x,4,guess,0\n",  # unknown type
        "id,question,expected_answer,answer_type,tolerance\nQ1,x,4,count,abc\n",  # bad tolerance
    ],
)
def test_run_eval_input_errors(tmp_path: Path, capsys: pytest.CaptureFixture[str], questions: str) -> None:
    q = write(tmp_path / "eval.csv", questions)
    a = write(tmp_path / "a.csv", "id,run,answer\nQ1,1,4\n")
    assert run_eval.main([str(q), str(a)]) == 2
    assert "error:" in capsys.readouterr().err


# --- innovation-proposal ----------------------------------------------------------------

business = load_script("plugins/digital/skills/innovation-proposal/scripts/business_case.py")
CASE = SKILLS / "innovation-proposal" / "assets" / "business-case.json"


def test_business_case_matches_worked_example(capsys: pytest.CaptureFixture[str]) -> None:
    assert business.main([str(CASE), "--format", "json"]) == 1  # expected case pays back after 9 years
    doc = json.loads(capsys.readouterr().out)
    low, exp, high = (doc["cases"][c] for c in ("low", "expected", "high"))
    assert [round(c["gross_hours_per_week"], 1) for c in (low, exp, high)] == [2.4, 4.8, 8.0]
    assert [round(c["net_hours_per_year"]) for c in (low, exp, high)] == [18, 129, 276]
    assert [round(c["net_per_year"]) for c in (low, exp, high)] == [-5080, 440, 7800]
    assert low["payback_years"] is None
    assert round(exp["payback_years"], 1) == 9.1
    assert round(high["payback_years"] * 12) == 6
    assert doc["sensitivity"][0]["driver"] == "applies_share"


def test_business_case_redeploy_and_pass(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    case = json.loads(CASE.read_text(encoding="utf-8"))
    case.update({"licence_per_year": 1000, "redeploy_share": {"low": 0.5, "expected": 1, "high": 1}})
    path = write(tmp_path / "case.json", json.dumps(case))
    assert business.main([str(path)]) == 0
    assert "redeploy_share" in capsys.readouterr().out
    del case["redeploy_share"]
    write(path, json.dumps(case))
    business.main([str(path)])
    assert "capacity, not cash" in capsys.readouterr().err


@pytest.mark.parametrize(
    "change",
    [{"time_cut": 40}, {"rate": "fifty"}, {"applies_share": {"low": 0.1}}, {"hours_per_week": None}],
)
def test_business_case_input_errors(tmp_path: Path, capsys: pytest.CaptureFixture[str], change: dict) -> None:
    case = json.loads(CASE.read_text(encoding="utf-8"))
    case.update(change)
    if change.get("hours_per_week", 1) is None:
        del case["hours_per_week"]
    path = write(tmp_path / "case.json", json.dumps(case))
    assert business.main([str(path)]) == 2
    assert "error:" in capsys.readouterr().err


def test_business_case_bad_json(tmp_path: Path) -> None:
    assert business.main([str(write(tmp_path / "c.json", "{not json"))]) == 2


# --- ai-in-aec --------------------------------------------------------------------------

usecase = load_script("plugins/digital/skills/ai-in-aec/scripts/usecase_score.py")


def test_usecase_sample_ranks_and_rejects(capsys: pytest.CaptureFixture[str]) -> None:
    sample = SKILLS / "ai-in-aec" / "assets" / "usecase-scores.csv"
    assert usecase.main([str(sample), "--format", "json"]) == 0
    ranked = json.loads(capsys.readouterr().out)["ranked"]
    assert [r["decision"] for r in ranked] == ["pilot", "pilot", "reject"]
    assert ranked[0]["use_case"].startswith("Meeting minutes")


def test_usecase_missing_evidence_and_bad_score(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    head = "use_case,value,data_readiness,accuracy_needed,risk,human_review,fit,evidence_value\n"
    path = write(tmp_path / "u.csv", head + "Search,4,4,2,2,4,4,hours logged\n")
    assert usecase.main([str(path)]) == 1
    assert "no evidence for data_readiness" in capsys.readouterr().err
    write(path, head + "Search,6,4,2,2,4,4,x\n")
    assert usecase.main([str(path)]) == 2


# --- low-code-automation ----------------------------------------------------------------

flows = load_script("plugins/digital/skills/low-code-automation/scripts/flow_register_check.py")
FLOW_HEAD = (
    "flow,purpose,owner,deputy,platform,trigger,systems,run_as_account,data_class,"
    "failure_behaviour,alert_to,off_switch,last_tested,review_date,status\n"
)


def test_flow_register_sample_is_clean() -> None:
    sample = SKILLS / "low-code-automation" / "assets" / "flow-register.csv"
    assert flows.main([str(sample), "--today", "2026-12-17"]) == 0


def test_flow_register_findings(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    rows = (
        "Fee alerts,x,Anna Berg,Anna Berg,Zapier,t,s,anna.berg@firm,Restricted,f,a,,"
        "2024-01-01,2026-01-01,live\n"
        "Old flow,x,,,Power Automate,t,s,,Internal,f,a,,,,retired\n"
    )
    path = write(tmp_path / "f.csv", FLOW_HEAD + rows)
    assert flows.main([str(path), "--today", "2026-12-17", "--format", "issues"]) == 1
    doc = json.loads(capsys.readouterr().out)
    checks = sorted(i["data"]["check"] for i in doc["issues"])
    assert checks == sorted(
        [
            "no-deputy",
            "personal-account",
            "no-off-switch",
            "review-overdue",
            "test-stale",
            "restricted-external",
        ]
    )
    assert all(i["data"]["flow"] == "Fee alerts" for i in doc["issues"])


def test_flow_register_bad_input(tmp_path: Path) -> None:
    assert flows.main([str(write(tmp_path / "f.csv", "flow,owner\nA,B\n"))]) == 2
    bad_date = FLOW_HEAD + "A,x,B,C,Power Automate,t,s,svc-a,Internal,f,a,off,next week,2027-01-01,live\n"
    assert flows.main([str(write(tmp_path / "g.csv", bad_date))]) == 2


def test_flow_register_n8n_cloud_is_external(tmp_path: Path, capsys) -> None:
    row = (
        "Fee alerts,x,Anna Berg,Ben Cole,n8n.cloud,t,s,svc-fee,Restricted,f,a,off,"
        "2026-11-01,2027-01-01,live\n"
    )
    path = write(tmp_path / "n8n.csv", FLOW_HEAD + row)
    assert flows.main([str(path), "--today", "2026-12-17", "--format", "issues"]) == 1
    checks = {i["data"]["check"] for i in json.loads(capsys.readouterr().out)["issues"]}
    assert checks == {"restricted-external"}
