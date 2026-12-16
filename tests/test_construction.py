"""Tests for the construction plugin scripts (takeoff, cost, 4D links, cranes, field, progress)."""

from __future__ import annotations

import csv
import json
from pathlib import Path

import ifcopenshell
import ifcopenshell.api.aggregate
import ifcopenshell.api.context
import ifcopenshell.api.pset
import ifcopenshell.api.root
import ifcopenshell.api.spatial
import ifcopenshell.api.unit
import ifcopenshell.guid
import pytest
from conftest import load_script

qto = load_script("plugins/construction/skills/quantity-takeoff/scripts/qto_from_ifc.py")
sched = load_script("plugins/construction/skills/4d-scheduling/scripts/link_schedule.py")
crane = load_script("plugins/construction/skills/site-logistics/scripts/crane_reach.py")
cost = load_script("plugins/construction/skills/cost-estimation/scripts/cost_from_qto.py")
deviation = load_script("plugins/construction/skills/as-built-verification/scripts/deviation_classes.py")
progress = load_script("plugins/construction/skills/progress-tracking/scripts/progress_to_ifc.py")
setting_out = load_script("plugins/construction/skills/field-bim/scripts/setting_out.py")


def with_wall_quantities(path: Path) -> Path:
    model = ifcopenshell.open(str(path))
    for wall in model.by_type("IfcWall"):
        q = ifcopenshell.api.pset.add_qto(model, product=wall, name="Qto_WallBaseQuantities")
        ifcopenshell.api.pset.edit_qto(model, qto=q, properties={"NetVolume": 1.5, "Length": 5.0})
        pset = ifcopenshell.api.pset.add_pset(model, product=wall, name="CPset_Construction")
        ifcopenshell.api.pset.edit_pset(model, pset=pset, properties={"TaskId": "T1"})
    model.write(str(path))
    return path


def add_curtain_wall(model, storey, qto_on_parent: bool = True):
    """A curtain wall (contained in the storey) made of two plates (not contained)."""
    api = ifcopenshell.api
    cw = api.root.create_entity(model, ifc_class="IfcCurtainWall", name="CW-01")
    api.spatial.assign_container(model, products=[cw], relating_structure=storey)
    plates = [api.root.create_entity(model, ifc_class="IfcPlate", name=f"CW-01-P{i}") for i in (1, 2)]
    api.aggregate.assign_object(model, products=plates, relating_object=cw)
    if qto_on_parent:
        q = api.pset.add_qto(model, product=cw, name="Qto_CurtainWallQuantities")
        api.pset.edit_qto(model, qto=q, properties={"GrossSideArea": 20.0})
    for plate in plates:
        q = api.pset.add_qto(model, product=plate, name="Qto_PlateBaseQuantities")
        api.pset.edit_qto(model, qto=q, properties={"NetArea": 10.0})
    return cw, plates


def mm_model(path: Path) -> Path:
    """IFC4 in millimetres, m2, m3 and tonnes, with one wall and an explicit-unit quantity."""
    api = ifcopenshell.api
    model = ifcopenshell.file(schema="IFC4")
    api.root.create_entity(model, ifc_class="IfcProject", name="mm")
    tonne_base = api.unit.add_si_unit(model, unit_type="MASSUNIT", prefix="KILO")
    tonne = model.createIfcConversionBasedUnit(
        model.createIfcDimensionalExponents(0, 1, 0, 0, 0, 0, 0),
        "MASSUNIT",
        "tonne",
        model.createIfcMeasureWithUnit(model.createIfcMassMeasure(1000.0), tonne_base),
    )
    units = [
        api.unit.add_si_unit(model, unit_type="LENGTHUNIT", prefix="MILLI"),
        api.unit.add_si_unit(model, unit_type="AREAUNIT"),
        api.unit.add_si_unit(model, unit_type="VOLUMEUNIT"),
        tonne,
    ]
    api.unit.assign_unit(model, units=units)
    storey = api.root.create_entity(model, ifc_class="IfcBuildingStorey", name="Level 1")
    wall = api.root.create_entity(model, ifc_class="IfcWall", name="W1")
    api.spatial.assign_container(model, products=[wall], relating_structure=storey)
    q = api.pset.add_qto(model, product=wall, name="Qto_WallBaseQuantities")
    api.pset.edit_qto(
        model, qto=q, properties={"Length": 5000.0, "NetSideArea": 15.0, "NetVolume": 3.0, "NetWeight": 7.2}
    )
    custom = api.pset.add_qto(model, product=wall, name="Custom_Quantities")
    api.pset.edit_qto(model, qto=custom, properties={"Perimeter": 12.0})
    metre = model.createIfcSIUnit(None, "LENGTHUNIT", None, "METRE")
    for quantity in custom.Quantities:
        quantity.Unit = metre  # explicit unit overrides the project's millimetres
    model.write(str(path))
    return path


# --- quantity takeoff ---------------------------------------------------------------


def test_qto_groups_and_sums(
    sample_ifc_copy: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    path = with_wall_quantities(sample_ifc_copy)
    out = tmp_path / "qto.csv"
    args = [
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
    assert qto.main(args) == 0
    rows = json.loads(capsys.readouterr().out)["rows"]
    assert rows == [
        {"class": "IfcWall", "type": "WAL-EXT-200", "count": 4, "Length_m": 20.0, "NetVolume_m3": 6.0}
    ]
    assert out.read_text(encoding="utf-8").splitlines()[0] == "class,type,count,Length_m,NetVolume_m3"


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
    assert rows == [
        {"class": "IfcWall", "count": 4, "GrossArea_m2": 60.0, "Length_m": 20.0, "NetVolume_m3": 6.0}
    ]


def test_qto_converts_each_quantity_with_its_own_unit(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    path = mm_model(tmp_path / "mm.ifc")
    assert qto.main([str(path), "--group-by", "class", "--format", "json"]) == 0
    row = json.loads(capsys.readouterr().out)["rows"][0]
    # mm length -> m; area and volume use AREAUNIT/VOLUMEUNIT (not the mm scale squared/cubed);
    # tonnes -> kg; the Perimeter quantity has its own unit (metre).
    assert row == {
        "class": "IfcWall",
        "count": 1,
        "Length_m": pytest.approx(5.0),
        "NetSideArea_m2": pytest.approx(15.0),
        "NetVolume_m3": pytest.approx(3.0),
        "NetWeight_kg": pytest.approx(7200.0),
        "Perimeter_m": pytest.approx(12.0),
    }


def test_qto_counts_aggregate_parts_once(sample_ifc_copy: Path, capsys: pytest.CaptureFixture[str]) -> None:
    model = ifcopenshell.open(str(sample_ifc_copy))
    add_curtain_wall(model, model.by_type("IfcBuildingStorey")[0])
    model.write(str(sample_ifc_copy))
    args = [str(sample_ifc_copy), "--class", "IfcCurtainWall", "--class", "IfcPlate", "--format", "json"]
    assert qto.main(args) == 0
    info = json.loads(capsys.readouterr().out)
    assert [a["class"] for a in info["aggregates_skipped"]] == ["IfcCurtainWall"]
    # the plates carry the storey of their curtain wall, and the parent's 20 m2 is not added again
    assert info["rows"] == [
        {"class": "IfcPlate", "type": "(no type)", "storey": "Level 1", "count": 2, "NetArea_m2": 20.0}
    ]
    # an aggregate selected without its parts is still counted
    assert qto.main([str(sample_ifc_copy), "--class", "IfcCurtainWall", "--format", "json"]) == 0
    assert json.loads(capsys.readouterr().out)["rows"][0]["GrossSideArea_m2"] == 20.0


def test_qto_flags_missing_quantities(sample_ifc: Path, capsys: pytest.CaptureFixture[str]) -> None:
    assert qto.main([str(sample_ifc), "--format", "json"]) == 1
    info = json.loads(capsys.readouterr().out)
    assert len(info["missing_quantities"]) == info["elements"] > 0


@pytest.mark.filterwarnings("ignore::pytest.PytestUnraisableExceptionWarning")
def test_qto_bad_input(sample_ifc: Path, tmp_path: Path) -> None:
    assert qto.main([str(tmp_path / "none.ifc")]) == 2
    assert qto.main([str(sample_ifc), "--group-by", "colour"]) == 2
    junk = tmp_path / "junk.ifc"
    junk.write_text("not an ifc", encoding="utf-8")
    assert qto.main([str(junk)]) == 2


# --- cost from takeoff --------------------------------------------------------------

RATES = """key,quantity,code,description,unit,rate,source,date
WAL-EXT-200,NetVolume_m3,C-200,Concrete wall,m3,100,Quote 12,2026-11-01
WAL-EXT-200,Length_m,J-01,Wall joint,m,2.5,Norm X,2026-11-01
WAL-EXT-200,Length_m,BAD,Wrong unit,m2,1,Norm X,2026-11-01
SLB-200,NetVolume_m3,C-SLB,Slab,m3,90,,
"""


def test_cost_prices_and_compares(
    sample_ifc_copy: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    path = with_wall_quantities(sample_ifc_copy)
    takeoff = tmp_path / "qto.csv"
    assert qto.main([str(path), "--class", "IfcWall", "--group-by", "type", "--csv", str(takeoff)]) == 0
    capsys.readouterr()
    rates = tmp_path / "rates.csv"
    rates.write_text(RATES, encoding="utf-8")
    estimate = tmp_path / "estimate.csv"
    assert (
        cost.main([str(takeoff), str(rates), "--key", "type", "--out", str(estimate), "--format", "json"])
        == 1
    )
    result = json.loads(capsys.readouterr().out)
    amounts = {line["code"]: line["amount"] for line in result["lines"]}
    assert amounts == {"C-200": 600.0, "J-01": 50.0}
    assert result["total"] == 650.0
    assert {f["rule"] for f in result["findings"]} == {"unit-mismatch", "unused-rate"}

    previous = tmp_path / "previous.csv"
    with previous.open("w", newline="", encoding="utf-8") as fh:
        writer = csv.DictWriter(fh, fieldnames=cost.OUT_FIELDS)
        writer.writeheader()
        writer.writerow({"key": "WAL-EXT-200", "code": "C-200", "quantity": 5.0, "amount": 500.0})
        writer.writerow({"key": "OLD", "code": "X", "quantity": 1, "amount": 10.0})
    assert cost.main([str(takeoff), str(rates), "--compare", str(previous), "--format", "json"]) == 1
    changes = {
        (c["code"], c["status"]): c["amount_change"] for c in json.loads(capsys.readouterr().out)["changes"]
    }
    assert changes == {("C-200", "changed"): 100.0, ("J-01", "new"): 50.0, ("X", "removed"): -10.0}


def test_cost_unmapped_and_bad_input(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    takeoff = tmp_path / "qto.csv"
    takeoff.write_text("type,count,NetVolume_m3\nA,2,3.0\nB,1,1.0\n", encoding="utf-8")
    rates = tmp_path / "rates.csv"
    rates.write_text("key,quantity,code,description,unit,rate,source,date\nA,NetVolume_m3,C,c,m3,10,s,d\n")
    assert cost.main([str(takeoff), str(rates), "--format", "json"]) == 1
    result = json.loads(capsys.readouterr().out)
    assert result["total"] == 30.0
    assert result["findings"] == [{"rule": "unmapped", "detail": "type=B"}]
    assert cost.main([str(takeoff), str(rates), "--key", "nokey"]) == 2
    bad = tmp_path / "bad.csv"
    bad.write_text("code,rate\nA,1\n", encoding="utf-8")
    assert cost.main([str(takeoff), str(bad)]) == 2


# --- 4D links -----------------------------------------------------------------------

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


def test_schedule_selector_booleans_and_numbers(
    sample_ifc_copy: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    model = ifcopenshell.open(str(sample_ifc_copy))
    beam = model.by_type("IfcBeam")[0]
    pset = ifcopenshell.api.pset.add_pset(model, product=beam, name="CPset_Size")
    ifcopenshell.api.pset.edit_pset(model, pset=pset, properties={"Width": 300.0})
    model.write(str(sample_ifc_copy))
    tasks = tmp_path / "tasks.csv"
    tasks.write_text(
        "id,name,start,finish,selector\n"
        "T1,External,2027-01-04,2027-01-15,Pset_WallCommon.IsExternal=true\n"
        "T2,Beam,2027-01-16,2027-01-20,CPset_Size.Width=300\n",
        encoding="utf-8",
    )
    assert sched.main([str(sample_ifc_copy), str(tasks), "--format", "json"]) == 1
    assert json.loads(capsys.readouterr().out)["per_task"] == {"T1": 4, "T2": 1}


def test_schedule_date_format_and_write_ifc(
    sample_ifc: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    tasks = tmp_path / "p6.csv"
    tasks.write_text(
        "id,name,start,finish,selector\nT1,Walls,04-Jan-27,15-Jan-27,class=IfcWall\n", encoding="utf-8"
    )
    assert sched.main([str(sample_ifc), str(tasks), "--format", "json"]) == 1
    assert "bad-dates" in {f["rule"] for f in json.loads(capsys.readouterr().out)["findings"]}
    out = tmp_path / "4d.ifc"
    args = [
        str(sample_ifc),
        str(tasks),
        "--date-format",
        "%d-%b-%y",
        "--write-ifc",
        str(out),
        "--format",
        "json",
    ]
    assert sched.main(args) == 1  # unlinked elements remain
    info = json.loads(capsys.readouterr().out)
    assert "bad-dates" not in {f["rule"] for f in info["findings"]}
    model = ifcopenshell.open(str(out))
    (task,) = model.by_type("IfcTask")
    assert task.Identification == "T1"
    assert task.TaskTime.ScheduleStart.startswith("2027-01-04")
    rels = model.by_type("IfcRelAssignsToProduct")
    assert len(rels) == 4 and all(
        r.RelatedObjects == (task,) and r.RelatingProduct.is_a("IfcWall") for r in rels
    )
    assert model.by_type("IfcRelAssignsToControl")[0].RelatedObjects == (task,)
    assert sched.main([str(sample_ifc), str(tasks), "--write-ifc", str(sample_ifc)]) == 2


def test_schedule_aggregate_parts_and_sequence(
    sample_ifc_copy: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    model = ifcopenshell.open(str(sample_ifc_copy))
    level1, level2 = sorted(model.by_type("IfcBuildingStorey"), key=lambda s: s.Elevation)
    add_curtain_wall(model, level1)
    column = ifcopenshell.api.root.create_entity(model, ifc_class="IfcColumn", name="COL-L2")
    ifcopenshell.api.spatial.assign_container(model, products=[column], relating_structure=level2)
    model.write(str(sample_ifc_copy))
    tasks = tmp_path / "tasks.csv"
    tasks.write_text(
        "id,name,start,finish,selector\n"
        "CW,Curtain wall,2027-03-01,2027-03-10,class=IfcCurtainWall;storey=Level 1\n"
        "C2,Columns L2,2027-01-01,2027-01-05,class=IfcColumn;storey=Level 2\n"
        "C1,Columns L1,2027-02-01,2027-02-05,class=IfcColumn;storey=Level 1\n",
        encoding="utf-8",
    )
    assert sched.main([str(sample_ifc_copy), str(tasks), "--format", "json"]) == 1
    info = json.loads(capsys.readouterr().out)
    # the two plates are linked (with the storey of their curtain wall); the curtain wall itself is not
    assert info["per_task"] == {"CW": 2, "C2": 1, "C1": 3}
    sequence = [f["detail"] for f in info["findings"] if f["rule"] == "sequence"]
    assert len(sequence) == 1 and sequence[0].startswith("IfcColumn: C2 (higher)")


def test_schedule_task_property(
    sample_ifc_copy: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    path = with_wall_quantities(sample_ifc_copy)
    tasks = tmp_path / "tasks.csv"
    tasks.write_text("id,name,start,finish\nT1,Walls,2027-01-04,2027-01-15\n", encoding="utf-8")
    assert (
        sched.main(
            [str(path), str(tasks), "--task-property", "CPset_Construction.TaskId", "--format", "json"]
        )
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


# --- crane reach --------------------------------------------------------------------

CHART = "radius_m,capacity_t\n5,2\n10,1\n15,0.5\n"


def test_crane_reach_loads_and_reach(
    sample_ifc: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    chart = tmp_path / "chart.csv"
    chart.write_text(CHART, encoding="utf-8")
    base = [
        str(sample_ifc),
        "--crane",
        "3.5,-5",
        "--chart",
        str(chart),
        "--class",
        "IfcColumn",
        "--class",
        "IfcBeam",
    ]
    assert crane.main([*base, "--density", "2500", "--format", "json"]) == 1
    rows = {r["name"]: r for r in json.loads(capsys.readouterr().out)["rows"]}
    col = rows["COL-300x300-02"]  # 0.3 x 0.3 x 3 m at 2500 kg/m3, centre (6.5, 3.0)
    assert col["mass_t"] == pytest.approx(0.675)
    assert col["radius_m"] == pytest.approx(8.544, abs=1e-3)
    assert col["capacity_t"] == 1.0 and col["status"] == "ok"
    beam = rows["BEA-300x500-01"]  # 9.6 x 0.3 x 0.5 m = 3.6 t, chart gives 1 t at 10 m
    assert beam["mass_t"] == pytest.approx(3.6) and beam["status"] == "overload"
    # rigging and factor push the columns over; hook height under the jib is too low
    assert (
        crane.main([*base, "--density", "2500", "--rigging", "0.2", "--factor", "1.2", "--format", "json"])
        == 1
    )
    rows = {r["name"]: r for r in json.loads(capsys.readouterr().out)["rows"]}
    assert rows["COL-300x300-02"]["load_t"] == pytest.approx((0.675 + 0.2) * 1.2)
    assert rows["COL-300x300-02"]["status"] == "overload"
    far = [
        str(sample_ifc),
        "--crane",
        "100,100",
        "--chart",
        str(chart),
        "--class",
        "IfcColumn",
        "--format",
        "json",
    ]
    assert crane.main(far) == 1
    statuses = {r["status"] for r in json.loads(capsys.readouterr().out)["rows"]}
    assert statuses == {"out-of-reach,no-mass"}


def test_crane_reach_bad_input(sample_ifc: Path, tmp_path: Path) -> None:
    chart = tmp_path / "chart.csv"
    chart.write_text("r,c\n1,2\n", encoding="utf-8")
    assert crane.main([str(sample_ifc), "--crane", "0,0", "--chart", str(chart)]) == 2
    chart.write_text(CHART, encoding="utf-8")
    assert crane.main([str(sample_ifc), "--crane", "0,0", "--chart", str(chart), "--factor", "0.5"]) == 2
    assert crane.main([str(tmp_path / "none.ifc"), "--crane", "0,0", "--chart", str(chart)]) == 2


# --- as-built deviation classes -----------------------------------------------------


def test_deviation_classes(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    asc = tmp_path / "c2m.asc"
    asc.write_text(
        "//X,Y,Z,C2M signed distances\n0,0,0,0.004\n1,0,0,-0.009\n2,0,0,0.015\n3,0,0,-0.030\n",
        encoding="utf-8",
    )
    assert deviation.main([str(asc), "--tolerance", "0.010", "--warning", "0.020", "--format", "json"]) == 1
    result = json.loads(capsys.readouterr().out)
    assert result["column"] == "C2M signed distances"
    assert {k: v["points"] for k, v in result["classes"].items()} == {"within": 2, "warning": 1, "out": 1}
    assert deviation.main([str(asc), "--tolerance", "0.05"]) == 0
    assert deviation.main([str(asc), "--tolerance", "0.02", "--warning", "0.01"]) == 2
    assert deviation.main([str(asc), "--tolerance", "0.02", "--column", "nope"]) == 2


# --- progress write-back ------------------------------------------------------------


def test_progress_to_ifc(sample_ifc: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    model = ifcopenshell.open(str(sample_ifc))
    walls = model.by_type("IfcWall")
    table = tmp_path / "progress.csv"
    table.write_text(
        "GlobalId,Status,ActualFinish\n"
        f"{walls[0].GlobalId},Installed,2027-01-10\n"
        f"{walls[1].GlobalId},Done,\n"
        f"{ifcopenshell.guid.new()},Installed,\n",
        encoding="utf-8",
    )
    out = tmp_path / "out.ifc"
    args = [
        str(sample_ifc),
        str(table),
        "-o",
        str(out),
        "--status-values",
        "Not started,Installed",
        "--format",
        "json",
    ]
    assert progress.main(args) == 1
    result = json.loads(capsys.readouterr().out)
    assert result["updated"] == 1
    assert {f["rule"] for f in result["findings"]} == {"bad-status", "unknown-guid"}
    import ifcopenshell.util.element as ue

    written = ifcopenshell.open(str(out)).by_guid(walls[0].GlobalId)
    pset = ue.get_pset(written, "CPset_Progress")
    assert pset["Status"] == "Installed" and pset["ActualFinish"] == "2027-01-10"
    assert progress.main([str(sample_ifc), str(table)]) == 2  # no --output
    assert progress.main([str(sample_ifc), str(table), "-o", str(sample_ifc)]) == 2


# --- setting-out points -------------------------------------------------------------


def grid_model(path: Path) -> Path:
    """Metres; grid A, B (x = 0, 10) x 1 (y = 0); map conversion rotated 90 degrees."""
    api = ifcopenshell.api
    model = ifcopenshell.file(schema="IFC4")
    api.root.create_entity(model, ifc_class="IfcProject", name="grid")
    api.unit.assign_unit(model, units=[api.unit.add_si_unit(model, unit_type="LENGTHUNIT")])
    context = ifcopenshell.api.context.add_context(model, context_type="Model")

    def line(a, b):
        return model.createIfcPolyline([model.createIfcCartesianPoint(a), model.createIfcCartesianPoint(b)])

    axes_u = [
        model.createIfcGridAxis(t, line((x, -1.0), (x, 10.0)), True) for t, x in (("A", 0.0), ("B", 10.0))
    ]
    axes_v = [model.createIfcGridAxis("1", line((-1.0, 0.0), (20.0, 0.0)), True)]
    origin = model.createIfcAxis2Placement3D(model.createIfcCartesianPoint((0.0, 0.0, 0.0)))
    model.createIfcGrid(
        ifcopenshell.guid.new(),
        Name="G",
        ObjectPlacement=model.createIfcLocalPlacement(None, origin),
        UAxes=axes_u,
        VAxes=axes_v,
    )
    crs = model.createIfcProjectedCRS(Name="EPSG:3405")
    model.createIfcMapConversion(context, crs, 500000.0, 1000000.0, 10.0, 0.0, 1.0, None)
    model.write(str(path))
    return path


def test_setting_out_grid_points_in_map_coordinates(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    path = grid_model(tmp_path / "grid.ifc")
    out = tmp_path / "points.csv"
    assert setting_out.main([str(path), "--out", str(out)]) == 0
    with out.open(encoding="utf-8") as fh:
        rows = {r["id"]: r for r in csv.DictReader(fh)}
    assert set(rows) == {"A/1", "B/1"}
    assert (float(rows["A/1"]["E"]), float(rows["A/1"]["N"]), float(rows["A/1"]["Z"])) == (
        500000.0,
        1000000.0,
        10.0,
    )
    # local +X points north (XAxisAbscissa 0, XAxisOrdinate 1)
    assert float(rows["B/1"]["E"]) == pytest.approx(500000.0)
    assert float(rows["B/1"]["N"]) == pytest.approx(1000010.0)
    assert setting_out.main([str(path), "--local", "--no-grids", "--class", "IfcWall"]) == 1


def test_setting_out_elements_local(sample_ifc: Path, capsys: pytest.CaptureFixture[str]) -> None:
    assert setting_out.main([str(sample_ifc), "--class", "IfcColumn"]) == 0
    captured = capsys.readouterr()
    assert "no map conversion" in captured.err
    rows = list(csv.DictReader(captured.out.splitlines()))
    assert {(r["id"], r["E"], r["N"]) for r in rows} >= {("COL-300x300-02", "6.35", "2.85")}


def test_unit_prefix_is_squared_and_cubed_for_area_and_volume() -> None:
    model = ifcopenshell.file(schema="IFC4")
    mm2 = model.createIfcSIUnit(None, "AREAUNIT", "MILLI", "SQUARE_METRE")
    cm3 = model.createIfcSIUnit(None, "VOLUMEUNIT", "CENTI", "CUBIC_METRE")
    kg = model.createIfcSIUnit(None, "MASSUNIT", "KILO", "GRAM")
    for module in (qto, crane):
        assert module.unit_to_si(mm2) == pytest.approx(1e-6)
        assert module.unit_to_si(cm3) == pytest.approx(1e-6)
        assert module.unit_to_si(kg) == pytest.approx(1.0)
