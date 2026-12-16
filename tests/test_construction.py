"""Tests for the construction plugin scripts (quantity takeoff and 4D links)."""

from __future__ import annotations

import json
from pathlib import Path

import ifcopenshell
import ifcopenshell.api.pset
import pytest
from conftest import load_script

qto = load_script("plugins/construction/skills/quantity-takeoff/scripts/qto_from_ifc.py")
sched = load_script("plugins/construction/skills/4d-scheduling/scripts/link_schedule.py")


def with_wall_quantities(path: Path) -> Path:
    model = ifcopenshell.open(str(path))
    for wall in model.by_type("IfcWall"):
        q = ifcopenshell.api.pset.add_qto(model, product=wall, name="Qto_WallBaseQuantities")
        ifcopenshell.api.pset.edit_qto(model, qto=q, properties={"NetVolume": 1.5, "Length": 5.0})
        pset = ifcopenshell.api.pset.add_pset(model, product=wall, name="Pset_Construction")
        ifcopenshell.api.pset.edit_pset(model, pset=pset, properties={"TaskId": "T1"})
    model.write(str(path))
    return path


def test_qto_groups_and_sums(
    sample_ifc_copy: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    path = with_wall_quantities(sample_ifc_copy)
    out = tmp_path / "qto.csv"
    assert (
        qto.main(
            [
                str(path),
                "--class",
                "IfcWall",
                "--group-by",
                "class,type",
                "--csv",
                str(out),
                "--format",
                "json",
            ]
        )
        == 0
    )
    rows = json.loads(capsys.readouterr().out)["rows"]
    assert rows == [{"class": "IfcWall", "type": "WAL-EXT-200", "count": 4, "Length": 20.0, "NetVolume": 6.0}]
    assert out.read_text(encoding="utf-8").splitlines()[0] == "class,type,count,Length,NetVolume"


def test_qto_counts_each_quantity_once_and_skips_dimensions(
    sample_ifc_copy: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    model = ifcopenshell.open(str(sample_ifc_copy))
    for wall in model.by_type("IfcWall"):
        q = ifcopenshell.api.pset.add_qto(model, product=wall, name="Qto_WallBaseQuantities")
        ifcopenshell.api.pset.edit_qto(
            model, qto=q, properties={"NetVolume": 1.5, "Length": 5.0, "Width": 0.2, "Height": 3.0}
        )
        # Revit-style duplicate set; a different NetVolume shows which set wins.
        q = ifcopenshell.api.pset.add_qto(model, product=wall, name="BaseQuantities")
        ifcopenshell.api.pset.edit_qto(model, qto=q, properties={"NetVolume": 9.0, "GrossArea": 15.0})
    model.write(str(sample_ifc_copy))
    args = [str(sample_ifc_copy), "--class", "IfcWall", "--group-by", "class", "--format", "json"]
    assert qto.main(args) == 0
    rows = json.loads(capsys.readouterr().out)["rows"]
    assert rows == [{"class": "IfcWall", "count": 4, "GrossArea": 60.0, "Length": 20.0, "NetVolume": 6.0}]


def test_qto_flags_missing_quantities(sample_ifc: Path, capsys: pytest.CaptureFixture[str]) -> None:
    assert qto.main([str(sample_ifc), "--format", "json"]) == 1
    info = json.loads(capsys.readouterr().out)
    assert len(info["missing_quantities"]) == info["elements"] > 0


def test_qto_bad_input(sample_ifc: Path, tmp_path: Path) -> None:
    assert qto.main([str(tmp_path / "none.ifc")]) == 2
    assert qto.main([str(sample_ifc), "--group-by", "colour"]) == 2


TASKS = """id,name,start,finish,selector
T1,Walls level 1,2027-01-04,2027-01-15,class=IfcWall;storey=Level 1
T2,Columns,2027-01-01,2027-01-03,class=IfcColumn
T3,Roof,2027-02-10,2027-02-01,class=IfcRoof
"""


def test_schedule_selectors(sample_ifc: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    tasks = tmp_path / "tasks.csv"
    tasks.write_text(TASKS, encoding="utf-8")
    out = tmp_path / "links.csv"
    assert sched.main([str(sample_ifc), str(tasks), "--out", str(out), "--format", "json"]) == 1
    info = json.loads(capsys.readouterr().out)
    assert info["per_task"] == {"T1": 4, "T2": 3}
    rules = {f["rule"] for f in info["findings"]}
    assert rules == {"bad-dates", "task-no-elements", "unlinked-elements"}
    assert len(out.read_text(encoding="utf-8").splitlines()) == 1 + 7


def test_schedule_task_property(
    sample_ifc_copy: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    path = with_wall_quantities(sample_ifc_copy)
    tasks = tmp_path / "tasks.csv"
    tasks.write_text("id,name,start,finish\nT1,Walls,2027-01-04,2027-01-15\n", encoding="utf-8")
    assert (
        sched.main([str(path), str(tasks), "--task-property", "Pset_Construction.TaskId", "--format", "json"])
        == 1
    )
    info = json.loads(capsys.readouterr().out)
    assert info["per_task"] == {"T1": 4}
    assert {f["rule"] for f in info["findings"]} == {"unlinked-elements"}


def test_schedule_bad_input(sample_ifc: Path, tmp_path: Path) -> None:
    bad = tmp_path / "bad.csv"
    bad.write_text("task,when\nA,today\n", encoding="utf-8")
    assert sched.main([str(sample_ifc), str(bad)]) == 2
    sel = tmp_path / "sel.csv"
    sel.write_text("id,name,start,finish,selector\nA,a,2027-01-01,2027-01-02,colour=red\n", encoding="utf-8")
    assert sched.main([str(sample_ifc), str(sel)]) == 2
    assert sched.main([str(sample_ifc), str(sel), "--task-property", "NoDot"]) == 2
