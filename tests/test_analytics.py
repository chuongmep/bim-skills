"""Tests for the data plugin (IFC to SQLite export, charts from the export)."""

from __future__ import annotations

import csv
import json
import shutil
import sqlite3
from pathlib import Path

import ifcopenshell
from conftest import ROOT, load_script

tool = load_script("plugins/data/skills/sqlite-bim/scripts/ifc_to_sqlite.py")


def test_export_matches_model(sample_ifc: Path, tmp_path: Path) -> None:
    db = tmp_path / "project.sqlite"
    assert tool.main([str(sample_ifc), "-o", str(db), "--csv", str(tmp_path / "csv")]) == 0
    model = ifcopenshell.open(str(sample_ifc))
    con = sqlite3.connect(db)
    n_elements = con.execute("SELECT COUNT(*) FROM elements").fetchone()[0]
    physical = [
        e
        for e in model.by_type("IfcElement")
        if not e.is_a("IfcFeatureElement") and not e.is_a("IfcVirtualElement")
    ]
    assert n_elements == len(physical) + len(model.by_type("IfcSpatialElement"))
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


def test_export_skips_feature_and_virtual_elements(sample_ifc: Path, tmp_path: Path) -> None:
    import ifcopenshell.api.feature
    import ifcopenshell.api.root

    model = ifcopenshell.open(str(sample_ifc))
    wall = next(w for w in model.by_type("IfcWall") if w.Name == "WAL-EXT-200-01")
    opening = ifcopenshell.api.root.create_entity(model, ifc_class="IfcOpeningElement", name="Opening-1")
    ifcopenshell.api.feature.add_feature(model, feature=opening, element=wall)
    source = tmp_path / "with-opening.ifc"
    model.write(str(source))
    db = tmp_path / "opening.sqlite"
    assert tool.main([str(source), "-o", str(db)]) == 0
    con = sqlite3.connect(db)
    classes = {r[0] for r in con.execute("SELECT DISTINCT ifc_class FROM elements")}
    assert "IfcOpeningElement" not in classes
    assert con.execute("SELECT COUNT(*) FROM elements WHERE ifc_class='IfcWall'").fetchone()[0] == 4
    con.close()


def test_export_creates_missing_output_folder_and_reports_write_errors(
    sample_ifc: Path, tmp_path: Path, capsys
) -> None:
    db = tmp_path / "new" / "sub" / "project.sqlite"
    assert tool.main([str(sample_ifc), "-o", str(db)]) == 0
    assert db.is_file()
    blocker = tmp_path / "blocker"
    blocker.write_text("not a folder", encoding="utf-8")
    assert tool.main([str(sample_ifc), "-o", str(blocker / "project.sqlite")]) == 2
    assert "error:" in capsys.readouterr().err


def test_export_requires_overwrite_for_existing_csv(sample_ifc: Path, tmp_path: Path) -> None:
    csv_dir = tmp_path / "csv"
    assert tool.main([str(sample_ifc), "-o", str(tmp_path / "a.sqlite"), "--csv", str(csv_dir)]) == 0
    assert tool.main([str(sample_ifc), "-o", str(tmp_path / "b.sqlite"), "--csv", str(csv_dir)]) == 2
    assert (
        tool.main(
            [
                str(sample_ifc),
                "-o",
                str(tmp_path / "b.sqlite"),
                "--csv",
                str(csv_dir),
                "--overwrite",
            ]
        )
        == 0
    )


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
    spatial = "('IfcSite','IfcBuilding','IfcBuildingStorey','IfcSpace')"
    physical = con.execute(f"SELECT COUNT(*) FROM elements WHERE ifc_class NOT IN {spatial}").fetchone()[0]
    assert sum(got.values()) == physical
    every = _json(capsys, [str(db), "counts", "--all-classes"])
    assert sum(r["elements"] for r in every) == con.execute("SELECT COUNT(*) FROM elements").fetchone()[0]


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
    assert got[("IfcWall", "kept")] >= 1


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


def _mm_model(path: Path) -> Path:
    """Revit-style units: mm lengths, m2 areas, m3 volumes; a wall placed inside a space."""
    import ifcopenshell.api

    f = ifcopenshell.file(schema="IFC4")
    run = ifcopenshell.api.run
    project = run("root.create_entity", f, ifc_class="IfcProject", name="P")
    units = [
        run("unit.add_si_unit", f, unit_type="LENGTHUNIT", prefix="MILLI"),
        run("unit.add_si_unit", f, unit_type="AREAUNIT"),
        run("unit.add_si_unit", f, unit_type="VOLUMEUNIT"),
    ]
    run("unit.assign_unit", f, units=units)
    site = run("root.create_entity", f, ifc_class="IfcSite", name="S")
    storey = run("root.create_entity", f, ifc_class="IfcBuildingStorey", name="Level 2")
    storey.Elevation = 3000.0
    space = run("root.create_entity", f, ifc_class="IfcSpace", name="101")
    run("aggregate.assign_object", f, products=[site], relating_object=project)
    run("aggregate.assign_object", f, products=[storey], relating_object=site)
    run("aggregate.assign_object", f, products=[space], relating_object=storey)
    wall = run("root.create_entity", f, ifc_class="IfcWall", name="W")
    run("spatial.assign_container", f, products=[wall], relating_structure=space)
    qto = run("pset.add_qto", f, product=wall, name="Qto_WallBaseQuantities")
    run("pset.edit_qto", f, qto=qto, properties={"Length": 5000.0, "NetSideArea": 12.0, "NetVolume": 2.4})
    f.write(str(path))
    return path


def test_quantities_stored_in_si_by_their_own_unit(tmp_path: Path) -> None:
    model = _mm_model(tmp_path / "mm.ifc")
    db = tmp_path / "mm.sqlite"
    assert tool.main([str(model), "-o", str(db)]) == 0
    con = sqlite3.connect(db)
    got = {
        name: (round(value, 6), kind, unit)
        for name, value, kind, unit in con.execute("SELECT name, value, kind, unit FROM quantities")
    }
    # A length-scale cube would give 2.4e-9 m3: the volume must keep its own (m3) unit.
    assert got == {
        "Length": (5.0, "length", "m"),
        "NetSideArea": (12.0, "area", "m2"),
        "NetVolume": (2.4, "volume", "m3"),
    }
    units = con.execute("SELECT length_unit_m, area_unit_m2, volume_unit_m3 FROM models").fetchone()
    assert units == (0.001, 1.0, 1.0)
    storey, elevation, container = con.execute(
        "SELECT storey, storey_elevation, container FROM elements WHERE ifc_class='IfcWall'"
    ).fetchone()
    assert (storey, elevation, container) == ("Level 2", 3.0, "101")


def test_charts_survive_cp1252_stdout(sample_ifc: Path, tmp_path: Path) -> None:
    """An agent's pipe on Windows is cp1252: the table must print and the chart must exist."""
    import os
    import subprocess
    import sys

    db = _export(sample_ifc, tmp_path)
    out = tmp_path / "counts.png"
    script = Path(charts.__file__)
    env = {**os.environ, "PYTHONIOENCODING": "cp1252"}
    result = subprocess.run(
        [sys.executable, str(script), str(db), "counts", "--by", "storey", "--out", str(out)],
        capture_output=True,
        env=env,
        check=False,
    )
    assert result.returncode == 0, result.stderr.decode("utf-8", "replace")
    assert out.read_bytes()[:8] == b"\x89PNG\r\n\x1a\n"


# --- schedule-excel-roundtrip: dry-run diff ----------------------------------------
excel_diff = load_script("plugins/data/skills/schedule-excel-roundtrip/scripts/excel_diff.py")


def _workbook(path: Path, rows: list[list]) -> Path:
    from openpyxl import Workbook

    wb = Workbook()
    ws = wb.active
    ws.title = "Doors"
    for row in rows:
        ws.append(row)
    wb.save(path)
    return path


def test_excel_diff_reports_changes_and_problems(tmp_path: Path, capsys) -> None:
    import json

    header = ["UniqueId", "Mark", "Fire Rating", "Area [m2] [RO]"]
    exported = _workbook(
        tmp_path / "a.xlsx",
        [header, ["u1", "D01", "EI 30", 2.1], ["u2", "D02", None, 2.1], ["u3", "D03", "EI 60", 2.0]],
    )
    edited = _workbook(
        tmp_path / "b.xlsx",
        [
            header,
            ["u1", "D01", "EI 60", 2.1],  # changed
            ["u2", "D02", "", 2.5],  # read-only edited; "" equals empty
            ["u2", "D02b", None, 2.1],  # duplicate key
            ["u9", "D09", None, 1.0],  # not in export
        ],
    )
    assert excel_diff.main([str(exported), str(edited), "--format", "json"]) == 1
    out = json.loads(capsys.readouterr().out)
    assert out["changes"] == [
        {"sheet": "Doors", "key": "u1", "parameter": "Fire Rating", "old": "EI 30", "new": "EI 60"}
    ]
    problems = {(p["key"], p["problem"].split(":")[0].split(" (")[0]) for p in out["problems"]}
    assert {
        ("u2", "read-only edited"),
        ("u2", "duplicate key"),
        ("u9", "row not in export"),
        ("u3", "row deleted"),
    } <= problems
    assert excel_diff.main([str(exported), str(exported)]) == 0
    assert excel_diff.main([str(exported), str(tmp_path / "missing.xlsx")]) == 2
    assert excel_diff.main([str(exported), str(edited), "--key", "GUID"]) == 2


def test_excel_diff_read_only_matches_header_with_unit(tmp_path: Path, capsys) -> None:
    import json

    header = ["UniqueId", "Mark", "Area [m2]"]
    exported = _workbook(tmp_path / "a.xlsx", [header, ["u1", "D01", 10]])
    edited = _workbook(tmp_path / "b.xlsx", [header, ["u1", "D01", 11]])
    assert excel_diff.main([str(exported), str(edited), "--read-only", "Area", "--format", "json"]) == 1
    out = json.loads(capsys.readouterr().out)
    assert out["changes"] == []
    assert out["problems"][0]["parameter"] == "Area [m2]"
    assert out["problems"][0]["problem"].startswith("read-only edited")


def test_excel_diff_csv_refused_while_problems_remain(tmp_path: Path, capsys) -> None:
    header = ["UniqueId", "Mark"]
    exported = _workbook(tmp_path / "a.xlsx", [header, ["u1", "D01"], ["u2", "D02"]])
    edited = _workbook(tmp_path / "b.xlsx", [header, ["u1", "D01x"]])  # u2 deleted
    assert excel_diff.main([str(exported), str(edited), "--format", "csv"]) == 1
    captured = capsys.readouterr()
    assert captured.out == ""
    assert "no CSV written" in captured.err
    clean = _workbook(tmp_path / "c.xlsx", [header, ["u1", "D01x"], ["u2", "D02"]])
    assert excel_diff.main([str(exported), str(clean), "--format", "csv"]) == 1
    assert "u1,Mark,D01,D01x" in capsys.readouterr().out


def test_excel_diff_skips_sheets_without_key(tmp_path: Path, capsys) -> None:
    from openpyxl import Workbook

    def book(path: Path, mark: str) -> Path:
        wb = Workbook()
        ws = wb.active
        ws.title = "Doors"
        ws.append(["UniqueId", "Mark"])
        ws.append(["u1", mark])
        ids = wb.create_sheet("Parameters")
        ids.append(["Column", "BuiltInParameter"])
        ids.append(["Mark", "ALL_MODEL_MARK"])
        wb.save(path)
        return path

    a, b = book(tmp_path / "a.xlsx", "D01"), book(tmp_path / "b.xlsx", "D02")
    assert excel_diff.main([str(a), str(b), "--format", "csv"]) == 1
    captured = capsys.readouterr()
    assert "sheet skipped" in captured.err
    assert "u1,Mark,D01,D02" in captured.out


def test_duplicate_globalid_exported_once_with_warning(sample_ifc_copy: Path, tmp_path: Path, capsys) -> None:
    model = ifcopenshell.open(str(sample_ifc_copy))
    walls = model.by_type("IfcWall")
    walls[1].GlobalId = walls[0].GlobalId
    model.write(str(sample_ifc_copy))
    db = tmp_path / "dup.sqlite"
    assert tool.main([str(sample_ifc_copy), "-o", str(db)]) == 0
    assert "reuse a GlobalId" in capsys.readouterr().err
    con = sqlite3.connect(db)
    guid = walls[0].GlobalId
    assert con.execute("SELECT COUNT(*) FROM elements WHERE guid=?", (guid,)).fetchone()[0] == 1
    rows = con.execute(
        "SELECT COUNT(*) FROM properties WHERE guid=? GROUP BY pset, name HAVING COUNT(*) > 1", (guid,)
    ).fetchall()
    assert rows == []


def test_properties_keep_measure_type_si_and_lists(tmp_path: Path) -> None:
    import ifcopenshell.api.pset
    import ifcopenshell.api.root
    import ifcopenshell.api.unit

    model = ifcopenshell.file(schema="IFC4")
    ifcopenshell.api.root.create_entity(model, ifc_class="IfcProject", name="P")
    mm = ifcopenshell.api.unit.add_si_unit(model, unit_type="LENGTHUNIT", prefix="MILLI")
    ifcopenshell.api.unit.assign_unit(model, units=[mm])
    door = ifcopenshell.api.root.create_entity(model, ifc_class="IfcDoor", name="D1")
    pset = ifcopenshell.api.pset.add_pset(model, product=door, name="ACME_Door")
    pset.HasProperties = [
        model.createIfcPropertySingleValue(
            "Width", None, model.create_entity("IfcPositiveLengthMeasure", 900.0)
        ),
        model.createIfcPropertySingleValue("Code", None, model.create_entity("IfcLabel", "007")),
        model.createIfcPropertyEnumeratedValue(
            "Finish", None, [model.create_entity("IfcLabel", "Oak"), model.create_entity("IfcLabel", "Matt")]
        ),
    ]
    path = tmp_path / "door.ifc"
    model.write(str(path))
    db = tmp_path / "door.sqlite"
    assert tool.main([str(path), "-o", str(db)]) == 0
    con = sqlite3.connect(db)
    rows = {r[0]: r[1:] for r in con.execute("SELECT name, value, num, measure_type, num_si FROM properties")}
    assert rows["Width"][2] == "IfcPositiveLengthMeasure"
    assert rows["Width"][1] == 900.0 and abs(rows["Width"][3] - 0.9) < 1e-9
    assert rows["Code"][0] == "007" and rows["Code"][3] is None
    assert rows["Finish"][0] == "Oak; Matt"
    meta = con.execute("SELECT authoring_tool, file_timestamp, file_sha256 FROM models").fetchone()
    assert len(meta[2]) == 64


def test_counts_skip_spatial_and_split_storeys_per_model(sample_ifc: Path, tmp_path: Path, capsys) -> None:
    import json

    other = tmp_path / "copy.ifc"
    shutil.copy(sample_ifc, other)
    db = tmp_path / "two.sqlite"
    assert tool.main([str(sample_ifc), str(other), "-o", str(db)]) == 0
    capsys.readouterr()
    assert charts.main([str(db), "counts", "--by", "storey", "--format", "json"]) == 0
    rows = json.loads(capsys.readouterr().out)
    classes = {r["ifc_class"] for r in rows}
    assert "IfcBuildingStorey" not in classes and "IfcSite" not in classes and "IfcWall" in classes
    storeys = {r["storey"] for r in rows}
    assert "sample-model: Level 1" in storeys and "copy: Level 1" in storeys
    assert charts.main([str(db), "counts", "--all-classes", "--format", "json"]) == 0
    assert "IfcBuildingStorey" in {r["ifc_class"] for r in json.loads(capsys.readouterr().out)}
    assert charts.main([str(db), "counts", "--by", "storey", "--out", str(tmp_path / "c.png")]) == 0
    out = capsys.readouterr().out
    assert "str" not in out.splitlines()[1]  # no dtype row in the table


def test_excel_diff_flags_text_turned_into_number(tmp_path: Path, capsys) -> None:
    import json

    header = ["UniqueId", "Mark"]
    exported = _workbook(tmp_path / "a.xlsx", [header, ["u1", "001"], ["u2", "D02"]])
    edited = _workbook(tmp_path / "b.xlsx", [header, ["u1", 1], ["u2", "D03"]])
    assert excel_diff.main([str(exported), str(edited), "--format", "json"]) == 1
    out = json.loads(capsys.readouterr().out)
    assert [c["key"] for c in out["changes"]] == ["u2"]
    assert any(p["key"] == "u1" and "text became a number" in p["problem"] for p in out["problems"])


speckle = load_script("plugins/data/skills/speckle/scripts/speckle_inventory.py")


def test_speckle_inventory_from_json(tmp_path: Path, capsys, monkeypatch) -> None:
    import json

    mesh = {"speckle_type": "Objects.Geometry.Mesh", "units": "mm"}
    wall = {
        "speckle_type": "Objects.BuiltElements.Wall",
        "applicationId": "a1",
        "units": "mm",
        "displayValue": [mesh, mesh],
        "properties": {"Fire Rating": "EI 60"},
    }
    bare = {"speckle_type": "Objects.Other.Revit.RevitInstance", "units": "m", "displayValue": [mesh]}
    root = {
        "speckle_type": "Speckle.Core.Models.Collection",
        "elements": [{"speckle_type": "Speckle.Core.Models.Collection", "elements": [wall, bare]}],
    }
    dump = tmp_path / "dump.json"
    dump.write_text(json.dumps(root), encoding="utf-8-sig")
    assert speckle.main(["--from-json", str(dump), "--format", "json"]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["objects"] == 4 and "Objects.Geometry.Mesh" not in out["by_speckle_type"]
    assert out["elements_with_display"] == 2
    assert out["elements_without_properties"] == 1 and out["elements_without_application_id"] == 1
    assert out["units"] == {"mm": 1, "m": 1}
    assert speckle.main(["--from-json", str(dump), "--include-display", "--format", "json"]) == 0
    assert json.loads(capsys.readouterr().out)["by_speckle_type"]["Objects.Geometry.Mesh"] == 3
    monkeypatch.delenv("SPECKLE_TOKEN", raising=False)
    assert speckle.main(["https://app.speckle.systems/projects/p1/models/m1@v1"]) == 2
    assert "SPECKLE_TOKEN" in capsys.readouterr().err
    monkeypatch.setenv("SPECKLE_TOKEN", "x")
    assert speckle.main(["https://example.com/streams/p1"]) == 2
    assert speckle.parse_url("https://app.speckle.systems/projects/p1/models/m1@v1")["version"] == "v1"
    assert speckle.main([]) == 2


# --- speckle 2026.9: bundle Model and receive3 dispatch ------------------------------


def test_speckle_script_declares_bundle_sdk_and_python_311() -> None:
    source = (
        ROOT / "plugins" / "data" / "skills" / "speckle" / "scripts" / "speckle_inventory.py"
    ).read_text(encoding="utf-8")
    assert '# requires-python = ">=3.11"' in source
    assert 'dependencies = ["specklepy[bundle]==2026.9.3"]' in source
    assert "operations.receive3(account, project_id, model_id, version_id" in source


def test_speckle_bundle_model_inventory() -> None:
    class Obj:
        def __init__(self, kind: str, app: str | None, geoms: int, props=None, type_props=None):
            self._kind = kind
            self.application_id = app
            self.geometries = [object()] * geoms
            self.properties = props or {}
            self.type_properties = type_props or {}

        def __getitem__(self, key: str):
            if key == "speckle_type":
                return self._kind
            if key == "units":
                return None
            raise KeyError(key)

    class Model:
        bundle = object()
        units = "mm"
        objects = [
            Obj("Objects.BuiltElements.Wall", "a1", 1, props={"Fire Rating": "EI 60"}),
            Obj("Objects.BuiltElements.Wall", None, 1, type_props={"Reference": "W1"}),
            Obj("Objects.BuiltElements.Wall", None, 1),
            Obj("Objects.BuiltElements.Column", "c1", 0),
        ]

    out = speckle.inventory(Model())
    assert out["objects"] == 4
    assert out["by_speckle_type"] == {"Objects.BuiltElements.Wall": 3, "Objects.BuiltElements.Column": 1}
    assert out["elements_with_display"] == 3
    assert out["elements_without_properties"] == 1  # type properties count as properties
    assert out["elements_without_application_id"] == 2
    assert out["units"] == {"mm": 3}


def test_speckle_receive_dispatches_bundle_to_receive3(monkeypatch) -> None:
    import sys
    import types

    calls: list[tuple] = []
    state = {"ref": "bundle.p1.m1.v1"}

    class Version:
        def __init__(self, ref: str):
            self.referenced_object = ref
            self.source_application = "Revit"
            self.created_at = "2026-12-17T00:00:00Z"

    class VersionResource:
        def get_versions(self, model_id: str, project_id: str, *, limit: int = 1):
            assert limit == 1
            return types.SimpleNamespace(items=[types.SimpleNamespace(id="v-latest")])

        def get(self, version_id: str, project_id: str):
            calls.append(("version.get", version_id, project_id))
            return Version(state["ref"])

    class Client:
        def __init__(self, host: str, use_ssl: bool):
            self.host = host
            self.version = VersionResource()

        def authenticate_with_token(self, token: str) -> None:
            assert token == "tok"

    class Operations:
        @staticmethod
        def receive3(account, project_id, model_id, version_id, **kwargs):
            calls.append(("receive3", account, project_id, model_id, version_id, kwargs))
            return "MODEL"

        @staticmethod
        def receive(reference, transport):
            calls.append(("receive", reference, transport))
            return "BASE"

    class Transport:
        def __init__(self, stream_id: str, client) -> None:
            self.stream_id = stream_id

    api = types.ModuleType("specklepy.api")
    api.operations = Operations  # type: ignore[attr-defined]
    client_mod = types.ModuleType("specklepy.api.client")
    client_mod.SpeckleClient = Client  # type: ignore[attr-defined]
    credentials = types.ModuleType("specklepy.api.credentials")
    credentials.get_account_from_token = lambda token, url: ("ACCOUNT", token, url)  # type: ignore[attr-defined]
    transports = types.ModuleType("specklepy.transports")
    server = types.ModuleType("specklepy.transports.server")
    server.ServerTransport = Transport  # type: ignore[attr-defined]
    for name, module in {
        "specklepy": types.ModuleType("specklepy"),
        "specklepy.api": api,
        "specklepy.api.client": client_mod,
        "specklepy.api.credentials": credentials,
        "specklepy.transports": transports,
        "specklepy.transports.server": server,
    }.items():
        monkeypatch.setitem(sys.modules, name, module)

    root, info = speckle.receive("https://app.speckle.systems/projects/p1/models/m1@v1", "tok")
    assert root == "MODEL" and info["version"] == "v1"
    assert [c[0] for c in calls] == ["version.get", "receive3"]
    _, account, project, model, version, kwargs = calls[1]
    assert (account, project, model, version) == (
        ("ACCOUNT", "tok", "https://app.speckle.systems"),
        "p1",
        "m1",
        "v1",
    )
    assert kwargs["mark_received"] is False

    calls.clear()
    state["ref"] = "abc123hash"
    root, info = speckle.receive("https://app.speckle.systems/projects/p1/models/m1", "tok")
    assert root == "BASE" and info["version"] == "v-latest"
    assert [c[0] for c in calls] == ["version.get", "receive"]
    assert calls[1][1] == "abc123hash"


def test_counts_and_completeness_skip_feature_and_virtual_elements() -> None:
    import polars as pl

    elements = pl.DataFrame(
        {
            "model": ["m", "m", "m", "m"],
            "guid": ["g1", "g2", "g3", "g4"],
            "ifc_class": ["IfcWall", "IfcOpeningElement", "IfcVirtualElement", "IfcSpace"],
            "storey": ["L1", "L1", "L1", "L1"],
            "storey_elevation": [0.0, 0.0, 0.0, 0.0],
        }
    )
    properties = pl.DataFrame(
        {
            "model": ["m", "m"],
            "guid": ["g1", "g4"],
            "pset": ["Pset_WallCommon", "Pset_SpaceCommon"],
            "name": ["FireRating", "Reference"],
            "value": ["REI 60", "101"],
            "num": [None, None],
        }
    )
    frames = {"elements": elements, "properties": properties}

    physical = charts.counts(frames, None)
    assert set(physical["ifc_class"].to_list()) == {"IfcWall"}
    everything = charts.counts(frames, None, True)
    assert {"IfcWall", "IfcOpeningElement", "IfcVirtualElement", "IfcSpace"} <= set(
        everything["ifc_class"].to_list()
    )

    complete = charts.completeness(frames, ["Pset_WallCommon.FireRating"], None, None, 12)
    assert set(complete["ifc_class"].to_list()) == {"IfcWall"}
    complete_all = charts.completeness(
        frames,
        ["Pset_WallCommon.FireRating", "Pset_SpaceCommon.Reference"],
        None,
        None,
        12,
        True,
    )
    assert {"IfcWall", "IfcSpace"} <= set(complete_all["ifc_class"].to_list())


# --- bcf-workflow: minimum fields and malformed input --------------------------------

bcf = load_script("plugins/data/skills/bcf-workflow/scripts/bcf_tool.py")


def _bcf_issue(**fields) -> dict:
    return {
        "schema": "bim-skills/issues@1",
        "source": "test",
        "models": ["arch.ifc"],
        "issues": [{"id": "X-1", "title": "A topic", **fields}],
    }


def test_bcf_from_issues_requires_title_and_keeps_optional_id(tmp_path: Path, capsys) -> None:
    source, out = tmp_path / "missing-title.json", tmp_path / "x.bcf"
    source.write_text(json.dumps(_bcf_issue(title="")), encoding="utf-8")
    assert bcf.main(["from-issues", str(source), "-o", str(out)]) == 2
    assert "title" in capsys.readouterr().err and not out.exists()

    no_id = {
        "schema": "bim-skills/issues@1",
        "source": "test",
        "models": ["arch.ifc"],
        "issues": [{"title": "Missing fire rating", "category": "data", "severity": "minor"}],
    }
    source = tmp_path / "no-id.json"
    source.write_text(json.dumps(no_id), encoding="utf-8")
    assert bcf.main(["from-issues", str(source), "-o", str(out)]) == 0
    assert "neither data.key nor id" in capsys.readouterr().err
    assert len(bcf.read_topics(out)) == 1


def test_bcf_rejects_malformed_issues_without_traceback(tmp_path: Path, capsys) -> None:
    malformed = [
        {"title": "Bad elements", "elements": ["0VA39624vBIxhRAWxx_WMZ"]},
        {"title": "Bad guid", "elements": [{"ifc_class": "IfcWall"}]},
        {"title": "Bad location", "location": "here"},
        {"title": "Short location", "location": [1, 2]},
        {"title": "Bad labels", "labels": "STR"},
        {"title": "Bad data", "data": "not an object"},
        {"title": "Bad id", "id": 7},
    ]
    for n, issue in enumerate(malformed):
        source, out = tmp_path / f"bad{n}.json", tmp_path / f"bad{n}.bcf"
        source.write_text(
            json.dumps(
                {
                    "schema": "bim-skills/issues@1",
                    "source": "test",
                    "models": ["arch.ifc"],
                    "issues": [issue],
                }
            ),
            encoding="utf-8",
        )
        assert bcf.main(["from-issues", str(source), "-o", str(out)]) == 2, issue["title"]
        err = capsys.readouterr().err
        assert "error:" in err and "Traceback" not in err
        assert not out.exists()

    source = tmp_path / "bad-models.json"
    source.write_text(
        json.dumps(
            {
                "schema": "bim-skills/issues@1",
                "source": "test",
                "models": "arch.ifc",
                "issues": [{"id": "X-1", "title": "A topic"}],
            }
        ),
        encoding="utf-8",
    )
    assert bcf.main(["from-issues", str(source), "-o", str(tmp_path / "m.bcf")]) == 2
