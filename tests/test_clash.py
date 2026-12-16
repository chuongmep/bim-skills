"""Tests for the coordination plugin scripts."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from conftest import PLUGINS, load_script

SKILLS = "plugins/coordination/skills"
MATRIX = PLUGINS / "coordination/skills/clash-matrix/templates/clash-matrix.json"
NW_SAMPLE = PLUGINS / "coordination/skills/navisworks-clash/templates/sample-clash-report.xml"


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
    assert len(tests) == 10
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
