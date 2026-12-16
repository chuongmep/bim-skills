"""Unit handling across plugins, on a Revit-like model in millimetres.

The model has lengths in mm and areas / volumes in m² / m³. A script that squares or
cubes the length scale is wrong by 10^6 or 10^9 here, so these tests catch it.
"""

from __future__ import annotations

import json
import sqlite3
from pathlib import Path

import pytest
from conftest import load_script

builder = load_script("examples/build_sample_model.py")
EXPECTED = builder.MM_EXPECTED
to_sqlite = load_script("plugins/data/skills/sqlite-bim/scripts/ifc_to_sqlite.py")
ifc_query = load_script("plugins/data/skills/ifc/scripts/ifc_query.py")


def test_sqlite_bim_stores_si_quantities(sample_ifc_mm: Path, tmp_path: Path) -> None:
    db = tmp_path / "mm.db"
    assert to_sqlite.main([str(sample_ifc_mm), "-o", str(db)]) == 0
    rows = {
        (qset, name): (value, unit)
        for qset, name, value, unit in sqlite3.connect(db).execute(
            "select qset, name, value, unit from quantities"
        )
    }
    wall, slab = "Qto_WallBaseQuantities", "Qto_SlabBaseQuantities"
    assert rows[(wall, "Length")][1] == "m"
    assert rows[(wall, "Length")][0] == pytest.approx(EXPECTED["wall_length_m"])
    assert rows[(wall, "NetSideArea")][0] == pytest.approx(EXPECTED["wall_net_side_area_m2"])
    assert rows[(wall, "NetVolume")][0] == pytest.approx(EXPECTED["wall_net_volume_m3"])
    assert rows[(slab, "NetArea")][0] == pytest.approx(EXPECTED["slab_net_area_m2"])
    assert rows[(slab, "NetVolume")][0] == pytest.approx(EXPECTED["slab_net_volume_m3"])


def test_ifc_query_si_converts_each_unit_type(sample_ifc_mm: Path, tmp_path: Path) -> None:
    out = tmp_path / "walls.json"
    args = [str(sample_ifc_mm), "IfcWall", "--si", "--format", "json", "-o", str(out)]
    for column in ("Length", "NetSideArea", "NetVolume"):
        args += ["-c", f"Qto_WallBaseQuantities.{column}"]
    assert ifc_query.main(args) == 0
    (row,) = json.loads(out.read_text(encoding="utf-8"))
    assert row["Qto_WallBaseQuantities.Length"] == pytest.approx(EXPECTED["wall_length_m"])
    assert row["Qto_WallBaseQuantities.NetSideArea"] == pytest.approx(EXPECTED["wall_net_side_area_m2"])
    assert row["Qto_WallBaseQuantities.NetVolume"] == pytest.approx(EXPECTED["wall_net_volume_m3"])


qto = load_script("plugins/construction/skills/quantity-takeoff/scripts/qto_from_ifc.py")


@pytest.fixture(scope="module")
def prefixed_units_ifc(tmp_path_factory: pytest.TempPathFactory) -> Path:
    """Areas in mm2, volumes in cm3, mass in kg: a prefix applies before the exponent."""
    import ifcopenshell.api.pset
    import ifcopenshell.api.root
    import ifcopenshell.api.unit

    path = tmp_path_factory.mktemp("prefixed") / "prefixed.ifc"
    builder.build_mm(path)
    model = ifcopenshell.open(str(path))
    project = model.by_type("IfcProject")[0]
    old = list(project.UnitsInContext.Units)
    ifcopenshell.api.unit.unassign_unit(model, units=old)
    units = [
        ifcopenshell.api.unit.add_si_unit(model, unit_type="LENGTHUNIT", prefix="MILLI"),
        ifcopenshell.api.unit.add_si_unit(model, unit_type="AREAUNIT", prefix="MILLI"),
        ifcopenshell.api.unit.add_si_unit(model, unit_type="VOLUMEUNIT", prefix="CENTI"),
        ifcopenshell.api.unit.add_si_unit(model, unit_type="MASSUNIT", prefix="KILO"),
    ]
    ifcopenshell.api.unit.assign_unit(model, units=units)
    wall = model.by_type("IfcWall")[0]
    qto_set = next(
        rel.RelatingPropertyDefinition
        for rel in wall.IsDefinedBy
        if rel.is_a("IfcRelDefinesByProperties")
        and rel.RelatingPropertyDefinition.Name == "Qto_WallBaseQuantities"
    )
    ifcopenshell.api.pset.edit_qto(
        model,
        qto=qto_set,
        properties={"NetSideArea": 30.0e6, "NetVolume": 6.0e6, "GrossWeight": 15000.0},
    )
    model.write(str(path))
    return path


def test_prefixed_units_sqlite(prefixed_units_ifc: Path, tmp_path: Path) -> None:
    db = tmp_path / "p.db"
    assert to_sqlite.main([str(prefixed_units_ifc), "-o", str(db)]) == 0
    rows = dict(
        sqlite3.connect(db).execute(
            "select name, value from quantities where qset = 'Qto_WallBaseQuantities'"
        )
    )
    assert rows["NetSideArea"] == pytest.approx(30.0)
    assert rows["NetVolume"] == pytest.approx(6.0)
    assert rows["GrossWeight"] == pytest.approx(15000.0)


def test_prefixed_units_ifc_query(prefixed_units_ifc: Path, tmp_path: Path) -> None:
    out = tmp_path / "q.json"
    args = [str(prefixed_units_ifc), "IfcWall", "--si", "--format", "json", "-o", str(out)]
    for column in ("NetSideArea", "NetVolume", "GrossWeight"):
        args += ["-c", f"Qto_WallBaseQuantities.{column}"]
    assert ifc_query.main(args) == 0
    (row,) = json.loads(out.read_text(encoding="utf-8"))
    assert row["Qto_WallBaseQuantities.NetSideArea"] == pytest.approx(30.0)
    assert row["Qto_WallBaseQuantities.NetVolume"] == pytest.approx(6.0)
    assert row["Qto_WallBaseQuantities.GrossWeight"] == pytest.approx(15000.0)


def test_prefixed_units_qto(prefixed_units_ifc: Path, capsys) -> None:
    assert qto.main([str(prefixed_units_ifc), "--class", "IfcWall", "--format", "json"]) == 0
    (row,) = json.loads(capsys.readouterr().out)["rows"]
    assert row["NetSideArea_m2"] == pytest.approx(30.0)
    assert row["NetVolume_m3"] == pytest.approx(6.0)
