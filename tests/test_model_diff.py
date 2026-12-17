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


def _wall_model(path: Path, prefix: str | None, length: float, volume: float, grid: bool = False) -> Path:
    """One wall with Qto values, in a file whose length unit is metres or millimetres."""
    f = ifcopenshell.file(schema="IFC4")
    run = ifcopenshell.api.run
    run("root.create_entity", f, ifc_class="IfcProject", name="P")
    units = [
        run("unit.add_si_unit", f, unit_type="LENGTHUNIT", prefix=prefix),
        run("unit.add_si_unit", f, unit_type="AREAUNIT"),
        run("unit.add_si_unit", f, unit_type="VOLUMEUNIT"),
    ]
    run("unit.assign_unit", f, units=units)
    wall = run("root.create_entity", f, ifc_class="IfcWall", name="W")
    wall.GlobalId = "0VA39624vBIxhRAWxx_WMZ"
    qto = run("pset.add_qto", f, product=wall, name="Qto_WallBaseQuantities")
    run("pset.edit_qto", f, qto=qto, properties={"Length": length, "NetVolume": volume})
    if grid:
        wall.ObjectPlacement = f.createIfcGridPlacement()
    f.write(str(path))
    return path


def test_unit_change_is_not_a_quantity_change(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    metres = _wall_model(tmp_path / "m.ifc", None, 5.0, 2.4)
    millimetres = _wall_model(tmp_path / "mm.ifc", "MILLI", 5000.0, 2.4)
    assert diff.main([str(metres), str(millimetres), "--format", "json"]) == 0
    capsys.readouterr()
    longer = _wall_model(tmp_path / "mm2.ifc", "MILLI", 5500.0, 2.4)
    assert diff.main([str(millimetres), str(longer), "--format", "json"]) == 1
    changes = [c for e in json.loads(capsys.readouterr().out)["changed"] for c in e["changes"]]
    assert changes == [{"field": "Qto_WallBaseQuantities.Length", "old": 5.0, "new": 5.5}]


def test_quantity_own_unit_is_respected(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    a = _wall_model(tmp_path / "m.ifc", None, 5.0, 2.4)
    b = _wall_model(tmp_path / "mm.ifc", "MILLI", 5000.0, 2.4)
    m = ifcopenshell.open(str(b))
    qto = m.by_type("IfcElementQuantity")[0]
    next(q for q in qto.Quantities if q.Name == "NetVolume").Unit = m.createIfcSIUnit(
        None, "VOLUMEUNIT", None, "CUBIC_METRE"
    )
    m.write(str(b))
    # Both files are 2.4 m3; the mm file's quantity has its own m3 Unit, which wins over mm3.
    assert diff.main([str(a), str(b), "--format", "json"]) == 0
    capsys.readouterr()


def test_unresolvable_placement_does_not_stop_the_run(tmp_path: Path) -> None:
    a = _wall_model(tmp_path / "a.ifc", None, 5.0, 2.4, grid=True)
    assert diff.main([str(a), str(a)]) == 0


def test_typo_class_is_an_input_error(sample_ifc: Path, capsys: pytest.CaptureFixture[str]) -> None:
    assert diff.main([str(sample_ifc), str(sample_ifc), "--class", "IfcWal"]) == 2
    assert "unknown IFC class 'IfcWal'" in capsys.readouterr().err


def test_geometry_change_in_place_and_keys(sample_ifc: Path, sample_ifc_copy: Path, tmp_path: Path) -> None:
    m = ifcopenshell.open(str(sample_ifc_copy))
    wall = next(w for w in m.by_type("IfcWall") if w.Name == "WAL-EXT-200-01")
    solid = next(
        i for r in wall.Representation.Representations for i in r.Items if i.is_a("IfcExtrudedAreaSolid")
    )
    solid.Depth = solid.Depth + 0.5 / ifcopenshell.util.unit.calculate_unit_scale(m)  # taller, same placement
    m.write(str(sample_ifc_copy))
    plain = tmp_path / "plain.json"
    assert diff.main([str(sample_ifc), str(sample_ifc_copy), "--class", "IfcWall", "-o", str(plain)]) == 0
    out = tmp_path / "geo.json"
    argv = [str(sample_ifc), str(sample_ifc_copy), "--class", "IfcWall", "--geometry", "--format", "issues"]
    assert diff.main([*argv, "-o", str(out)]) == 1
    issues = json.loads(out.read_text(encoding="utf-8"))["issues"]
    assert [i["elements"][0]["name"] for i in issues] == ["WAL-EXT-200-01"]
    change = next(c for c in issues[0]["data"]["changes"] if c["field"] == "bbox_size")
    assert max(b - a for a, b in zip(change["old"], change["new"], strict=True)) == pytest.approx(
        0.5, abs=1e-3
    )
    again = tmp_path / "geo2.json"
    diff.main([*argv, "-o", str(again)])
    key = issues[0]["data"]["key"]
    assert len(key) == 12 and json.loads(again.read_text(encoding="utf-8"))["issues"][0]["data"]["key"] == key
