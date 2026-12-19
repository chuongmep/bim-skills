"""Tests for the coordination plugin scripts."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from conftest import PLUGINS, load_script

SKILLS = "plugins/coordination/skills"
MATRIX = PLUGINS / "coordination/skills/clash-matrix/assets/clash-matrix.json"
NW_SAMPLE = PLUGINS / "coordination/skills/navisworks-clash/assets/sample-clash-report.xml"


@pytest.fixture(scope="module")
def clash():
    return load_script(f"{SKILLS}/clash-detection/scripts/ifc_clash.py")


@pytest.fixture(scope="module")
def triage():
    return load_script(f"{SKILLS}/clash-triage/scripts/triage_clashes.py")


@pytest.fixture(scope="module")
def nw():
    return load_script(f"{SKILLS}/navisworks-clash/scripts/navisworks_xml_to_issues.py")


def _run_json(module, argv: list[str], out: Path) -> tuple[int, dict]:
    code = module.main([*argv, "--output", str(out)])
    return code, json.loads(out.read_text(encoding="utf-8"))


# --------------------------------------------------------------------------- ifc_clash.py
def test_beam_duct_hard_clash(clash, sample_ifc, tmp_path):
    code, doc = _run_json(
        clash,
        [str(sample_ifc), "--a", "IfcBeam", "--b", "IfcDuctSegment", "--format", "issues"],
        tmp_path / "out.json",
    )
    assert code == 1
    assert doc["schema"] == "bim-skills/issues@1"
    assert len(doc["issues"]) == 1
    issue = doc["issues"][0]
    names = {e["name"] for e in issue["elements"]}
    assert names == {"BEA-300x500-01", "DUC-400x300-01"}
    assert issue["category"] == "clash"
    assert issue["data"]["distance"] == pytest.approx(0.3, abs=0.01)
    x, y, z = issue["location"]
    assert 4.8 <= x <= 5.2 and 2.5 <= z <= 3.0


def test_duplicates(clash, sample_ifc, tmp_path):
    code, results = _run_json(
        clash, [str(sample_ifc), "--mode", "duplicates", "--format", "json"], tmp_path / "d.json"
    )
    assert code == 1
    assert len(results) == 1
    r = results[0]
    assert r["a"]["ifc_class"] == r["b"]["ifc_class"] == "IfcColumn"
    assert r["a"]["guid"] != r["b"]["guid"]


def test_clearance(clash, sample_ifc, tmp_path):
    code, results = _run_json(
        clash,
        [
            str(sample_ifc),
            "--mode",
            "clearance",
            "--clearance",
            "0.15",
            "--a",
            "IfcDuctSegment",
            "--b",
            "IfcSlab",
            "--format",
            "json",
        ],
        tmp_path / "c.json",
    )
    assert code == 1
    assert results[0]["clash_type"] == "clearance"
    assert results[0]["distance"] == pytest.approx(0.1, abs=0.01)


def test_no_clash_returns_zero(clash, sample_ifc, tmp_path):
    code, results = _run_json(
        clash,
        [str(sample_ifc), "--a", "IfcFurniture", "--b", "IfcDuctSegment", "--format", "json"],
        tmp_path / "n.json",
    )
    assert code == 0 and results == []


def test_matrix_config_runs(clash, sample_ifc, tmp_path):
    code, doc = _run_json(
        clash, [str(sample_ifc), "--config", str(MATRIX), "--format", "issues"], tmp_path / "m.json"
    )
    assert code == 1
    tests = {i["data"]["test"] for i in doc["issues"]}
    assert "01 STR x HVAC (hard)" in tests
    assert "10 Duplicates (all disciplines)" in tests
    # the clearance test must not repeat the beam x duct pair already found as a hard clash
    assert not any(i["data"]["mode"] == "clearance" for i in doc["issues"])


def test_multi_model_with_globs(clash, sample_ifc, tmp_path):
    other = tmp_path / "mep-copy.ifc"
    other.write_bytes(sample_ifc.read_bytes())
    code, results = _run_json(
        clash,
        [
            str(sample_ifc),
            str(other),
            "--a",
            "IfcBeam",
            "--a-models",
            "sample*",
            "--b",
            "IfcDuctSegment",
            "--b-models",
            "mep*",
            "--format",
            "json",
        ],
        tmp_path / "mm.json",
    )
    assert code == 1
    assert len(results) == 1
    assert results[0]["a"]["model"] == "sample-model.ifc"
    assert results[0]["b"]["model"] == "mep-copy.ifc"


def test_bad_inputs(clash, tmp_path):
    assert clash.main([str(tmp_path / "missing.ifc")]) == 2
    bad = tmp_path / "bad.json"
    bad.write_text('{"tests": []}', encoding="utf-8")
    sample = Path(__file__).resolve().parents[1] / "examples" / "sample-model.ifc"
    assert clash.main([str(sample), "--config", str(bad)]) == 2


def test_matrix_template_is_valid_config(clash):
    tests = clash.load_config(MATRIX)
    assert len(tests) == 13
    assert {t.mode for t in tests} == {"intersection", "clearance", "duplicates"}


# --------------------------------------------------------------------------- triage_clashes.py
def test_triage_groups_and_assigns(clash, triage, sample_ifc, tmp_path):
    clashes = tmp_path / "all.json"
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
    code, doc = _run_json(triage, [str(clashes), "--group-by", "none"], tmp_path / "t.json")
    assert code == 1
    issue = doc["issues"][0]
    assert issue["assigned_to"] == "HVAC"  # duct moves, beam stays
    assert issue["severity"] == "critical"  # 300 mm penetration
    assert set(issue["data"]["disciplines"]) == {"STR", "HVAC"}


def test_triage_element_grouping(triage, tmp_path):
    beam = {"guid": "B1", "ifc_class": "IfcBeam", "name": "B1", "model": "s.ifc"}
    ducts = [
        {"guid": f"D{i}", "ifc_class": "IfcDuctSegment", "name": f"D{i}", "model": "m.ifc"} for i in range(3)
    ]
    pipe = {"guid": "P1", "ifc_class": "IfcPipeSegment", "name": "drain-01", "model": "m.ifc"}
    issues = [
        {
            "id": f"CL-{i}",
            "category": "clash",
            "severity": "major",
            "status": "open",
            "location": [i, 0, 0],
            "elements": [beam, d],
            "labels": [],
            "data": {"mode": "intersection", "distance": 0.03},
        }
        for i, d in enumerate(ducts)
    ]
    issues.append(
        {
            "id": "CL-9",
            "category": "clash",
            "severity": "major",
            "status": "open",
            "location": [50, 0, 0],
            "elements": [ducts[0], pipe],
            "labels": [],
            "data": {"mode": "intersection", "distance": 0.2},
        }
    )
    src = tmp_path / "in.json"
    src.write_text(
        json.dumps({"schema": "bim-skills/issues@1", "models": [], "issues": issues}), encoding="utf-8"
    )
    _, doc = _run_json(triage, [str(src)], tmp_path / "g.json")
    sizes = sorted(len(i["data"]["members"]) for i in doc["issues"])
    assert sizes == [1, 3]
    drain = next(i for i in doc["issues"] if i["data"]["members"] == ["CL-9"])
    assert drain["severity"] == "critical"
    assert drain["assigned_to"] == "HVAC"  # DRN (gravity) outranks HVAC, so the duct moves
    _, cells = _run_json(triage, [str(src), "--group-by", "cell", "--cell", "10"], tmp_path / "c.json")
    assert len(cells["issues"]) == 2


def test_triage_group_keeps_test_provenance_and_person(triage, tmp_path):
    beam = {"guid": "B1", "ifc_class": "IfcBeam", "name": "B1", "model": "s.ifc"}
    issues = []
    for i, (person, test) in enumerate(
        (("Alice", "01 STR x HVAC"), ("Alice", "01 STR x HVAC"), ("Bob", "02 STR x PLU"))
    ):
        issues.append(
            {
                "id": f"CL-{i}",
                "title": f"clash {i}",
                "category": "clash",
                "severity": "major",
                "status": "open",
                "location": [i, 0, 0],
                "elements": [
                    beam,
                    {"guid": f"D{i}", "ifc_class": "IfcDuctSegment", "name": f"D{i}", "model": "m.ifc"},
                ],
                "labels": [],
                "assigned_to": person,
                "data": {"mode": "intersection", "test": test, "distance": 0.03},
            }
        )
    src = _write_issues(tmp_path / "in.json", issues)
    _, doc = _run_json(triage, [str(src)], tmp_path / "grouped.json")
    group = next(i for i in doc["issues"] if i["id"].startswith("CG-"))
    assert group["data"]["test"] == "01 STR x HVAC; 02 STR x PLU"
    assert group["data"]["tests"] == ["01 STR x HVAC", "02 STR x PLU"]
    assert group["data"]["mode"] == "intersection" and group["data"]["distance"] == pytest.approx(0.03)
    assert group["assigned_to"] == "Alice"  # person from the source is kept, not replaced by the discipline

    duplicates = [
        {
            **_clash(
                f"DUP-{i}",
                [beam, {"guid": f"C{i}", "ifc_class": "IfcColumn", "name": f"C{i}", "model": "s.ifc"}],
            ),
            "category": "geometry",
            "data": {"mode": "duplicates", "test": "10 Duplicates (all disciplines)", "key": f"dup{i}"},
        }
        for i in (1, 2)
    ]
    dup_src = _write_issues(tmp_path / "dup.json", duplicates)
    _, dup_doc = _run_json(triage, [str(dup_src)], tmp_path / "dup-grouped.json")
    dup = next(i for i in dup_doc["issues"] if i["id"].startswith("CG-"))
    assert dup["category"] == "geometry" and dup["data"]["test"] == "10 Duplicates (all disciplines)"


def _clash(cid: str, elements: list[dict], status: str = "open", distance: float = 0.03, loc=None) -> dict:
    return {
        "id": cid,
        "category": "clash",
        "severity": "major",
        "status": status,
        "location": loc or [0, 0, 0],
        "elements": elements,
        "labels": [],
        "data": {"mode": "intersection", "distance": distance},
    }


def _write_issues(path: Path, issues: list[dict]) -> Path:
    path.write_text(
        json.dumps({"schema": "bim-skills/issues@1", "models": [], "issues": issues}), encoding="utf-8"
    )
    return path


def test_triage_keeps_closed_clashes_out_of_groups(triage, tmp_path):
    beam = {"guid": "B1", "ifc_class": "IfcBeam", "name": "B1", "model": "s.ifc"}
    duct = lambda i: {"guid": f"D{i}", "ifc_class": "IfcDuctSegment", "name": f"D{i}", "model": "m.ifc"}  # noqa: E731
    issues = [
        _clash("CL-1", [beam, duct(1)], "open", 0.03),
        _clash("CL-2", [beam, duct(2)], "open", 0.03),
        _clash("CL-3", [beam, duct(3)], "closed", 0.5),
        _clash("CL-4", [beam, duct(4)], "Resolved", 0.5),
    ]
    src = _write_issues(tmp_path / "in.json", issues)
    for by in ("element", "cell"):
        _, doc = _run_json(triage, [str(src), "--group-by", by], tmp_path / f"{by}.json")
        group = next(i for i in doc["issues"] if i["id"].startswith("CG-"))
        assert group["data"]["members"] == ["CL-1", "CL-2"]
        assert group["severity"] == "major"  # the closed 0.5 m clashes do not make it critical
        passed = {i["id"]: i["status"] for i in doc["issues"] if not i["id"].startswith("CG-")}
        assert passed == {"CL-3": "closed", "CL-4": "Resolved"}


def test_triage_does_not_merge_elements_by_type_name(triage, tmp_path):
    def wall(model: str = "a.ifc") -> dict:
        return {"ifc_class": "IfcWall", "name": "Basic Wall: Generic 200mm", "model": model}

    pipe = lambda i: {"guid": f"P{i}", "ifc_class": "IfcPipeSegment", "name": f"P{i}", "model": "m.ifc"}  # noqa: E731
    issues = [_clash(f"CL-{i}", [wall(), pipe(i)], loc=[i * 100, 0, 0]) for i in range(3)]
    src = _write_issues(tmp_path / "in.json", issues)
    _, doc = _run_json(triage, [str(src)], tmp_path / "g.json")
    assert sorted(len(i["data"]["members"]) for i in doc["issues"]) == [1, 1, 1]
    # A path still identifies an element without guid or element_id.
    issues = [
        _clash(f"CL-{i}", [{**wall(), "path": "Level 1/W-7"}, pipe(i)], loc=[i, 0, 0]) for i in range(3)
    ]
    src = _write_issues(tmp_path / "in2.json", issues)
    _, doc = _run_json(triage, [str(src)], tmp_path / "g2.json")
    assert [len(i["data"]["members"]) for i in doc["issues"]] == [3]


def test_triage_project_rules_take_precedence(triage, tmp_path):
    plate = {"guid": "PL1", "ifc_class": "IfcPlate", "name": "Panel", "model": "Firestation-STR.ifc"}
    pipe = {"guid": "P1", "ifc_class": "IfcPipeSegment", "name": "SAN-100", "model": "Firestation-MEP.ifc"}
    src = _write_issues(tmp_path / "in.json", [_clash("CL-1", [plate, pipe])])
    rules = tmp_path / "rules.json"
    rules.write_text(
        json.dumps(
            {
                "ranks": {"FAC": 85},
                "disciplines": {"FAC": ["IfcCurtainWall", "IfcPlate"]},
                "name_overrides": {"DRN": ["drain", "SAN-"]},
            }
        ),
        encoding="utf-8",
    )
    _, doc = _run_json(triage, [str(src), "--group-by", "none", "--rules", str(rules)], tmp_path / "t.json")
    # IfcPlate -> FAC (project rule beats default STR); "SAN-" matches "SAN-100"; the
    # "Fire" in the model file name does not turn either element into FP.
    assert doc["issues"][0]["data"]["disciplines"] == ["FAC", "DRN"]
    assert doc["issues"][0]["assigned_to"] == "DRN"
    _, doc = _run_json(triage, [str(src), "--group-by", "none"], tmp_path / "d.json")
    assert doc["issues"][0]["data"]["disciplines"] == ["STR", "PLU"]


def test_triage_rejects_foreign_json(triage, tmp_path):
    src = tmp_path / "x.json"
    src.write_text('{"foo": 1}', encoding="utf-8")
    assert triage.main([str(src)]) == 2


def test_overlapping_sets_report_each_pair_once(clash, sample_ifc, tmp_path):
    # IfcElement includes the beam, so A x B also meets every pair as B x A.
    code, results = _run_json(
        clash,
        [str(sample_ifc), "--a", "IfcElement", "--b", "IfcBeam, IfcDuctSegment", "--format", "json"],
        tmp_path / "o.json",
    )
    assert code == 1
    pairs = [frozenset({r["a"]["guid"], r["b"]["guid"]}) for r in results]
    assert len(pairs) == len(set(pairs))


def test_default_tolerance_matches_matrix(clash):
    assert clash.build_parser().get_default("tolerance") == 0.01
    assert json.loads(MATRIX.read_text(encoding="utf-8"))["defaults"]["tolerance"] == 0.01


def test_duplicates_are_geometry_issues(clash, sample_ifc, tmp_path):
    _, doc = _run_json(
        clash, [str(sample_ifc), "--mode", "duplicates", "--format", "issues"], tmp_path / "d.json"
    )
    assert {i["category"] for i in doc["issues"]} == {"geometry"}


def test_unmatched_model_glob_is_logged_as_skipped(clash, sample_ifc, tmp_path, capsys):
    code = clash.main([str(sample_ifc), "--a", "IfcBeam", "--a-models", "*STR*", "--format", "json"])
    assert code == 1  # every test skipped: nothing was checked, so it must not pass
    err = capsys.readouterr().err
    assert "skipped" in err and "nothing was checked" in err


def test_typo_class_is_an_input_error(clash, sample_ifc, capsys):
    assert clash.main([str(sample_ifc), "--a", "IfcWal", "--b", "IfcSlab"]) == 2
    assert "unknown IFC class 'IfcWal'" in capsys.readouterr().err


def test_overlap_sharing_faces_is_a_collision(clash, sample_ifc_mm, tmp_path):
    # wall 0..10 x 0..0.2 x 0..3 m stands in slab 0..10 x 0..6 x 0..0.2 m: 0.2 m overlap, coplanar faces
    code, doc = _run_json(
        clash,
        [str(sample_ifc_mm), "--a", "IfcWall", "--b", "IfcSlab", "--format", "issues"],
        tmp_path / "ws.json",
    )
    assert code == 1
    assert len(doc["issues"]) == 1
    data = doc["issues"][0]["data"]
    assert data["clash_type"] == "collision" and data["key"]
    assert data["distance"] == pytest.approx(0.2, abs=0.01)
    # --no-collision restores the plain intersection engine, which misses it
    code, results = _run_json(
        clash,
        [str(sample_ifc_mm), "--a", "IfcWall", "--b", "IfcSlab", "--no-collision", "--format", "json"],
        tmp_path / "nc.json",
    )
    assert code == 0 and results == []


def test_clearance_reports_overlap_as_collision(clash, sample_ifc_mm, tmp_path):
    code, results = _run_json(
        clash,
        [
            str(sample_ifc_mm),
            *("--mode", "clearance", "--clearance", "0.5", "--a", "IfcWall", "--b", "IfcSlab"),
            *("--format", "json"),
        ],
        tmp_path / "cl.json",
    )
    assert code == 1
    assert [(r["clash_type"], r["distance"]) for r in results] == [("collision", 0.0)]


# --------------------------------------------------------------------------- triage keywords and keys
def test_triage_name_keywords_do_not_reclassify_walls_and_beams(triage, tmp_path):
    wall = {"guid": "W1", "ifc_class": "IfcWall", "name": "WAL-FIRE-200", "model": "a.ifc"}
    beam = {"guid": "B1", "ifc_class": "IfcBeam", "name": "Fire-rated beam", "model": "s.ifc"}
    waste_wall = {"guid": "W2", "ifc_class": "IfcWall", "name": "Waste room wall", "model": "a.ifc"}
    duct = {"guid": "D1", "ifc_class": "IfcDuctSegment", "name": "DUC-1", "model": "m.ifc"}
    sprinkler = {"guid": "P1", "ifc_class": "IfcPipeSegment", "name": "Sprinkler main", "model": "m.ifc"}
    issues = [
        _clash("CL-1", [wall, duct]),
        _clash("CL-2", [beam, duct]),
        _clash("CL-3", [waste_wall, sprinkler]),
    ]
    src = _write_issues(tmp_path / "in.json", issues)
    _, doc = _run_json(triage, [str(src), "--group-by", "none"], tmp_path / "t.json")
    got = {i["id"]: (i["data"]["disciplines"], i["assigned_to"]) for i in doc["issues"]}
    assert got["CL-1"] == (["ARC", "HVAC"], "HVAC")  # the duct moves, not the "FIRE" wall
    assert got["CL-2"] == (["STR", "HVAC"], "HVAC")
    assert got["CL-3"] == (["ARC", "FP"], "FP")  # keywords still work on pipes


def test_triage_walls_in_structural_model_are_str(triage, tmp_path):
    wall = {"guid": "W1", "ifc_class": "IfcWall", "name": "Core wall", "model": "PRJ-STR-01.ifc"}
    duct = {"guid": "D1", "ifc_class": "IfcDuctSegment", "name": "DUC-1", "model": "PRJ-MEP-01.ifc"}
    src = _write_issues(tmp_path / "in.json", [_clash("CL-1", [wall, duct])])
    _, doc = _run_json(triage, [str(src), "--group-by", "none"], tmp_path / "t.json")
    assert doc["issues"][0]["data"]["disciplines"] == ["STR", "HVAC"]


def test_triage_critical_classes_rule(triage, tmp_path):
    column = {"guid": "C1", "ifc_class": "IfcColumn", "name": "C1", "model": "s.ifc"}
    pipe = {"guid": "P1", "ifc_class": "IfcPipeSegment", "name": "P1", "model": "m.ifc"}
    src = _write_issues(tmp_path / "in.json", [_clash("CL-1", [column, pipe], distance=0.005)])
    rules = tmp_path / "rules.json"
    rules.write_text(json.dumps({"critical_classes": ["IfcColumn"]}), encoding="utf-8")
    _, doc = _run_json(triage, [str(src), "--group-by", "none"], tmp_path / "d.json")
    assert doc["issues"][0]["severity"] == "major"  # 5 mm, but a column: structural review
    off = tmp_path / "off.json"
    off.write_text(json.dumps({"structural_review_classes": []}), encoding="utf-8")
    _, doc = _run_json(triage, [str(src), "--group-by", "none", "--rules", str(off)], tmp_path / "o.json")
    assert doc["issues"][0]["severity"] == "minor"
    _, doc = _run_json(triage, [str(src), "--group-by", "none", "--rules", str(rules)], tmp_path / "r.json")
    assert doc["issues"][0]["severity"] == "critical"


def test_triage_bad_rules_and_dropped_issues(triage, tmp_path, capsys):
    beam = {"guid": "B1", "ifc_class": "IfcBeam", "name": "B1", "model": "s.ifc"}
    duct = {"guid": "D1", "ifc_class": "IfcDuctSegment", "name": "D1", "model": "m.ifc"}
    qa = {**_clash("QA-1", [beam]), "category": "data"}
    src = _write_issues(tmp_path / "in.json", [_clash("CL-1", [beam, duct]), qa])
    rules = tmp_path / "rules.json"
    rules.write_text(json.dumps({"severity": {"major": 0.02, "critical": "high"}}), encoding="utf-8")
    assert triage.main([str(src), "--rules", str(rules)]) == 2
    capsys.readouterr()
    assert triage.main([str(src), "--output", str(tmp_path / "t.json")]) == 1
    assert "1 non-clash issue(s) left out" in capsys.readouterr().err


def test_triage_keeps_stable_keys(triage, tmp_path):
    beam = {"guid": "B1", "ifc_class": "IfcBeam", "name": "B1", "model": "s.ifc"}
    duct = lambda i: {"guid": f"D{i}", "ifc_class": "IfcDuctSegment", "name": f"D{i}", "model": "m.ifc"}  # noqa: E731
    issues = [_clash(f"CL-{i}", [beam, duct(i)]) for i in range(3)]
    for i, issue in enumerate(issues):
        issue["data"]["key"] = f"k{i}"
    issues.append(_clash("CL-9", [duct(7), duct(8)]))  # no key: derived from the elements
    src = _write_issues(tmp_path / "in.json", issues)
    _, run1 = _run_json(triage, [str(src)], tmp_path / "1.json")
    group = next(i for i in run1["issues"] if len(i["data"]["members"]) == 3)
    assert sorted(group["data"]["member_keys"]) == ["k0", "k1", "k2"]
    single = next(i for i in run1["issues"] if i["data"]["members"] == ["CL-9"])
    assert single["data"]["key"] and single["data"]["member_keys"] == [single["data"]["key"]]
    # Round 2: one clash fixed and the rest renumbered; the group keeps its key.
    renumbered = [{**issues[1], "id": "CL-5"}, {**issues[2], "id": "CL-6"}, issues[3]]
    src2 = _write_issues(tmp_path / "in2.json", renumbered)
    _, run2 = _run_json(triage, [str(src2)], tmp_path / "2.json")
    group2 = next(i for i in run2["issues"] if len(i["data"]["members"]) == 2)
    assert group2["data"]["key"] == group["data"]["key"]
    _, none = _run_json(triage, [str(src), "--group-by", "none"], tmp_path / "n.json")
    assert [i["data"]["key"] for i in none["issues"]][:3] == ["k0", "k1", "k2"]


def test_clash_triage_bcf_round_trip(clash, triage, sample_ifc, tmp_path):
    """ifc_clash -> triage -> BCF -> issues: element GUIDs, ids and keys survive."""
    bcf_tool = load_script("plugins/data/skills/bcf-workflow/scripts/bcf_tool.py")
    clashes, triaged = tmp_path / "clashes.json", tmp_path / "triaged.json"
    assert (
        clash.main([str(sample_ifc), "--config", str(MATRIX), "--format", "issues", "--output", str(clashes)])
        == 1
    )
    assert triage.main([str(clashes), "--output", str(triaged)]) == 1
    doc = json.loads(triaged.read_text(encoding="utf-8"))
    bcf_path, back = tmp_path / "round.bcf", tmp_path / "back.json"
    assert bcf_tool.main(["from-issues", str(triaged), "-o", str(bcf_path), "--project", "P001"]) == 0
    assert bcf_tool.main(["to-issues", str(bcf_path), "-o", str(back)]) == 0
    restored = {i["id"]: i for i in json.loads(back.read_text(encoding="utf-8"))["issues"]}
    assert set(restored) == {i["id"] for i in doc["issues"]}
    for issue in doc["issues"]:
        got = restored[issue["id"]]
        assert got["data"]["key"] == issue["data"]["key"]
        assert {e["guid"] for e in got["elements"]} == {e["guid"] for e in issue["elements"]}
    # Re-running the whole chain gives the same topic GUIDs (same keys, same project).
    again = tmp_path / "again.bcf"
    assert bcf_tool.main(["from-issues", str(triaged), "-o", str(again), "--project", "P001"]) == 0
    assert sorted(t["guid"] for t in bcf_tool.read_topics(again)) == sorted(
        t["guid"] for t in bcf_tool.read_topics(bcf_path)
    )


# --------------------------------------------------------------------------- navisworks_xml_to_issues.py
def test_navisworks_conversion(nw, tmp_path):
    code, doc = _run_json(nw, [str(NW_SAMPLE)], tmp_path / "nw.json")
    assert code == 1
    assert len(doc["issues"]) == 3
    first = doc["issues"][0]
    assert first["severity"] == "critical"  # -0.300 m hard
    assert first["status"] == "open"
    assert first["location"] == [5.0, 2.85, 2.75]
    assert first["elements"][0]["guid"] == "2eSZkOSunEBRS_XXWF$6df"
    assert first["elements"][0]["ifc_class"] == "IfcBeam"
    assert first["elements"][0]["model"] == "STR.ifc"
    grouped = doc["issues"][1]
    assert grouped["data"]["group"] == "Riser shaft"
    assert grouped["assigned_to"] == "MEP Coordinator"
    assert grouped["severity"] == "minor"
    assert doc["issues"][2]["status"] == "resolved"


def test_navisworks_filters_and_table(nw, tmp_path, capsys):
    code, doc = _run_json(nw, [str(NW_SAMPLE), "--status", "resolved"], tmp_path / "r.json")
    assert code == 1 and len(doc["issues"]) == 1
    assert nw.main([str(NW_SAMPLE), "--format", "table"]) == 1
    assert "STR vs MEP" in capsys.readouterr().out


def test_navisworks_bad_input(nw, tmp_path):
    bad = tmp_path / "bad.xml"
    bad.write_text("<notexchange/>", encoding="utf-8")
    assert nw.main([str(bad)]) == 2
    assert nw.main([str(tmp_path / "missing.xml")]) == 2


def test_navisworks_output_feeds_triage(nw, triage, tmp_path):
    converted = tmp_path / "nw.json"
    nw.main([str(NW_SAMPLE), "--output", str(converted)])
    code, doc = _run_json(triage, [str(converted), "--group-by", "none"], tmp_path / "t.json")
    assert code == 1 and len(doc["issues"]) == 3


def _nw_variant(tmp_path: Path, name: str, units: str | None, test_type: str = "hard") -> Path:
    text = NW_SAMPLE.read_text(encoding="utf-8")
    head = '<exchange units="m"'
    text = text.replace(head, f'<exchange units="{units}"' if units is not None else "<exchange", 1)
    text = text.replace('test_type="hard"', f'test_type="{test_type}"', 1)
    path = tmp_path / name
    path.write_text(text, encoding="utf-8")
    return path


@pytest.mark.parametrize("units", ["ft", "Feet", "FEET"])
def test_navisworks_feet_are_converted(nw, tmp_path, units):
    src = _nw_variant(tmp_path, "ft.xml", units)
    code, doc = _run_json(nw, [str(src)], tmp_path / "ft.json")
    assert code == 1
    first = doc["issues"][0]
    assert first["location"] == pytest.approx([5.0 * 0.3048, 2.85 * 0.3048, 2.75 * 0.3048], abs=1e-4)
    assert first["data"]["distance"] == pytest.approx(-0.3 * 0.3048, abs=1e-6)


def test_navisworks_unknown_units_fail_unless_given(nw, tmp_path, capsys):
    src = _nw_variant(tmp_path, "odd.xml", "furlongs")
    assert nw.main([str(src), "--output", str(tmp_path / "x.json")]) == 2
    assert "unknown report units" in capsys.readouterr().err
    code, doc = _run_json(nw, [str(src), "--units", "mm"], tmp_path / "mm.json")
    assert code == 1 and doc["issues"][0]["location"] == pytest.approx([0.005, 0.0029, 0.0027], abs=1e-4)
    missing = _nw_variant(tmp_path, "none.xml", None)
    code, doc = _run_json(nw, [str(missing)], tmp_path / "none.json")
    assert code == 1 and doc["issues"][0]["location"] == [5.0, 2.85, 2.75]
    assert "no 'units' attribute" in capsys.readouterr().err


def test_navisworks_duplicate_tests(nw, tmp_path):
    src = _nw_variant(tmp_path, "dup.xml", "m", test_type="duplicate")
    _, doc = _run_json(nw, [str(src)], tmp_path / "dup.json")
    first = doc["issues"][0]
    assert first["severity"] == "major" and first["category"] == "geometry"
    assert first["data"]["mode"] == "duplicate"


def test_navisworks_non_ifc_item_type_is_not_a_class(nw, tmp_path):
    text = NW_SAMPLE.read_text(encoding="utf-8").replace("<value>IfcBeam</value>", "<value>Solid</value>", 1)
    src = tmp_path / "solid.xml"
    src.write_text(text, encoding="utf-8")
    _, doc = _run_json(nw, [str(src)], tmp_path / "s.json")
    element = doc["issues"][0]["elements"][0]
    assert element["ifc_class"] is None and element["item_type"] == "Solid"


# --------------------------------------------------------------------------- update_tracker.py
@pytest.fixture(scope="module")
def tracker_tool():
    return load_script(f"{SKILLS}/coordination-meeting/scripts/update_tracker.py")


def test_tracker_follows_keys_across_runs(tracker_tool, tmp_path):
    import csv

    def run(name: str, keys: list[str], date: str) -> Path:
        issues = [
            {**_clash(f"CG-{n:04d}", []), "title": f"clash {k}", "data": {"key": k, "test": "01"}}
            for n, k in enumerate(keys, 1)
        ]
        return _write_issues(tmp_path / f"{name}.json", issues)

    tracker = tmp_path / "tracker.csv"
    r1 = run("r1", ["a", "b"], "2026-12-01")
    assert tracker_tool.main([str(tracker), str(r1), "--date", "2026-12-01", "--in-place"]) == 0
    rows = list(csv.DictReader(open(tracker, encoding="utf-8")))
    assert [(r["key"], r["status"], r["raised"]) for r in rows] == [
        ("a", "open", "2026-12-01"),
        ("b", "open", "2026-12-01"),
    ]
    rows[0]["decision"], rows[0]["due"] = "HVAC lowers duct", "2026-12-05"
    with open(tracker, "w", newline="", encoding="utf-8") as fh:
        writer = csv.DictWriter(fh, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    # Round 2: "b" fixed, "c" new, "a" renumbered to CG-0002.
    r2 = run("r2", ["c", "a"], "2026-12-08")
    assert tracker_tool.main([str(tracker), str(r2), "--date", "2026-12-08", "--in-place"]) == 0
    rows = {r["key"]: r for r in csv.DictReader(open(tracker, encoding="utf-8"))}
    assert rows["a"]["id"] == "CG-0002" and rows["a"]["decision"] == "HVAC lowers duct"
    assert rows["b"]["status"] == "resolved" and rows["b"]["closed"] == "2026-12-08"
    assert rows["c"]["raised"] == "2026-12-08"
    # Round 3: "b" comes back.
    r3 = run("r3", ["a", "b"], "2026-12-15")
    out = tmp_path / "t3.csv"
    assert tracker_tool.main([str(tracker), str(r3), "--date", "2026-12-15", "--output", str(out)]) == 0
    rows = {r["key"]: r for r in csv.DictReader(open(out, encoding="utf-8"))}
    assert rows["b"]["status"] == "open" and rows["b"]["closed"] == "" and "reopened" in rows["b"]["notes"]


def test_tracker_bad_input(tracker_tool, tmp_path):
    foreign = tmp_path / "x.json"
    foreign.write_text('{"issues": []}', encoding="utf-8")
    assert tracker_tool.main([str(tmp_path / "t.csv"), str(foreign), "--in-place"]) == 2
    assert tracker_tool.main([str(tmp_path / "t.csv"), str(foreign)]) == 2  # no output


def test_tracker_keeps_human_status_and_accepted_clashes(tracker_tool, tmp_path):
    import csv

    def run(name: str, keys: list[str]) -> Path:
        issues = [
            {**_clash(f"CG-{n:04d}", []), "title": f"clash {k}", "data": {"key": k, "test": "01"}}
            for n, k in enumerate(keys, 1)
        ]
        return _write_issues(tmp_path / f"{name}.json", issues)

    def rows(path: Path) -> dict[str, dict[str, str]]:
        with open(path, encoding="utf-8") as fh:
            return {r["key"]: r for r in csv.DictReader(fh)}

    tracker = tmp_path / "tracker.csv"
    assert (
        tracker_tool.main(
            [str(tracker), str(run("r1", ["a", "b", "c"])), "--date", "2026-12-01", "--in-place"]
        )
        == 0
    )
    edited = rows(tracker)
    edited["a"]["status"] = "approved"
    edited["a"]["decision"] = "insulation overlap, false positive"
    edited["b"]["status"] = "closed"
    edited["b"]["decision"] = "accepted as built"
    edited["c"]["status"] = "in-progress"
    with open(tracker, "w", newline="", encoding="utf-8") as fh:
        writer = csv.DictWriter(fh, fieldnames=list(edited["a"]))
        writer.writeheader()
        writer.writerows(edited.values())
    for date in ("2026-12-08", "2026-12-15"):
        assert (
            tracker_tool.main([str(tracker), str(run("r", ["a", "b", "c"])), "--date", date, "--in-place"])
            == 0
        )
    after = rows(tracker)
    assert after["a"]["status"] == "approved" and "reopened" not in after["a"]["notes"]
    assert after["b"]["status"] == "closed" and "reopened" not in after["b"]["notes"]
    assert after["c"]["status"] == "in-progress"
    # history: one line per run date, re-runs replace the line
    assert (
        tracker_tool.main([str(tracker), str(run("r", ["a", "b"])), "--date", "2026-12-15", "--in-place"])
        == 0
    )
    with open(tmp_path / "tracker-history.csv", encoding="utf-8") as fh:
        history = list(csv.DictReader(fh))
    assert [h["date"] for h in history] == ["2026-12-01", "2026-12-08", "2026-12-15"]
    assert history[-1]["reopened"] == "0" and history[-1]["open"] == "0"
    assert history[0]["avg_open_age_days"] == "0.0"
    assert rows(tracker)["c"]["status"] == "resolved"


def test_matrix_arc_mep_test_skips_insulation(clash, sample_ifc_copy):
    import ifcopenshell
    import ifcopenshell.api

    model = ifcopenshell.open(str(sample_ifc_copy))
    for kind in ("CEILING", "INSULATION"):
        ifcopenshell.api.run("root.create_entity", model, ifc_class="IfcCovering", predefined_type=kind)
    raw = json.loads(MATRIX.read_text(encoding="utf-8"))
    test05 = next(t for t in raw["tests"] if t["name"].startswith("05"))
    loaded = [clash.LoadedModel(sample_ifc_copy, model)]
    import ifcopenshell.util.selector as sel

    picked = sel.filter_elements(model, test05["a"]["query"])
    kinds = {e.PredefinedType for e in picked if e.is_a("IfcCovering")}
    assert kinds == {"CEILING"}
    clash.check_classes(test05["a"]["query"], loaded)  # every class in it exists
    names = [t.name for t in clash.load_config(MATRIX)]
    assert not any(n.startswith(("11", "12", "13", "14")) for n in names)  # shipped disabled
    assert {t["name"][:2] for t in raw["tests"]} >= {"11", "12", "13", "14"}


def test_triage_ifc2x3_generic_mep_classes(triage):
    rules = triage.load_rules(None)
    seg = lambda name, model="m.ifc": {"ifc_class": "IfcFlowSegment", "name": name, "model": model}  # noqa: E731
    assert triage.discipline(seg("Duct 400x300"), rules) == "HVAC"
    assert triage.discipline(seg("Pipe DN50"), rules) == "PLU"
    assert triage.discipline(seg("Cable tray 300"), rules) == "ELE"
    assert triage.discipline(seg("Segment 1", "PRJ-HVAC-01.ifc"), rules) == "HVAC"
    assert triage.discipline(seg("Segment 1"), rules) == "MEP"
    assert triage.discipline({"ifc_class": "IfcEnergyConversionDevice", "name": "AHU-01"}, rules) == "HVAC"
    assert triage.responsible(["STR", "MEP"], rules) == "MEP"


def test_triage_list_json_is_an_input_error(triage, tmp_path, capsys):
    src = tmp_path / "list.json"
    src.write_text("[]", encoding="utf-8")
    assert triage.main([str(src)]) == 2
    assert "error:" in capsys.readouterr().err


def test_triage_max_distance_ignores_clearance_gaps(triage, tmp_path):
    beam = {"guid": "B1", "ifc_class": "IfcBeam", "name": "B1", "model": "s.ifc"}
    duct = {"guid": "D1", "ifc_class": "IfcDuctSegment", "name": "D1", "model": "m.ifc"}
    hard = _clash("CL-1", [beam, duct], distance=0.03)
    gap = _clash("CL-2", [beam, {**duct, "guid": "D2"}], distance=0.04)
    gap["data"]["mode"] = "clearance"
    src = _write_issues(tmp_path / "in.json", [hard, gap])
    _, doc = _run_json(triage, [str(src)], tmp_path / "out.json")
    group = next(i for i in doc["issues"] if len(i["data"]["members"]) == 2)
    assert group["data"]["max_distance"] == pytest.approx(0.03)
