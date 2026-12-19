"""Edge cases for the QA, meeting, RFI and transmittal scripts of the coordination plugin (v0.10.1 review)."""

from __future__ import annotations

import csv
import json
from pathlib import Path

import pytest
from conftest import PLUGINS, load_script

SKILLS = "plugins/coordination/skills"
tracker = load_script(f"{SKILLS}/coordination-meeting/scripts/update_tracker.py")
rfi = load_script(f"{SKILLS}/rfi-writer/scripts/rfi_log_stats.py")
issue_set = load_script(f"{SKILLS}/transmittal/scripts/check_issue_set.py")
completeness = load_script(f"{SKILLS}/parameter-completeness/scripts/check_completeness.py")
report = load_script(f"{SKILLS}/qaqc-report/scripts/build_report.py")
health = load_script(f"{SKILLS}/model-health-check/scripts/model_health.py")
names = load_script(f"{SKILLS}/naming-convention-check/scripts/check_names.py")
diff = load_script(f"{SKILLS}/model-diff/scripts/ifc_diff.py")


# --------------------------------------------------------------------------- update_tracker.py
def _run(path: Path, issues: list[dict], coverage: list | None = None) -> str:
    doc = {"schema": "bim-skills/issues@1", "models": ["m.ifc"], "issues": issues}
    if coverage is not None:
        doc["coverage"] = [c if isinstance(c, dict) else {"test": c, "tested": 1} for c in coverage]
    path.write_text(json.dumps(doc), encoding="utf-8")
    return str(path)


def _group(members: list[str], key: str = "g", test: str = "01 A") -> dict:
    data = {"key": key, "test": test, "member_keys": members}
    return {"id": "CG-0001", "title": f"{len(members)} clashes", "status": "open", "data": data}


def _rows(path: Path) -> list[dict[str, str]]:
    with open(path, encoding="utf-8") as fh:
        return list(csv.DictReader(fh))


def _save(path: Path, rows: list[dict[str, str]], encoding: str = "utf-8") -> None:
    with open(path, "w", newline="", encoding=encoding) as fh:
        writer = csv.DictWriter(fh, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


def _update(csv_path: Path, run: str, date: str) -> int:
    return tracker.main([str(csv_path), run, "--date", date, "--in-place", "--no-history"])


def test_tracker_closes_a_row_of_two_tests_when_both_ran(tmp_path, capsys):
    path = tmp_path / "t.csv"
    _update(path, _run(tmp_path / "1.json", [_group(["a", "b"], test="01 A; 02 B")]), "2026-12-01")
    assert _update(path, _run(tmp_path / "2.json", [], ["01 A", "02 B"]), "2026-12-08") == 0
    assert _rows(path)[0]["status"] == "resolved"
    assert "not run" not in capsys.readouterr().err


def test_tracker_approved_group_reopens_when_new_clashes_join(tmp_path, capsys):
    path = tmp_path / "t.csv"
    _update(path, _run(tmp_path / "1.json", [_group(["a", "b"])]), "2026-12-01")
    rows = _rows(path)
    rows[0].update(status="approved", decision="agreed openings for 2 ducts")
    _save(path, rows)
    # Same members, then fewer members: the decision holds.
    for n, members in enumerate((["a", "b"], ["a"])):
        _update(path, _run(tmp_path / "2.json", [_group(members)]), f"2026-12-0{n + 2}")
        assert _rows(path)[0]["status"] == "approved"
    capsys.readouterr()
    _update(path, _run(tmp_path / "3.json", [_group(["a", "b", "c", "d"])]), "2026-12-08")
    row = _rows(path)[0]
    captured = capsys.readouterr()
    assert row["status"] == "open" and row["closed"] == ""
    assert "2 new clash(es)" in row["notes"] and row["decision"] == "agreed openings for 2 ducts"
    assert "1 reopened" in captured.out and "approved" in captured.err
    # Approving the larger group again holds for the four members.
    row["status"] = "approved"
    _save(path, [row])
    _update(path, _run(tmp_path / "4.json", [_group(["a", "b", "c", "d"])]), "2026-12-15")
    assert _rows(path)[0]["status"] == "approved"


def test_tracker_approved_group_of_an_older_tracker_warns(tmp_path, capsys):
    path = tmp_path / "t.csv"
    _update(path, _run(tmp_path / "1.json", [_group(["a", "b"])]), "2026-12-01")
    rows = _rows(path)
    rows[0].update(status="approved")
    for row in rows:
        row.pop("member_keys", None)  # written before the column existed
    _save(path, rows)
    capsys.readouterr()
    _update(path, _run(tmp_path / "2.json", [_group(["a", "b", "c"])]), "2026-12-08")
    assert _rows(path)[0]["status"] == "approved"
    assert "cannot tell" in capsys.readouterr().err


def test_tracker_test_with_nothing_tested_closes_nothing(tmp_path):
    path = tmp_path / "t.csv"
    _update(path, _run(tmp_path / "1.json", [_group(["a", "b"])]), "2026-12-01")
    _update(path, _run(tmp_path / "2.json", [], [{"test": "01 A", "selected": 3, "tested": 0}]), "2026-12-08")
    assert _rows(path)[0]["status"] == "open"


def test_tracker_names_bad_dates_and_statuses_and_keeps_extra_columns(tmp_path, capsys):
    path = tmp_path / "t.csv"
    _update(path, _run(tmp_path / "1.json", [_group(["a"])]), "2026-12-01")
    row = _rows(path)[0] | {"due": "05/12/2026", "status": "Wartet auf Prüfung", "cost code": "X1"}
    _save(path, [row], encoding="cp1252")  # saved by a spreadsheet program
    assert _update(path, _run(tmp_path / "2.json", [_group(["a"])]), "2026-12-08") == 1
    err = capsys.readouterr().err
    assert "05/12/2026" in err and "Wartet auf Prüfung" in err
    after = _rows(path)[0]
    assert after["cost code"] == "X1" and after["due"] == "05/12/2026"


def test_tracker_rejects_duplicate_keys_and_unreadable_run(tmp_path, capsys):
    path = tmp_path / "t.csv"
    _update(path, _run(tmp_path / "1.json", [_group(["a"])]), "2026-12-01")
    _save(path, _rows(path) * 2)
    before = path.read_bytes()
    assert _update(path, _run(tmp_path / "2.json", [_group(["a"])]), "2026-12-08") == 2
    assert "'g'" in capsys.readouterr().err and path.read_bytes() == before
    bad = tmp_path / "bad.json"
    bad.write_bytes(b'{"schema": "\xff"}')
    assert _update(tmp_path / "n.csv", str(bad), "2026-12-08") == 2


# --------------------------------------------------------------------------- rfi_log_stats.py
RFI = "id,addressed_to,date_raised,required_by,response_period_days,date_answered,status\n"


def _log(tmp_path: Path, rows: str) -> str:
    path = tmp_path / "log.csv"
    path.write_text(RFI + rows, encoding="utf-8")
    return str(path)


def _stats(capsys, code: int, *args: str) -> dict:
    assert rfi.main([*args, "--today", "2026-12-17", "--format", "json"]) == code
    return json.loads(capsys.readouterr().out)


def test_rfi_unknown_status_counts_as_open_and_is_reported(tmp_path, capsys):
    log = _log(tmp_path, "R1,STR,2026-01-01,2026-01-10,,,Sent\nR2,STR,2026-12-16,2026-12-30,,,Awaiting\n")
    result = _stats(capsys, 1, log)
    assert result["open"] == 2 and [i["id"] for i in result["overdue"]] == ["R1"]
    assert any("Sent" in p for p in result["problems"])
    # Not overdue, but the label is still a finding.
    log = _log(tmp_path, "R2,STR,2026-12-16,2026-12-30,,,Awaiting\n")
    assert len(_stats(capsys, 1, log)["problems"]) == 1


def test_rfi_answer_before_raised_and_duplicate_id(tmp_path, capsys):
    log = _log(
        tmp_path,
        "R1,STR,2026-02-01,,,2026-01-01,Closed\n"
        "R2,STR,2026-02-01,,,2026-02-05,Closed\n"
        "R2,STR,2026-02-01,,,2026-02-05,Closed\n"
        ",STR,2026-02-01,,,,Open\n",
    )
    result = _stats(capsys, 1, log)
    assert result["response_by_addressee"]["STR"]["mean_days"] == 4
    text = " ".join(result["problems"])
    assert "before date_raised" in text and "R2" in text and "no id" in text


def test_rfi_status_dash_variants_and_missing_answer_dates(tmp_path, capsys):
    log = _log(
        tmp_path,
        "R1,STR,2026-12-01,,,2026-12-03,Closed \u2013 Change\nR2,STR,2026-12-01,,,,Closed\n"
        "R3,STR,2026-12-01,,,,Open\n",
    )
    result = _stats(capsys, 0, log)
    assert result["change_rate_percent"] == 100.0 and not result["problems"]
    notes = " ".join(result["notes"])
    assert "R2" in notes and "R3" in notes  # closed without a date; open without a due date


# --------------------------------------------------------------------------- check_issue_set.py
def _folder(tmp_path: Path, *files: str) -> str:
    folder = tmp_path / "issue"
    folder.mkdir(exist_ok=True)
    for name in files:
        (folder / name).write_text("x", encoding="utf-8")
    return str(folder)


def test_issue_set_accepts_iso_names_without_revision(tmp_path, capsys):
    folder = _folder(tmp_path, "PRJ01-ABC-ZZ-01-DR-A-0001.pdf", "PRJ01-ABC-ZZ-ZZ-M3-A-0001.ifc")
    register = str(PLUGINS / "coordination/skills/transmittal/assets/document-register.csv")
    assert issue_set.main([folder, register]) == 0
    captured = capsys.readouterr()
    assert "2 file name(s) carry no revision" in captured.err
    assert issue_set.main([folder, register, "--require-revision"]) == 1
    assert "revision missing in file name" in capsys.readouterr().out


def test_issue_set_duplicate_register_lines(tmp_path, capsys):
    folder = _folder(tmp_path, "PRJ-0001-P01.pdf", "PRJ-0001-P01.dwg")
    register = tmp_path / "r.csv"
    head = "document_number,revision,format\n"
    # One line per format is one document.
    register.write_text(head + "PRJ-0001,P01,pdf\nPRJ-0001,P01,dwg\n", encoding="utf-8")
    assert issue_set.main([folder, str(register)]) == 0
    capsys.readouterr()
    # Two revisions on the register, or a line without a number, are findings.
    register.write_text(head + "PRJ-0001,P02,pdf\nprj-0001,P01,pdf\n,P01,pdf\n", encoding="utf-8")
    assert issue_set.main([folder, str(register)]) == 1
    out = capsys.readouterr().out
    assert "several register lines" in out and "no document_number" in out


# --------------------------------------------------------------------------- check_completeness.py
def _walls(tmp_path: Path, count: int, unnamed: int) -> str:
    import ifcopenshell
    import ifcopenshell.guid

    f = ifcopenshell.file(schema="IFC4")
    units = f.createIfcUnitAssignment([f.createIfcSIUnit(None, "LENGTHUNIT", None, "METRE")])
    f.createIfcProject(ifcopenshell.guid.new(), Name="P", UnitsInContext=units)
    for n in range(count):
        f.createIfcWall(ifcopenshell.guid.new(), Name=None if n < unnamed else f"W{n}")
    path = tmp_path / "walls.ifc"
    f.write(str(path))
    return str(path)


def _requirements(tmp_path: Path, requirement: dict, **top) -> str:
    path = tmp_path / "req.json"
    path.write_text(json.dumps({"name": "r", "requirements": [requirement], **top}), encoding="utf-8")
    return str(path)


def test_completeness_gate_uses_the_unrounded_percentage(tmp_path, capsys):
    model = _walls(tmp_path, 2500, 1)
    req = _requirements(tmp_path, {"ifc_class": "IfcWall", "attributes": ["Name"]})
    assert completeness.main([model, "--requirements", req, "--min-percent", "100"]) == 1
    out = capsys.readouterr().out
    assert "99.9%  (2499/2500" in out and "Name: 99.9% filled" in out
    assert completeness.main([model, "--requirements", req, "--min-percent", "99.96"]) == 0


def test_completeness_unknown_keys_are_input_errors(tmp_path, capsys):
    model = _walls(tmp_path, 1, 0)
    prop = {"pset": "Pset_WallCommon", "name": "FireRating", "alowed": ["REI 60"]}
    req = _requirements(tmp_path, {"ifc_class": "IfcWall", "properties": [prop]})
    assert completeness.main([model, "--requirements", req]) == 2
    assert "alowed" in capsys.readouterr().err
    req = _requirements(tmp_path, {"ifc_class": "IfcWall", "atributes": ["Name"]})
    assert completeness.main([model, "--requirements", req]) == 2


def test_completeness_same_property_at_two_levels(tmp_path, capsys):
    model = _walls(tmp_path, 1, 0)
    props = [{"pset": "P", "name": "X", "level": level} for level in ("occurrence", "type")]
    req = _requirements(tmp_path, {"ifc_class": "IfcWall", "properties": props})
    completeness.main([model, "--requirements", req, "--format", "json"])
    assert len(json.loads(capsys.readouterr().out)["classes"][0]["fields"]) == 2


# --------------------------------------------------------------------------- check_names.py
def test_naming_unknown_rule_key_is_an_input_error(tmp_path, capsys):
    model = _walls(tmp_path, 1, 0)
    rules = tmp_path / "rules.json"
    rule = {"ifc_class": "IfcWall", "pattern": "W.*", "atribute": "Tag"}
    rules.write_text(json.dumps({"rules": [rule]}), encoding="utf-8")
    assert names.main([model, "--rules", str(rules)]) == 2
    assert "atribute" in capsys.readouterr().err


# --------------------------------------------------------------------------- skipped checks in the report
def test_report_names_skipped_checks(sample_ifc, tmp_path, capsys):
    out = tmp_path / "h.json"
    health.main([str(sample_ifc), "--no-geometry", "--no-validate", "--format", "issues", "-o", str(out)])
    skipped = json.loads(out.read_text(encoding="utf-8"))["skipped_checks"]
    assert [s["check"] for s in skipped] == ["H05", "H11", "H12", "H13"]
    files = {k: tmp_path / f"r.{k}" for k in ("md", "html", "json")}
    assert (
        report.main(
            [str(out), "--md", str(files["md"]), "--html", str(files["html"]), "--merged", str(files["json"])]
        )
        == 0
    )
    assert "4 check(s) not run" in capsys.readouterr().out
    for path in files.values():
        assert "H11" in path.read_text(encoding="utf-8")


def test_report_names_elements_a_clash_run_did_not_test(tmp_path):
    src = tmp_path / "c.json"
    doc = {"schema": "bim-skills/issues@1", "source": "clash", "issues": []}
    doc["coverage"] = [{"test": "01 STR", "selected": 5, "tested": 3, "untested": []}]
    src.write_text(json.dumps(doc), encoding="utf-8")
    md = tmp_path / "r.md"
    report.main([str(src), "--md", str(md)])
    assert "tested 3 of 5" in md.read_text(encoding="utf-8")


def test_report_unknown_labels_and_empty_input(tmp_path, capsys):
    def write(name: str, issue: dict, source: str = "x") -> str:
        path = tmp_path / name
        doc = {"schema": "bim-skills/issues@1", "source": source, "issues": [issue]}
        path.write_text(json.dumps(doc), encoding="utf-8")
        return str(path)

    assert report.main([write("a.json", {"id": "A", "title": "t", "severity": "blocker"})]) == 2
    assert "blocker" in capsys.readouterr().err
    waiting = write("b.json", {"id": "A", "title": "t", "severity": "Major", "status": "waiting"})
    assert report.main([waiting, "--fail-on", "major"]) == 1  # unknown status counts as open
    assert "waiting" in capsys.readouterr().err
    # The same file twice is read once; only report output as input is not a score of 100.
    assert report.main([waiting, waiting, "--score-mode", "issue"]) == 0
    assert "Score 95.0" in capsys.readouterr().out
    assert report.main([write("m.json", {"id": "A"}, "coordination/qaqc-report")]) == 2


# --------------------------------------------------------------------------- model_health.py
def _storey_model(tmp_path: Path, buildings: int, storeys: int = 1, name: str = "b.ifc") -> Path:
    import ifcopenshell
    import ifcopenshell.api

    f = ifcopenshell.file(schema="IFC4")
    run = ifcopenshell.api.run
    project = run("root.create_entity", f, ifc_class="IfcProject", name="P")
    run("unit.assign_unit", f, units=[run("unit.add_si_unit", f, unit_type="LENGTHUNIT")])
    for b in range(buildings):
        building = run("root.create_entity", f, ifc_class="IfcBuilding", name=f"B{b}")
        run("aggregate.assign_object", f, products=[building], relating_object=project)
        for _ in range(storeys):
            storey = run("root.create_entity", f, ifc_class="IfcBuildingStorey", name="Level 1")
            storey.Elevation = 0.0
            run("aggregate.assign_object", f, products=[storey], relating_object=building)
    path = tmp_path / name
    f.write(str(path))
    return path


def _check(path: Path, cid: str) -> dict:
    result = health.run_checks(path, validate=False, use_geometry=False)
    return next(c for c in result["checks"] if c["id"] == cid)


def test_health_storeys_are_compared_per_building(tmp_path):
    assert _check(_storey_model(tmp_path, 2), "H14")["status"] == "pass"
    assert _check(_storey_model(tmp_path, 1, storeys=2), "H14")["count"] == 2


def test_health_model_without_elements_does_not_pass_element_checks(tmp_path):
    assert _check(_storey_model(tmp_path, 1), "H04")["status"] == "skipped"


# --------------------------------------------------------------------------- ifc_diff.py
@pytest.mark.parametrize("flags", [[], ["--geometry"]])
def test_diff_reports_lost_geometry(sample_ifc, sample_ifc_copy, capsys, flags):
    import ifcopenshell

    model = ifcopenshell.open(str(sample_ifc_copy))
    model.by_type("IfcBeam")[0].Representation = None
    model.write(str(sample_ifc_copy))
    assert diff.main([str(sample_ifc), str(sample_ifc_copy), "--format", "json", *flags]) == 1
    changed = json.loads(capsys.readouterr().out)["changed"]
    assert [c["field"] for e in changed for c in e["changes"]] == ["representation"]


def test_diff_geometry_that_stops_producing_a_shape(sample_ifc, capsys):
    old = {"a": {"guid": "a", "class": "IfcBeam", "origin": None, "bbox_size": [1.0, 1.0, 1.0]}}
    new = {"a": {"guid": "a", "class": "IfcBeam", "origin": None, "bbox_size": None}}
    changes = diff.diff(old, new, 0.001)["changed"][0]["changes"]
    assert changes == [{"field": "bbox_size", "old": [1.0, 1.0, 1.0], "new": None}]


def test_diff_duplicate_guids_are_named(tmp_path, capsys):
    import ifcopenshell

    path = tmp_path / "w.ifc"
    model = ifcopenshell.open(_walls(tmp_path, 2, 0))
    first, second = model.by_type("IfcWall")
    second.GlobalId = first.GlobalId
    model.write(str(path))
    assert diff.main([str(path), str(path)]) == 1
    assert first.GlobalId in capsys.readouterr().err
