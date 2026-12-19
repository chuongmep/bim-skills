"""Messy-input tests for the operations plugin scripts (v0.10.1 review)."""

from __future__ import annotations

import csv
import json
from pathlib import Path

import ifcopenshell
import ifcopenshell.api.aggregate
import ifcopenshell.api.group
import ifcopenshell.api.pset
import ifcopenshell.api.root
import ifcopenshell.api.spatial
import ifcopenshell.api.system
import ifcopenshell.api.type
import pytest
from conftest import load_script

BASE = "plugins/operations/skills"
assets = load_script(f"{BASE}/fm-asset-data/scripts/asset_register.py")
brick = load_script(f"{BASE}/brick-haystack/scripts/ifc_to_brick.py")
cobie = load_script(f"{BASE}/cobie-handover/scripts/cobie_extract.py")
checker = load_script(f"{BASE}/cobie-handover/scripts/cobie_check.py")
spaces = load_script(f"{BASE}/space-management/scripts/space_inventory.py")
util = load_script(f"{BASE}/space-management/scripts/utilisation.py")
bms = load_script(f"{BASE}/iot-integration/scripts/bms_points.py")
ts = load_script(f"{BASE}/iot-integration/scripts/ts_quality.py")
forecast = load_script(f"{BASE}/maintenance-planning/scripts/replacement_forecast.py")
ppm = load_script(f"{BASE}/maintenance-planning/scripts/ppm_schedule.py")
twin = load_script(f"{BASE}/digital-twin-architecture/scripts/twin_scoring.py")


def write(path: Path, text: str) -> str:
    path.write_text(text, encoding="utf-8")
    return str(path)


def run(module, capsys, *args) -> tuple[int, dict, str]:
    code = module.main([*map(str, args), "--format", "json"])
    captured = capsys.readouterr()
    return code, json.loads(captured.out), captured.err


def rules(result: dict, key: str) -> set[tuple]:
    return {(f["rule"], f[key]) for f in result["findings"]}


# --- replacement_forecast -------------------------------------------------------------


def costs(tmp_path: Path, *rows: str) -> str:
    head = "asset;install_date;expected_life;replacement_cost\n".replace(";", ",")
    return write(tmp_path / "a.csv", head + "".join(f"{r}\n" for r in rows))


WINDOW = ("--start-year", "2027", "--years", "1")


def test_forecast_lone_thousands_dot_is_flagged(tmp_path: Path, capsys) -> None:
    reg = costs(tmp_path, "A,2000,20,12.500", "B,2000,20,1.250")
    code, r, err = run(forecast, capsys, reg, *WINDOW)
    assert code == 1 and [a["asset"] for a in r["ambiguous"]] == ["A", "B"]
    assert r["total"] == pytest.approx(13.75) and "12.500" in err and "--decimal-comma" in err
    code, r, _ = run(forecast, capsys, reg, *WINDOW, "--decimal-point")
    assert code == 0 and r["total"] == pytest.approx(13.75)
    code, r, _ = run(forecast, capsys, reg, *WINDOW, "--decimal-comma")
    assert code == 0 and r["total"] == pytest.approx(13750)
    with pytest.raises(SystemExit):
        forecast.main([reg, "--decimal-comma", "--decimal-point"])


def test_forecast_other_cells_settle_the_separator(tmp_path: Path, capsys) -> None:
    # 99.95 can only be a decimal point: 12.500 is 12.5
    code, r, _ = run(forecast, capsys, costs(tmp_path, "A,2000,20,12.500", "B,2000,20,99.95"), *WINDOW)
    assert code == 0 and r["total"] == pytest.approx(112.45)
    # "20,5" years can only be a decimal comma: 12.500 and 1,250 are refused, not guessed
    reg = costs(tmp_path, 'A,2000,"20,5",12.500', 'B,2000,20,"1,250"', "C,2000,20,100")
    code, r, _ = run(forecast, capsys, reg, *WINDOW)
    assert code == 1 and r["total"] == 100
    assert [s["asset"] for s in r["skipped"]] == ["A", "B"]
    # a decimal-point file read with --decimal-comma: 1,250 is refused as well
    reg = costs(tmp_path, 'A,2000,20,"1,250"', 'B,2000,20,"1,234.50"')
    code, r, _ = run(forecast, capsys, reg, *WINDOW, "--decimal-comma")
    assert code == 1 and len(r["skipped"]) == 2
    # plain grouped thousands keep working
    code, r, _ = run(forecast, capsys, costs(tmp_path, 'A,2000,20,"12,500"'), *WINDOW)
    assert code == 0 and r["total"] == 12500


# --- utilisation ----------------------------------------------------------------------

OBS = "space_id,start,end,count\n"


def test_utilisation_is_weighted_by_hours(tmp_path: Path, capsys) -> None:
    sp = write(tmp_path / "s.csv", "space_id,capacity\nR1,10\n")
    obs = write(tmp_path / "o.csv", OBS + "R1,2026-03-02T08:00,2026-03-02T09:00,10\n"
                "R1,2026-03-02T09:00,2026-03-02T18:00,1\n")  # fmt: skip
    code, r, _ = run(util, capsys, obs, sp)
    row = r["spaces"]["R1"]
    assert code == 0 and row["utilisation"] == pytest.approx(0.19) and row["occupancy"] == pytest.approx(0.19)
    assert row["peak"] == pytest.approx(0.1)  # 90 % of the occupied time is at 1 person


def test_utilisation_mixed_offsets_between_rows(tmp_path: Path, capsys) -> None:
    sp = write(tmp_path / "s.csv", "space_id,capacity\nR1,10\n")
    obs = write(tmp_path / "o.csv", OBS + "R1,2026-03-02T08:00,2026-03-02T09:00,1\n"
                "R1,2026-03-02T09:00Z,2026-03-02T10:00Z,1\nR1,2026-03-02T10:00,2026-03-02T11:00,1\n"
                "R1,2026-03-02T12:00,2026-03-02T13:00,nan\n")  # fmt: skip
    code, r, _ = run(util, capsys, obs, sp)
    assert code == 1 and r["spaces"]["R1"]["frequency"] == pytest.approx(0.2)
    bad = sorted(f["detail"].split(":")[0] for f in r["findings"] if f["rule"] == "bad-row")
    assert bad == ["line 3", "line 5"]


def test_utilisation_missing_rooms_and_hours(tmp_path: Path, capsys) -> None:
    sp = write(
        tmp_path / "s.csv",
        "space_id,capacity,type\nR1,10,Meeting\nR2,10,Meeting\nR3,4,Meeting\nR3,8,Meeting\nR4,,Meeting\n",
    )
    obs = write(tmp_path / "o.csv", OBS + "R1,2026-03-02T06:00,2026-03-02T18:00,5\n"
                "R4,2026-03-02T09:00,2026-03-02T10:00,5\n")  # fmt: skip
    code, r, _ = run(util, capsys, obs, sp)
    found = rules(r, "space")
    assert code == 1
    assert {("no-observation", "R2"), ("no-observation", "R3"), ("duplicate-space", "R3")} <= found
    assert ("over-available", "R1") in found  # 12 h occupied in a 10 h day
    assert r["types"]["Meeting"]["occupancy"] == pytest.approx(0.5)  # R4 has no capacity: not a 0 %
    code, r, _ = run(util, capsys, obs, sp, "--hours-per-day", "24")
    assert ("over-available", "R1") not in rules(r, "space")


def test_utilisation_interval_over_several_days(tmp_path: Path, capsys) -> None:
    sp = write(tmp_path / "s.csv", "space_id,capacity\nR1,10\n")
    obs = write(tmp_path / "o.csv", OBS + "R1,2026-03-02T00:00,2026-03-04T00:00,5\n")
    _, r, _ = run(util, capsys, obs, sp, "--hours-per-day", "24")
    assert r["spaces"]["R1"]["available_hours"] == 48 and r["spaces"]["R1"]["frequency"] == 1


# --- IFC spaces -----------------------------------------------------------------------


def add_space(m, name: str, parent, area: float | None = None, kind: str | None = None):
    space = ifcopenshell.api.root.create_entity(m, ifc_class="IfcSpace", name=name, predefined_type=kind)
    ifcopenshell.api.aggregate.assign_object(m, products=[space], relating_object=parent)
    if area is not None:
        qto = ifcopenshell.api.pset.add_qto(m, product=space, name="Qto_SpaceBaseQuantities")
        ifcopenshell.api.pset.edit_qto(m, qto=qto, properties={"NetFloorArea": area, "GrossFloorArea": area})
    return space


def nested_model(path: Path) -> Path:
    """Rooms 201 (40 m2, with 201a of 15 m2 inside) and 202 (60 m2), and a 120 m2 GFA boundary."""
    m = ifcopenshell.open(str(path))
    for s in m.by_type("IfcSpace"):
        ifcopenshell.api.root.remove_product(m, product=s)
    level = next(s for s in m.by_type("IfcBuildingStorey") if s.Name == "Level 1")
    room = add_space(m, "201", level, 40.0)
    child = add_space(m, "201a", room, 15.0)
    add_space(m, "202", level, 60.0)
    add_space(m, "GFA-L1", level, 120.0, "GFA")
    zone = ifcopenshell.api.system.add_system(m, ifc_class="IfcZone")
    zone.Name = "Lab"
    ifcopenshell.api.group.assign_group(m, products=[child], group=zone)
    m.write(str(path))
    return path


def test_space_totals_leave_out_gfa_and_nested(sample_ifc_copy: Path, tmp_path: Path, capsys) -> None:
    path = nested_model(sample_ifc_copy)
    out = tmp_path / "s.csv"
    code, r, _ = run(spaces, capsys, path, "--ignore", "no-classification", "--csv", out)
    assert code == 0 and r["total_area_m2"] == pytest.approx(100.0)
    assert r["by_storey"] == {"Level 1": pytest.approx(100.0)}
    assert r["by_zone"]["Lab"] == pytest.approx(15.0)  # the zone holds only the inner room
    counted = {row["Number"]: row["Counted"] for row in csv.DictReader(out.open(encoding="utf-8"))}
    assert counted == {"201": "yes", "202": "yes", "201a": "no: inside 201", "GFA-L1": "no: GFA"}
    assert r["not_counted"] == {"GFA": 1, "nested": 1}
    spaces.main([str(path)])
    assert "1 GFA" in capsys.readouterr().out


def test_nested_space_counts_when_the_outer_has_no_area(sample_ifc_copy: Path, capsys) -> None:
    path = nested_model(sample_ifc_copy)
    m = ifcopenshell.open(str(path))
    outer = add_space(m, "300", m.by_type("IfcBuildingStorey")[0])
    add_space(m, "300a", outer, 12.0)
    m.write(str(path))
    _, r, _ = run(spaces, capsys, path)
    assert r["total_area_m2"] == pytest.approx(112.0)


def test_cobie_extract_gfa_nested_and_comma_names(sample_ifc_copy: Path, capsys) -> None:
    path = nested_model(sample_ifc_copy)
    m = ifcopenshell.open(str(path))
    level = next(s for s in m.by_type("IfcBuildingStorey") if s.Name == "Level 1")
    room = add_space(m, "Room 1, North", level, 10.0)
    fan = ifcopenshell.api.root.create_entity(m, ifc_class="IfcFan", name="F-1")
    ifcopenshell.api.spatial.assign_container(m, products=[fan], relating_structure=room)
    sheets = cobie.extract(m, "fm@example.com", ["IfcFan"], [])
    rows = {r["Name"]: r for r in sheets["Space"]}
    assert "GFA-L1" not in rows and "GFA-L1" in capsys.readouterr().err
    assert rows["201a"]["FloorName"] == "Level 1"
    found = [(g["Sheet"], g["Name"], g["Problem"]) for g in cobie.cross_references(sheets)]
    assert not [g for g in found if "not on the Space sheet" in g[2]]
    assert [g for g in found if g[:2] == ("Space", "Room 1, North") and "comma" in g[2]]


def test_cobie_extract_plain_number_durations(sample_ifc_copy: Path) -> None:
    m = ifcopenshell.open(str(sample_ifc_copy))
    fan = ifcopenshell.api.root.create_entity(m, ifc_class="IfcFan", name="F-1")
    ftype = ifcopenshell.api.root.create_entity(m, ifc_class="IfcFanType", name="FT")
    ifcopenshell.api.type.assign_type(m, related_objects=[fan], relating_type=ftype)
    for pset_name, prop in (("Pset_ServiceLife", "ServiceLifeDuration"), ("Pset_Warranty", "WarrantyPeriod")):
        pset = ifcopenshell.api.pset.add_pset(m, product=ftype, name=pset_name)
        value = 20.0 if prop == "ServiceLifeDuration" else 2 * cobie.SECONDS_PER_YEAR
        pset.HasProperties = [
            m.createIfcPropertySingleValue(prop, None, m.create_entity("IfcTimeMeasure", value), None)
        ]
    problems: list[dict] = []
    row = cobie.extract(m, "fm@example.com", ["IfcFan"], problems)["Type"][0]
    assert row["ExpectedLife"] == "" and row["WarrantyDurationParts"] == 2
    assert [p["Field"] for p in problems] == ["ExpectedLife"] and "seconds" in problems[0]["Problem"]


# --- cobie_check ----------------------------------------------------------------------

BY = "fm@x.example,2026-12-01T10:00:00"


def cobie_folder(tmp_path: Path, **changes: str) -> Path:
    folder = tmp_path / "cobie"
    folder.mkdir(exist_ok=True)
    by = "CreatedBy,CreatedOn"
    sheets = {
        "Contact": f"Email,{by},Category,Company,Phone\nfm@x.example,{BY},Owner,ACME,123\n",
        "Facility": f"Name,{by}\nHQ,{BY}\n",
        "Floor": f"Name,{by}\nL1,{BY}\n",
        "Space": f"Name,{by},Category,FloorName,GrossArea,NetArea\n101,{BY},SL_20,L1,11,10\n",
        "Type": f"Name,{by},Category,AssetType,Manufacturer,ModelNumber\nFAN,{BY},Pr_60,Fixed,ACME,M1\n",
        "Component": f"Name,{by},TypeName,Space,SerialNumber\nF1,{BY},FAN,101,SN1\n",
    } | changes
    for name, text in sheets.items():
        write(folder / f"{name}.csv", text)
    return folder


def test_cobie_check_empty_handover_fields(tmp_path: Path, capsys) -> None:
    assert run(checker, capsys, cobie_folder(tmp_path))[0] == 0
    by = "CreatedBy,CreatedOn"
    folder = cobie_folder(
        tmp_path,
        Contact=f"Email,{by},Category,Company,Phone\nfm@x.example,{BY},,,\n",
        Type=f"Name,{by},Category,AssetType,Manufacturer\nFAN,{BY},Pr_60,,\n",
        Component=f"Name,{by},TypeName,Space,SerialNumber\nF1,{BY},FAN,101,\n",
    )
    code, r, _ = run(checker, capsys, folder)
    found = {(f["rule"], f"{f['sheet']}.{f['column']}") for f in r["findings"]}
    assert code == 1
    for field in (
        "Contact.Category",
        "Contact.Company",
        "Contact.Phone",
        "Type.AssetType",
        "Type.Manufacturer",
        "Component.SerialNumber",
    ):
        assert ("missing-value", field) in found
    assert ("missing-column", "Type.ModelNumber") in found


def test_cobie_check_design_stage_and_responsibility_matrix(tmp_path: Path, capsys) -> None:
    by = "CreatedBy,CreatedOn"
    folder = cobie_folder(
        tmp_path,
        Type=f"Name,{by},Category,AssetType,Manufacturer,ModelNumber\nFAN,{BY},Pr_60,Fixed,,\n",
        Component=f"Name,{by},TypeName,Space,SerialNumber\nF1,{BY},FAN,101,\n",
    )
    code, r, err = run(checker, capsys, folder, "--stage", "design")
    assert code == 0 and r["findings"] == []
    assert r["not_required"] == ["Component.SerialNumber", "Type.Manufacturer", "Type.ModelNumber"]
    assert "Type.Manufacturer" in err  # never a silent pass
    skip = ["--not-required", "Type.Manufacturer", "--not-required", "Type.ModelNumber"]
    code, r, _ = run(checker, capsys, folder, *skip)
    assert code == 1 and {f["column"] for f in r["findings"]} == {"SerialNumber"}
    assert checker.main([str(folder), "--not-required", "Type.Manufaktur"]) == 2


def test_cobie_required_fields_match_the_extractor() -> None:
    assert checker.REQUIRED == cobie.REQUIRED


def test_cobie_check_sheet_names_and_commas(tmp_path: Path, capsys) -> None:
    by = "CreatedBy,CreatedOn"
    folder = cobie_folder(
        tmp_path,
        Space=f"Name,{by},Category,FloorName,GrossArea,NetArea\n"
        f'101,{BY},SL_20,L1,11,10\n"Room 1, North",{BY},SL_20,L1,11,10\n',
        Component=f"Name,{by},TypeName,Space,SerialNumber\n"
        f'F1,{BY},FAN,"Room 1, North",SN1\nF2,{BY},FAN,"101, Room 1, North,9",SN2\n',
        Attribute=f"Name,{by},SheetName,RowName,Value\n"
        f"Speed,{BY},Componnt,F1,3\nSpeed,{BY},Component,F9,3\nSpeed,{BY},System,S1,3\nSpeed,{BY},,F1,3\n",
    )
    code, r, _ = run(checker, capsys, folder)
    broken = {
        (f["sheet"], f["column"], f["detail"]) for f in r["findings"] if f["rule"] == "broken-reference"
    }
    assert code == 1
    assert {d for s, _, d in broken if s == "Component"} == {"'9' not on Space"}
    assert [d for s, c, d in broken if c == "SheetName" and "Componnt" in d]
    assert [d for s, c, d in broken if c == "SheetName" and "System" in d]  # a COBie sheet, but absent
    assert ("Attribute", "RowName", "'F9' not on Component") in broken
    assert [f for f in r["findings"] if f["rule"] == "missing-value" and f["column"] == "SheetName"]
    assert ("comma-name", "Room 1, North") in {(f["rule"], f["row"]) for f in r["findings"]}


def test_cobie_check_picklist_that_matches_nothing(tmp_path: Path, capsys) -> None:
    picks = write(tmp_path / "p.csv", "sheet,column,value\nTypes,AssetType,Fixed\nType,Asset,Fixed\n")
    _, _, err = run(checker, capsys, cobie_folder(tmp_path), "--picklist", picks)
    assert "Types.AssetType" in err and "Type.Asset" in err


# --- ts_quality -----------------------------------------------------------------------


def hourly(point: str, hours: range) -> str:
    return "".join(f"{point},{1767225600 + h * 3600},{20 + h % 5}\n" for h in hours)


def test_ts_stopped_late_and_absent_points(tmp_path: Path, capsys) -> None:
    text = "point_id,timestamp,value\n" + hourly("GOOD", range(720)) + hourly("DEAD", range(48))
    data = write(tmp_path / "t.csv", text + hourly("LATE", range(100, 720)) + hourly("ONE", range(1)))
    ranges = write(tmp_path / "r.csv", "point_id,min,max\nGONE,0,40\n")
    code, r, _ = run(ts, capsys, data, "--ranges", ranges)
    found = {p: {f["rule"] for f in i["findings"]} for p, i in r["points"].items()}
    assert code == 1
    assert found == {
        "GOOD": set(),
        "DEAD": {"stopped"},
        "LATE": {"late-start"},
        "ONE": {"stopped"},
        "GONE": {"no-readings"},
    }
    assert r["points"]["GOOD"]["complete_pct"] == 100
    assert r["points"]["DEAD"]["complete_pct"] == pytest.approx(6.7, abs=0.1)
    alone = write(tmp_path / "d.csv", "point_id,timestamp,value\n" + hourly("DEAD", range(48)))
    assert run(ts, capsys, alone)[0] == 0
    code, r, _ = run(ts, capsys, alone, "--to", "2026-01-31T00:00:00Z")
    assert code == 1 and r["points"]["DEAD"]["findings"][0]["rule"] == "stopped"
    assert ts.main([alone, "--from", "31/01/2026"]) == 2
    assert ts.main([alone, "--from", "2026-02-01", "--to", "2026-01-01"]) == 2


def test_ts_unreadable_timestamps_and_epochs(tmp_path: Path, capsys) -> None:
    rows = "".join(f"A,2026-01-13T{h:02d}:00:00Z,{h}\n" for h in range(5))
    rows += "A,13/01/2026 05:00,5\nB,13/01/2026 05:00,5\nB,20260113,5\nB,46035.5,5\nB,nan,1\n"
    code, r, _ = run(ts, capsys, write(tmp_path / "t.csv", "point_id,timestamp,value\n" + rows))
    assert code == 1
    assert r["points"]["A"]["findings"][0]["rule"] == "bad-timestamp"
    assert "4 " in r["points"]["B"]["findings"][0]["detail"] and r["points"]["B"]["readings"] == 0
    ms = "".join(f"M,{(1767225600 + i * 300) * 1000},{i % 3 + 20}\n" for i in range(50))
    code, r, _ = run(ts, capsys, write(tmp_path / "m.csv", "point_id,timestamp,value\n" + ms))
    assert code == 0 and r["points"]["M"]["interval_s"] == 300


def test_ts_steady_points_and_bad_ranges(tmp_path: Path, capsys) -> None:
    rows = "".join(f"AHU1_SP,{1767225600 + h * 3600},21\n" for h in range(24))
    data = write(tmp_path / "t.csv", "point_id,timestamp,value\n" + rows)
    assert run(ts, capsys, data)[0] == 1
    code, _, err = run(ts, capsys, data, "--steady", "_SP$")
    assert code == 0 and "1 point" in err
    assert ts.main([data, "--steady", "("]) == 2
    for bad in ("AHU1_SP,abc,40\n", "AHU1_SP,50,40\n", "AHU1_SP,0,40\nAHU1_SP,0,50\n"):
        assert ts.main([data, "--ranges", write(tmp_path / "r.csv", "point_id,min,max\n" + bad)]) == 2


# --- bms_points -----------------------------------------------------------------------


def test_ede_names_are_unique_per_device(tmp_path: Path, capsys) -> None:
    head = "# keyname;device obj.-instance;object-name;object-type;object-instance\n"
    rows = "a;1001;AHU1_SAT;0;1\nb;1002;AHU1_SAT;0;1\n"
    pattern = r"^(?P<equip>AHU\d+)_(?P<point>\w+)$"
    ede = write(tmp_path / "e.csv", head + rows)
    assert bms.main([ede, "--ede", "--pattern", pattern]) == 0
    assert "more than one device" in capsys.readouterr().err
    ede = write(tmp_path / "e.csv", head + rows + "c;1002;AHU1_SAT;0;2\n")
    assert bms.main([ede, "--ede", "--pattern", pattern]) == 1
    out = list(csv.DictReader(capsys.readouterr().out.splitlines()))
    assert [r["status"] for r in out] == ["parsed", "duplicate-name", "duplicate-name"]


def test_bms_map_with_conflicting_codes(tmp_path: Path) -> None:
    points = write(tmp_path / "p.csv", "name\nAHU1_SAT\n")
    pmap = write(tmp_path / "m.csv", "code,point_type\nSAT,A\nSAT,B\n")
    assert bms.main([points, "--pattern", "_(?P<point>.+)$", "--point-map", pmap]) == 2


# --- ppm_schedule ---------------------------------------------------------------------

TASKS = "asset_type,task,frequency,duration_h,trade,statutory,reference\n"


def test_ppm_criticality_formats(tmp_path: Path, capsys) -> None:
    reg = write(
        tmp_path / "r.csv",
        'asset,asset_type,criticality\nA,X,4.0\nB,X,"5,0"\nC,X,9\nD,X,high\nE,X,\nE,X,\n',
    )
    tasks = write(tmp_path / "t.csv", TASKS + "Y,T,P1M,1,HVAC,maybe,\nY,U,P1M,nan,HVAC,no,\n")
    code, r, _ = run(ppm, capsys, reg, tasks)
    found = rules(r, "item")
    assert code == 1
    assert {("critical-no-task", "A"), ("critical-no-task", "B")} <= found
    assert {("bad-criticality", "C"), ("bad-criticality", "D"), ("duplicate-asset", "E")} <= found
    assert ("bad-criticality", "E") not in found
    assert {("bad-statutory", "Y: T"), ("bad-duration", "Y: U")} <= found
    assert ppm.criticality({"safety": "2.0", "cost": "5"}) == 5


def test_ppm_last_done_sets_the_first_visit(tmp_path: Path, capsys) -> None:
    reg = write(tmp_path / "r.csv", "asset,asset_type\nL1,Lift\nL2,Lift\nL3,Lift\nL4,Lift\n")
    tasks = write(
        tmp_path / "t.csv",
        TASKS + "Lift,Examination,P6M,3,Lift,yes,REG\nLift,Load test,P2Y,8,Lift,yes,REG\n",
    )
    code, r, err = run(ppm, capsys, reg, tasks)
    assert code == 0 and "last done" in err  # statutory dates unknown: say so
    done = write(
        tmp_path / "d.csv",
        "asset,task,last_done\n"
        "L1,Examination,2026-08-01\nL1,Examination,2026-01-01\n"  # due 2027-02-01
        "L2,Examination,2026-05-01\n"  # due 2026-11-01: overdue
        "L3,Examination,2026-12-20\nL4,Examination,13/01/2026\n"
        "L1,Load test,2025-06-30\nL2,Load test,2026-10-01\nL3,Load test,2025-12-01\n"
        "L9,Load test,2025-12-01\n",
    )
    args = (reg, tasks, "--last-done", done, "--start", "2027-01-04")
    code, r, _ = run(ppm, capsys, *args)
    first = {}
    for v in r["visits"]:
        first.setdefault((v["asset"], v["task"]), v["week"])
    assert code == 1
    assert first[("L1", "Examination")] <= 4  # week 4 ends 2027-01-31
    assert first[("L2", "Examination")] == 1
    assert first[("L3", "Examination")] <= 24
    assert first[("L1", "Load test")] <= 25 and first[("L3", "Load test")] <= 47
    assert ("L2", "Load test") not in first  # due in 2028
    found = {(f["rule"], f["item"]) for f in r["findings"]}
    assert ("overdue", "L2: Examination") in found
    assert ("bad-last-done", "L4: Examination") in found
    assert ("no-last-done", "L4: Load test") in found
    assert ("unknown-last-done", "L9: Load test") in found
    assert ppm.main([reg, tasks, "--last-done", done]) == 2  # needs --start
    assert ppm.main([reg, tasks, "--last-done", done, "--start", "4/1/2027"]) == 2


# --- twin_scoring and output paths ----------------------------------------------------


def test_twin_scoring_unknown_must_and_nan(tmp_path: Path) -> None:
    head = "criterion,weight_percent,must,a_score\n"
    assert twin.main([write(tmp_path / "m.csv", head + "Fit,100,required,4\n")]) == 2
    assert twin.main([write(tmp_path / "m.csv", head + "Fit,nan,yes,4\n")]) == 2
    assert twin.main([write(tmp_path / "m.csv", head + "Fit,100,yes,4\n")]) == 0


def test_unwritable_output_is_an_input_error(sample_ifc: Path, tmp_path: Path, capsys) -> None:
    gone = tmp_path / "missing" / "out.csv"
    reg = costs(tmp_path, "A,2000,20,100")
    plan = write(tmp_path / "r.csv", "asset,asset_type\nA,X\n")
    tasks = write(tmp_path / "t.csv", TASKS + "X,T,P1M,1,HVAC,no,\n")
    points = write(tmp_path / "p.csv", "name\nAHU1_SAT\n")
    assert forecast.main([reg, "--detail", str(gone)]) == 2
    assert ppm.main([plan, tasks, "-o", str(gone)]) == 2
    assert spaces.main([str(sample_ifc), "--csv", str(gone)]) == 2
    assert assets.main([str(sample_ifc), "--csv", str(gone)]) == 2
    assert bms.main([points, "--pattern", "(?P<point>.+)", "-o", str(gone)]) == 2
    assert brick.main([str(sample_ifc), str(gone)]) == 2
    assert capsys.readouterr().err.count("error: cannot write") == 6
