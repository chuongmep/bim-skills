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


def _with_map_conversion(src: Path, dst: Path, scale: float, crs: str = "EPSG:25832") -> Path:
    """Add the same map conversion to a model, using its own project unit scale."""
    import math

    import ifcopenshell

    model = ifcopenshell.open(str(src))
    ctx = model.by_type("IfcGeometricRepresentationContext")[0]
    map_unit = model.createIfcSIUnit(UnitType="LENGTHUNIT", Name="METRE")
    model.createIfcMapConversion(
        SourceCRS=ctx,
        TargetCRS=model.createIfcProjectedCRS(Name=crs, MapUnit=map_unit),
        Eastings=580_000.0,
        Northings=1_200_000.0,
        OrthogonalHeight=5.0,
        XAxisAbscissa=math.cos(0.1),
        XAxisOrdinate=math.sin(0.1),
        Scale=scale,
    )
    model.write(str(dst))
    return dst


def test_federation_compares_effective_scale_and_crs(federation, sample_ifc, sample_ifc_mm, tmp_path, capsys):
    # Same georeference in a metre model (Scale 1.0) and a millimetre model (Scale 0.001):
    # both effective scales are 1.0, so F02 must not report a critical mismatch.
    a = _with_map_conversion(sample_ifc, tmp_path / "arch-m.ifc", 1.0)
    b = _with_map_conversion(sample_ifc_mm, tmp_path / "str-mm.ifc", 0.001)
    assert federation.main([str(a), str(b), "--format", "json"]) == 0, capsys.readouterr().out
    capsys.readouterr()
    # A different CRS with the same numbers is not the same georeference.
    c = _with_map_conversion(sample_ifc_mm, tmp_path / "str-mm-other-crs.ifc", 0.001, crs="EPSG:25833")
    assert federation.main([str(a), str(c), "--format", "json"]) == 1
    findings = json.loads(capsys.readouterr().out)["findings"]
    assert [f["check"] for f in findings] == ["F02"]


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


# --------------------------------------------------------------------------- clash-matrix
MATRIX = PLUGINS / "coordination/skills/clash-matrix/assets/clash-matrix.json"


def test_matrix_tests_services_through_fire_rated_walls(clash, sample_ifc):
    """Openings and firestopping come from MEP x wall hits; the template must test them."""
    import ifcopenshell
    import ifcopenshell.util.selector as sel

    raw = json.loads(MATRIX.read_text(encoding="utf-8"))
    test15 = next(t for t in raw["tests"] if t["name"].startswith("15"))
    assert test15["mode"] == "intersection" and test15.get("enabled", True)
    walls = sel.filter_elements(ifcopenshell.open(str(sample_ifc)), test15["a"]["query"])
    assert {w.Name for w in walls} == {"WAL-EXT-200-01", "WAL-EXT-200-02", "Wall"}  # FireRating set
    zones = next(t for t in raw["tests"] if t["name"].startswith("16"))
    assert zones["enabled"] is False and zones["mode"] == "intersection"
    names = [t.name for t in clash.load_config(MATRIX)]
    assert any(n.startswith("15") for n in names) and not any(n.startswith("16") for n in names)


def test_matrix_to_table(tmp_path, capsys):
    table = load_script(f"{SKILLS}/clash-matrix/scripts/matrix_to_table.py")
    assert table.main([str(MATRIX), "--enabled-only"]) == 0
    out = capsys.readouterr().out
    assert "| 01 STR x HVAC (hard) | H 10 |" in out and "| C 50 |" in out and "| S 1 |" in out
    assert "11 STR x PLU" not in out
    bad = tmp_path / "bad.json"
    bad.write_text("[]", encoding="utf-8")
    assert table.main([str(bad)]) == 2


# --------------------------------------------------------------------------- clash-triage
@pytest.fixture(scope="module")
def triage():
    return load_script(f"{SKILLS}/clash-triage/scripts/triage_clashes.py")


def _clash(
    cls_a: str, cls_b: str, distance: float, mode: str = "intersection", test: str = "t", **extra
) -> dict:
    return {
        "id": f"CL-{cls_a}-{cls_b}-{distance}",
        "title": "x",
        "category": "clash",
        "severity": "major",
        "status": "open",
        "location": [0.0, 0.0, 0.0],
        "elements": [
            {"guid": f"A{cls_a}{distance}", "ifc_class": cls_a, "name": "a", "model": "m.ifc"},
            {"guid": f"B{cls_b}{distance}", "ifc_class": cls_b, "name": "b", "model": "m.ifc"},
        ],
        "data": {"mode": mode, "distance": distance, "test": test, **extra},
    }


def _doc(*issues: dict) -> dict:
    return {"schema": "bim-skills/issues@1", "source": "x", "models": ["m.ifc"], "issues": list(issues)}


def test_triage_shallow_hit_on_primary_structure_goes_to_structural_review(triage):
    rules = triage.load_rules(None)
    out = triage.triage(_doc(_clash("IfcBeam", "IfcPipeSegment", 0.012)), rules, "none", 5, 3)
    issue = out["issues"][0]
    assert issue["severity"] == "major"  # depth alone says minor
    assert issue["data"]["structural_review"] is True and "STR-review" in issue["labels"]
    assert issue["data"]["discipline"] == "PLU"  # the pipe still moves
    plain = triage.triage(_doc(_clash("IfcSlab", "IfcPipeSegment", 0.012)), rules, "none", 5, 3)
    assert plain["issues"][0]["severity"] == "minor" and not plain["issues"][0]["data"]["structural_review"]


def test_triage_severity_per_test_overrides_clearance_default(triage, tmp_path):
    rules_file = tmp_path / "rules.json"
    rules_file.write_text(json.dumps({"test_severity": {"13 HVAC x ELE*": "major"}}), encoding="utf-8")
    rules = triage.load_rules(rules_file)
    doc = _doc(
        _clash(
            "IfcDuctSegment", "IfcCableCarrierSegment", 0.02, "clearance", "13 HVAC x ELE (clearance 50 mm)"
        ),
        _clash("IfcDuctSegment", "IfcPipeSegment", 0.02, "clearance", "12 HVAC x PLU/DRN"),
    )
    sev = {i["data"]["test"]: i["severity"] for i in triage.triage(doc, rules, "none", 5, 3)["issues"]}
    assert sev == {"13 HVAC x ELE (clearance 50 mm)": "major", "12 HVAC x PLU/DRN": "minor"}
    bad = tmp_path / "bad.json"
    bad.write_text(json.dumps({"test_severity": {"x": "urgent"}}), encoding="utf-8")
    with pytest.raises(triage.RulesError):
        triage.load_rules(bad)


def test_triage_keeps_people_apart_from_disciplines(triage):
    """assigned_to from Navisworks is a person; the summary groups by data.discipline."""
    issue = _clash("IfcBeam", "IfcDuctSegment", 0.2)
    issue["assigned_to"] = "MEP Coordinator"
    out = triage.triage(_doc(issue), triage.load_rules(None), "none", 5, 3)
    got = out["issues"][0]
    assert got["assigned_to"] == "MEP Coordinator" and got["data"]["discipline"] == "HVAC"
    table = triage.summary_table(out)
    assert table.splitlines()[2].startswith("HVAC")


def test_triage_locate_adds_storey(triage, clash, sample_ifc, tmp_path):
    clashes = tmp_path / "c.json"
    clash.main(
        [
            str(sample_ifc),
            "--a",
            "IfcBeam",
            "--b",
            "IfcDuctSegment",
            "--format",
            "issues",
            "--output",
            str(clashes),
        ]
    )
    out = tmp_path / "t.json"
    assert triage.main([str(clashes), "--locate", str(sample_ifc), "--output", str(out)]) == 1
    doc = json.loads(out.read_text(encoding="utf-8"))
    assert doc["coverage"][0]["tested"] == 2  # passed through for update_tracker.py
    issue = doc["issues"][0]
    assert issue["data"]["area"].startswith("Level")
    assert triage.main([str(clashes), "--locate", str(tmp_path / "nope.ifc")]) == 2


# --------------------------------------------------------------------------- coordination-meeting
@pytest.fixture(scope="module")
def tracker_tool():
    return load_script(f"{SKILLS}/coordination-meeting/scripts/update_tracker.py")


def _run_file(
    path: Path, pairs: list[tuple[str, str]], models: list[str], coverage: list[str] | None = None
) -> Path:
    issues = [
        {
            "id": f"CG-{n:04d}",
            "title": k,
            "category": "clash",
            "severity": "major",
            "status": "open",
            "data": {"key": k, "test": t},
        }
        for n, (k, t) in enumerate(pairs, 1)
    ]
    doc = {"schema": "bim-skills/issues@1", "source": "x", "models": models, "issues": issues}
    if coverage is not None:
        doc["coverage"] = [{"test": t, "selected": 1, "tested": 1, "untested": []} for t in coverage]
    path.write_text(json.dumps(doc), encoding="utf-8")
    return path


def _rows(path: Path) -> dict[str, dict[str, str]]:
    import csv

    with open(path, encoding="utf-8") as fh:
        return {r["key"]: r for r in csv.DictReader(fh)}


def test_tracker_does_not_close_rows_of_tests_that_did_not_run(tracker_tool, tmp_path, capsys):
    tracker = tmp_path / "tracker.csv"
    first = _run_file(tmp_path / "r1.json", [("a", "01"), ("b", "02")], ["A.ifc", "M.ifc"], ["01", "02"])
    assert tracker_tool.main([str(tracker), str(first), "--date", "2026-12-01", "--in-place"]) == 0
    # Round 2 ran only test 01 (coverage says so): b must stay open, a is fixed.
    second = _run_file(tmp_path / "r2.json", [], ["A.ifc", "M.ifc"], ["01"])
    capsys.readouterr()
    assert tracker_tool.main([str(tracker), str(second), "--date", "2026-12-08", "--in-place"]) == 0
    rows = _rows(tracker)
    assert rows["a"]["status"] == "resolved" and rows["b"]["status"] == "open"
    assert "not run" in capsys.readouterr().err
    # Without coverage the old rule applies, with a warning naming the missing test.
    third = _run_file(tmp_path / "r3.json", [("c", "01")], ["A.ifc", "M.ifc"])
    assert tracker_tool.main([str(tracker), str(third), "--date", "2026-12-15", "--in-place"]) == 0
    assert _rows(tracker)["b"]["status"] == "resolved"
    assert "'02'" in capsys.readouterr().err
    # --tests declares the tests that ran explicitly.
    tracker2 = tmp_path / "t2.csv"
    tracker_tool.main([str(tracker2), str(first), "--date", "2026-12-01", "--in-place"])
    tracker_tool.main([str(tracker2), str(third), "--date", "2026-12-08", "--in-place", "--tests", "01"])
    assert _rows(tracker2)["b"]["status"] == "open"


def test_tracker_warns_when_fewer_models_and_ignores_example_rows(tracker_tool, tmp_path, capsys):
    tracker = tmp_path / "tracker.csv"
    tracker.write_text(
        "id,key,title,test,area,severity,responsible,assigned_to,status,raised,due,closed,decision,bcf_guid,notes\n"
        "CG-0001,3f9a,x,01,,major,HVAC,,open,2026-12-16,,,,,example row: delete before use\n",
        encoding="utf-8",
    )
    run = _run_file(tmp_path / "r1.json", [("a", "01")], ["A.ifc", "M.ifc", "S.ifc"])
    assert tracker_tool.main([str(tracker), str(run), "--date", "2026-12-01", "--in-place"]) == 0
    assert "example row" in capsys.readouterr().err
    assert set(_rows(tracker)) == {"a"}
    fewer = _run_file(tmp_path / "r2.json", [("a", "01")], ["A.ifc"])
    assert tracker_tool.main([str(tracker), str(fewer), "--date", "2026-12-08", "--in-place"]) == 0
    assert "fewer models" in capsys.readouterr().err
    with open(tmp_path / "tracker-history.csv", encoding="utf-8") as fh:
        assert fh.readline().strip().endswith("models,tests")


def test_tracker_asset_has_no_example_rows():
    asset = PLUGINS / "coordination/skills/coordination-meeting/assets/clash-tracker.csv"
    assert len(asset.read_text(encoding="utf-8").strip().splitlines()) == 1


def test_tracker_empty_coverage_closes_nothing(tracker_tool, tmp_path, capsys):
    import csv

    tracker = tmp_path / "tracker.csv"
    first = _run_file(
        tmp_path / "r1.json",
        [("a", "01"), ("b", "02")],
        ["m.ifc"],
        coverage=["01", "02"],
    )
    assert tracker_tool.main([str(tracker), str(first), "--date", "2026-12-01", "--in-place"]) == 0
    # A run where every test was skipped sends coverage: [] (present, but no test ran).
    empty = _run_file(tmp_path / "r2.json", [], ["m.ifc"], coverage=[])
    assert tracker_tool.main([str(tracker), str(empty), "--date", "2026-12-08", "--in-place"]) == 0
    captured = capsys.readouterr()
    assert "coverage lists no tests that ran" in captured.err
    with open(tracker, encoding="utf-8") as fh:
        rows = {r["key"]: r for r in csv.DictReader(fh)}
    assert {k: r["status"] for k, r in rows.items()} == {"a": "open", "b": "open"}
    # A grouped issue spanning two tests keeps the row open when only one test ran.
    tracker2 = tmp_path / "tracker2.csv"
    first2 = _run_file(tmp_path / "g1.json", [("g", "01; 02")], ["m.ifc"], coverage=["01", "02"])
    assert tracker_tool.main([str(tracker2), str(first2), "--date", "2026-12-01", "--in-place"]) == 0
    capsys.readouterr()
    partial = _run_file(tmp_path / "g2.json", [], ["m.ifc"], coverage=["01"])
    assert tracker_tool.main([str(tracker2), str(partial), "--date", "2026-12-08", "--in-place"]) == 0
    assert "not run this time were kept open" in capsys.readouterr().err
    with open(tracker2, encoding="utf-8") as fh:
        assert {r["key"]: r["status"] for r in csv.DictReader(fh)} == {"g": "open"}


# --------------------------------------------------------------------------- model-diff
@pytest.fixture(scope="module")
def ifc_diff():
    return load_script(f"{SKILLS}/model-diff/scripts/ifc_diff.py")


def _regenerate_guids(src: Path, dst: Path) -> Path:
    import ifcopenshell
    import ifcopenshell.guid

    model = ifcopenshell.open(str(src))
    for e in model.by_type("IfcProduct"):
        e.GlobalId = ifcopenshell.guid.new()
    model.write(str(dst))
    return dst


def test_diff_warns_on_guid_churn_and_matches_by_name_and_placement(ifc_diff, sample_ifc, tmp_path, capsys):
    new = _regenerate_guids(sample_ifc, tmp_path / "new.ifc")
    assert ifc_diff.main([str(sample_ifc), str(new), "--format", "json"]) == 1
    captured = capsys.readouterr()
    result = json.loads(captured.out)
    assert result["summary"]["guid_match_percent"] == 0.0
    assert "regenerated GlobalIds" in captured.err
    # Fallback matching: class + name + placement. The duplicated column (same name and
    # place) is ambiguous and stays unmatched; everything else matches, GUID change reported.
    assert ifc_diff.main([str(sample_ifc), str(new), "--format", "json", "--match-by", "name-placement"]) == 1
    result = json.loads(capsys.readouterr().out)
    assert result["match_by"] == "name-placement"
    assert result["summary"]["changed"] >= 1
    assert all(c["field"] == "GlobalId" for e in result["changed"] for c in e["changes"])
    assert result["summary"]["added"] == result["summary"]["removed"] <= 2


def test_diff_detects_rotation_and_summarises_by_class(ifc_diff, sample_ifc, sample_ifc_copy, capsys):
    import ifcopenshell
    import ifcopenshell.api
    import ifcopenshell.util.placement as upl
    import numpy as np

    m = ifcopenshell.open(str(sample_ifc_copy))
    beam = m.by_type("IfcBeam")[0]
    matrix = upl.get_local_placement(beam.ObjectPlacement)
    rot = np.array([[0.0, -1.0, 0.0, 0.0], [1.0, 0.0, 0.0, 0.0], [0.0, 0.0, 1.0, 0.0], [0.0, 0.0, 0.0, 1.0]])
    new = matrix.copy()
    new[:3, :3] = rot[:3, :3] @ matrix[:3, :3]
    ifcopenshell.api.run("geometry.edit_object_placement", m, product=beam, matrix=new, is_si=False)
    m.write(str(sample_ifc_copy))
    assert ifc_diff.main([str(sample_ifc), str(sample_ifc_copy), "--no-psets"]) == 1
    out = capsys.readouterr().out
    assert "rotation" in out and "1.5708" in out
    assert "By class" in out and "IfcBeam" in out


# --------------------------------------------------------------------------- model-health-check
@pytest.fixture(scope="module")
def health():
    return load_script(f"{SKILLS}/model-health-check/scripts/model_health.py")


def test_health_header_and_storey_checks(health, sample_ifc_copy, capsys):
    import ifcopenshell

    model = ifcopenshell.open(str(sample_ifc_copy))
    first, second = model.by_type("IfcBuildingStorey")[:2]
    second.Name = first.Name  # same name twice
    loc = second.ObjectPlacement.RelativePlacement
    loc.Location = model.createIfcCartesianPoint((0.0, 0.0, 0.0))  # same elevation as the first
    model.write(str(sample_ifc_copy))
    result = health.run_checks(sample_ifc_copy, validate=False, use_geometry=False)
    assert result["header"]["originating_system"].startswith("IfcOpenShell")
    assert result["header"]["mvd"]
    h14 = next(c for c in result["checks"] if c["id"] == "H14")
    titles = " ".join(f["title"] for f in h14["findings"])
    assert "same elevation" in titles and "name" in titles
    h15 = next(c for c in result["checks"] if c["id"] == "H15")
    assert h15["status"] in {"pass", "info"}
    assert health.main([str(sample_ifc_copy), "--no-validate", "--no-geometry"]) == 1
    out = capsys.readouterr().out
    assert "Written by" in out and "H14" in out


def test_health_group_by_class(health, sample_ifc, tmp_path):
    out = tmp_path / "g.json"
    health.main([str(sample_ifc), "--no-validate", "--group-by-class", "--format", "issues", "-o", str(out)])
    issues = json.loads(out.read_text(encoding="utf-8"))["issues"]
    h07 = [i for i in issues if i["data"]["check"] == "H07"]
    per_class = {i["elements"][0]["ifc_class"] for i in h07}
    assert len(h07) == len(per_class)  # one issue per class
    assert all(i["data"]["count"] == len(i["elements"]) for i in h07)
    assert all(i["data"]["key"] for i in h07)


# --------------------------------------------------------------------------- parameter-completeness
@pytest.fixture(scope="module")
def completeness():
    return load_script(f"{SKILLS}/parameter-completeness/scripts/check_completeness.py")


def test_completeness_classification_and_occurrence_level(completeness, sample_ifc_copy, tmp_path):
    import ifcopenshell
    import ifcopenshell.api

    model = ifcopenshell.open(str(sample_ifc_copy))
    run = ifcopenshell.api.run
    system = run("classification.add_classification", model, classification="Uniclass 2015")
    walls = sorted(model.by_type("IfcWall"), key=lambda w: w.Name or "")
    run(
        "classification.add_reference",
        model,
        products=[walls[0]],
        identification="Pr_20_93",
        name="x",
        classification=system,
    )
    run(
        "classification.add_reference",
        model,
        products=[walls[1]],
        identification="EF_25_10",
        name="y",
        classification=system,
    )
    model.write(str(sample_ifc_copy))
    req = tmp_path / "req.json"
    req.write_text(
        json.dumps(
            {
                "name": "t",
                "requirements": [
                    {
                        "ifc_class": "IfcWall",
                        "classification": {"system": "Uniclass", "pattern": "^Pr_"},
                        "properties": [
                            {"pset": "Pset_WallCommon", "name": "IsExternal", "level": "occurrence"}
                        ],
                    }
                ],
            }
        ),
        encoding="utf-8",
    )
    result = completeness.evaluate(sample_ifc_copy, json.loads(req.read_text(encoding="utf-8")))
    fields = result["classes"][0]["fields"]
    assert fields["classification[Uniclass]"] == 25.0  # 1 of 4 walls has a Pr_ code
    problems = " ".join(p for g in result["gaps"] for p in g["problems"])
    assert "EF_25_10" in problems and "no Uniclass reference" in problems
    assert "Pset_WallCommon.IsExternal" in fields
    bad = tmp_path / "bad.json"
    bad.write_text(
        json.dumps(
            {
                "requirements": [
                    {"ifc_class": "IfcWall", "properties": [{"pset": "P", "name": "n", "level": "x"}]}
                ]
            }
        ),
        encoding="utf-8",
    )
    assert completeness.main([str(sample_ifc_copy), "--requirements", str(bad)]) == 2


# --------------------------------------------------------------------------- naming-convention-check
@pytest.fixture(scope="module")
def names():
    return load_script(f"{SKILLS}/naming-convention-check/scripts/check_names.py")


def test_naming_rule_on_another_attribute(names, sample_ifc, tmp_path, capsys):
    rules = tmp_path / "rules.json"
    rules.write_text(
        json.dumps(
            {
                "rules": [
                    {
                        "ifc_class": "IfcSpace",
                        "attribute": "LongName",
                        "pattern": "^[A-Z ]+$",
                        "description": "upper case",
                    }
                ]
            }
        ),
        encoding="utf-16",
    )
    out = tmp_path / "n.json"
    assert names.main([str(sample_ifc), "--rules", str(rules), "--format", "issues", "-o", str(out)]) == 1
    issue = json.loads(out.read_text(encoding="utf-8"))["issues"][0]
    assert "LongName 'Office'" in issue["title"]
    rules.write_text(
        json.dumps({"rules": [{"ifc_class": "IfcSpace", "attribute": "Bogus", "pattern": "x"}]}),
        encoding="utf-8",
    )
    assert names.main([str(sample_ifc), "--rules", str(rules)]) == 2
    assert "attribute" in capsys.readouterr().err


# --------------------------------------------------------------------------- transmittal
@pytest.fixture(scope="module")
def issue_set():
    return load_script(f"{SKILLS}/transmittal/scripts/check_issue_set.py")


def test_issue_set_manifest_and_csv(issue_set, tmp_path, capsys):
    import csv
    import hashlib

    folder = tmp_path / "issue"
    folder.mkdir()
    (folder / "PRJ-A-0001-P02.pdf").write_bytes(b"%PDF-1.7 drawing")
    register = tmp_path / "register.csv"
    register.write_text(
        "document_number,revision,status_code,format\nPRJ-A-0001,P02,S2,pdf\n", encoding="cp1252"
    )
    manifest = tmp_path / "manifest.csv"
    assert issue_set.main([str(folder), str(register), "--manifest", str(manifest)]) == 0
    with open(manifest, encoding="utf-8") as fh:
        rows = list(csv.DictReader(fh))
    assert rows[0]["file"] == "PRJ-A-0001-P02.pdf" and rows[0]["bytes"] == "16"
    assert rows[0]["sha256"] == hashlib.sha256(b"%PDF-1.7 drawing").hexdigest()
    assert rows[0]["document_number"] == "PRJ-A-0001"
    capsys.readouterr()
    (folder / "extra.dwg").write_bytes(b"x")
    assert issue_set.main([str(folder), str(register), "--format", "csv"]) == 1
    assert capsys.readouterr().out.splitlines()[0] == "problem,document,file"
