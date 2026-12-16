"""Tests for the data plugin (IFC to SQLite export, charts from the export)."""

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


def test_export_ifc2x3_model(ifc2x3_model: Path, tmp_path: Path) -> None:
    db = tmp_path / "old.sqlite"
    assert tool.main([str(ifc2x3_model), "-o", str(db)]) == 0
    con = sqlite3.connect(db)
    rows = dict(con.execute("SELECT ifc_class, COUNT(*) FROM elements GROUP BY ifc_class").fetchall())
    assert rows == {"IfcWall": 1, "IfcBuildingStorey": 1}


def _typed_wall_model(path: Path) -> Path:
    """A wall whose type carries a quantity and a property, and the instance one property."""
    import ifcopenshell.api

    f = ifcopenshell.file(schema="IFC4")
    ifcopenshell.api.run("root.create_entity", f, ifc_class="IfcProject", name="P")
    wall = ifcopenshell.api.run("root.create_entity", f, ifc_class="IfcWall", name="W")
    wtype = ifcopenshell.api.run("root.create_entity", f, ifc_class="IfcWallType", name="T")
    ifcopenshell.api.run("type.assign_type", f, related_objects=[wall], relating_type=wtype)
    qto = ifcopenshell.api.run("pset.add_qto", f, product=wtype, name="Qto_WallBaseQuantities")
    ifcopenshell.api.run("pset.edit_qto", f, qto=qto, properties={"Width": 0.2})
    tpset = ifcopenshell.api.run("pset.add_pset", f, product=wtype, name="Pset_WallCommon")
    ifcopenshell.api.run(
        "pset.edit_pset", f, pset=tpset, properties={"FireRating": "REI 60", "Reference": "T1"}
    )
    ipset = ifcopenshell.api.run("pset.add_pset", f, product=wall, name="Pset_WallCommon")
    ifcopenshell.api.run("pset.edit_pset", f, pset=ipset, properties={"FireRating": "REI 120"})
    f.write(str(path))
    return path


def test_type_values_counted_once_with_source(tmp_path: Path) -> None:
    model = _typed_wall_model(tmp_path / "typed.ifc")
    db = tmp_path / "typed.sqlite"
    assert tool.main([str(model), "-o", str(db)]) == 0
    con = sqlite3.connect(db)
    qtys = con.execute("SELECT name, value FROM quantities").fetchall()
    assert qtys == [("Width", 0.2)]
    props = {
        name: (value, source)
        for name, value, source in con.execute(
            "SELECT name, value, source FROM properties WHERE pset='Pset_WallCommon'"
        )
    }
    assert props == {"FireRating": ("REI 120", "instance"), "Reference": ("T1", "type")}


# --- bim-data-analysis: charts from the SQLite export -------------------------------

charts = load_script("plugins/data/skills/bim-data-analysis/scripts/bim_charts.py")


def _export(sample_ifc: Path, tmp_path: Path, name: str = "project") -> Path:
    db = tmp_path / f"{name}.sqlite"
    assert tool.main([str(sample_ifc), "-o", str(db), "--csv", str(tmp_path / f"{name}_csv")]) == 0
    return db


def _json(capsys, argv: list[str]) -> list[dict]:
    import json

    assert charts.main([*argv, "--format", "json"]) == 0
    return json.loads(capsys.readouterr().out)


def test_counts_match_sql(sample_ifc: Path, tmp_path: Path, capsys) -> None:
    db = _export(sample_ifc, tmp_path)
    rows = _json(capsys, [str(db), "counts", "--by", "storey"])
    con = sqlite3.connect(db)
    expected = con.execute(
        "SELECT SUM(n) FROM v_counts WHERE ifc_class='IfcWall' AND storey='Level 1'"
    ).fetchone()[0]
    got = {(r["ifc_class"], r["storey"]): r["elements"] for r in rows}
    assert got[("IfcWall", "Level 1")] == expected
    assert sum(got.values()) == con.execute("SELECT COUNT(*) FROM elements").fetchone()[0]


def test_counts_chart_from_csv_folder(sample_ifc: Path, tmp_path: Path, capsys) -> None:
    _export(sample_ifc, tmp_path)
    out = tmp_path / "counts.png"
    assert charts.main([str(tmp_path / "project_csv"), "counts", "--out", str(out)]) == 0
    assert out.read_bytes()[:8] == b"\x89PNG\r\n\x1a\n"


def test_completeness_matches_sql(sample_ifc: Path, tmp_path: Path, capsys) -> None:
    db = _export(sample_ifc, tmp_path)
    rows = _json(
        capsys,
        [
            str(db),
            "completeness",
            "--property",
            "Pset_WallCommon.FireRating",
            "--class",
            "IfcWall",
            "--class",
            "IfcColumn",
        ],
    )
    con = sqlite3.connect(db)
    walls = con.execute("SELECT COUNT(*) FROM elements WHERE ifc_class='IfcWall'").fetchone()[0]
    filled = con.execute(
        "SELECT COUNT(DISTINCT guid) FROM v_props WHERE ifc_class='IfcWall' AND pset='Pset_WallCommon' "
        "AND property='FireRating' AND TRIM(value) <> ''"
    ).fetchone()[0]
    by_class = {r["ifc_class"]: r for r in rows}
    assert by_class["IfcWall"]["elements"] == walls
    assert by_class["IfcWall"]["filled"] == filled
    assert by_class["IfcWall"]["pct"] == round(100 * filled / walls, 1)
    assert by_class["IfcColumn"]["pct"] == 0.0  # asked for explicitly: missing is 0 %


def test_completeness_auto_leaves_unused_cells_empty(sample_ifc: Path, tmp_path: Path, capsys) -> None:
    db = _export(sample_ifc, tmp_path)
    out = tmp_path / "fill.svg"
    rows = _json(capsys, [str(db), "completeness", "--out", str(out)])
    assert out.read_text(encoding="utf-8").lstrip().startswith("<?xml")
    assert all(r["pct"] is None for r in rows if r["filled"] == 0)
    assert any(r["pct"] and r["pct"] > 0 for r in rows)


def test_diff_by_guid(sample_ifc: Path, tmp_path: Path, capsys) -> None:
    import ifcopenshell

    db1 = _export(sample_ifc, tmp_path, "v1")
    v2 = tmp_path / "v2.ifc"
    model = ifcopenshell.open(str(sample_ifc))
    model.remove(model.by_type("IfcFurniture")[0])
    model.write(str(v2))
    db2 = _export(v2, tmp_path, "v2")
    rows = _json(capsys, [str(db1), "diff", "--against", str(db2)])
    got = {(r["ifc_class"], r["change"]): r["elements"] for r in rows}
    assert got[("IfcFurniture", "removed")] == 1
    assert not any(change == "added" for _, change in got)
    assert got[("IfcWall", "unchanged")] >= 1


def test_chart_bad_input(sample_ifc: Path, tmp_path: Path) -> None:
    db = _export(sample_ifc, tmp_path)
    assert charts.main([str(tmp_path / "missing.sqlite"), "counts"]) == 2
    assert charts.main([str(db), "diff"]) == 2  # no --against
    assert charts.main([str(db), "counts", "--out", str(tmp_path / "x.jpg")]) == 2
    assert charts.main([str(db), "counts", "--model", "nope"]) == 2
    assert charts.main([str(db), "completeness", "--pset", "Pset_DoesNotExist"]) == 2
    not_db = tmp_path / "not.sqlite"
    not_db.write_text("plain text", encoding="utf-8")
    assert charts.main([str(not_db), "counts"]) == 2
