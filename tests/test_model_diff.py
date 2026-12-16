"""Tests for the coordination model-diff script."""

from __future__ import annotations

import json
from pathlib import Path

import ifcopenshell
import ifcopenshell.api
import ifcopenshell.util.element as uel
import pytest
from conftest import load_script

diff = load_script("plugins/coordination/skills/model-diff/scripts/ifc_diff.py")


def test_identical(sample_ifc: Path) -> None:
    assert diff.main([str(sample_ifc), str(sample_ifc)]) == 0


def test_changes(sample_ifc: Path, sample_ifc_copy: Path, capsys: pytest.CaptureFixture[str]) -> None:
    m = ifcopenshell.open(str(sample_ifc_copy))
    wall = next(w for w in m.by_type("IfcWall") if w.Name == "WAL-EXT-200-03")  # no FireRating
    wall.Name = "WAL-EXT-200-99"
    pset = m.by_id(uel.get_psets(wall)["Pset_WallCommon"]["id"])
    ifcopenshell.api.run("pset.edit_pset", m, pset=pset, properties={"FireRating": "REI 60"})
    chair = next(e for e in m.by_type("IfcFurniture"))
    removed_gid = chair.GlobalId
    ifcopenshell.api.run("root.remove_product", m, product=chair)
    beam = m.by_type("IfcBeam")[0]
    matrix = ifcopenshell.util.placement.get_local_placement(beam.ObjectPlacement)
    matrix[0][3] += 0.5 / ifcopenshell.util.unit.calculate_unit_scale(m)
    ifcopenshell.api.run("geometry.edit_object_placement", m, product=beam, matrix=matrix, is_si=False)
    storey = m.by_type("IfcBuildingStorey")[0]
    new_wall = ifcopenshell.api.run("root.create_entity", m, ifc_class="IfcWall", name="WAL-NEW-01")
    ifcopenshell.api.run("spatial.assign_container", m, products=[new_wall], relating_structure=storey)
    m.write(str(sample_ifc_copy))

    assert diff.main([str(sample_ifc), str(sample_ifc_copy), "--format", "json"]) == 1
    r = json.loads(capsys.readouterr().out)
    assert [e["name"] for e in r["added"]] == ["WAL-NEW-01"]
    assert [e["guid"] for e in r["removed"]] == [removed_gid]
    by_name = {e["name"]: {c["field"]: c for c in e["changes"]} for e in r["changed"]}
    w = by_name["WAL-EXT-200-99"]
    assert w["Name"]["old"] == "WAL-EXT-200-03"
    assert w["Pset_WallCommon.FireRating"] == {
        "field": "Pset_WallCommon.FireRating",
        "old": None,
        "new": "REI 60",
    }
    beam_changes = by_name[beam.Name]
    assert beam_changes["placement"]["moved_m"] == pytest.approx(0.5, abs=1e-3)
    assert uel.get_type(beam) is None or "type" not in beam_changes


def test_issues_and_filters(sample_ifc: Path, sample_ifc_copy: Path, tmp_path: Path) -> None:
    m = ifcopenshell.open(str(sample_ifc_copy))
    m.by_type("IfcColumn")[0].Name = "COL-RENAMED"
    m.by_type("IfcWall")[0].Name = "WAL-RENAMED"
    m.write(str(sample_ifc_copy))
    out = tmp_path / "issues.json"
    code = diff.main(
        [
            str(sample_ifc),
            str(sample_ifc_copy),
            "--class",
            "IfcColumn",
            "--no-psets",
            "--format",
            "issues",
            "-o",
            str(out),
        ]
    )
    assert code == 1
    doc = json.loads(out.read_text(encoding="utf-8"))
    assert doc["schema"] == "bim-skills/issues@1" and len(doc["issues"]) == 1
    assert doc["issues"][0]["elements"][0]["name"] == "COL-RENAMED"


def test_bad_input(tmp_path: Path, sample_ifc: Path) -> None:
    assert diff.main([str(tmp_path / "missing.ifc"), str(sample_ifc)]) == 2
    bad = tmp_path / "bad.ifc"
    bad.write_text("not ifc", encoding="utf-8")
    assert diff.main([str(bad), str(sample_ifc)]) == 2


def test_enumerated_property_change(
    sample_ifc: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    def with_status(value: str, path: Path) -> Path:
        m = ifcopenshell.open(str(sample_ifc))
        wall = m.by_type("IfcWall")[0]
        pset = ifcopenshell.api.run("pset.add_pset", m, product=wall, name="Custom_Status")
        prop = m.createIfcPropertyEnumeratedValue("Status", None, [m.createIfcLabel(value)], None)
        pset.HasProperties = [prop]
        m.write(str(path))
        return path

    a = with_status("NEW", tmp_path / "a.ifc")
    b = with_status("DEMOLISH", tmp_path / "b.ifc")
    assert diff.main([str(a), str(b), "--format", "json"]) == 1
    changes = [c for e in json.loads(capsys.readouterr().out)["changed"] for c in e["changes"]]
    assert {"field": "Custom_Status.Status", "old": ["NEW"], "new": ["DEMOLISH"]} in changes
