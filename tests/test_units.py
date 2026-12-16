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
