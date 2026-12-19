"""Edge cases of the analysis plugin scripts: missing data, lost flags, hand-checked formulas."""

from __future__ import annotations

import json
import math
from pathlib import Path

import ifcopenshell
import ifcopenshell.api.material
import ifcopenshell.api.pset
import ifcopenshell.api.root
import ifcopenshell.api.unit
import pytest
from conftest import load_script

SKILLS = "plugins/analysis/skills"
carbon = load_script(f"{SKILLS}/embodied-carbon/scripts/carbon_from_ifc.py")
factors_check = load_script(f"{SKILLS}/embodied-carbon/scripts/factors_check.py")
vdrop = load_script(f"{SKILLS}/mep-calculations/scripts/voltage_drop.py")
critical = load_script(f"{SKILLS}/mep-calculations/scripts/critical_path.py")
flow = load_script(f"{SKILLS}/mep-calculations/scripts/fixture_flow.py")
mep = load_script(f"{SKILLS}/mep-calculations/scripts/mep_sizing.py")
structural = load_script(f"{SKILLS}/structural-analysis-exchange/scripts/structural_counts.py")
calib = load_script(f"{SKILLS}/energy-modeling/scripts/calibration_stats.py")
gbxml = load_script(f"{SKILLS}/energy-modeling/scripts/gbxml_check.py")
tracker = load_script(f"{SKILLS}/green-certification/scripts/credit_tracker_check.py")
grid = load_script(f"{SKILLS}/daylight-solar/scripts/grid_passing.py")

Capsys = pytest.CaptureFixture[str]


def write(path: Path, *lines: str) -> str:
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return str(path)


def rules(result: dict, key: str = "findings") -> dict[str, list[str]]:
    return {f["rule"]: f["detail"] for f in result[key]}


# --- embodied carbon -------------------------------------------------------------------


def window_model(path: Path, set_type: str, fractions: tuple[float | None, ...] = (None, None)) -> str:
    """One 0.1 m3 window of glass and aluminium."""
    api = ifcopenshell.api
    m = ifcopenshell.file(schema="IFC4")
    api.root.create_entity(m, ifc_class="IfcProject", name="P")
    api.unit.assign_unit(m)
    mats = [api.material.add_material(m, name=n) for n in ("Glass", "Aluminium")]
    if set_type == "IfcMaterialList":
        mset = m.createIfcMaterialList(mats)
    elif set_type == "IfcMaterialProfileSet":
        mset = m.createIfcMaterialProfileSet(
            "W", None, [m.createIfcMaterialProfile(Material=x) for x in mats]
        )
    else:
        parts = [
            m.createIfcMaterialConstituent(x.Name, None, x, f) for x, f in zip(mats, fractions, strict=True)
        ]
        mset = m.createIfcMaterialConstituentSet("W", None, parts)
    window = api.root.create_entity(m, ifc_class="IfcWindow", name="W-1")
    m.createIfcRelAssociatesMaterial(ifcopenshell.guid.new(), None, None, None, [window], mset)
    qto = api.pset.add_qto(m, product=window, name="BaseQuantities")
    m3 = m.createIfcSIUnit(None, "VOLUMEUNIT", None, "CUBIC_METRE")
    qto.Quantities = [m.createIfcQuantityVolume("NetVolume", None, m3, 0.1)]
    m.write(str(path))
    return str(path)


FACTORS = (
    "material,unit,factor,density,source,module",
    "Glass,kg,1,2500,EPD,A1-A3",
    "Aluminium,kg,10,2700,EPD,A1-A3",
)


def test_carbon_modules_d1_d2_stay_out_of_the_total(tmp_path: Path, capsys: Capsys) -> None:
    model = window_model(tmp_path / "w.ifc", "IfcMaterialConstituentSet", (0.5, 0.5))
    table = write(tmp_path / "f.csv", *FACTORS, "Aluminium,kg,-6,2700,EPD,D1", "Aluminium,kg,-1,2700,EPD,d2")
    assert carbon.main([model, table, "--format", "json"]) == 0
    r = json.loads(capsys.readouterr().out)
    # 0.05 m3 each: glass 125 kg x 1; aluminium 135 kg x 10; credits 135 x -6 and 135 x -1
    assert r["total_kgCO2e"] == pytest.approx(125 + 1350)
    assert r["by_module"] == {"A1-A3": pytest.approx(1475)}
    assert r["module_d_kgCO2e"] == pytest.approx(-945)
    assert r["module_d_by_module"] == {"D1": pytest.approx(-810), "D2": pytest.approx(-135)}
    assert r["warnings"] == []
    assert factors_check.main([table, "--format", "json"]) == 0
    assert json.loads(capsys.readouterr().out)["modules"] == ["A1-A3"]


@pytest.mark.parametrize("module", ["A1-D", "C+D1", "D3", "product stage"])
def test_carbon_unknown_or_mixed_module_is_refused(module: str, tmp_path: Path, capsys: Capsys) -> None:
    model = window_model(tmp_path / "w.ifc", "IfcMaterialConstituentSet", (0.5, 0.5))
    table = write(tmp_path / "f.csv", FACTORS[0], f"Glass,kg,1,2500,EPD,{module}")
    assert carbon.main([model, table]) == 2
    assert "module" in capsys.readouterr().err
    assert factors_check.main([table, "--format", "json"]) == 1
    assert "bad-module" in rules(json.loads(capsys.readouterr().out))


@pytest.mark.parametrize(
    "module", ["A1-A3", "a1-a3", "A1\u2013A3", "Module A4", "A5.1", "B6.2", "B8", "C3-C4", "A-C", "C3/C4", ""]
)
def test_carbon_usual_module_labels_are_accepted(module: str, tmp_path: Path) -> None:
    model = window_model(tmp_path / "w.ifc", "IfcMaterialConstituentSet", (0.5, 0.5))
    table = write(
        tmp_path / "f.csv", FACTORS[0], f"Glass,kg,1,2500,EPD,{module}", f"Aluminium,kg,1,2700,EPD,{module}"
    )
    assert carbon.main([model, table]) == 0
    assert factors_check.main([table]) == 0


@pytest.mark.parametrize(
    "set_type", ["IfcMaterialConstituentSet", "IfcMaterialList", "IfcMaterialProfileSet"]
)
def test_carbon_equal_split_is_a_finding(set_type: str, tmp_path: Path, capsys: Capsys) -> None:
    table = write(tmp_path / "f.csv", *FACTORS)
    assert carbon.main([window_model(tmp_path / "w.ifc", set_type), table, "--format", "json"]) == 1
    r = json.loads(capsys.readouterr().out)
    assert r["total_kgCO2e"] == pytest.approx(1475)
    assert rules(r) == {"assumed-split": ["IfcWindow W-1 (Glass, Aluminium)"]}


def test_carbon_fractions_must_add_up_to_one(tmp_path: Path, capsys: Capsys) -> None:
    table = write(tmp_path / "f.csv", *FACTORS)
    percent = window_model(tmp_path / "w.ifc", "IfcMaterialConstituentSet", (60.0, 40.0))
    assert carbon.main([percent, table, "--format", "json"]) == 1
    assert "fraction-sum" in rules(json.loads(capsys.readouterr().out))


def test_carbon_nan_factor_is_bad_input(tmp_path: Path) -> None:
    model = window_model(tmp_path / "w.ifc", "IfcMaterialConstituentSet", (0.5, 0.5))
    table = write(tmp_path / "f.csv", FACTORS[0], "Glass,kg,nan,2500,EPD,A1-A3")
    assert carbon.main([model, table]) == 2
    assert factors_check.main([table]) == 1


# --- MEP -------------------------------------------------------------------------------


def test_voltage_drop_batch_uses_the_flags_for_empty_cells(tmp_path: Path, capsys: Capsys) -> None:
    table = write(tmp_path / "c.csv", "id,current,length,size,conductor", "L1,32,50,6,", "L2,32,50,6,cu")
    args = ["--batch", table, "--phases", "1", "--conductor", "al", "--limit", "5", "--format", "json"]
    assert vdrop.main(args) == 1
    l1, l2 = json.loads(capsys.readouterr().out)
    # by hand, L1: R = 0.028264 x (1 + 0.00403 x 50) / 6 = 5.6599 mohm/m;
    # dU = 2 x 32 x 50 x (5.6599 x 0.85 + 0.08 x 0.52678) / 1000 = 15.53 V = 6.75 % of 230 V
    assert l1["drop_v"] == pytest.approx(15.53, abs=0.01) and l1["drop_pct"] == pytest.approx(6.75, abs=0.01)
    # L2 keeps its own copper: R = 0.017241 x 1.1965 / 6 = 3.4381 mohm/m -> 9.49 V
    assert l2["drop_v"] == pytest.approx(9.49, abs=0.01)
    assert (
        vdrop.main(
            ["--batch", table, "--insulation", "xlpe", "--pf", "1", "--voltage", "690", "--format", "json"]
        )
        == 0
    )
    l2 = json.loads(capsys.readouterr().out)[1]
    # sqrt(3) x 32 x 50 x 0.017241 x (1 + 0.00393 x 70) / 6 = 10.154 V = 1.47 % of 690 V
    assert l2["drop_v"] == pytest.approx(10.15, abs=0.01) and l2["drop_pct"] == pytest.approx(1.47, abs=0.01)


def test_voltage_drop_batch_refuses_flags_it_cannot_apply(tmp_path: Path, capsys: Capsys) -> None:
    table = write(tmp_path / "c.csv", "id,current,length,size,phases", "L1,32,50,6,1", "L2,32,50,6,3")
    for flag in ("--current", "--power", "--length", "--size"):
        assert vdrop.main(["--batch", table, flag, "10"]) == 2
        assert flag in capsys.readouterr().err
    # one --voltage cannot serve single- and three-phase rows
    assert vdrop.main(["--batch", table, "--voltage", "400"]) == 2
    assert "line 2" in capsys.readouterr().err


def test_voltage_drop_needs_a_limit_to_pick_a_size(tmp_path: Path, capsys: Capsys) -> None:
    assert vdrop.main(["--current", "63", "--length", "85"]) == 2
    assert "--limit" in capsys.readouterr().err
    assert vdrop.main(["--batch", write(tmp_path / "c.csv", "id,current,length", "L1,63,85")]) == 2


@pytest.mark.parametrize("size", ["0", "-6", "nan"])
def test_voltage_drop_bad_size(size: str) -> None:
    assert vdrop.main(["--current", "10", "--length", "10", f"--size={size}", "--limit", "4"]) == 2


def test_critical_path_rectangular_duct_uses_the_real_velocity(tmp_path: Path, capsys: Capsys) -> None:
    table = write(
        tmp_path / "s.csv", "id,parent,flow,length,width_mm,height_mm,sum_zeta", "S1,,1,10,500,250,1"
    )
    assert critical.main([table, "--flow-unit", "m3/s", "--format", "json"]) == 0
    sec = json.loads(capsys.readouterr().out)["sections"]["S1"]
    # by hand: v = 1 / (0.5 x 0.25) = 8 m/s; 1.2 x 8^2 / 2 = 38.4 Pa
    assert sec["velocity_m_s"] == 8.0 and sec["fittings_pa"] == 38.4
    # friction at De = 1.30 x 125000^0.625 / 750^0.25 = 380.9 mm, as a round duct
    round_dp = mep.evaluate(1.0, 0.3809, mep.FLUIDS["duct"])["dp_pa_m"]
    assert sec["friction_pa"] / 10 == pytest.approx(round_dp, rel=2e-3)


def test_critical_path_section_sizes(tmp_path: Path, capsys: Capsys) -> None:
    head = "id,parent,flow,length,diameter_mm,width_mm,height_mm,sum_zeta"
    mixed = write(tmp_path / "s.csv", head, "S1,,1000,10,381,500,250,1", "S2,S1,500,5,315,,,1")
    assert critical.main([mixed, "--format", "json"]) == 0  # a schedule may carry both
    sections = json.loads(capsys.readouterr().out)["sections"]
    assert sections["S1"]["velocity_m_s"] == 8.0
    assert sections["S2"]["velocity_m_s"] == pytest.approx(0.5 / (math.pi * 0.1575**2), abs=1e-3)
    for row in ("S1,,1000,10,,500,,1", "S1,,1000,10,600,500,250,1", "S1,,1000,10,,,,1", "S1,,nan,10,315,,,1"):
        assert critical.main([write(tmp_path / "b.csv", head, row)]) == 2
        assert "line 2" in capsys.readouterr().err


def test_fixture_flow_refuses_units_without_a_fixture(tmp_path: Path, capsys: Capsys) -> None:
    head = "section,parent,fixture,count,du"
    assert flow.main([write(tmp_path / "f.csv", head, "S1,,,4,2.0", "S1,,Basin,4,0.5"), "--k", "0.5"]) == 2
    assert "line 2" in capsys.readouterr().err
    named = write(tmp_path / "f.csv", head, "S1,,WC,4,2.0", "S1,,Basin,4,0.5")
    assert flow.main([named, "--k", "0.5", "--format", "json"]) == 0
    s1 = json.loads(capsys.readouterr().out)["sections"][0]
    assert s1["sum_du"] == 10 and s1["q_ww_l_s"] == pytest.approx(1.581)  # 0.5 x sqrt(10)
    assert flow.main([write(tmp_path / "f.csv", head, "S1,,WC,4,nan"), "--k", "0.5"]) == 2


@pytest.mark.parametrize(
    "flags",
    [
        ["--density", "1050"],
        ["--viscosity", "3e-6"],
        ["--material", "copper"],
        ["--sizes", "20,30"],
        ["--roughness-mm", "0.1"],
    ],
)
def test_mep_batch_refuses_one_fluid_for_ducts_and_pipes(
    flags: list[str], tmp_path: Path, capsys: Capsys
) -> None:
    mixed = write(tmp_path / "m.csv", "id,system,flow", "A,duct,1200", "B,pipe,1")
    assert mep.main(["batch", mixed, *flags]) == 2
    assert flags[0] in capsys.readouterr().err
    assert mep.main(["batch", mixed]) == 0
    assert mep.main(["batch", write(tmp_path / "p.csv", "id,system,flow", "B,pipe,0.2"), *flags]) == 0


def test_mep_batch_empty_file_and_zero_limits(tmp_path: Path) -> None:
    assert mep.main(["batch", write(tmp_path / "e.csv", "id,system,flow")]) == 2
    assert mep.main(["batch", write(tmp_path / "z.csv", "id,system,flow,max_dp", "A,pipe,1,0")]) == 2
    assert mep.main(["batch", write(tmp_path / "n.csv", "id,system,flow", "A,pipe,nan")]) == 2


def test_swamee_jain_against_colebrook() -> None:
    worst = 0.0
    for re in (4e3, 1e4, 1e5, 1e6, 1e7):
        for rough in (1e-6, 1e-4, 1e-3, 1e-2, 2e-2):
            f = mep.friction_factor(re, rough)
            x = 1 / math.sqrt(f)
            for _ in range(60):
                x = -2 * math.log10(rough / 3.7 + 2.51 * x / re)
            worst = max(worst, abs(f * x * x - 1))
    assert 0.03 < worst < 0.035  # the figure SKILL.md states


# --- structural exchange ---------------------------------------------------------------


def beams(path: Path, *members: tuple[str | None, str | None, str | None], slabs: int = 0) -> str:
    """Curve members as (name, profile, GlobalId); None leaves the value out."""
    api = ifcopenshell.api
    m = ifcopenshell.file(schema="IFC4")
    api.root.create_entity(m, ifc_class="IfcProject", name="P")
    api.unit.assign_unit(m)
    for name, profile, guid in members:
        member = api.root.create_entity(m, ifc_class="IfcStructuralCurveMember", name=name)
        if guid:
            member.GlobalId = guid
        if profile:
            prof = m.createIfcIShapeProfileDef("AREA", profile, None, 0.2, 0.1, 0.006, 0.009)
            mset = m.createIfcMaterialProfileSet(profile, None, [m.createIfcMaterialProfile(Profile=prof)])
            m.createIfcRelAssociatesMaterial(ifcopenshell.guid.new(), None, None, None, [member], mset)
    for i in range(slabs):
        api.root.create_entity(m, ifc_class="IfcStructuralSurfaceMember", name=f"S{i}")
    m.write(str(path))
    return str(path)


@pytest.mark.parametrize("name", ["Beam", None])
def test_structural_deep_compares_duplicate_and_unnamed_members(
    name: str | None, tmp_path: Path, capsys: Capsys
) -> None:
    a = beams(tmp_path / "a.ifc", (name, "UC254", None), (name, "UB300", None))
    same = beams(tmp_path / "same.ifc", (name, "UB300", None), (name, "UC254", None))
    b = beams(tmp_path / "b.ifc", (name, "UB300", None), (name, "UB100", None))
    assert structural.main([a, same, "--deep"]) == 0
    capsys.readouterr()
    assert structural.main([a, b, "--deep", "--format", "json"]) == 1
    (diff,) = json.loads(capsys.readouterr().out)["deep"]
    assert [m["profile"] for m in diff["before"]] == [["UC254"]]
    assert [m["profile"] for m in diff["after"]] == [["UB100"]]
    assert structural.main([a, b, "--deep", "--format", "issues"]) == 1
    (issue,) = json.loads(capsys.readouterr().out)["issues"]
    assert "UC254" in issue["title"] and len(issue["elements"]) == 1


def test_structural_duplicate_names_with_stable_guids(tmp_path: Path, capsys: Capsys) -> None:
    g = [ifcopenshell.guid.new() for _ in range(2)]
    a = beams(tmp_path / "a.ifc", ("Beam", "UC254", g[0]), ("Beam", "UB300", g[1]))
    b = beams(tmp_path / "b.ifc", ("Beam", "UB300", g[0]), ("Beam", "UC254", g[1]))  # swapped
    assert structural.main([a, b, "--deep", "--format", "issues"]) == 1
    issues = json.loads(capsys.readouterr().out)["issues"]
    assert {i["elements"][0]["guid"] for i in issues} == set(g)
    assert len({i["data"]["key"] for i in issues}) == 2
    # unique name before, repeated after: still compared
    one = beams(tmp_path / "one.ifc", ("Beam", "UC254", None))
    assert structural.main([one, a, "--deep", "--format", "json"]) == 1
    assert json.loads(capsys.readouterr().out)["deep"]


def test_structural_deep_says_what_it_did_not_compare(tmp_path: Path, capsys: Capsys) -> None:
    bare = beams(tmp_path / "a.ifc", ("B1", None, None), ("B2", "UC254", None), slabs=2)
    assert structural.main([bare, bare, "--deep"]) == 1  # B1 has nothing to compare
    out = capsys.readouterr().out
    assert "not compared" in out and "1 curve member" in out and "2 surface member" in out
    full = beams(tmp_path / "f.ifc", ("B2", "UC254", None), slabs=2)
    assert structural.main([full, full, "--deep"]) == 0
    assert "2 surface member" in capsys.readouterr().out


# --- energy, certification, daylight ---------------------------------------------------


def test_calibration_warns_below_a_year(tmp_path: Path, capsys: Capsys) -> None:
    rows = [f"{i},100,{s}" for i, s in enumerate([99, 101] * 6, start=1)]
    short = write(tmp_path / "s.csv", "period,measured,simulated", *rows[:2])
    assert calib.main([short, "--interval", "monthly"]) == 0
    captured = capsys.readouterr()
    assert "12" in captured.err and "not evidence" in captured.out
    assert calib.main([short, "--interval", "hourly", "--format", "json"]) == 0
    assert json.loads(capsys.readouterr().out)["enough_periods"] is False
    assert (
        calib.main([write(tmp_path / "y.csv", "period,measured,simulated", *rows), "--interval", "monthly"])
        == 0
    )
    captured = capsys.readouterr()
    assert captured.err == "" and "not evidence" not in captured.out
    assert (
        calib.main([write(tmp_path / "n.csv", "measured,simulated", "nan,1", "2,2"), "--interval", "monthly"])
        == 2
    )


def test_gbxml_empty_model_is_a_finding(tmp_path: Path, capsys: Capsys) -> None:
    xml = '<gbXML xmlns="http://www.gbxml.org/schema" lengthUnit="Meters" areaUnit="SquareMeters">'
    path = write(tmp_path / "e.xml", xml, '<Campus id="c"/></gbXML>')
    assert gbxml.main([path, "--format", "json"]) == 1
    assert rules(json.loads(capsys.readouterr().out)) == {"empty-model": ["no Space", "no Surface"]}
    assert gbxml.main([path, "--format", "issues"]) == 1
    assert len(json.loads(capsys.readouterr().out)["issues"]) == 2


def test_credit_tracker_points_above_the_maximum(tmp_path: Path, capsys: Capsys) -> None:
    head = "system,version,credit_code,credit_name,points_available,points_targeted"
    head += ",status,owner,evidence,due,last_checked"
    tail = "Yes,Ann,LCA,2027-01-10,2026-12-01"
    table = write(
        tmp_path / "t.csv", head, f"LEED,v5,MRc2,EC,6,60,{tail}", f"LEED,v5,EQc2,Day,1-4 of 1-7,4,{tail}"
    )
    args = ["--today", "2026-12-19", "--format", "json"]
    assert tracker.main([table, "--target-level", "gold", *args]) == 1
    r = json.loads(capsys.readouterr().out)
    assert set(rules(r)) == {"points-over-available", "below-target"}
    assert r["totals"]["LEED v5"]["yes"] == 10  # 6 + 4, not 64
    for cells in ("six,3", "6,-3", "6,nan"):
        bad = write(tmp_path / "b.csv", head, f"LEED,v5,MRc2,EC,{cells},{tail}")
        assert tracker.main([bad, *args]) == 1
        assert set(rules(json.loads(capsys.readouterr().out))) == {"bad-points"}
    bad = write(tmp_path / "d.csv", head, "LEED,v5,MRc2,EC,6,3,Yes,Ann,LCA,2027-01-10,01/12/2026")
    assert tracker.main([bad, *args]) == 1
    assert set(rules(json.loads(capsys.readouterr().out))) == {"bad-date"}


def test_credit_tracker_level_without_leed_rows_warns(tmp_path: Path, capsys: Capsys) -> None:
    table = write(
        tmp_path / "t.csv", "system,version,credit_code,credit_name,status", "BREEAM,V7.1,Man 01,Brief,Maybe"
    )
    tracker.main([table, "--target-level", "gold"])
    assert "no LEED" in capsys.readouterr().err


def test_grid_scale_refuses_an_ase_run(tmp_path: Path, capsys: Capsys) -> None:
    ase = write(tmp_path / "g.csv", "x,y,value,space", "0,0,400,A", "1,0,300,A")
    for extra in (["--compare", "gt"], ["--max-percent", "20"]):
        assert grid.main([ase, "--threshold", "250", "--scale", "leed-v5", *extra]) == 2
        assert "--scale" in capsys.readouterr().err
    grid.main([ase, "--threshold", "250", "--scale", "leed-v5"])
    assert "--threshold 50" in capsys.readouterr().err
    assert grid.main([write(tmp_path / "n.csv", "x,y,value,space", "0,0,nan,A"), "--threshold", "50"]) == 2
