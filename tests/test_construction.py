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
        {
            "class": "IfcWall",
            "type": "WAL-EXT-200",
            "count": 4,
            "count_missing": 0,
            "Length_m": 20.0,
            "NetVolume_m3": 6.0,
        }
    ]
    assert (
        out.read_text(encoding="utf-8").splitlines()[0]
        == "class,type,count,count_missing,Length_m,NetVolume_m3"
    )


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
        {
            "class": "IfcWall",
            "count": 4,
            "count_missing": 0,
            "GrossArea_m2": 60.0,
            "Length_m": 20.0,
            "NetVolume_m3": 6.0,
        }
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
        "count_missing": 0,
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
        {
            "class": "IfcPlate",
            "type": "(no type)",
            "storey": "Level 1",
            "count": 2,
            "count_missing": 0,
            "NetArea_m2": 20.0,
        }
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
    assert setting_out.main([str(sample_ifc), "--class", "IfcColumn"]) == 1  # duplicate column names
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


# --- review 2 fixes -------------------------------------------------------------------


def grid_model_mm(path: Path, scale: float) -> Path:
    """Millimetres; grid A, B (x = 0, 10 m) x 1 (y = 0); metre map unit; Scale as given."""
    api = ifcopenshell.api
    model = ifcopenshell.file(schema="IFC4")
    api.root.create_entity(model, ifc_class="IfcProject", name="grid")
    api.unit.assign_unit(model, units=[api.unit.add_si_unit(model, unit_type="LENGTHUNIT", prefix="MILLI")])
    context = ifcopenshell.api.context.add_context(model, context_type="Model")

    def line(a, b):
        return model.createIfcPolyline([model.createIfcCartesianPoint(a), model.createIfcCartesianPoint(b)])

    axes_u = [
        model.createIfcGridAxis(t, line((x, -1000.0), (x, 10000.0)), True)
        for t, x in (("A", 0.0), ("B", 10000.0))
    ]
    axes_v = [model.createIfcGridAxis("1", line((-1000.0, 0.0), (20000.0, 0.0)), True)]
    origin = model.createIfcAxis2Placement3D(model.createIfcCartesianPoint((0.0, 0.0, 0.0)))
    model.createIfcGrid(
        ifcopenshell.guid.new(),
        Name="G",
        ObjectPlacement=model.createIfcLocalPlacement(None, origin),
        UAxes=axes_u,
        VAxes=axes_v,
    )
    metre = model.createIfcSIUnit(None, "LENGTHUNIT", None, "METRE")
    crs = model.createIfcProjectedCRS(Name="EPSG:27700", MapUnit=metre)
    model.createIfcMapConversion(context, crs, 500000.0, 100000.0, 0.0, 1.0, 0.0, scale)
    model.write(str(path))
    return path


def test_setting_out_stops_on_wrong_map_scale(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    good = grid_model_mm(tmp_path / "good.ifc", 0.001)
    assert setting_out.main([str(good)]) == 0
    captured = capsys.readouterr()
    rows = {r["id"]: r for r in csv.DictReader(captured.out.splitlines())}
    assert float(rows["B/1"]["E"]) == pytest.approx(500010.0)
    assert "check: first point" in captured.err
    wrong = grid_model_mm(tmp_path / "wrong.ifc", 1.0)  # a mm model with Scale 1: B/1 10 km out
    assert setting_out.main([str(wrong)]) == 2
    assert "expected Scale 0.001" in capsys.readouterr().err
    assert setting_out.main([str(wrong), "--trust-scale"]) == 0
    rows = {r["id"]: r for r in csv.DictReader(capsys.readouterr().out.splitlines())}
    assert float(rows["B/1"]["E"]) == pytest.approx(510000.0)


def test_schedule_times_and_duration(
    sample_ifc: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    tasks = tmp_path / "p6.csv"
    tasks.write_text(
        "id,name,start,finish,selector\nT1,Walls,04-Jan-27 08:00,15-Jan-27 17:00,class=IfcWall\n",
        encoding="utf-8",
    )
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
    sched.main(args)
    assert "bad-dates" not in {f["rule"] for f in json.loads(capsys.readouterr().out)["findings"]}
    (task,) = ifcopenshell.open(str(out)).by_type("IfcTask")
    assert task.TaskTime.ScheduleDuration == "P12D"
    assert sched.parse_date("2027-01-04T08:00", None).isoformat() == "2027-01-04"
    assert sched.parse_date("1/4/27 8:00 AM", "%m/%d/%y").isoformat() == "2027-01-04"
    with pytest.raises(ValueError):
        sched.parse_date("2027-13-04", None)


def test_deviation_asymmetric_and_acceptance(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    asc = tmp_path / "c2m.asc"
    values = [0.004] * 90 + [-0.008] * 6 + [0.03] * 4  # 4 % noise far out
    asc.write_text(
        "//X,Y,Z,C2M signed distances\n" + "".join(f"0,0,0,{v}\n" for v in values), encoding="utf-8"
    )
    base = [str(asc), "--tolerance-minus", "0.010", "--tolerance-plus", "0.005", "--format", "json"]
    assert deviation.main(base) == 1  # any point out fails by default
    r = json.loads(capsys.readouterr().out)
    assert r["classes"]["within"]["points"] == 96 and r["classes"]["out"]["points"] == 4
    assert r["tolerance"] == {"minus": 0.010, "plus": 0.005}
    assert deviation.main([*base, "--max-out-percent", "5"]) == 0
    assert json.loads(capsys.readouterr().out)["accepted"] is True
    assert deviation.main([*base, "--max-out-percent", "3"]) == 1
    capsys.readouterr()
    # 0.004 is within +5 mm but a symmetric 3 mm tolerance puts it in the warning class
    assert deviation.main([str(asc), "--tolerance", "0.003", "--warning", "0.009", "--format", "json"]) == 1
    assert json.loads(capsys.readouterr().out)["classes"]["warning"]["points"] == 96
    assert deviation.main([str(asc), "--tolerance-minus", "0.01"]) == 2


def test_cost_decimal_comma_and_adjustments(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    takeoff = tmp_path / "qto.csv"
    takeoff.write_text('type,NetVolume_m3\nW1,"1,5"\n', encoding="utf-8")
    rates = tmp_path / "rates.csv"
    rates.write_text(
        "key,quantity,code,description,unit,rate,source,date\nW1,NetVolume_m3,C1,Concrete,m3,100,Q,2026-12\n",
        encoding="utf-8",
    )
    assert cost.main([str(takeoff), str(rates)]) == 2
    assert "ambiguous number" in capsys.readouterr().err
    adj = tmp_path / "adj.csv"
    adj.write_text(
        "code,description,percent,base\nPRE,Preliminaries,10,measured\nCON,Contingency,5,running\n",
        encoding="utf-8",
    )
    out = tmp_path / "est.csv"
    args = [str(takeoff), str(rates), "--decimal-comma", "--adjustments", str(adj), "--out", str(out)]
    assert cost.main([*args, "--format", "json"]) == 0
    r = json.loads(capsys.readouterr().out)
    assert r["measured_total"] == 150.0  # 1.5 m3 x 100
    adjust = {line["code"]: line["amount"] for line in r["lines"] if line["key"] == "(adjustment)"}
    assert adjust == {"PRE": 15.0, "CON": pytest.approx(8.25)}  # 5 % of 165
    assert r["total"] == pytest.approx(173.25)
    takeoff.write_text('type,NetVolume_m3\nW1,"1,500.5"\n', encoding="utf-8")
    assert cost.main([str(takeoff), str(rates), "--format", "json"]) == 0
    assert json.loads(capsys.readouterr().out)["total"] == pytest.approx(150050.0)


def test_crane_pick_radius_governs(
    sample_ifc: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    chart = tmp_path / "chart.csv"
    chart.write_text(CHART, encoding="utf-8")
    base = [str(sample_ifc), "--crane", "3.5,-5", "--chart", str(chart), "--class", "IfcColumn"]
    base += ["--density", "2500", "--format", "json"]
    crane.main(base)
    near = {r["name"]: r for r in json.loads(capsys.readouterr().out)["rows"]}["COL-300x300-02"]
    assert near["governing_radius_m"] == near["radius_m"] and near["status"] == "ok"
    assert crane.main([*base, "--pick", "3.5,-17"]) == 1  # truck bay 12 m from the crane
    far = {r["name"]: r for r in json.loads(capsys.readouterr().out)["rows"]}["COL-300x300-02"]
    assert far["pick_radius_m"] == pytest.approx(12.0) and far["governing_radius_m"] == pytest.approx(12.0)
    assert far["capacity_t"] == 0.5 and far["status"] == "overload"  # 0.675 t at the 15 m chart step
    assert crane.main([str(sample_ifc), "--crane", "0,0", "--chart", str(chart), "--class", "IfcPump"]) == 1


def test_progress_newest_row_and_task_times(
    sample_ifc: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    tasks = tmp_path / "tasks.csv"
    tasks.write_text(
        "id,name,start,finish,selector\nT1,Walls,2027-01-04,2027-01-15,class=IfcWall\n", encoding="utf-8"
    )
    four_d = tmp_path / "4d.ifc"
    sched.main([str(sample_ifc), str(tasks), "--write-ifc", str(four_d)])
    capsys.readouterr()
    walls = ifcopenshell.open(str(four_d)).by_type("IfcWall")
    rows = ["GlobalId,Status,ActualStart,ActualFinish,UpdatedOn"]
    rows.append(f"{walls[0].GlobalId},Installed,2027-01-05,2027-01-08,2027-01-09")
    rows.append(f"{walls[0].GlobalId},In progress,2027-01-05,,2027-01-06")  # older, comes later
    for w in walls[1:]:
        rows.append(f"{w.GlobalId},In progress,2027-01-06,,2027-01-07")
    table = tmp_path / "p.csv"
    table.write_text("\n".join(rows) + "\n", encoding="utf-8")
    out = tmp_path / "out.ifc"
    assert progress.main([str(four_d), str(table), "-o", str(out), "--tasks", "--format", "json"]) == 1
    r = json.loads(capsys.readouterr().out)
    assert [f["rule"] for f in r["findings"]] == ["duplicate-guid"] and "kept line 2" in r["findings"][0][
        "detail"
    ]
    assert r["tasks_updated"] == ["T1"] and r["tasks_open"] == ["T1"]
    import ifcopenshell.util.element as ue

    model = ifcopenshell.open(str(out))
    assert ue.get_pset(model.by_guid(walls[0].GlobalId), "CPset_Progress")["Status"] == "Installed"
    (task,) = model.by_type("IfcTask")
    assert task.TaskTime.ActualStart.startswith("2027-01-05") and task.TaskTime.ActualFinish is None
    # every wall finished: the task gets its actual finish
    done = ["GlobalId,ActualStart,ActualFinish"] + [
        f"{w.GlobalId},2027-01-05,2027-01-1{i}" for i, w in enumerate(walls)
    ]
    table.write_text("\n".join(done) + "\n", encoding="utf-8")
    assert progress.main([str(out), str(table), "-o", str(tmp_path / "out2.ifc"), "--tasks"]) == 0
    (task,) = ifcopenshell.open(str(tmp_path / "out2.ifc")).by_type("IfcTask")
    assert task.TaskTime.ActualFinish.startswith(f"2027-01-1{len(walls) - 1}")
    capsys.readouterr()
    table.write_text(f"GlobalId,ActualStart\n{walls[0].GlobalId},05/01/2027\n", encoding="utf-8")
    assert progress.main([str(out), str(table), "--dry-run", "--format", "json"]) == 1
    assert json.loads(capsys.readouterr().out)["findings"][0]["rule"] == "bad-date"


def test_qto_space_storey_from_aggregate(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    api = ifcopenshell.api
    m = ifcopenshell.file(schema="IFC4")
    project = api.root.create_entity(m, ifc_class="IfcProject", name="P")
    api.unit.assign_unit(m)
    storey = api.root.create_entity(m, ifc_class="IfcBuildingStorey", name="Level 1")
    api.aggregate.assign_object(m, products=[storey], relating_object=project)
    space = api.root.create_entity(m, ifc_class="IfcSpace", name="101")
    api.aggregate.assign_object(m, products=[space], relating_object=storey)
    q = api.pset.add_qto(m, product=space, name="BaseQuantities")
    api.pset.edit_qto(m, qto=q, properties={"NetFloorArea": 25.0})
    path = tmp_path / "s.ifc"
    m.write(str(path))
    assert qto.main([str(path), "--class", "IfcSpace", "--format", "json"]) == 0
    out = capsys.readouterr().out
    assert "Level 1" in out and "(no storey)" not in out


# --- review v0.9.1 fixes ----------------------------------------------------------------


def write(path: Path, text: str) -> Path:
    path.write_text(text, encoding="utf-8")
    return path


RATES_HEADER = "key,quantity,code,description,unit,rate,source,date\n"


def test_cost_single_comma_group_is_ambiguous(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    """'1,234' is 1.234 in a decimal-comma file and 1234 in a thousands-comma file: refuse to guess."""
    takeoff = write(tmp_path / "qto.csv", 'type,NetVolume_m3\nW1,"1,234"\n')
    rates = write(tmp_path / "rates.csv", RATES_HEADER + "W1,NetVolume_m3,C1,Concrete,m3,100,Q,2026-12\n")
    assert cost.main([str(takeoff), str(rates)]) == 2
    assert "ambiguous number" in capsys.readouterr().err
    assert cost.main([str(takeoff), str(rates), "--thousands-comma", "--format", "json"]) == 0
    assert json.loads(capsys.readouterr().out)["total"] == pytest.approx(123400.0)
    assert cost.main([str(takeoff), str(rates), "--decimal-comma", "--format", "json"]) == 0
    assert json.loads(capsys.readouterr().out)["total"] == pytest.approx(123.4)
    write(takeoff, 'type,NetVolume_m3\nW1,"1,234,567"\n')  # two groups: only thousands makes sense
    assert cost.main([str(takeoff), str(rates), "--format", "json"]) == 0
    assert json.loads(capsys.readouterr().out)["total"] == pytest.approx(123456700.0)
    assert cost.main([str(takeoff), str(rates), "--decimal-comma", "--thousands-comma"]) == 2


def test_cost_zero_rate_currency_and_stale_rates(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    takeoff = write(tmp_path / "qto.csv", "type,NetVolume_m3,NetSideArea_m2\nW1,2,10\n")
    rates = write(
        tmp_path / "rates.csv",
        "key,quantity,code,description,unit,rate,source,date,currency\n"
        "W1,NetVolume_m3,C1,Concrete,m3,100,Quote 1,2025-01-15,EUR\n"
        "W1,NetSideArea_m2,F1,Formwork,m2,0,Placeholder,2026-11-01,USD\n",
    )
    args = [str(takeoff), str(rates), "--base-date", "2026-12", "--max-age", "12", "--format", "json"]
    assert cost.main(args) == 1
    r = json.loads(capsys.readouterr().out)
    rules = {f["rule"] for f in r["findings"]}
    assert rules == {"zero-rate", "stale-rate", "mixed-currency"}
    assert [line["code"] for line in r["lines"]] == ["C1"]  # a zero rate is unpriced, not priced at 0
    assert r["lines"][0]["currency"] == "EUR"
    assert r["subtotals"] == {"W1": 200.0}
    assert cost.main([*args[:2], "--base-date", "2026-13"]) == 2


def test_schedule_summary_milestones_weekdays_and_predecessors(
    sample_ifc: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    tasks = write(
        tmp_path / "msp.csv",
        "id,name,start,finish,selector,type,predecessors\n"
        "A1000,Structure,Mon 1/4/27,Fri 1/29/27,,summary,\n"
        "T1,Walls,Mon 1/4/27,Fri 1/15/27,class=IfcWall,task,\n"
        "T2,Columns,Mon 1/18/27,Fri 1/22/27,class=IfcColumn,,T1\n"
        "M100,Frame complete,Fri 1/29/27,Fri 1/29/27,,milestone,T2;T9\n",
    )
    unlinked = tmp_path / "unlinked.csv"
    out = tmp_path / "4d.ifc"
    args = [str(sample_ifc), str(tasks), "--date-format", "%m/%d/%y", "--unlinked-out", str(unlinked)]
    assert sched.main([*args, "--write-ifc", str(out), "--format", "json"]) == 1
    info = json.loads(capsys.readouterr().out)
    rules = [f["rule"] for f in info["findings"]]
    assert "bad-dates" not in rules  # the weekday prefix is stripped
    assert "task-no-elements" not in rules  # summary and milestone rows build nothing
    assert "unknown-predecessor" in rules  # T9 is not a task
    with unlinked.open(encoding="utf-8") as fh:
        rows = list(csv.DictReader(fh))
    assert rows and set(rows[0]) == {"GlobalId", "class", "name", "storey"}
    assert len(rows) == info["elements"] - info["linked"]
    model = ifcopenshell.open(str(out))
    seqs = {
        (r.RelatingProcess.Identification, r.RelatedProcess.Identification)
        for r in model.by_type("IfcRelSequence")
    }
    assert seqs == {("T1", "T2"), ("T2", "M100")}
    bad = write(
        tmp_path / "bad.csv", "id,name,start,finish,selector,type\nX,x,2027-01-01,2027-01-02,,phase\n"
    )
    assert sched.main([str(sample_ifc), str(bad)]) == 2


def test_crane_min_radius_critical_density_map_and_hook_chart(
    sample_ifc: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    chart = write(tmp_path / "chart.csv", CHART)
    near = [str(sample_ifc), "--crane", "6.5,1.0", "--chart", str(chart), "--class", "IfcColumn"]
    near += ["--density", "2500", "--format", "json"]
    crane.main(near)  # saddle jib: the trolley reaches 2 m, capacity of the first chart row
    col = {r["name"]: r for r in json.loads(capsys.readouterr().out)["rows"]}["COL-300x300-02"]
    assert col["radius_m"] == pytest.approx(2.0, abs=0.01) and col["capacity_t"] == 2.0
    assert crane.main([*near, "--crane-type", "luffing"]) == 1  # below the 5 m minimum radius
    col = {r["name"]: r for r in json.loads(capsys.readouterr().out)["rows"]}["COL-300x300-02"]
    assert "inside-min-radius" in col["status"] and col["capacity_t"] is None
    crane.main([*near, "--crane-type", "luffing", "--min-radius", "1.5"])
    col = {r["name"]: r for r in json.loads(capsys.readouterr().out)["rows"]}["COL-300x300-02"]
    assert col["status"] == "ok"

    base = [str(sample_ifc), "--crane", "3.5,-5", "--chart", str(chart), "--class", "IfcColumn"]
    assert crane.main([*base, "--density", "2500", "--critical", "0.6", "--format", "json"]) == 1
    col = {r["name"]: r for r in json.loads(capsys.readouterr().out)["rows"]}["COL-300x300-02"]
    assert col["status"] == "critical-lift"  # 0.675 t of 1 t
    both = [*base, "--class", "IfcBeam", "--format", "json"]
    crane.main([*both, "--density", "2500"])
    assert "one --density" in capsys.readouterr().err  # one density for columns and beams
    crane.main([*both, "--density-map", "IfcBeam=7850,IfcColumn=2500"])
    rows = {r["name"]: r for r in json.loads(capsys.readouterr().out)["rows"]}
    assert rows["BEA-300x500-01"]["mass_t"] == pytest.approx(1.44 * 7.85)
    assert rows["COL-300x300-02"]["mass_t"] == pytest.approx(0.675)

    hooks = write(tmp_path / "luffer.csv", "radius_m,capacity_t,hook_height_m\n5,2,10\n10,1,2.5\n15,0.5,2\n")
    args = [str(sample_ifc), "--crane", "3.5,-5", "--chart", str(hooks), "--class", "IfcColumn"]
    crane.main([*args, "--density", "2500", "--format", "json"])
    col = {r["name"]: r for r in json.loads(capsys.readouterr().out)["rows"]}["COL-300x300-02"]
    assert col["hook_height_m"] == 2.5 and "hook-height" in col["status"]
    crane.main([*args, "--density", "2500"])
    assert "GlobalId" in capsys.readouterr().out.splitlines()[0]
    assert crane.main([*args, "--density-map", "IfcColumn"]) == 2


def test_crane_issues_format(sample_ifc: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    chart = write(tmp_path / "chart.csv", CHART)
    args = [str(sample_ifc), "--crane", "3.5,-5", "--chart", str(chart), "--class", "IfcBeam"]
    assert crane.main([*args, "--density", "7850", "--format", "issues"]) == 1
    doc = json.loads(capsys.readouterr().out)
    assert doc["schema"] == "bim-skills/issues@1" and doc["source"] == "construction/site-logistics"
    issue = doc["issues"][0]
    assert issue["elements"][0]["ifc_class"] == "IfcBeam" and issue["severity"] == "critical"
    crane.main([*args, "--density", "7850", "--format", "issues"])
    assert json.loads(capsys.readouterr().out)["issues"][0]["data"]["key"] == issue["data"]["key"]


deviation_by_element = load_script(
    "plugins/construction/skills/as-built-verification/scripts/deviation_by_element.py"
)


def test_deviation_percentiles_skipped_and_utf16(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    values = [0.001 * i for i in range(1, 101)] + ["nan"]  # 1..100 mm and one NaN
    text = "//X,Y,Z,C2M signed distances\n" + "".join(f"0,0,0,{v}\n" for v in values)
    asc = tmp_path / "c2m.asc"
    asc.write_text(text, encoding="utf-16")
    assert deviation.main([str(asc), "--tolerance", "0.2", "--format", "json"]) == 0
    r = json.loads(capsys.readouterr().out)
    assert r["skipped"] == 1 and r["points"] == 100
    assert r["abs_percentiles"]["p50"] == pytest.approx(0.0505, abs=1e-6)
    assert r["abs_percentiles"]["p95"] == pytest.approx(0.09505, abs=1e-6)
    assert r["abs_percentiles"]["p99"] == pytest.approx(0.09901, abs=1e-6)
    assert deviation.main([str(asc), "--tolerance", "0.2"]) == 0
    out = capsys.readouterr().out
    assert "P95" in out and "1 skipped" in out


def test_deviation_by_element(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    rows = ["X,Y,Z,C2M signed distances,GlobalId"]
    rows += [f"{i},0,0,0.002,WALL-OK" for i in range(60)]
    rows += [f"{i},5,0,{0.03 if i < 20 else 0.001},WALL-BAD" for i in range(60)]
    rows += ["0,9,0,0.001,SLAB-THIN"] * 3
    points = write(tmp_path / "c2m.csv", "\n".join(rows) + "\n")
    elements = write(
        tmp_path / "elements.csv",
        "GlobalId,class,name\nWALL-OK,IfcWall,W1\nWALL-BAD,IfcWall,W2\nSLAB-THIN,IfcSlab,S1\nCOL-NONE,IfcColumn,C1\n",
    )
    tolerances = write(tmp_path / "tol.csv", "class,minus,plus\nIfcWall,0.010,0.010\nIfcSlab,0.010,0.005\n")
    args = [str(points), "--element-column", "GlobalId", "--elements", str(elements)]
    args += ["--tolerances", str(tolerances), "--tolerance", "0.015", "--min-points", "50"]
    assert deviation_by_element.main([*args, "--format", "json"]) == 1
    result = {r["GlobalId"]: r for r in json.loads(capsys.readouterr().out)["elements"]}
    assert result["WALL-OK"]["status"] == "ok"
    assert result["WALL-BAD"]["status"] == "out" and result["WALL-BAD"]["out_percent"] == pytest.approx(
        33.33, abs=0.01
    )
    assert result["SLAB-THIN"]["status"] == "no-coverage"  # 3 points < 50
    assert result["COL-NONE"]["status"] == "no-coverage" and result["COL-NONE"]["points"] == 0
    assert deviation_by_element.main([*args, "--format", "issues"]) == 1
    doc = json.loads(capsys.readouterr().out)
    assert doc["schema"] == "bim-skills/issues@1"
    by_guid = {i["elements"][0]["guid"]: i for i in doc["issues"]}
    assert set(by_guid) == {"WALL-BAD", "SLAB-THIN", "COL-NONE"}
    assert by_guid["WALL-BAD"]["category"] == "geometry" and by_guid["WALL-BAD"]["location"] == [
        29.5,
        5.0,
        0.0,
    ]
    assert len({i["data"]["key"] for i in doc["issues"]}) == 3
    # one file per element: the file name is the element id
    per = write(tmp_path / "WALL-OK.asc", "//X,Y,Z,C2M signed distances\n" + "0,0,0,0.001\n" * 60)
    assert deviation_by_element.main([str(per), "--tolerance", "0.01", "--format", "json"]) == 0
    assert json.loads(capsys.readouterr().out)["elements"][0]["GlobalId"] == "WALL-OK"
    assert deviation_by_element.main([str(per)]) == 2  # no tolerance


def test_progress_date_logic_history_and_typed_dates(
    sample_ifc: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    walls = ifcopenshell.open(str(sample_ifc)).by_type("IfcWall")
    table = write(
        tmp_path / "p.csv",
        "GlobalId,Status,ActualStart,ActualFinish,UpdatedOn\n"
        f"{walls[0].GlobalId},Accepted,2027-01-20,2027-01-10,2027-01-21\n"  # finish before start
        f"{walls[1].GlobalId},Installed,2027-01-05,,2027-01-06\n"  # installed without a finish
        f"{walls[2].GlobalId},In progress,2027-05-01,,2027-01-06\n"  # start after the data date
        f"{walls[3].GlobalId},In progress,2027-01-05,,2027-01-05\n"
        f"{walls[3].GlobalId},Installed,2027-01-05,2027-01-09,2027-01-09\n",
    )
    out = tmp_path / "out.ifc"
    args = [str(sample_ifc), str(table), "-o", str(out), "--data-date", "2027-01-31", "--format", "json"]
    assert progress.main(args) == 1
    r = json.loads(capsys.readouterr().out)
    rules = sorted(f["rule"] for f in r["findings"])
    assert rules == ["duplicate-guid", "finish-before-start", "future-date", "status-without-date"]
    assert progress.main([*args, "--history"]) == 1
    rules = {f["rule"] for f in json.loads(capsys.readouterr().out)["findings"]}
    assert "duplicate-guid" not in rules  # an append-only log repeats GlobalIds on purpose
    model = ifcopenshell.open(str(out))
    pset = model.by_guid(walls[3].GlobalId).IsDefinedBy
    values = {
        p.Name: p.NominalValue
        for rel in pset
        if rel.is_a("IfcRelDefinesByProperties") and rel.RelatingPropertyDefinition.Name == "CPset_Progress"
        for p in rel.RelatingPropertyDefinition.HasProperties
    }
    assert values["ActualFinish"].is_a("IfcDate") and values["ActualFinish"].wrappedValue == "2027-01-09"
    assert values["Status"].is_a("IfcLabel")
    assert progress.main([*args[:4], "--data-date", "31/01/2027"]) == 2


progress_summary = load_script("plugins/construction/skills/progress-tracking/scripts/progress_summary.py")


def test_progress_summary_rules_of_credit(sample_ifc_copy: Path, tmp_path: Path, capsys) -> None:
    path = with_wall_quantities(sample_ifc_copy)  # 4 walls, NetVolume 1.5 m3 each
    walls = ifcopenshell.open(str(path)).by_type("IfcWall")
    table = write(
        tmp_path / "p.csv",
        "GlobalId,Status\n"
        f"{walls[0].GlobalId},Installed\n{walls[1].GlobalId},In progress\n{walls[2].GlobalId},Not started\n",
    )
    progressed = tmp_path / "progress.ifc"
    assert progress.main([str(path), str(table), "-o", str(progressed)]) == 1  # Installed, no finish
    capsys.readouterr()
    credit = "Not started=0,In progress=0.5,Installed=1"
    args = [str(progressed), "--class", "IfcWall", "--credit", credit, "--weight", "NetVolume"]
    assert progress_summary.main([*args, "--group-by", "class", "--format", "json"]) == 1
    r = json.loads(capsys.readouterr().out)
    (row,) = r["rows"]
    assert row["weight_total"] == pytest.approx(6.0) and row["weight_earned"] == pytest.approx(2.25)
    assert row["percent_complete"] == pytest.approx(37.5)
    assert row["no_status"] == 1  # one wall has no status: counted at 0 and reported
    assert r["weight_unit"] == "m3"
    assert progress_summary.main([*args, "--weight", "count", "--format", "json"]) == 1
    assert json.loads(capsys.readouterr().out)["rows"][0]["percent_complete"] == pytest.approx(37.5)
    assert progress_summary.main([str(progressed), "--credit", "Installed=2"]) == 2
    assert progress_summary.main([str(progressed), "--credit", credit, "--weight", "Nope"]) == 1


qto_compare = load_script("plugins/construction/skills/quantity-takeoff/scripts/qto_compare.py")


def test_qto_missing_per_group_required_quantities_and_csv(
    sample_ifc_copy: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    model = ifcopenshell.open(str(sample_ifc_copy))
    walls = model.by_type("IfcWall")
    for wall in walls[:3]:  # the fourth wall has no quantity set at all
        q = ifcopenshell.api.pset.add_qto(model, product=wall, name="Qto_WallBaseQuantities")
        props = {"Length": 5.0} if wall == walls[0] else {"Length": 5.0, "NetVolume": 1.5}
        ifcopenshell.api.pset.edit_qto(model, qto=q, properties=props)
    model.write(str(sample_ifc_copy))
    args = [str(sample_ifc_copy), "--class", "IfcWall", "--group-by", "class", "--require", "NetVolume"]
    assert qto.main([*args, "--format", "json"]) == 1
    info = json.loads(capsys.readouterr().out)
    (row,) = info["rows"]
    assert row["count"] == 4 and row["count_missing"] == 1 and row["missing_NetVolume"] == 2
    assert {m["rule"] for m in info["missing_required"]} == {"missing-NetVolume"}
    assert qto.main([*args, "--format", "csv"]) == 1
    lines = capsys.readouterr().out.splitlines()
    assert lines[0] == "class,count,count_missing,missing_NetVolume,Length_m,NetVolume_m3"
    assert qto.main([*args[:-2], "--format", "table"]) == 1
    assert "Wall" in capsys.readouterr().out.split("[missing-quantities]")[1]  # names listed in the table


def test_qto_compare(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    old = write(
        tmp_path / "rev1.csv",
        "class,type,count,NetVolume_m3\nIfcWall,W1,4,6.0\nIfcSlab,S1,2,20.0\nIfcBeam,B1,1,1\n",
    )
    new = write(
        tmp_path / "rev2.csv",
        "class,type,count,NetVolume_m3\nIfcWall,W1,4,6.1\nIfcSlab,S1,2,22.0\nIfcColumn,C1,3,0.8\n",
    )
    assert qto_compare.main([str(old), str(new), "--key", "class,type", "--format", "json"]) == 1
    r = json.loads(capsys.readouterr().out)
    by = {(d["class"], d["type"], d["quantity"]): d for d in r["changes"]}
    assert by[("IfcSlab", "S1", "NetVolume_m3")]["percent"] == pytest.approx(10.0)
    assert by[("IfcSlab", "S1", "NetVolume_m3")]["flag"] == "over-tolerance"
    assert by[("IfcWall", "W1", "NetVolume_m3")]["flag"] == ""  # 1.7 % under the 3 % default
    assert by[("IfcColumn", "C1", "count")]["status"] == "new"
    assert by[("IfcBeam", "B1", "count")]["status"] == "removed"
    assert (
        qto_compare.main([str(old), str(new), "--key", "class,type", "--tolerance", "15"]) == 1
    )  # new/removed
    capsys.readouterr()
    assert qto_compare.main([str(old), str(old), "--key", "class,type"]) == 0
    assert qto_compare.main([str(old), str(new), "--key", "zone"]) == 2


def test_setting_out_duplicates_columns_storey_prefix_and_georef(
    sample_ifc: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    # the sample has two columns named COL-300x300-01 at one position: a controller rejects that file
    assert setting_out.main([str(sample_ifc), "--no-grids", "--class", "IfcColumn"]) == 1
    err = capsys.readouterr().err
    assert "duplicate-id" in err and "COL-300x300-01" in err
    args = [str(sample_ifc), "--no-grids", "--class", "IfcColumn", "--prefix-storey", "--columns", "id,N,E,Z"]
    setting_out.main(args)
    captured = capsys.readouterr()
    rows = list(csv.DictReader(captured.out.splitlines()))
    assert list(rows[0]) == ["id", "N", "E", "Z"]
    assert all("/" in r["id"] or "-" in r["id"] for r in rows)
    assert any(r["id"].startswith("Level 1-") or r["id"].startswith("Level 1/") for r in rows)
    assert setting_out.main([str(sample_ifc), "--class", "IfcColumn", "--require-georef"]) == 1
    assert "no map conversion" in capsys.readouterr().err
    assert setting_out.main([str(sample_ifc), "--columns", "id,E,E,Z"]) == 2


def test_crane_and_progress_summary_in_a_mm_model(
    sample_ifc_mm: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """mm lengths, m3 volumes: mass and weight must use VOLUMEUNIT, not the mm scale cubed."""
    chart = write(tmp_path / "chart.csv", "radius_m,capacity_t\n100,100\n")
    args = [str(sample_ifc_mm), "--crane", "0,0", "--chart", str(chart), "--class", "IfcWall"]
    crane.main([*args, "--density", "2500", "--format", "json"])
    (row,) = json.loads(capsys.readouterr().out)["rows"]
    assert row["mass_source"] == "qto-volume" and row["mass_t"] == pytest.approx(6.0 * 2.5)
    assert row["radius_m"] < 100  # placement in mm converted to metres
    credit = "Installed=1"
    assert (
        progress_summary.main(
            [
                str(sample_ifc_mm),
                "--class",
                "IfcWall",
                "--credit",
                credit,
                "--weight",
                "NetVolume",
                "--format",
                "json",
            ]
        )
        == 1
    )  # no status yet
    r = json.loads(capsys.readouterr().out)
    assert r["weight_unit"] == "m3" and r["rows"][0]["weight_total"] == pytest.approx(6.0)


# --- regressions: setting-out IFC2X3, progress dates, storey climb, bad 4D dates ---


def _ifc2x3_georef_model(path: Path, *, owner_site: bool = False) -> Path:
    """IFC2X3, mm project units, one column at (1000, 2000) mm, ePSet georeference on project/site."""
    m = ifcopenshell.file(schema="IFC2X3")
    new = ifcopenshell.guid.new
    mm = m.createIfcSIUnit(None, "LENGTHUNIT", "MILLI", "METRE")
    project = m.createIfcProject(new(), Name="P", UnitsInContext=m.createIfcUnitAssignment([mm]))
    site = m.createIfcSite(new(), Name="Site")
    storey = m.createIfcBuildingStorey(new(), Name="L1")
    m.createIfcRelAggregates(new(), RelatingObject=project, RelatedObjects=[site])
    m.createIfcRelAggregates(new(), RelatingObject=site, RelatedObjects=[storey])
    placement = m.createIfcLocalPlacement(
        None, m.createIfcAxis2Placement3D(m.createIfcCartesianPoint((1000.0, 2000.0, 0.0)), None, None)
    )
    column = m.createIfcColumn(new(), Name="C1", ObjectPlacement=placement)
    m.createIfcRelContainedInSpatialStructure(new(), RelatedElements=[column], RelatingStructure=storey)
    owner = site if owner_site else project

    def pset(name: str, values: dict) -> None:
        props = [
            m.createIfcPropertySingleValue(
                key,
                None,
                m.createIfcLengthMeasure(value)
                if key in ("Eastings", "Northings", "OrthogonalHeight")
                else (m.createIfcIdentifier(value) if isinstance(value, str) else m.createIfcReal(value)),
                None,
            )
            for key, value in values.items()
        ]
        p = m.createIfcPropertySet(new(), Name=name, HasProperties=props)
        m.createIfcRelDefinesByProperties(new(), RelatedObjects=[owner], RelatingPropertyDefinition=p)

    pset(
        "ePSet_MapConversion",
        {
            "Eastings": 500000.0,
            "Northings": 5600000.0,
            "OrthogonalHeight": 0.0,
            "XAxisAbscissa": 1.0,
            "XAxisOrdinate": 0.0,
            "Scale": 0.001,
        },
    )
    pset("ePSet_ProjectedCRS", {"Name": "EPSG:25832", "MapUnit": "METRE"})
    m.write(str(path))
    return path


@pytest.mark.parametrize("owner_site", [False, True])
@pytest.mark.parametrize("prop, value", [("Scale", 0.0), ("XAxisAbscissa", None), ("Eastings", None)])
def test_setting_out_refuses_incomplete_ifc2x3_map_conversion(
    prop: str, value: float | None, owner_site: bool, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    path = _ifc2x3_georef_model(tmp_path / "s.ifc", owner_site=owner_site)
    m = ifcopenshell.open(str(path))
    (p,) = [p for p in m.by_type("IfcPropertySingleValue") if p.Name == prop]
    p.NominalValue = None if value is None else m.createIfcReal(value)
    m.write(str(path))
    argv = [str(path), "--no-grids", "--class", "IfcColumn", "--out", str(tmp_path / "p.csv")]
    assert setting_out.main(argv) == 2
    assert not (tmp_path / "p.csv").exists()
    assert "cale" in capsys.readouterr().err or prop != "Scale"


@pytest.mark.parametrize("owner_site", [False, True])
def test_setting_out_reads_ifc2x3_epset_georeference(
    owner_site: bool, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    model = _ifc2x3_georef_model(tmp_path / f"s{owner_site}.ifc", owner_site=owner_site)
    out = tmp_path / "points.csv"
    assert (
        setting_out.main(
            [str(model), "--no-grids", "--class", "IfcColumn", "--require-georef", "--out", str(out)]
        )
        == 0
    )
    (row,) = list(csv.DictReader(out.open(encoding="utf-8")))
    assert row["id"] == "C1"
    assert float(row["E"]) == pytest.approx(500001.0, abs=1e-3)
    assert float(row["N"]) == pytest.approx(5600002.0, abs=1e-3)
    assert float(row["Z"]) == pytest.approx(0.0, abs=1e-3)
    blocker = tmp_path / "file"
    blocker.write_text("x", encoding="utf-8")
    assert (
        setting_out.main([str(model), "--no-grids", "--class", "IfcColumn", "--out", str(blocker / "p.csv")])
        == 2
    )


def test_progress_rejects_invalid_updated_on(sample_ifc_copy: Path, tmp_path: Path, capsys) -> None:
    m = ifcopenshell.open(str(sample_ifc_copy))
    gid = m.by_type("IfcWall")[0].GlobalId
    csv_path = tmp_path / "p.csv"
    csv_path.write_text(
        f"GlobalId,Status,ActualStart,ActualFinish,UpdatedOn\n{gid},Installed,2027-01-01,2027-01-02,not-a-date\n",
        encoding="utf-8",
    )
    out = tmp_path / "out.ifc"
    assert progress.main([str(sample_ifc_copy), str(csv_path), "-o", str(out)]) == 1
    captured = capsys.readouterr()
    assert "bad-date" in captured.out and "0 of 1 row(s)" in captured.out
    # --data-date must report the row, not abort with an uncaught ValueError.
    assert (
        progress.main([str(sample_ifc_copy), str(csv_path), "-o", str(out), "--data-date", "2027-01-31"]) == 1
    )
    captured = capsys.readouterr()
    assert "bad-date" in captured.out and "Traceback" not in captured.err


def _space_contained_model(path: Path) -> Path:
    """A wall contained in an IfcSpace, which is aggregated in Level 1."""
    api = ifcopenshell.api
    m = ifcopenshell.file(schema="IFC4")
    project = api.root.create_entity(m, ifc_class="IfcProject", name="P")
    api.unit.assign_unit(m, length={"is_metric": True, "raw": "METERS"})
    storey = api.root.create_entity(m, ifc_class="IfcBuildingStorey", name="Level 1")
    space = api.root.create_entity(m, ifc_class="IfcSpace", name="Office 101")
    api.aggregate.assign_object(m, products=[storey], relating_object=project)
    api.aggregate.assign_object(m, products=[space], relating_object=storey)
    wall = api.root.create_entity(m, ifc_class="IfcWall", name="W1")
    api.spatial.assign_container(m, products=[wall], relating_structure=space)
    q = api.pset.add_qto(m, product=wall, name="Qto_WallBaseQuantities")
    api.pset.edit_qto(m, qto=q, properties={"NetVolume": 2.4})
    pset = api.pset.add_pset(m, product=wall, name="CPset_Progress")
    api.pset.edit_pset(m, pset=pset, properties={"Status": "Installed"})
    m.write(str(path))
    return path


def test_storey_climbs_through_space_container(tmp_path: Path, capsys) -> None:
    path = _space_contained_model(tmp_path / "space.ifc")
    assert qto.main([str(path), "--class", "IfcWall", "--format", "json"]) == 0
    rows = json.loads(capsys.readouterr().out)["rows"]
    assert rows[0]["storey"] == "Level 1" and rows[0]["NetVolume_m3"] == pytest.approx(2.4)
    assert (
        progress_summary.main(
            [
                str(path),
                "--class",
                "IfcWall",
                "--credit",
                "Installed=1",
                "--weight",
                "NetVolume",
                "--group-by",
                "storey",
                "--format",
                "json",
            ]
        )
        == 0
    )
    rows = json.loads(capsys.readouterr().out)["rows"]
    assert rows[0]["storey"] == "Level 1" and rows[0]["percent_complete"] == 100.0
    tasks = write(
        tmp_path / "tasks.csv",
        "id,name,start,finish,selector\nT1,Walls,2027-01-04,2027-01-15,class=IfcWall;storey=Level 1\n",
    )
    assert sched.main([str(path), str(tasks), "--format", "json"]) == 0
    assert json.loads(capsys.readouterr().out)["per_task"] == {"T1": 1}


def test_schedule_does_not_write_bad_date_task_time(
    sample_ifc: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    tasks = write(
        tmp_path / "bad.csv",
        "id,name,start,finish,selector\nT1,Walls,2027-01-10,2027-01-05,class=IfcWall\n",
    )
    out = tmp_path / "4d.ifc"
    assert sched.main([str(sample_ifc), str(tasks), "--write-ifc", str(out), "--format", "json"]) == 1
    info = json.loads(capsys.readouterr().out)
    assert "bad-dates" in {f["rule"] for f in info["findings"]}
    model = ifcopenshell.open(str(out))
    (task,) = model.by_type("IfcTask")
    assert task.TaskTime is None


def test_qto_output_path_error_returns_two(sample_ifc: Path, tmp_path: Path, capsys) -> None:
    blocker = tmp_path / "file"
    blocker.write_text("x", encoding="utf-8")
    assert qto.main([str(sample_ifc), "--csv", str(blocker / "qto.csv")]) == 2
    assert "cannot write" in capsys.readouterr().err


def test_cost_and_schedule_output_path_errors_return_two(
    sample_ifc: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    blocker = tmp_path / "file"
    blocker.write_text("x", encoding="utf-8")
    takeoff = write(tmp_path / "qto.csv", "type,count,NetVolume_m3\nA,2,3.0\n")
    rates = write(
        tmp_path / "rates.csv",
        "key,quantity,code,description,unit,rate,source,date\nA,NetVolume_m3,C,c,m3,10,s,2026-12-01\n",
    )
    assert cost.main([str(takeoff), str(rates), "--out", str(blocker / "e.csv")]) == 2
    assert "cannot write" in capsys.readouterr().err
    tasks = write(
        tmp_path / "tasks.csv",
        "id,name,start,finish,selector\nT1,Walls,2027-01-04,2027-01-15,class=IfcWall\n",
    )
    assert sched.main([str(sample_ifc), str(tasks), "--out", str(blocker / "links.csv")]) == 2
    assert "cannot write" in capsys.readouterr().err
