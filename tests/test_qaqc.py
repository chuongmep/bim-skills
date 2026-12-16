"""Tests for the coordination plugin scripts, run against the deliberately flawed sample model."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from conftest import ROOT, load_script

SKILLS = "plugins/coordination/skills"
IDS_TEMPLATE = ROOT / SKILLS / "ids-validation/templates/sample-requirements.ids"
NAMING_RULES = ROOT / SKILLS / "naming-convention-check/templates/naming-rules.json"
REQUIREMENTS = ROOT / SKILLS / "parameter-completeness/templates/requirements.json"


@pytest.fixture(scope="module")
def health():
    return load_script(f"{SKILLS}/model-health-check/scripts/model_health.py")


@pytest.fixture(scope="module")
def ids_validate():
    return load_script(f"{SKILLS}/ids-validation/scripts/ids_validate.py")


@pytest.fixture(scope="module")
def names():
    return load_script(f"{SKILLS}/naming-convention-check/scripts/check_names.py")


@pytest.fixture(scope="module")
def completeness():
    return load_script(f"{SKILLS}/parameter-completeness/scripts/check_completeness.py")


@pytest.fixture(scope="module")
def report():
    return load_script(f"{SKILLS}/qaqc-report/scripts/build_report.py")


def read_issues(path: Path) -> dict:
    data = json.loads(path.read_text(encoding="utf-8"))
    assert data["schema"] == "bim-skills/issues@1"
    for issue in data["issues"]:
        assert {"id", "title", "category", "severity", "status", "elements"} <= issue.keys()
        assert issue["severity"] in {"critical", "major", "minor", "info"}
    return data


# --- model-health-check ------------------------------------------------------------


def test_health_finds_planted_defects(health, sample_ifc):
    result = health.run_checks(sample_ifc)
    checks = {c["id"]: c for c in result["checks"]}
    assert checks["H01"]["status"] == "pass"
    assert checks["H03"]["status"] == "pass"
    assert [f["elements"][0]["name"] for f in checks["H04"]["findings"]] == ["Chair"]
    duplicates = checks["H05"]["findings"]
    assert len(duplicates) == 1
    assert {e["name"] for e in duplicates[0]["elements"]} == {"COL-300x300-01"}
    assert len(duplicates[0]["elements"]) == 2
    assert duplicates[0]["location"] is not None
    assert checks["H02"]["status"] == "fail"  # sample is not georeferenced


def test_health_cli_issues_and_exit_code(health, sample_ifc, tmp_path):
    out = tmp_path / "health.json"
    assert health.main([str(sample_ifc), "--format", "issues", "-o", str(out)]) == 1
    data = read_issues(out)
    assert any("Chair" in i["title"] for i in data["issues"])


def test_health_no_geometry_skips_duplicates(health, sample_ifc):
    result = health.run_checks(sample_ifc, use_geometry=False)
    h05 = next(c for c in result["checks"] if c["id"] == "H05")
    assert h05["status"] == "skipped"


def test_health_missing_file_returns_2(health, tmp_path):
    assert health.main([str(tmp_path / "missing.ifc")]) == 2


# --- ids-validation ----------------------------------------------------------------


def test_ids_template_is_valid(ids_validate):
    assert ids_validate.main([str(IDS_TEMPLATE), "--check-ids"]) == 0


def test_ids_finds_missing_fire_rating(ids_validate, sample_ifc, tmp_path):
    issues, html_out, json_out = tmp_path / "ids.json", tmp_path / "ids.html", tmp_path / "full.json"
    code = ids_validate.main(
        [
            str(IDS_TEMPLATE),
            str(sample_ifc),
            "--issues",
            str(issues),
            "--html",
            str(html_out),
            "--json",
            str(json_out),
        ]
    )
    assert code == 1
    data = read_issues(issues)
    assert len(data["issues"]) == 1
    issue = data["issues"][0]
    assert issue["elements"][0]["name"] == "WAL-EXT-200-03"
    assert "FireRating" in issue["description"]
    assert html_out.stat().st_size > 0
    assert json.loads(json_out.read_text(encoding="utf-8"))["total_specifications"] == 3


def test_ids_invalid_file_returns_2(ids_validate, tmp_path):
    bad = tmp_path / "bad.ids"
    bad.write_text("<ids>not valid</ids>", encoding="utf-8")
    assert ids_validate.main([str(bad), "--check-ids"]) == 2


# --- naming-convention-check -------------------------------------------------------


def test_naming_flags_bad_and_duplicate_names(names, sample_ifc):
    result = names.check(sample_ifc, names.load_rules(NAMING_RULES))
    titles = [v["title"] for v in result["violations"]]
    assert any("'Wall'" in t for t in titles)
    assert any(v["kind"] == "duplicate-name" and "COL-300x300-01" in v["title"] for v in result["violations"])
    assert any(v["kind"] == "file-name" for v in result["violations"])
    # Correct names are not reported.
    assert not any("WAL-EXT-200-01" in t for t in titles)


def test_naming_cli_issues(names, sample_ifc, tmp_path):
    out = tmp_path / "naming.json"
    assert (
        names.main([str(sample_ifc), "--rules", str(NAMING_RULES), "--format", "issues", "-o", str(out)]) == 1
    )
    assert all(i["category"] == "naming" for i in read_issues(out)["issues"])


def test_naming_invalid_regex_returns_2(names, sample_ifc, tmp_path):
    rules = tmp_path / "rules.json"
    rules.write_text(json.dumps({"rules": [{"ifc_class": "IfcWall", "pattern": "("}]}), encoding="utf-8")
    assert names.main([str(sample_ifc), "--rules", str(rules)]) == 2


# --- parameter-completeness --------------------------------------------------------


def test_completeness_reports_missing_fire_rating(completeness, sample_ifc):
    result = completeness.evaluate(sample_ifc, json.loads(REQUIREMENTS.read_text(encoding="utf-8")))
    walls = next(c for c in result["classes"] if c["ifc_class"] == "IfcWall")
    assert walls["elements"] == 4
    assert walls["fields"]["Pset_WallCommon.FireRating"] == 75.0
    assert [g["element"]["name"] for g in result["gaps"]] == ["WAL-EXT-200-03"]
    assert 0 < result["overall_percent"] < 100


def test_completeness_allowed_values(completeness, sample_ifc, tmp_path):
    req = {
        "requirements": [
            {
                "ifc_class": "IfcWall",
                "properties": [{"pset": "Pset_WallCommon", "name": "FireRating", "allowed": ["REI 60"]}],
            }
        ]
    }
    result = completeness.evaluate(sample_ifc, req)
    assert len(result["gaps"]) == 4  # three have REI 120, one is missing
    assert any("not in allowed list" in p for g in result["gaps"] for p in g["problems"])


def test_completeness_min_percent_gate(completeness, sample_ifc):
    args = [str(sample_ifc), "--requirements", str(REQUIREMENTS)]
    assert completeness.main(args) == 1
    assert completeness.main(args + ["--min-percent", "90"]) == 0
    assert completeness.main(args + ["--min-percent", "99.9"]) == 1


# --- qaqc-report -------------------------------------------------------------------


def test_report_merges_all_checks(health, names, completeness, ids_validate, report, sample_ifc, tmp_path):
    files = {
        "health": tmp_path / "health.json",
        "naming": tmp_path / "naming.json",
        "completeness": tmp_path / "completeness.json",
        "ids": tmp_path / "ids.json",
    }
    health.main([str(sample_ifc), "--format", "issues", "-o", str(files["health"])])
    names.main(
        [str(sample_ifc), "--rules", str(NAMING_RULES), "--format", "issues", "-o", str(files["naming"])]
    )
    completeness.main(
        [
            str(sample_ifc),
            "--requirements",
            str(REQUIREMENTS),
            "--format",
            "issues",
            "-o",
            str(files["completeness"]),
        ]
    )
    ids_validate.main([str(IDS_TEMPLATE), str(sample_ifc), "--issues", str(files["ids"])])

    md, html_out, merged = tmp_path / "qa.md", tmp_path / "qa.html", tmp_path / "merged.json"
    code = report.main(
        [
            *map(str, files.values()),
            "--title",
            "Sample <QA>",
            "--md",
            str(md),
            "--html",
            str(html_out),
            "--merged",
            str(merged),
        ]
    )
    assert code == 0
    text = md.read_text(encoding="utf-8")
    assert "Score:" in text and "WAL-EXT-200-03" in text and "Chair" in text
    page = html_out.read_text(encoding="utf-8")
    assert page.startswith("<!DOCTYPE html>")
    assert "Sample &lt;QA&gt;" in page  # escaped
    data = read_issues(merged)
    total = sum(len(json.loads(f.read_text(encoding="utf-8"))["issues"]) for f in files.values())
    assert len(data["issues"]) == total
    assert data["issues"][0]["id"] == "QA-0001"


def test_report_score(report):
    issues = [
        {"severity": "critical", "status": "open"},
        {"severity": "major", "status": "open"},
        {"severity": "minor", "status": "resolved"},
    ]
    assert report.score(issues, report.DEFAULT_WEIGHTS) == (85.0, "B")


def test_report_rejects_foreign_json(report, tmp_path):
    other = tmp_path / "other.json"
    other.write_text("{}", encoding="utf-8")
    assert report.main([str(other), "--md", str(tmp_path / "r.md")]) == 2
