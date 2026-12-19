"""Tests for the coordination plugin scripts, run against the deliberately flawed sample model."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from conftest import ROOT, load_script

SKILLS = "plugins/coordination/skills"
IDS_TEMPLATE = ROOT / SKILLS / "ids-validation/assets/sample-requirements.ids"
NAMING_RULES = ROOT / SKILLS / "naming-convention-check/assets/naming-rules.json"
REQUIREMENTS = ROOT / SKILLS / "parameter-completeness/assets/requirements.json"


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


PROHIBITED_IDS = """<?xml version="1.0" encoding="utf-8"?>
<ids xmlns="http://standards.buildingsmart.org/IDS" xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance"
     xsi:schemaLocation="http://standards.buildingsmart.org/IDS http://standards.buildingsmart.org/IDS/1.0/ids.xsd">
  <info><title>Prohibited</title></info>
  <specifications>
    <specification name="No furniture" ifcVersion="IFC4">
      <applicability minOccurs="0" maxOccurs="0">
        <entity><name><simpleValue>IFCFURNITURE</simpleValue></name></entity>
      </applicability>
    </specification>
  </specifications>
</ids>
"""


def test_ids_prohibited_specification_produces_issues(ids_validate, sample_ifc, tmp_path):
    ids_file, issues = tmp_path / "prohibited.ids", tmp_path / "ids.json"
    ids_file.write_text(PROHIBITED_IDS, encoding="utf-8")
    assert ids_validate.main([str(ids_file), str(sample_ifc), "--issues", str(issues)]) == 1
    data = read_issues(issues)
    assert [i["elements"][0]["name"] for i in data["issues"]] == ["Chair"]
    assert data["issues"][0]["data"]["specification"] == "No furniture"
    assert "prohibited" in data["issues"][0]["description"]


def test_ids_invalid_file_fails_the_check(ids_validate, tmp_path):
    bad = tmp_path / "bad.ids"
    bad.write_text("<ids>not valid</ids>", encoding="utf-8")
    assert ids_validate.main([str(bad), "--check-ids"]) == 1  # same code as ids_from_spec --check
    assert ids_validate.main([str(tmp_path / "missing.ids"), "--check-ids"]) == 2
    assert ids_validate.main([str(bad), str(tmp_path / "missing.ifc")]) == 2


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


def test_naming_checks_ifc2x3_models(names, ifc2x3_model):
    # IFC2X3 has no IfcSpatialElement; the check must not abort on it.
    result = names.check(ifc2x3_model, names.load_rules(NAMING_RULES))
    assert any("'bad name'" in v["title"] for v in result["violations"])
    assert names.main([str(ifc2x3_model), "--rules", str(NAMING_RULES)]) == 1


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


def test_completeness_checks_enumerated_values(completeness):
    spec = {"allowed": ["NEW", "EXISTING"], "pattern": "^[A-Z]+$"}
    assert completeness.check_value(["NEW"], spec) is None
    assert completeness.check_value(["NEW", "EXISTING"], spec) is None
    assert "not in allowed list" in completeness.check_value(["NEW", "DEMOLISH"], spec)
    assert completeness.check_value([], spec) == "missing"
    assert completeness.check_value([], {}) == "missing"
    assert completeness.check_value(["", None], {}) == "missing"
    assert "does not match" in completeness.check_value(["new"], {"pattern": "^[A-Z]+$"})


def test_completeness_enumerated_property_in_model(completeness, sample_ifc_copy):
    import ifcopenshell
    import ifcopenshell.guid

    model = ifcopenshell.open(str(sample_ifc_copy))
    walls = model.by_type("IfcWall")
    for wall, values in zip(walls[:2], (["NEW"], []), strict=False):
        prop = model.create_entity(
            "IfcPropertyEnumeratedValue",
            Name="Status",
            EnumerationValues=[model.create_entity("IfcLabel", v) for v in values] or None,
        )
        pset = model.create_entity(
            "IfcPropertySet", GlobalId=ifcopenshell.guid.new(), Name="Pset_Status", HasProperties=[prop]
        )
        model.create_entity(
            "IfcRelDefinesByProperties",
            GlobalId=ifcopenshell.guid.new(),
            RelatedObjects=[wall],
            RelatingPropertyDefinition=pset,
        )
    model.write(str(sample_ifc_copy))
    req = {
        "requirements": [
            {
                "ifc_class": "IfcWall",
                "properties": [{"pset": "Pset_Status", "name": "Status", "allowed": ["NEW", "EXISTING"]}],
            }
        ]
    }
    result = completeness.evaluate(sample_ifc_copy, req)
    problems = {g["element"]["name"]: g["problems"] for g in result["gaps"]}
    assert walls[0].Name not in problems  # ['NEW'] is an allowed value
    assert problems[walls[1].Name] == ["Pset_Status.Status: missing"]


def test_completeness_min_percent_gate(completeness, sample_ifc):
    args = [str(sample_ifc), "--requirements", str(REQUIREMENTS)]
    assert completeness.main(args) == 1
    assert completeness.main(args + ["--min-percent", "90"]) == 0
    assert completeness.main(args + ["--min-percent", "99.9"]) == 1


# --- qaqc-report -------------------------------------------------------------------


def _write_req(tmp_path: Path, cls: str, props: list | None = None) -> Path:
    path = tmp_path / f"req-{cls}.json"
    req = {"requirements": [{"ifc_class": cls, "properties": props or [{"pset": "P", "name": "X"}]}]}
    path.write_text(json.dumps(req), encoding="utf-8")
    return path


def test_completeness_typo_class_is_an_input_error(completeness, sample_ifc, tmp_path, capsys):
    args = [str(sample_ifc), "--requirements", str(_write_req(tmp_path, "IfcWal"))]
    assert completeness.main(args) == 2
    assert completeness.main(args + ["--min-percent", "0"]) == 2
    assert "not an IFC class" in capsys.readouterr().err


def test_completeness_zero_checks_never_pass(completeness, sample_ifc, ifc2x3_model, tmp_path, capsys):
    # Valid class, no elements of it in the model: warn and fail the gate.
    req = _write_req(tmp_path, "IfcRamp")
    assert completeness.main([str(sample_ifc), "--requirements", str(req), "--min-percent", "0"]) == 1
    assert "no IfcRamp elements" in capsys.readouterr().err
    # IFC4-only class on an IFC2X3 model: skipped with a warning, not a crash.
    req = _write_req(tmp_path, "IfcElectricDistributionBoard")
    assert completeness.main([str(ifc2x3_model), "--requirements", str(req)]) == 1
    assert "does not exist in IFC2X3" in capsys.readouterr().err


def test_completeness_range_uses_si_quantities(completeness, tmp_path):
    import ifcopenshell
    import ifcopenshell.api

    f = ifcopenshell.file(schema="IFC4")
    run = ifcopenshell.api.run
    run("root.create_entity", f, ifc_class="IfcProject", name="P")
    units = [
        run("unit.add_si_unit", f, unit_type="LENGTHUNIT", prefix="MILLI"),
        run("unit.add_si_unit", f, unit_type="AREAUNIT"),
        run("unit.add_si_unit", f, unit_type="VOLUMEUNIT"),
    ]
    run("unit.assign_unit", f, units=units)
    for name, width, volume in (("thin", 50.0, 0.4), ("ok", 200.0, 1.6)):
        wall = run("root.create_entity", f, ifc_class="IfcWall", name=name)
        qto = run("pset.add_qto", f, product=wall, name="Qto_WallBaseQuantities")
        run("pset.edit_qto", f, qto=qto, properties={"Width": width, "NetVolume": volume})
    path = tmp_path / "mm.ifc"
    f.write(str(path))
    req = {
        "requirements": [
            {
                "ifc_class": "IfcWall",
                "properties": [
                    {"pset": "Qto_WallBaseQuantities", "name": "Width", "min": 0.1},
                    {"pset": "Qto_WallBaseQuantities", "name": "NetVolume", "min": 0.5, "max": 2.0},
                ],
            }
        ]
    }
    result = completeness.evaluate(path, req)
    problems = {g["element"]["name"]: g["problems"] for g in result["gaps"]}
    assert set(problems) == {"thin"}  # 200 mm = 0.2 m passes; 1.6 m3 is not cubed away
    assert any("below min 0.1" in p for p in problems["thin"])


def test_completeness_uses_quantity_own_unit_and_rejects_attribute_typos(completeness, tmp_path, capsys):
    import ifcopenshell
    import ifcopenshell.api

    f = ifcopenshell.file(schema="IFC4")
    run = ifcopenshell.api.run
    run("root.create_entity", f, ifc_class="IfcProject", name="P")
    units = [
        run("unit.add_si_unit", f, unit_type="LENGTHUNIT", prefix="MILLI"),
        run("unit.add_si_unit", f, unit_type="AREAUNIT"),
        run("unit.add_si_unit", f, unit_type="VOLUMEUNIT", prefix="MILLI"),
    ]
    run("unit.assign_unit", f, units=units)
    wall = run("root.create_entity", f, ifc_class="IfcWall", name="W")
    qto = run("pset.add_qto", f, product=wall, name="Qto_WallBaseQuantities")
    run("pset.edit_qto", f, qto=qto, properties={"NetVolume": 2.0})
    qto.Quantities[0].Unit = f.createIfcSIUnit(None, "VOLUMEUNIT", None, "CUBIC_METRE")
    path = tmp_path / "own-unit.ifc"
    f.write(str(path))
    req = {
        "requirements": [
            {
                "ifc_class": "IfcWall",
                "attributes": ["Name"],
                "properties": [{"pset": "Qto_WallBaseQuantities", "name": "NetVolume", "min": 0.5}],
            }
        ]
    }
    result = completeness.evaluate(path, req)
    assert result["gaps"] == [] and result["overall_percent"] == 100.0
    typo = {"requirements": [{"ifc_class": "IfcWall", "attributes": ["Nmae"], "properties": []}]}
    typo_path = tmp_path / "typo.json"
    typo_path.write_text(json.dumps(typo), encoding="utf-8")
    assert completeness.main([str(path), "--requirements", str(typo_path)]) == 2
    err = capsys.readouterr().err
    assert "no attribute" in err and "Nmae" in err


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


def _issues_file(path: Path, source: str, issues: list[dict]) -> Path:
    path.write_text(
        json.dumps(
            {"schema": "bim-skills/issues@1", "source": source, "models": ["m.ifc"], "issues": issues}
        ),
        encoding="utf-8",
    )
    return path


def _qa_issue(iid: str, category: str, guid: str, severity: str = "major") -> dict:
    return {
        "id": iid,
        "title": f"{category} on {guid}",
        "category": category,
        "severity": severity,
        "status": "open",
        "elements": [{"guid": guid, "ifc_class": "IfcWall", "name": guid}],
    }


def test_report_scores_the_same_finding_once(report, tmp_path, capsys):
    ids = _issues_file(
        tmp_path / "ids.json", "coordination/ids-validation", [_qa_issue("IDS-1", "data", "W1")]
    )
    pc = _issues_file(
        tmp_path / "pc.json",
        "coordination/parameter-completeness",
        [_qa_issue("PC-1", "data", "W1"), _qa_issue("PC-2", "data", "W2")],
    )
    md = tmp_path / "qa.md"
    assert report.main([str(ids), str(pc), "--md", str(md), "--score-mode", "issue"]) == 0
    assert "Score 90.0/100" in capsys.readouterr().out  # W1 once (5) + W2 (5), not 15
    assert "scored once" in md.read_text(encoding="utf-8")


def test_report_merged_subfolder_keys_and_no_self_count(report, tmp_path, capsys):
    src = _issues_file(
        tmp_path / "h.json", "coordination/model-health-check", [_qa_issue("HC-1", "geometry", "C1")]
    )
    merged = tmp_path / "new" / "sub" / "qa-issues.json"
    assert report.main([str(src), "--merged", str(merged)]) == 0
    first = json.loads(merged.read_text(encoding="utf-8"))["issues"][0]
    assert first["data"]["key"]
    # A second run over out/*.json that includes the merged file does not count it again.
    capsys.readouterr()
    again = tmp_path / "again.json"
    assert report.main([str(src), str(merged), "--merged", str(again)]) == 0
    out = capsys.readouterr()
    assert "skipped" in out.err and "Score 95.0/100" in out.out
    assert json.loads(again.read_text(encoding="utf-8"))["issues"][0]["data"]["key"] == first["data"]["key"]


def test_report_fail_on_gate(report, tmp_path):
    src = _issues_file(tmp_path / "h.json", "x", [_qa_issue("A", "data", "W1", "major")])
    assert report.main([str(src), "--fail-on", "critical"]) == 0
    assert report.main([str(src), "--fail-on", "major"]) == 1


def _health_model(tmp_path: Path, name: str, build) -> Path:
    import ifcopenshell
    import ifcopenshell.api

    f = ifcopenshell.file(schema="IFC4")
    run = ifcopenshell.api.run
    project = run("root.create_entity", f, ifc_class="IfcProject", name="P")
    run("unit.assign_unit", f, units=[run("unit.add_si_unit", f, unit_type="LENGTHUNIT")])
    site = run("root.create_entity", f, ifc_class="IfcSite", name="S")
    run("aggregate.assign_object", f, products=[site], relating_object=project)
    build(f, run, site)
    path = tmp_path / name
    f.write(str(path))
    return path


def test_health_georeference_levels(health, tmp_path):
    def latlong(lat, lon):
        def build(f, run, site):
            site.RefLatitude, site.RefLongitude = lat, lon

        return build

    approx = _health_model(tmp_path, "approx.ifc", latlong((48, 8, 0), (11, 34, 0)))
    zero = _health_model(tmp_path, "zero.ifc", latlong((0, 0, 0), (0, 0, 0)))
    h02 = lambda p: next(c for c in health.run_checks(p, use_geometry=False)["checks"] if c["id"] == "H02")  # noqa: E731
    assert h02(approx)["status"] == "info"
    assert h02(approx)["findings"][0]["severity"] == "info"
    assert h02(zero)["status"] == "fail"


def test_health_skips_assemblies_whose_parts_have_geometry(health, sample_ifc, tmp_path):
    import ifcopenshell
    import ifcopenshell.api

    model = ifcopenshell.open(str(sample_ifc))
    walls = model.by_type("IfcWall")[:2]
    assembly = ifcopenshell.api.run("root.create_entity", model, ifc_class="IfcElementAssembly", name="ASM")
    ifcopenshell.api.run("aggregate.assign_object", model, products=walls, relating_object=assembly)
    path = tmp_path / "asm.ifc"
    model.write(str(path))
    checks = {c["id"]: c for c in health.run_checks(path, use_geometry=False)["checks"]}
    for cid in ("H06", "H07"):
        assert not any("ASM" in f["title"] for f in checks[cid]["findings"])


def test_health_duplicates_across_rounding_boundary(health):
    class El:
        def __init__(self, n):
            self.n = n

        def id(self):
            return self.n

        def is_a(self):
            return "IfcColumn"

    a, b = El(1), El(2)
    # 0.0149 and 0.0151 round to different 10 mm buckets but are 0.2 mm apart.
    boxes = {1: ((0.0149, 0, 0), (1, 1, 3)), 2: ((0.0151, 0, 0), (1, 1, 3))}
    groups = health.duplicate_groups([a, b], boxes, 0.01)
    assert [sorted(e.n for e in g) for g in groups] == [[1, 2]]


# --- transmittal: issue set against the register ----------------------------------
def test_issue_set_against_register(tmp_path, capsys):
    tool = load_script(f"{SKILLS}/transmittal/scripts/check_issue_set.py")
    register = tmp_path / "register.csv"
    register.write_text(
        "document_number,title,revision,format\n"
        "PRJ-ABC-ZZ-01-DR-A-0001,Plan,P02,pdf;dwg\n"
        "PRJ-ABC-ZZ-01-DR-A-0002,Section,P01,pdf\n"
        "PRJ-ABC-ZZ-01-DR-A-0003,Detail,P01,pdf\n",
        encoding="utf-8",
    )
    folder = tmp_path / "issue"
    folder.mkdir()
    for name in (
        "PRJ-ABC-ZZ-01-DR-A-0001-P02.pdf",
        "PRJ-ABC-ZZ-01-DR-A-0002_P01.pdf",
        "PRJ-ABC-ZZ-01-DR-A-0002_P00.pdf",  # superseded copy left behind
        "PRJ-ABC-ZZ-01-DR-A-00012.pdf",  # not a revision of 0001
    ):
        (folder / name).write_text("x", encoding="utf-8")
    assert tool.main([str(folder), str(register), "--format", "json"]) == 1
    problems = {(p["problem"].split(":")[0], p["document"]) for p in json.loads(capsys.readouterr().out)}
    assert ("no .dwg file", "PRJ-ABC-ZZ-01-DR-A-0001") in problems
    assert ("several revisions in the set", "PRJ-ABC-ZZ-01-DR-A-0002") in problems
    assert ("revision P00 in file name, register says P01", "PRJ-ABC-ZZ-01-DR-A-0002") in problems
    assert ("missing file", "PRJ-ABC-ZZ-01-DR-A-0003") in problems
    assert ("not on register", "") in problems
    clean = tmp_path / "clean"
    clean.mkdir()
    (clean / "PRJ-ABC-ZZ-01-DR-A-0003-P01.pdf").write_text("x", encoding="utf-8")
    one = tmp_path / "one.csv"
    one.write_text("document_number,revision\nPRJ-ABC-ZZ-01-DR-A-0003,P01\n", encoding="utf-8")
    assert tool.main([str(clean), str(one)]) == 0
    capsys.readouterr()
    # The revision is metadata: a name without it is a problem only with --require-revision.
    (clean / "PRJ-ABC-ZZ-01-DR-A-0003-P01.pdf").rename(clean / "PRJ-ABC-ZZ-01-DR-A-0003.pdf")
    assert tool.main([str(clean), str(one)]) == 0
    capsys.readouterr()
    assert tool.main([str(clean), str(one), "--format", "json", "--require-revision"]) == 1
    problems = json.loads(capsys.readouterr().out)
    assert any(p["problem"] == "revision missing in file name, register says P01" for p in problems)
    assert tool.main([str(clean), str(tmp_path / "missing.csv")]) == 2


def test_ids_writes_bcf(ids_validate, sample_ifc, tmp_path):
    import zipfile

    bcf = tmp_path / "ids.bcf"
    assert ids_validate.main([str(IDS_TEMPLATE), str(sample_ifc), "--bcf", str(bcf)]) == 1
    assert zipfile.is_zipfile(bcf)
    assert any(n.endswith("markup.bcf") for n in zipfile.ZipFile(bcf).namelist())


# --- model-health-check: H11-H13, IFC2X3 georeference, keys ------------------------


def test_health_schema_validation_and_far_geometry(health, sample_ifc_copy):
    import ifcopenshell

    model = ifcopenshell.open(str(sample_ifc_copy))
    model.by_type("IfcWall")[0].GlobalId = "bad"
    model.write(str(sample_ifc_copy))
    checks = {c["id"]: c for c in health.run_checks(sample_ifc_copy, max_distance=5.0)["checks"]}
    assert checks["H11"]["status"] == "fail"
    assert (
        "GlobalId" in checks["H11"]["findings"][0]["title"] or "Guid" in checks["H11"]["findings"][0]["title"]
    )
    assert checks["H12"]["status"] == "fail" and checks["H12"]["findings"][0]["elements"]
    skipped = {c["id"]: c for c in health.run_checks(sample_ifc_copy, validate=False)["checks"]}
    assert skipped["H11"]["status"] == "skipped" and skipped["H12"]["status"] == "pass"


def test_health_representation_without_shape(health, sample_ifc_copy):
    import ifcopenshell
    import ifcopenshell.api

    model = ifcopenshell.open(str(sample_ifc_copy))
    context = model.by_type("IfcGeometricRepresentationContext")[0]
    rep = model.createIfcShapeRepresentation(
        context, "Body", "PointCloud", [model.createIfcCartesianPoint((0.0, 0.0, 0.0))]
    )
    wall = ifcopenshell.api.run("root.create_entity", model, ifc_class="IfcWall", name="EMPTY")
    wall.Representation = model.createIfcProductDefinitionShape(None, None, [rep])
    model.write(str(sample_ifc_copy))
    h13 = next(c for c in health.run_checks(sample_ifc_copy, validate=False)["checks"] if c["id"] == "H13")
    assert [f["elements"][0]["name"] for f in h13["findings"]] == ["EMPTY"]


def test_health_ifc2x3_revit_georeference_psets(health, ifc2x3_model):
    import ifcopenshell
    import ifcopenshell.guid

    model = ifcopenshell.open(str(ifc2x3_model))
    project = model.by_type("IfcProject")[0]
    prop = model.createIfcPropertySingleValue("Eastings", None, model.createIfcLengthMeasure(500000.0), None)
    pset = model.createIfcPropertySet(
        ifcopenshell.guid.new(), Name="ePset_MapConversion", HasProperties=[prop]
    )
    model.createIfcRelDefinesByProperties(
        ifcopenshell.guid.new(), RelatedObjects=[project], RelatingPropertyDefinition=pset
    )
    model.write(str(ifc2x3_model))
    h02 = next(c for c in health.run_checks(ifc2x3_model, use_geometry=False)["checks"] if c["id"] == "H02")
    assert h02["status"] == "pass"


def test_health_ifc2x3_epset_spelling_alias(health, ifc2x3_model):
    import ifcopenshell
    import ifcopenshell.guid

    model = ifcopenshell.open(str(ifc2x3_model))
    project = model.by_type("IfcProject")[0]
    prop = model.createIfcPropertySingleValue("Eastings", None, model.createIfcLengthMeasure(500000.0), None)
    pset = model.createIfcPropertySet(
        ifcopenshell.guid.new(), Name="ePSet_MapConversion", HasProperties=[prop]
    )
    model.createIfcRelDefinesByProperties(
        ifcopenshell.guid.new(), RelatedObjects=[project], RelatingPropertyDefinition=pset
    )
    model.write(str(ifc2x3_model))
    h02 = next(c for c in health.run_checks(ifc2x3_model, use_geometry=False)["checks"] if c["id"] == "H02")
    assert h02["status"] == "pass"


def test_health_accepts_ifc43_rigid_operation(health, tmp_path):
    import ifcopenshell

    f = ifcopenshell.file(schema="IFC4X3_ADD2")
    f.createIfcProject(
        GlobalId=ifcopenshell.guid.new(),
        Name="P",
        UnitsInContext=f.createIfcUnitAssignment([f.createIfcSIUnit(UnitType="LENGTHUNIT", Name="METRE")]),
    )
    origin = f.createIfcAxis2Placement3D(f.createIfcCartesianPoint((0.0, 0.0, 0.0)))
    ctx = f.createIfcGeometricRepresentationContext(
        ContextType="Model", CoordinateSpaceDimension=3, Precision=1e-5, WorldCoordinateSystem=origin
    )
    f.by_type("IfcProject")[0].RepresentationContexts = [ctx]
    f.createIfcRigidOperation(
        SourceCRS=ctx,
        TargetCRS=f.createIfcProjectedCRS(Name="EPSG:25832"),
        FirstCoordinate=f.createIfcLengthMeasure(500_000.0),
        SecondCoordinate=f.createIfcLengthMeasure(5_600_000.0),
        Height=0.0,
    )
    path = tmp_path / "rigid.ifc"
    f.write(str(path))
    h02 = next(c for c in health.run_checks(path, use_geometry=False)["checks"] if c["id"] == "H02")
    assert h02["status"] == "pass", h02["findings"]


def test_health_geometry_failure_marks_h12_h13_skipped(health, sample_ifc, monkeypatch):
    def boom(*args, **kwargs):
        raise RuntimeError("geometry kernel failed")

    monkeypatch.setattr(health, "bounding_boxes", boom)
    checks = {c["id"]: c for c in health.run_checks(sample_ifc, validate=False)["checks"]}
    assert checks["H05"]["status"] == "skipped"
    assert checks["H12"]["status"] == "skipped" and checks["H12"]["note"]
    assert checks["H13"]["status"] == "skipped" and checks["H13"]["note"]


def test_health_issue_keys_are_stable(health, sample_ifc, tmp_path):
    keys = []
    for n in (1, 2):
        out = tmp_path / f"h{n}.json"
        health.main([str(sample_ifc), "--format", "issues", "-o", str(out)])
        issues = read_issues(out)["issues"]
        assert all(len(i["data"]["key"]) == 12 for i in issues)
        keys.append([i["data"]["key"] for i in issues])
    assert keys[0] == keys[1] and len(set(keys[0])) == len(keys[0])


def test_naming_typo_class_and_empty_runs(names, sample_ifc, tmp_path, capsys):
    typo = tmp_path / "typo.json"
    typo.write_text(json.dumps({"rules": [{"ifc_class": "IfcWal", "pattern": ".*"}]}), encoding="utf-8")
    assert names.main([str(sample_ifc), "--rules", str(typo)]) == 2
    assert "not an IFC class" in capsys.readouterr().err
    other = tmp_path / "other.json"
    other.write_text(
        json.dumps({"rules": [{"ifc_class": "IfcAlignment", "pattern": ".*"}]}), encoding="utf-8"
    )
    assert names.main([str(sample_ifc), "--rules", str(other)]) == 1  # nothing checked must not pass
    err = capsys.readouterr().err
    assert "matched no entity" in err and "no name" in err


def test_naming_issue_keys(names, sample_ifc, tmp_path):
    out = tmp_path / "naming.json"
    names.main([str(sample_ifc), "--rules", str(NAMING_RULES), "--format", "issues", "-o", str(out)])
    keys = [i["data"]["key"] for i in read_issues(out)["issues"]]
    assert keys and all(len(k) == 12 for k in keys) and len(set(keys)) == len(keys)


def test_every_qaqc_producer_writes_stable_keys(
    health, ids_validate, names, completeness, sample_ifc, tmp_path, capsys
):
    bcf_tool = load_script("plugins/data/skills/bcf-workflow/scripts/bcf_tool.py")
    runs = {
        "health": lambda o: health.main([str(sample_ifc), "--format", "issues", "-o", str(o)]),
        "ids": lambda o: ids_validate.main([str(IDS_TEMPLATE), str(sample_ifc), "--issues", str(o)]),
        "names": lambda o: names.main(
            [str(sample_ifc), "--rules", str(NAMING_RULES), "--format", "issues", "-o", str(o)]
        ),
        "completeness": lambda o: completeness.main(
            [str(sample_ifc), "--requirements", str(REQUIREMENTS), "--format", "issues", "-o", str(o)]
        ),
    }
    for name, run in runs.items():
        keys = []
        for n in (1, 2):
            out = tmp_path / f"{name}{n}.json"
            run(out)
            issues = read_issues(out)["issues"]
            assert issues, name
            keys.append([i["data"]["key"] for i in issues])
        assert keys[0] == keys[1], name
        assert len(set(keys[0])) == len(keys[0]), name
        capsys.readouterr()
        assert bcf_tool.main(["from-issues", str(out), "-o", str(tmp_path / f"{name}.bcf")]) == 0
        assert "no data.key" not in capsys.readouterr().err, name


def test_issue_set_empty_files_copies_and_status(tmp_path, capsys):
    tool = load_script(f"{SKILLS}/transmittal/scripts/check_issue_set.py")
    register = tmp_path / "register.csv"
    register.write_text(
        "document_number,revision,status_code\nPRJ-A-0001,P01,S2\nPRJ-A-0002,P01,S0\nPRJ-A-0003,P01,S5\n",
        encoding="utf-8",
    )
    folder = tmp_path / "issue"
    folder.mkdir()
    (folder / "PRJ-A-0001.pdf").write_text("x", encoding="utf-8")
    (folder / "PRJ-A-0001 (1).pdf").write_text("x", encoding="utf-8")
    (folder / "PRJ-A-0002.pdf").write_bytes(b"")
    (folder / "PRJ-A-0003.pdf").write_text("x", encoding="utf-8")
    assert tool.main([str(folder), str(register), "--format", "json", "--allowed-status", "S1", "S2"]) == 1
    problems = {(p["problem"], p["document"] or p["file"]) for p in json.loads(capsys.readouterr().out)}
    assert ("empty file (0 bytes)", "PRJ-A-0002.pdf") in problems
    assert ("duplicate copy (' (1)' suffix)", "PRJ-A-0001 (1).pdf") in problems
    assert ("status S0 is work in progress, not for issue", "PRJ-A-0002") in problems
    assert ("status S5 not in the allowed list", "PRJ-A-0003") in problems
    assert not any("revision 1" in p for p, _ in problems)
