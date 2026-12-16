"""Tests for the data plugin (IFC to SQLite export)."""

from __future__ import annotations

import csv
import shutil
import sqlite3
from pathlib import Path

import ifcopenshell
from conftest import load_script

tool = load_script("plugins/data/skills/sqlite-bim/scripts/ifc_to_sqlite.py")


def test_export_matches_model(sample_ifc: Path, tmp_path: Path) -> None:
    db = tmp_path / "project.sqlite"
    assert tool.main([str(sample_ifc), "-o", str(db), "--csv", str(tmp_path / "csv")]) == 0
    model = ifcopenshell.open(str(sample_ifc))
    con = sqlite3.connect(db)
    n_elements = con.execute("SELECT COUNT(*) FROM elements").fetchone()[0]
    assert n_elements == len(model.by_type("IfcElement")) + len(model.by_type("IfcSpatialElement"))
    fire = con.execute(
        "SELECT value FROM v_props WHERE ifc_class='IfcWall' AND pset='Pset_WallCommon' "
        "AND property='FireRating'"
    ).fetchall()
    assert ("REI 120",) in fire
    walls_on_level = con.execute(
        "SELECT SUM(n) FROM v_counts WHERE ifc_class='IfcWall' AND storey='Level 1'"
    ).fetchone()[0]
    assert walls_on_level >= 1
    flag = con.execute(
        "SELECT num FROM properties WHERE pset='Pset_WallCommon' AND name='IsExternal' LIMIT 1"
    ).fetchone()[0]
    assert flag in (0.0, 1.0)
    with open(tmp_path / "csv" / "elements.csv", encoding="utf-8") as fh:
        assert len(list(csv.reader(fh))) == n_elements + 1


def test_federated_models_and_overwrite(sample_ifc: Path, tmp_path: Path) -> None:
    second = tmp_path / "mep.ifc"
    shutil.copy(sample_ifc, second)
    db = tmp_path / "fed.sqlite"
    assert tool.main([str(sample_ifc), str(second), "-o", str(db)]) == 0
    assert tool.main([str(sample_ifc), "-o", str(db)]) == 2  # exists, no --overwrite
    con = sqlite3.connect(db)
    assert {r[0] for r in con.execute("SELECT model FROM models")} == {sample_ifc.stem, "mep"}
    con.close()
    assert tool.main([str(sample_ifc), "-o", str(db), "--overwrite"]) == 0


def test_bad_input(tmp_path: Path) -> None:
    db = tmp_path / "x.sqlite"
    assert tool.main([str(tmp_path / "missing.ifc"), "-o", str(db)]) == 2
    broken = tmp_path / "broken.ifc"
    broken.write_text("not ifc", encoding="utf-8")
    assert tool.main([str(broken), "-o", str(db)]) == 2
    assert not db.exists()
