"""Tests for coordination plugin fixes from the v0.9.1 review (scores, trackers, logs, checks)."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from conftest import PLUGINS, load_script

SKILLS = "plugins/coordination/skills"


@pytest.fixture(scope="module")
def report():
    return load_script(f"{SKILLS}/qaqc-report/scripts/build_report.py")


def _issues(path: Path, source: str, issues: list[dict]) -> Path:
    doc = {"schema": "bim-skills/issues@1", "source": source, "models": ["m.ifc"], "issues": issues}
    path.write_text(json.dumps(doc), encoding="utf-8")
    return path


def _untyped(n: int, severity: str = "minor") -> list[dict]:
    return [
        {
            "id": f"HC-{i:04d}",
            "title": f"IfcWall 'W{i}' has no type",
            "category": "model-health",
            "severity": severity,
            "status": "open",
            "elements": [{"guid": f"G{i}", "ifc_class": "IfcWall", "name": f"W{i}"}],
            "data": {"check": "H07", "key": f"k{i}"},
        }
        for i in range(n)
    ]


# --------------------------------------------------------------------------- qaqc-report score
def test_report_default_score_does_not_saturate_on_large_models(report, tmp_path, capsys):
    """300 untyped walls are one pattern, not 300 penalties (review: score always 0/F)."""
    src = _issues(tmp_path / "h.json", "coordination/model-health-check", _untyped(300))
    assert report.main([str(src)]) == 0
    out = capsys.readouterr().out
    assert "Score 98.0/100" in out and "grade A" in out
    assert report.main([str(src), "--score-mode", "issue"]) == 0
    assert "Score 0.0/100 (grade F, issue mode)" in capsys.readouterr().out


def test_report_density_score_needs_element_count(report, tmp_path, capsys):
    src = _issues(tmp_path / "h.json", "coordination/model-health-check", _untyped(50))
    assert report.main([str(src), "--score-mode", "density"]) == 2
    assert "--elements" in capsys.readouterr().err
    # 50 minor (2 each) on 5000 elements = 100 points per 5000 = 2 per 100 elements
    assert report.main([str(src), "--score-mode", "density", "--elements", "5000"]) == 0
    assert "Score 98.0/100" in capsys.readouterr().out


def test_report_markdown_lists_patterns(report, tmp_path):
    src = _issues(tmp_path / "h.json", "coordination/model-health-check", _untyped(12))
    md = tmp_path / "r.md"
    assert report.main([str(src), "--md", str(md)]) == 0
    text = md.read_text(encoding="utf-8")
    assert "## Patterns" in text and "| 12 |" in text and "H07" in text


# --------------------------------------------------------------------------- ids-validation
@pytest.fixture(scope="module")
def ids_validate():
    return load_script(f"{SKILLS}/ids-validation/scripts/ids_validate.py")


def test_ids_validate_keeps_the_model_alive(ids_validate, sample_ifc):
    """IfcTester keeps entity instances, not the file. With IfcOpenShell 0.9 an entity whose
    file was garbage-collected crashes the HTML and BCF reporters (access violation in
    get_type), so validate() must hand the model back for the caller to hold."""
    import gc

    import ifcopenshell

    ids = PLUGINS / "coordination/skills/ids-validation/assets/sample-requirements.ids"
    specs, results, model = ids_validate.validate(ids, sample_ifc)
    gc.collect()
    assert isinstance(model, ifcopenshell.file)
    entity = specs.specifications[0].applicable_entities[0]
    assert entity.wrapped_data.file_pointer() == model.wrapped_data.file_pointer()
    assert results["total_specifications"] == 3


# --------------------------------------------------------------------------- clash-detection
@pytest.fixture(scope="module")
def clash():
    return load_script(f"{SKILLS}/clash-detection/scripts/ifc_clash.py")


def _add_shapeless_wall(path: Path) -> None:
    import ifcopenshell
    import ifcopenshell.api

    model = ifcopenshell.open(str(path))
    context = model.by_type("IfcGeometricRepresentationContext")[0]
    rep = model.createIfcShapeRepresentation(
        context, "Body", "PointCloud", [model.createIfcCartesianPoint((0.0, 0.0, 0.0))]
    )
    wall = ifcopenshell.api.run("root.create_entity", model, ifc_class="IfcWall", name="EMPTY")
    wall.Representation = model.createIfcProductDefinitionShape(None, None, [rep])
    model.write(str(path))


def test_clash_reports_elements_that_were_not_tested(clash, sample_ifc_copy, tmp_path, capsys):
    """An element without a triangulated shape is not tested; say so instead of 'no clash'."""
    _add_shapeless_wall(sample_ifc_copy)
    out = tmp_path / "c.json"
    clash.main(
        [
            str(sample_ifc_copy),
            "--a",
            "IfcWall",
            "--b",
            "IfcDuctSegment",
            "--format",
            "issues",
            "--output",
            str(out),
        ]
    )
    err = capsys.readouterr().err
    assert "tested 5 of 6" in err and "EMPTY" in err
    coverage = json.loads(out.read_text(encoding="utf-8"))["coverage"][0]
    assert coverage["selected"] == 6 and coverage["tested"] == 5
    assert [e["name"] for e in coverage["untested"]] == ["EMPTY"]


def test_clash_include_spaces(clash, sample_ifc, tmp_path, capsys):
    """IfcSpace is skipped by default; access or maintenance zones exported as spaces need the flag."""
    args = [
        str(sample_ifc),
        "--mode",
        "clearance",
        "--clearance",
        "0.05",
        "--a",
        "IfcSpace",
        "--b",
        "IfcColumn",
        "--format",
        "json",
    ]
    assert clash.main(args) == 1
    assert "skipped" in capsys.readouterr().err
    out = tmp_path / "s.json"
    assert clash.main([*args, "--include-spaces", "--output", str(out)]) == 1
    results = json.loads(out.read_text(encoding="utf-8"))
    assert results and {r["a"]["ifc_class"] for r in results} == {"IfcSpace"}


@pytest.fixture(scope="module")
def federation():
    return load_script(f"{SKILLS}/clash-detection/scripts/federation_check.py")


def _shifted(src: Path, dst: Path, site_dx: float = 0.0, storey: str | None = None, dz: float = 0.0) -> Path:
    import ifcopenshell

    model = ifcopenshell.open(str(src))
    if site_dx:  # move every root placement: the whole model shifts (another origin)
        for placement in model.by_type("IfcLocalPlacement"):
            if placement.PlacementRelTo is None:
                loc = placement.RelativePlacement.Location
                x, y, z = (list(loc.Coordinates) + [0.0])[:3]
                placement.RelativePlacement.Location = model.createIfcCartesianPoint((x + site_dx, y, z))
    if storey:
        s = next(s for s in model.by_type("IfcBuildingStorey") if s.Name == storey)
        loc = s.ObjectPlacement.RelativePlacement.Location
        x, y, z = (list(loc.Coordinates) + [0.0])[:3]
        s.ObjectPlacement.RelativePlacement.Location = model.createIfcCartesianPoint((x, y, z + dz))
    model.write(str(dst))
    return dst


def test_federation_aligned_models_pass(federation, sample_ifc, tmp_path, capsys):
    copy = _shifted(sample_ifc, tmp_path / "copy.ifc")
    assert federation.main([str(sample_ifc), str(copy)]) == 0
    assert "OK" in capsys.readouterr().out


def test_federation_finds_shifted_origin_and_storey(federation, sample_ifc, tmp_path):
    moved = _shifted(sample_ifc, tmp_path / "MEP.ifc", site_dx=5000.0)
    level = _shifted(sample_ifc, tmp_path / "STR.ifc", storey="Level 2", dz=0.05)
    out = tmp_path / "fed.json"
    assert (
        federation.main([str(sample_ifc), str(moved), str(level), "--format", "issues", "-o", str(out)]) == 1
    )
    issues = json.loads(out.read_text(encoding="utf-8"))["issues"]
    checks = sorted(i["data"]["check"] for i in issues)
    assert checks == ["F03", "F04"]
    assert all(i["data"]["key"] for i in issues)
    assert "5000.0 m apart" in next(i["title"] for i in issues if i["data"]["check"] == "F03")


def test_federation_needs_two_models(federation, sample_ifc, tmp_path):
    assert federation.main([str(sample_ifc)]) == 2
    assert federation.main([str(sample_ifc), str(tmp_path / "missing.ifc")]) == 2


# --------------------------------------------------------------------------- rfi-writer
@pytest.fixture(scope="module")
def rfi_stats():
    return load_script(f"{SKILLS}/rfi-writer/scripts/rfi_log_stats.py")


RFI_HEADER = "id,title,addressed_to,date_raised,required_by,response_period_days,date_answered,status\n"


def test_rfi_stats_overdue_and_response_times(rfi_stats, tmp_path, capsys):
    log = tmp_path / "rfi-log.csv"
    log.write_text(
        RFI_HEADER
        + "R1,a,STR,2026-12-01,2026-12-20,7,,Open\n"  # period ends 12-08: overdue 9 days
        + "R2,b,STR,2026-12-01,,,2026-12-05,Closed\n"
        + "R3,c,ARC,2026-12-10,2026-12-30,,2026-12-16,Closed - change\n"
        + "R4,d,ARC,2026-12-15,2026-12-30,,,Open\n"
        + "R5,e,ARC,2026-12-01,,,,Draft\n",
        encoding="utf-16",
    )
    assert rfi_stats.main([str(log), "--today", "2026-12-17", "--format", "json"]) == 1
    result = json.loads(capsys.readouterr().out)
    assert [i["id"] for i in result["overdue"]] == ["R1"] and result["overdue"][0]["days_late"] == 9
    assert result["rfis"] == 4 and result["open"] == 2
    assert result["response_by_addressee"]["STR"]["mean_days"] == 4
    assert result["change_rate_percent"] == 50.0


def test_rfi_stats_template_and_bad_input(rfi_stats, tmp_path, capsys):
    template = PLUGINS / "coordination/skills/rfi-writer/assets/rfi-log.csv"
    assert rfi_stats.main([str(template), "--today", "2026-12-05"]) == 0
    assert "1 open" in capsys.readouterr().out
    bad = tmp_path / "bad.csv"
    bad.write_text(RFI_HEADER + "R1,a,STR,01/12/2026,,,,Open\n", encoding="utf-8")
    assert rfi_stats.main([str(bad)]) == 2
    assert "error:" in capsys.readouterr().err
