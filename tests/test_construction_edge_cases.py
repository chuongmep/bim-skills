"""Messy-input tests for the construction plugin (v0.10.1 review)."""

from __future__ import annotations

import json
from pathlib import Path

import ifcopenshell
import ifcopenshell.api.geometry
import ifcopenshell.api.pset
import ifcopenshell.api.root
import ifcopenshell.api.sequence
import ifcopenshell.api.type
import ifcopenshell.util.element as ue
import pytest
from conftest import load_script

SKILLS = "plugins/construction/skills"
cost = load_script(f"{SKILLS}/cost-estimation/scripts/cost_from_qto.py")
progress = load_script(f"{SKILLS}/progress-tracking/scripts/progress_to_ifc.py")
summary = load_script(f"{SKILLS}/progress-tracking/scripts/progress_summary.py")
classes = load_script(f"{SKILLS}/as-built-verification/scripts/deviation_classes.py")
by_element = load_script(f"{SKILLS}/as-built-verification/scripts/deviation_by_element.py")
qto_compare = load_script(f"{SKILLS}/quantity-takeoff/scripts/qto_compare.py")
setting_out = load_script(f"{SKILLS}/field-bim/scripts/setting_out.py")
sched = load_script(f"{SKILLS}/4d-scheduling/scripts/link_schedule.py")
crane = load_script(f"{SKILLS}/site-logistics/scripts/crane_reach.py")

RATES = "key,quantity,code,description,unit,rate,source,date\n"


def write(path: Path, text: str, encoding: str = "utf-8") -> Path:
    path.write_text(text, encoding=encoding)
    return path


def run(module, args: list, capsys) -> tuple[int, dict]:
    code = module.main([*(str(a) for a in args), "--format", "json"])
    return code, json.loads(capsys.readouterr().out)


# --- cost_from_qto.py ---------------------------------------------------------------------


@pytest.fixture
def euro(tmp_path: Path) -> list[Path]:
    """A takeoff with decimal points (qto_from_ifc.py) and a rates file with decimal commas."""
    takeoff = write(tmp_path / "qto.csv", "type,count,count_missing,NetVolume_m3\nW1,4,0,12.3702\n")
    rates = write(tmp_path / "rates.csv", RATES + 'W1,NetVolume_m3,C1,Concrete,m3,"150,00",Quote,2026-12\n')
    return [takeoff, rates]


def test_cost_decimal_comma_applies_to_one_file(euro, tmp_path: Path, capsys) -> None:
    assert cost.main([str(p) for p in euro]) == 2
    assert "--decimal-comma-in rates" in capsys.readouterr().err
    out = tmp_path / "est.csv"
    code, r = run(cost, [*euro, "--decimal-comma-in", "rates", "--out", out], capsys)
    assert code == 0 and r["total"] == pytest.approx(1855.53)
    # the previous estimate is an --out file of this script: always decimal points
    code, r = run(cost, [*euro, "--decimal-comma-in", "rates", "--compare", out], capsys)
    assert code == 0 and r["changes"] == []


@pytest.mark.parametrize("quantity", ["12.3702", "12.375"])
def test_cost_global_decimal_comma_refuses_a_point_file(euro, quantity: str, capsys) -> None:
    write(euro[0], f"type,NetVolume_m3\nW1,{quantity}\n")
    assert cost.main([*(str(p) for p in euro), "--decimal-comma"]) == 2
    err = capsys.readouterr().err
    assert quantity in err and "--decimal-comma-in" in err


def test_cost_decimal_comma_still_reads_grouping_points(euro, capsys) -> None:
    write(euro[0], 'type,NetVolume_m3\nW1,"1.234,5"\nW1,2.000\n')
    code, r = run(cost, [*euro, "--decimal-comma"], capsys)
    assert code == 0 and r["lines"][0]["quantity"] == pytest.approx(3234.5)


def test_cost_thousands_comma_needs_groups_of_three(euro, capsys) -> None:
    write(euro[0], 'type,NetVolume_m3\nW1,"1,5"\n')
    write(euro[1], RATES + "W1,NetVolume_m3,C1,Concrete,m3,150,Quote,2026-12\n")
    assert cost.main([*(str(p) for p in euro), "--thousands-comma"]) == 2


@pytest.mark.parametrize(
    "takeoff",
    [
        "type,count,count_missing,missing_NetVolume,NetVolume_m3\nW1,4,0,1,12\n",
        "type,count,count_missing,NetVolume_m3\nW1,4,1,12\n",
        "type,storey,count,NetVolume_m3\nW1,L1,3,12\nW1,L2,1,\n",
    ],
)
def test_cost_reports_incomplete_quantities(euro, takeoff: str, capsys) -> None:
    write(euro[0], takeoff)
    write(euro[1], RATES + "W1,NetVolume_m3,C1,Concrete,m3,150,Quote,2026-12\n")
    code, r = run(cost, euro, capsys)
    assert code == 1
    assert [f["rule"] for f in r["findings"]] == ["incomplete-quantity"]
    assert "1 element" in r["findings"][0]["detail"] or "1 takeoff row" in r["findings"][0]["detail"]


@pytest.mark.parametrize("cell", ["n/a", "nan", "12 m3"])
def test_cost_unreadable_quantity_is_an_error(euro, cell: str, capsys) -> None:
    write(euro[0], f"type,NetVolume_m3\nW1,5\nW1,{cell}\n")
    write(euro[1], RATES + "W1,NetVolume_m3,C1,Concrete,m3,150,Quote,2026-12\n")
    assert cost.main([str(p) for p in euro]) == 2
    err = capsys.readouterr().err
    assert cell in err and "NetVolume_m3" in err and "line 3" in err


def test_cost_ignores_text_in_columns_that_are_not_priced(euro, capsys) -> None:
    write(euro[0], 'type,storey,NetVolume_m3\nW1,"1,234",5\n')
    write(euro[1], RATES + "W1,NetVolume_m3,C1,Concrete,m3,150,Quote,2026-12\n")
    assert run(cost, euro, capsys)[1]["total"] == 750


def test_cost_duplicate_rate_and_compare_sums(euro, tmp_path: Path, capsys) -> None:
    write(euro[0], "type,NetVolume_m3,NetArea_m2\nW1,5,10\n")
    line = "W1,NetVolume_m3,C1,Concrete,m3,100,Quote,2026-12\n"
    write(euro[1], RATES + line + line)
    code, r = run(cost, euro, capsys)
    assert code == 1 and [f["rule"] for f in r["findings"]] == ["duplicate-rate"]
    # two lines share a cost code on purpose: the comparison adds them, it does not keep the last
    write(euro[1], RATES + line + "W1,NetArea_m2,C1,Formwork,m2,10,Quote,2026-12\n")
    out = tmp_path / "est.csv"
    assert run(cost, [*euro, "--out", out], capsys)[0] == 0
    write(euro[0], "type,NetVolume_m3,NetArea_m2\nW1,6,10\n")
    (change,) = run(cost, [*euro, "--compare", out], capsys)[1]["changes"]
    assert (change["amount_before"], change["amount_now"]) == (600, 700)


def test_cost_unreadable_previous_amount(euro, tmp_path: Path, capsys) -> None:
    write(euro[1], RATES + "W1,NetVolume_m3,C1,Concrete,m3,150,Quote,2026-12\n")
    previous = write(tmp_path / "old.csv", "key,code,quantity,amount\nW1,C1,12,#REF!\n")
    assert cost.main([*(str(p) for p in euro), "--compare", str(previous)]) == 2
    assert "#REF!" in capsys.readouterr().err


# --- qto_compare.py -----------------------------------------------------------------------


def test_qto_compare_refuses_unreadable_numbers(tmp_path: Path, capsys) -> None:
    old = write(tmp_path / "a.csv", 'class,type,storey,NetVolume_m3\nIfcWall,W1,L1,"12,5"\n')
    new = write(tmp_path / "b.csv", 'class,type,storey,NetVolume_m3\nIfcWall,W1,L1,"99,5"\n')
    assert qto_compare.main([str(old), str(new)]) == 2
    err = capsys.readouterr().err
    assert "12,5" in err and "NetVolume_m3" in err and "line 2" in err


def test_qto_compare_text_columns_and_missing_counts(tmp_path: Path, capsys) -> None:
    head = "class,type,storey,note,count_missing,NetVolume_m3\n"
    old = write(tmp_path / "a.csv", head + "IfcWall,W1,L1,as drawn,0,12\n")
    new = write(tmp_path / "b.csv", head + "IfcWall,W1,L1,as drawn,2,12\n")
    assert qto_compare.main([str(old), str(new), "--key", "class,type"]) == 0
    err = capsys.readouterr().err
    assert "note" in err and "2 element(s) without quantities" in err


# --- deviation scripts --------------------------------------------------------------------


def cloud(path: Path, values: list, header: str = "X,Y,Z,C2M signed distances") -> Path:
    return write(path, f"//{header}\n" + "".join(f"0,0,0,{v}\n" for v in values))


def test_deviation_points_at_max_dist_are_never_within(tmp_path: Path, capsys) -> None:
    asc = cloud(tmp_path / "c.asc", [0.002] * 60 + [0.1] * 40)
    args = [asc, "--tolerance", "0.01", "--max-dist", "0.1"]
    code, r = run(classes, args, capsys)
    assert code == 1
    assert r["classes"]["beyond"]["points"] == 40 and r["classes"]["within"]["points"] == 60
    assert r["max"] == 0.002 and r["abs_percentiles"]["p95"] == 0.002  # measured points only
    # a limit inside the tolerance cannot separate the two
    low = cloud(tmp_path / "low.asc", [0.002] * 60 + [0.01] * 5000)
    for extra in (["--tolerance", "0.01"], ["--tolerance", "0.005", "--warning", "0.01"]):
        assert classes.main([str(low), *extra, "--max-dist", "0.01"]) == 2
    capsys.readouterr()
    classes.main([str(low), "--tolerance", "0.01"])
    assert "--max-dist" in capsys.readouterr().err
    assert run(classes, [cloud(tmp_path / "all.asc", [0.1] * 60), *args[1:]], capsys)[0] == 1
    assert classes.main([str(tmp_path / "all.asc"), *args[1:]]) == 1
    assert "beyond: 60" in capsys.readouterr().out


def test_deviation_by_element_max_dist(tmp_path: Path, capsys) -> None:
    asc = cloud(tmp_path / "W1.asc", [0.002] * 60 + [0.1] * 40)
    args = [asc, "--tolerance", "0.01", "--max-dist", "0.1"]
    code, r = run(by_element, args, capsys)
    (row,) = r["elements"]
    assert code == 1 and row["status"] == "out" and row["out_percent"] == 40 and row["beyond"] == 40
    assert row["max"] == 0.002
    assert by_element.main([str(asc), "--tolerance", "0.1", "--max-dist", "0.1"]) == 2


def test_deviation_mostly_skipped_is_not_accepted(tmp_path: Path, capsys) -> None:
    asc = cloud(tmp_path / "W1.asc", [0.002] * 60 + ["nan"] * 5000)
    code, r = run(classes, [asc, "--tolerance", "0.01"], capsys)
    assert code == 1 and r["accepted"] is False and r["skipped_percent"] > 98
    assert run(classes, [asc, "--tolerance", "0.01", "--max-skipped-percent", "100"], capsys)[0] == 0
    code, r = run(by_element, [asc, "--tolerance", "0.01"], capsys)
    assert code == 1 and r["elements"][0]["status"] == "unmeasured"
    by_element.main([str(asc), "--tolerance", "0.01", "--format", "issues"])
    (issue,) = json.loads(capsys.readouterr().out)["issues"]
    assert "5000" in issue["description"]


def test_deviation_points_without_an_element_id(tmp_path: Path, capsys) -> None:
    asc = write(tmp_path / "c.csv", "d distance,GlobalId\n" + "0.001,A\n" * 60 + "0.5,\n" * 60)
    code, r = run(by_element, [asc, "--element-column", "GlobalId", "--tolerance", "0.01"], capsys)
    assert code == 1 and r["elements"][0]["status"] == "ok" and r["unassigned"] == 60


def test_deviation_decimal_comma_is_not_read_as_zero(tmp_path: Path) -> None:
    asc = write(tmp_path / "c.csv", "C2M;id\n" + "0,5;A\n" * 60)
    assert classes.main([str(asc), "--tolerance", "0.01"]) == 2


def test_deviation_bad_tables(tmp_path: Path, capsys) -> None:
    asc = cloud(tmp_path / "W1.asc", [0.002] * 60)
    for body in (
        "IfcWall,0.01,0.01\nIfcWall,0.05,0.05\n",
        "IfcWall,-0.01,0.01\n",
        "IfcWall,nan,0.01\n",
    ):
        tol = write(tmp_path / "tol.csv", "class,minus,plus\n" + body)
        assert by_element.main([str(asc), "--tolerances", str(tol), "--tolerance", "0.01"]) == 2
        assert "IfcWall" in capsys.readouterr().err
    elements = write(tmp_path / "e.csv", "GlobalId,class,name\nW1,IfcWall,a\nW1,IfcSlab,b\n")
    assert by_element.main([str(asc), "--elements", str(elements), "--tolerance", "0.01"]) == 2


# --- progress -----------------------------------------------------------------------------


def three_walls(source: Path, target: Path, where: str) -> tuple[Path, list[str]]:
    """Three walls whose CPset_Progress is one shared set, or sits on their type."""
    model = ifcopenshell.open(str(source))
    walls = model.by_type("IfcWall")[:3]
    if where == "type":
        owner = ifcopenshell.api.root.create_entity(model, ifc_class="IfcWallType", name="W")
        ifcopenshell.api.type.assign_type(model, related_objects=walls, relating_type=owner)
    else:
        owner = walls[0]
    pset = ifcopenshell.api.pset.add_pset(model, product=owner, name="CPset_Progress")
    ifcopenshell.api.pset.edit_pset(model, pset=pset, properties={"Status": "Not started", "Zone": "A"})
    if where == "shared":
        ifcopenshell.api.pset.assign_pset(model, products=walls[1:], pset=pset)
    model.write(str(target))
    return target, [w.GlobalId for w in walls]


@pytest.mark.parametrize("where", ["shared", "type"])
def test_progress_changes_only_the_listed_element(sample_ifc: Path, tmp_path: Path, where, capsys) -> None:
    path, gids = three_walls(sample_ifc, tmp_path / "in.ifc", where)
    table = write(tmp_path / "p.csv", f"GlobalId,Status,ActualFinish\n{gids[0]},Installed,2026-12-05\n")
    out = tmp_path / "out.ifc"
    assert progress.main([str(path), str(table), "-o", str(out)]) == 0
    model = ifcopenshell.open(str(out))
    status = [ue.get_pset(model.by_guid(g), "CPset_Progress", "Status") for g in gids]
    assert status == ["Installed", "Not started", "Not started"]
    assert ue.get_pset(model.by_guid(gids[0]), "CPset_Progress", "Zone") == "A"


def test_progress_reopened_element_loses_its_finish(sample_ifc: Path, tmp_path: Path, capsys) -> None:
    gid = ifcopenshell.open(str(sample_ifc)).by_type("IfcWall")[0].GlobalId
    head = "GlobalId,Status,ActualStart,ActualFinish\n"
    first = write(tmp_path / "1.csv", f"{head}{gid},Installed,2026-12-01,2026-12-05\n")
    done = tmp_path / "done.ifc"
    assert progress.main([str(sample_ifc), str(first), "-o", str(done)]) == 0
    again = write(tmp_path / "2.csv", f"{head}{gid},In progress,,\n")
    out = tmp_path / "out.ifc"
    capsys.readouterr()
    code, r = run(progress, [done, again, "-o", out], capsys)
    assert code == 1 and [f["rule"] for f in r["findings"]] == ["finish-cleared"]
    assert "2026-12-05" in r["findings"][0]["detail"]
    props = ue.get_pset(ifcopenshell.open(str(out)).by_guid(gid), "CPset_Progress")
    assert props["Status"] == "In progress" and "ActualFinish" not in props
    assert props["ActualStart"] == "2026-12-01"  # other empty cells are still skipped


def test_progress_mixed_time_zones_and_bad_log_dates(sample_ifc: Path, tmp_path: Path, capsys) -> None:
    gid = ifcopenshell.open(str(sample_ifc)).by_type("IfcWall")[0].GlobalId
    table = write(
        tmp_path / "log.csv",
        "GlobalId,Status,UpdatedOn\n"
        f"{gid},In progress,2026-12-06T08:00:00\n{gid},Not started,2026-12-05T08:00:00Z\n",
    )
    out = tmp_path / "out.ifc"
    args = [sample_ifc, table, "-o", out, "--history", "--data-date", "2026-12-31"]
    assert run(progress, args, capsys)[0] == 0
    assert ue.get_pset(ifcopenshell.open(str(out)).by_guid(gid), "CPset_Progress", "Status") == "In progress"
    with table.open("a", encoding="utf-8") as fh:
        fh.write(f"{gid},Installed,7/12/26\n")
    code, r = run(progress, args, capsys)
    assert code == 1 and r["findings"] == [
        {"rule": "bad-date", "detail": f"{gid}: line 4, UpdatedOn '7/12/26' is not ISO; row ignored"}
    ]


def test_progress_task_time_shared_by_two_tasks(sample_ifc: Path, tmp_path: Path, capsys) -> None:
    model = ifcopenshell.open(str(sample_ifc))
    seq = ifcopenshell.api.sequence
    schedule = seq.add_work_schedule(model, name="S")
    walls, tasks = model.by_type("IfcWall")[:2], []
    for wall in walls:
        task = seq.add_task(model, work_schedule=schedule, name="T", identification=wall.Name)
        seq.assign_product(model, relating_product=wall, related_object=task)
        tasks.append(task)
    tasks[1].TaskTime = seq.add_task_time(model, task=tasks[0])
    path = tmp_path / "4d.ifc"
    model.write(str(path))
    table = write(tmp_path / "p.csv", f"GlobalId,Status,ActualStart\n{walls[0].GlobalId},x,2026-12-01\n")
    out = tmp_path / "out.ifc"
    assert progress.main([str(path), str(table), "-o", str(out), "--tasks"]) == 0
    result = ifcopenshell.open(str(out))
    starts = [result.by_guid(t.GlobalId).TaskTime.ActualStart for t in tasks]
    assert starts == ["2026-12-01T00:00:00", None]


def test_progress_summary_refuses_a_status_given_twice(sample_ifc: Path, capsys) -> None:
    assert summary.main([str(sample_ifc), "--credit", "Installed=0.5,Installed=1"]) == 2
    assert "Installed" in capsys.readouterr().err


# --- setting_out.py -----------------------------------------------------------------------


def test_coincident_points_across_a_cell_border() -> None:
    def rows(*eastings):
        return [{"id": f"P{i}", "E": e, "N": 0.0, "Z": 0.0} for i, e in enumerate(eastings)]

    assert setting_out.point_checks(rows(10.0004, 10.0006)) == ["coincident-point: P0, P1 at E 10.0004 N 0.0"]
    assert len(setting_out.point_checks(rows(10.0, 10.001))) == 1
    assert setting_out.point_checks(rows(10.0, 10.0011)) == []
    assert setting_out.point_checks(rows(10.0, 10.0, 20.0, 20.0)) == [
        "coincident-point: P0, P1 at E 10.0 N 0.0",
        "coincident-point: P2, P3 at E 20.0 N 0.0",
    ]


# --- link_schedule.py ---------------------------------------------------------------------


def test_schedule_p6_date_markers(tmp_path: Path) -> None:
    tasks = write(tmp_path / "t.csv", "id,name,start,finish\nA,a,2027-01-01 A,2027-01-05*\n")
    (task,), findings = sched.parse_tasks(tasks)
    assert findings == [] and str(task["start"]) == "2027-01-01" and str(task["finish"]) == "2027-01-05"
    write(tasks, "id,name,start,finish\nA,a,01-Jan-27 08:00 A,05-Jan-27 17:00*\nB,b,01-Jan-27 B,05-Jan-27\n")
    (a, b), findings = sched.parse_tasks(tasks, "%d-%b-%y")
    assert str(a["start"]) == "2027-01-01" and str(a["finish"]) == "2027-01-05"
    assert b["start"] is None and [f["rule"] for f in findings] == ["bad-dates"]


# --- crane_reach.py -----------------------------------------------------------------------

CHART = "radius_m,capacity_t\n5,5\n15,2\n30,1\n"


@pytest.fixture
def lift(sample_ifc: Path, tmp_path: Path) -> list:
    chart = write(tmp_path / "chart.csv", CHART)
    return [sample_ifc, "--crane", "3.5,-5", "--chart", chart, "--class", "IfcColumn"]


@pytest.mark.parametrize(
    "chart",
    [
        "radius_m,capacity_t\n5,nan\n15,nan\n30,nan\n",  # nan never compares as an overload
        "radius_m,capacity_t\n5,5\n15,inf\n30,1\n",
        "radius_m,capacity_t\n5,5\n15,2\n15,4\n30,1\n",  # two configurations in one file
        "radius_m,capacity_t\n5,5\n15,\n30,1\n",
    ],
)
def test_crane_bad_charts(lift, chart: str, capsys) -> None:
    write(lift[4], chart)
    assert crane.main([*(str(a) for a in lift), "--density", "2500"]) == 2
    assert "chart" in capsys.readouterr().err


@pytest.mark.parametrize(
    "extra",
    [
        ["--density", "nan"],
        ["--density-map", "IfcColumn=nan"],
        ["--density-map", "IfcColum=2500"],  # typo: the class would silently fall back to --density
        ["--density-map", "IfcColumn=2500,IfcColumn=7850"],
        ["--density", "2500", "--rigging", "nan"],
        ["--density", "2500", "--factor", "nan"],
        ["--density", "2500", "--hook-height", "nan"],
        ["--density", "2500", "--sling-height", "-4"],
        ["--density", "2500", "--pick", "nan,0"],
    ],
)
def test_crane_bad_numbers_and_classes(lift, extra: list[str]) -> None:
    assert crane.main([*(str(a) for a in lift), *extra]) == 2


def test_crane_density_map_uses_the_most_specific_class(lift, capsys) -> None:
    args = [*lift, "--density-map", "IfcElement=2500,IfcColumn=7850"]
    heavy = run(crane, args, capsys)[1]["rows"][0]
    light = run(crane, [*lift, "--density", "2500"], capsys)[1]["rows"][0]
    assert heavy["mass_t"] == pytest.approx(light["mass_t"] * 3.14, rel=1e-3)


def test_crane_chart_encoding_and_warnings(lift, capsys) -> None:
    write(lift[4], "radius_m,capacity_t\n5,1\n15,2\n30,1\n", "utf-16")
    crane.main([*(str(a) for a in lift), "--class", "IfcPump", "--density", "2500", "--crane-type", "mobile"])
    err = capsys.readouterr().err
    assert "capacity rises" in err  # a typo, or rows of two configurations
    assert "IfcPump" in err  # this class selected nothing
    assert "hook height is not checked" in err


def test_crane_open_surface_has_no_volume(sample_ifc_copy: Path, lift, capsys) -> None:
    model = ifcopenshell.open(str(sample_ifc_copy))
    body = next(c for c in model.by_type("IfcGeometricRepresentationSubContext") if c.TargetView)
    column = model.by_type("IfcColumn")[0]
    for c in model.by_type("IfcColumn"):
        for rel in list(c.IsDefinedBy):
            if rel.RelatingPropertyDefinition.is_a("IfcElementQuantity"):
                model.remove(rel)
    points = model.create_entity(
        "IfcCartesianPointList3D", [[9.0, 0.0, 500.0], [9.1, 0.0, 500.0], [9.0, 0.1, 500.1]]
    )
    faces = model.create_entity("IfcTriangulatedFaceSet", points, None, False, [[1, 2, 3]])
    column.Representation.Representations = [
        model.create_entity("IfcShapeRepresentation", body, "Body", "Tessellation", [faces])
    ]
    model.write(str(sample_ifc_copy))
    code, r = run(crane, [sample_ifc_copy, *lift[1:], "--density", "2500"], capsys)
    row = {x["GlobalId"]: x for x in r["rows"]}[column.GlobalId]
    assert code == 1 and "no-mass" in row["status"] and "mass_t" not in row
