"""Tests for the analysis plugin scripts (embodied carbon and MEP sizing)."""

from __future__ import annotations

import json
import math
from pathlib import Path

import ifcopenshell
import ifcopenshell.api.aggregate
import ifcopenshell.api.material
import ifcopenshell.api.pset
import ifcopenshell.api.root
import ifcopenshell.api.unit
import pytest
from conftest import load_script

carbon = load_script("plugins/analysis/skills/embodied-carbon/scripts/carbon_from_ifc.py")
mep = load_script("plugins/analysis/skills/mep-calculations/scripts/mep_sizing.py")

FACTORS = """material,unit,factor,density,source
Concrete C30*,m3,300,,EPD-123
Mineral wool,kg,1.2,30,ICE v4.1
Steel S355,kg,1.5,7850,EPD-456
"""


def carbon_model(path: Path) -> Path:
    m = ifcopenshell.open(str(path))
    api = ifcopenshell.api.material
    concrete = api.add_material(m, name="Concrete C30/37")
    wool = api.add_material(m, name="Mineral wool")
    unknown = api.add_material(m, name="Timber")
    layers = api.add_material_set(m, name="Wall build-up", set_type="IfcMaterialLayerSet")
    for mat, t in ((concrete, 0.15), (wool, 0.05)):
        api.edit_layer(
            m, layer=api.add_layer(m, layer_set=layers, material=mat), attributes={"LayerThickness": t}
        )
    for wall in m.by_type("IfcWall"):
        api.assign_material(m, products=[wall], type="IfcMaterialLayerSet", material=layers)
        q = ifcopenshell.api.pset.add_qto(m, product=wall, name="Qto_WallBaseQuantities")
        ifcopenshell.api.pset.edit_qto(m, qto=q, properties={"NetVolume": 2.0})
    slab = m.by_type("IfcSlab")[0]
    api.assign_material(m, products=[slab], material=concrete)  # no quantities
    api.assign_material(m, products=m.by_type("IfcBeam"), material=unknown)
    m.write(str(path))
    return path


def test_carbon_layers_and_findings(
    sample_ifc_copy: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    path = carbon_model(sample_ifc_copy)
    factors = tmp_path / "f.csv"
    factors.write_text(FACTORS, encoding="utf-8")
    assert carbon.main([str(path), str(factors), "--floor-area", "100", "--format", "json"]) == 1
    r = json.loads(capsys.readouterr().out)
    # 4 walls x 2 m3: concrete 3/4 of the volume (6 m3 x 300), wool 1/4 (2 m3 x 30 kg/m3 x 1.2)
    by = {row["material"]: row["kgCO2e"] for row in r["by_material"]}
    assert by == {"Concrete C30/37": pytest.approx(1800.0), "Mineral wool": pytest.approx(72.0)}
    assert r["total_kgCO2e"] == pytest.approx(1872.0)
    assert r["per_m2_floor"] == pytest.approx(18.72)
    rules = {f["rule"]: f["detail"] for f in r["findings"]}
    assert rules["no-factor"] == ["Timber"]
    assert any("SLB-200-L2" in d for d in rules["no-quantity"])
    assert "no-material" in rules


def test_carbon_bad_input(sample_ifc: Path, tmp_path: Path) -> None:
    bad = tmp_path / "bad.csv"
    bad.write_text("material,unit,factor\nX,tonnes,1\n", encoding="utf-8")
    assert carbon.main([str(sample_ifc), str(bad)]) == 2
    assert carbon.main([str(sample_ifc), str(tmp_path / "none.csv")]) == 2


def test_friction_factor_matches_colebrook() -> None:
    re, rr = 1e5, 1e-4
    f = mep.friction_factor(re, rr)
    colebrook = -2 * math.log10(rr / 3.7 + 2.51 / (re * math.sqrt(f)))
    assert 1 / math.sqrt(f) == pytest.approx(colebrook, rel=0.02)
    assert mep.friction_factor(1000, 0.0) == pytest.approx(0.064)


def test_duct_picks_smallest_size_within_limits(capsys: pytest.CaptureFixture[str]) -> None:
    assert mep.main(["duct", "--flow", "1000", "--flow-unit", "l/s", "--format", "json"]) == 0
    r = json.loads(capsys.readouterr().out)[0]
    assert r["velocity_m_s"] <= 6 and r["dp_pa_m"] <= 1.0
    smaller = mep.DUCT_SIZES_MM[mep.DUCT_SIZES_MM.index(r["diameter_mm"]) - 1]
    prev = mep.evaluate(1.0, smaller / 1000, mep.FLUIDS["duct"])
    assert prev["velocity_m_s"] > 6 or prev["dp_pa_m"] > 1.0
    a, b = (int(x) for x in r["rectangular_mm"].split("x"))
    assert a == 2 * b or a > b


def test_pipe_and_batch(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    assert mep.main(["pipe", "--flow", "2.5", "--format", "json"]) == 0
    r = json.loads(capsys.readouterr().out)[0]
    assert r["size"] == "DN50" and r["velocity_m_s"] <= 2.0
    rows = tmp_path / "rows.csv"
    rows.write_text("id,system,flow,flow_unit\nA,pipe,1,l/s\nB,pipe,500,l/s\n", encoding="utf-8")
    assert mep.main(["batch", str(rows), "--format", "json"]) == 1
    out = json.loads(capsys.readouterr().out)
    assert out[0]["size"] and out[1]["size"] is None
    assert mep.main(["pipe", "--flow", "-1"]) == 2


@pytest.mark.parametrize("row", ["A,pipe,-2,l/s", "A,pipe,0,l/s", "A,pipe"])
def test_batch_rejects_bad_flow(row: str, tmp_path: Path) -> None:
    rows = tmp_path / "rows.csv"
    rows.write_text(f"id,system,flow,flow_unit\n{row}\n", encoding="utf-8")
    assert mep.main(["batch", str(rows)]) == 2


def test_grid_passing_empty_space_fails_and_withholds_leed_points(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    rooms = tmp_path / "rooms.csv"
    rooms.write_text(
        "space,x,y\nA,0,0\nA,2,0\nA,2,2\nA,0,2\nB,10,0\nB,12,0\nB,12,2\nB,10,2\n", encoding="utf-8"
    )
    sda = tmp_path / "sda.csv"
    sda.write_text("x,y,value\n0.5,0.5,80\n1.5,0.5,80\n", encoding="utf-8")
    assert (
        grid.main(
            [
                str(sda),
                "--spaces",
                str(rooms),
                "--threshold",
                "50",
                "--min-percent",
                "55",
                "--cell-area",
                "0.36",
                "--scale",
                "leed-v5",
                "--format",
                "json",
            ]
        )
        == 1
    )
    captured = capsys.readouterr()
    assert "1 space(s) have no grid points" in captured.err and "B" in captured.err
    out = json.loads(captured.out)
    assert out["incomplete"] is True and out["empty_spaces"] == ["B"]
    rows = {r["space"]: r for r in out["spaces"]}
    assert rows["B"] == {
        "space": "B",
        "points": 0,
        "meeting": 0,
        "percent": None,
        "pass": False,
        "area_m2": None,
        "area_meeting_m2": None,
    }
    assert "points_scored" not in out["total"] and out["total"]["incomplete"] is True
    # CSV output stays rectangular even when an empty space has no area values
    assert (
        grid.main(
            [
                str(sda),
                "--spaces",
                str(rooms),
                "--threshold",
                "50",
                "--cell-area",
                "0.36",
                "--format",
                "csv",
            ]
        )
        == 1
    )
    lines = capsys.readouterr().out.splitlines()
    assert lines[0].startswith("space,points,meeting,percent,pass,area_m2,area_meeting_m2")


def _tonne_model(path: Path) -> Path:
    """Model in tonnes and mm2/mm3 with a curtain wall made of two plates."""
    api = ifcopenshell.api
    m = ifcopenshell.file(schema="IFC4")
    api.root.create_entity(m, ifc_class="IfcProject", name="P")
    kg = m.createIfcSIUnit(None, "MASSUNIT", "KILO", "GRAM")
    tonne = m.createIfcConversionBasedUnit(
        m.createIfcDimensionalExponents(0, 1, 0, 0, 0, 0, 0),
        "MASSUNIT",
        "tonne",
        m.createIfcMeasureWithUnit(m.createIfcMassMeasure(1000.0), kg),
    )
    units = [
        m.createIfcSIUnit(None, "LENGTHUNIT", "MILLI", "METRE"),
        m.createIfcSIUnit(None, "AREAUNIT", "MILLI", "SQUARE_METRE"),
        m.createIfcSIUnit(None, "VOLUMEUNIT", "MILLI", "CUBIC_METRE"),
        tonne,
    ]
    api.unit.assign_unit(m, units=units)
    glass = api.material.add_material(m, name="Glass")
    steel = api.material.add_material(m, name="Steel S355")
    cw = api.root.create_entity(m, ifc_class="IfcCurtainWall", name="CW-1")
    api.material.assign_material(m, products=[cw], material=glass)
    q = api.pset.add_qto(m, product=cw, name="Qto_CurtainWallQuantities")
    api.pset.edit_qto(m, qto=q, properties={"GrossSideArea": 4.0e6})
    plates = []
    for i in range(2):
        plate = api.root.create_entity(m, ifc_class="IfcPlate", name=f"PL-{i}")
        api.material.assign_material(m, products=[plate], material=glass)
        q = api.pset.add_qto(m, product=plate, name="Qto_PlateBaseQuantities")
        api.pset.edit_qto(m, qto=q, properties={"GrossArea": 2.0e6})  # 2 m2 in mm2
        plates.append(plate)
    api.aggregate.assign_object(m, products=plates, relating_object=cw)
    beam = api.root.create_entity(m, ifc_class="IfcBeam", name="B-1")
    api.material.assign_material(m, products=[beam], material=steel)
    q = api.pset.add_qto(m, product=beam, name="Qto_BeamBaseQuantities")
    api.pset.edit_qto(m, qto=q, properties={"NetWeight": 2.0, "NetVolume": 1.0e9})  # 2 t, 1 m3
    unnamed = api.material.add_material(m, name="x")
    unnamed.Name = ""  # Name is mandatory but exporters write empty strings
    col = api.root.create_entity(m, ifc_class="IfcColumn", name="C-1")
    api.material.assign_material(m, products=[col], material=unnamed)
    m.write(str(path))
    return path


def test_carbon_units_and_aggregates(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    path = _tonne_model(tmp_path / "t.ifc")
    factors = tmp_path / "f.csv"
    factors.write_text("material,unit,factor,density\nGlass,m2,10,\nSteel*,kg,1.5,7850\n", encoding="utf-8")
    out = tmp_path / "el.csv"
    assert carbon.main([str(path), str(factors), "--format", "json", "--elements-csv", str(out)]) == 1
    r = json.loads(capsys.readouterr().out)
    by = {row["material"]: row["kgCO2e"] for row in r["by_material"]}
    # 2 plates x 2 m2 x 10 (the curtain wall itself is not counted again); 2 t = 2000 kg x 1.5
    assert by == {"Glass": pytest.approx(40.0), "Steel S355": pytest.approx(3000.0)}
    assert r["aggregates_skipped"] == ["IfcCurtainWall CW-1"]
    assert {f["rule"] for f in r["findings"]} == {"no-factor"}
    assert "(unnamed material)" in r["findings"][0]["detail"]
    lines = out.read_text(encoding="utf-8").splitlines()
    assert lines[0] == "GlobalId,class,name,material,quantity,unit,kgCO2e" and len(lines) == 4


def test_carbon_unit_scale_squares_prefix() -> None:
    m = ifcopenshell.file(schema="IFC4")
    assert carbon.unit_to_si(m.createIfcSIUnit(None, "AREAUNIT", "MILLI", "SQUARE_METRE")) == pytest.approx(
        1e-6
    )
    assert carbon.unit_to_si(m.createIfcSIUnit(None, "VOLUMEUNIT", "MILLI", "CUBIC_METRE")) == pytest.approx(
        1e-9
    )
    assert carbon.unit_to_si(m.createIfcSIUnit(None, "MASSUNIT", "KILO", "GRAM")) == pytest.approx(1.0)


def test_carbon_compute_volume_from_geometry(
    sample_ifc_copy: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    m = ifcopenshell.open(str(sample_ifc_copy))
    slab = m.by_type("IfcSlab")[0]
    ifcopenshell.api.material.assign_material(
        m, products=[slab], material=ifcopenshell.api.material.add_material(m, name="Concrete C30/37")
    )
    m.write(str(sample_ifc_copy))
    factors = tmp_path / "f.csv"
    factors.write_text(FACTORS, encoding="utf-8")
    carbon.main([str(sample_ifc_copy), str(factors), "--format", "json"])
    before = json.loads(capsys.readouterr().out)
    assert any("SLB-200-L2" in d for f in before["findings"] for d in f["detail"])
    carbon.main([str(sample_ifc_copy), str(factors), "--format", "json", "--compute-volume"])
    after = json.loads(capsys.readouterr().out)
    concrete = {row["material"]: row["kgCO2e"] for row in after["by_material"]}["Concrete C30/37"]
    assert concrete > 0


def test_batch_normalises_system_and_unit(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    rows = tmp_path / "rows.csv"
    rows.write_text("id,system,flow,flow_unit\nA,Duct,100,\nB,PIPE,1,L/S\n", encoding="utf-8")
    assert mep.main(["batch", str(rows), "--aspect", "3", "--format", "json"]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out[0]["system"] == "duct" and out[0]["flow_m3_s"] == pytest.approx(0.1)
    a, b = (int(x) for x in out[0]["rectangular_mm"].split("x"))
    assert a >= 3 * b - 50
    rows.write_text("id,system,flow,flow_unit\nA,water,1,l/s\n", encoding="utf-8")
    assert mep.main(["batch", str(rows)]) == 2
    assert "line 2: unknown system" in capsys.readouterr().err


def test_overrides_and_regime(capsys: pytest.CaptureFixture[str]) -> None:
    args = ["pipe", "--flow", "1", "--material", "ppr", "--sizes", "20.4,26,32.6,40.8", "--format", "json"]
    assert mep.main(args) == 0
    r = json.loads(capsys.readouterr().out)[0]
    assert r["size"].startswith("ID")
    smooth = mep.evaluate(1e-3, 0.0326, {**mep.FLUIDS["pipe"], "eps_mm": 0.007})
    rough = mep.evaluate(1e-3, 0.0326, mep.FLUIDS["pipe"])
    assert smooth["dp_pa_m"] < rough["dp_pa_m"]
    assert mep.evaluate(1e-5, 0.0042, mep.FLUIDS["pipe"])["regime"] == "transitional"
    assert mep.main(["pipe", "--flow", "1", "--density", "0"]) == 2
    assert mep.main(["pipe", "--flow", "1", "--sizes", "a,b"]) == 2


vdrop = load_script("plugins/analysis/skills/mep-calculations/scripts/voltage_drop.py")


def test_voltage_drop_three_phase(capsys: pytest.CaptureFixture[str]) -> None:
    assert vdrop.main(["--current", "63", "--length", "85", "--size", "16", "--format", "json"]) == 0
    r = json.loads(capsys.readouterr().out)[0]
    rho = 0.017241 * (1 + 0.00393 * 50)  # copper at 70 C
    expected = math.sqrt(3) * 63 * 85 * (rho / 16 * 0.85 + 0.08e-3 * math.sqrt(1 - 0.85**2))
    assert r["drop_v"] == pytest.approx(expected, abs=0.01)
    assert r["drop_pct"] == pytest.approx(100 * expected / 400, abs=0.01)
    assert vdrop.main(["--current", "63", "--length", "85", "--size", "16", "--limit", "2"]) == 1


def test_voltage_drop_picks_size_and_batch(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    assert vdrop.main(["--power", "30", "--length", "120", "--limit", "4", "--format", "json"]) == 0
    r = json.loads(capsys.readouterr().out)[0]
    assert r["drop_pct"] <= 4
    smaller = vdrop.SIZES_MM2[vdrop.SIZES_MM2.index(r["size_mm2"]) - 1]
    r_small = vdrop.resistance_ohm_m(smaller, "cu", "pvc")
    assert vdrop.drop(r["current_a"], 120, r_small, 0.08e-3, 0.85, 3, 400)[1] > 4
    rows = tmp_path / "c.csv"
    rows.write_text("id,current,length,phases\nL1,10,30,1\nL2,10,,1\n", encoding="utf-8")
    assert vdrop.main(["--batch", str(rows)]) == 2
    assert "line 3" in capsys.readouterr().err
    assert vdrop.main(["--current", "10"]) == 2


gbxml = load_script("plugins/analysis/skills/energy-modeling/scripts/gbxml_check.py")

GBXML = """<?xml version="1.0"?>
<gbXML xmlns="http://www.gbxml.org/schema" lengthUnit="Feet" areaUnit="SquareFeet" version="0.37">
 <Campus id="c"><Building id="b">
  <Space id="sp1"/><Space id="sp2"/><Space id="sp3"/>
 </Building>
 <Surface id="s1" surfaceType="ExteriorWall"><AdjacentSpaceId spaceIdRef="sp1"/>
  <RectangularGeometry><Azimuth>180</Azimuth><Width>10</Width><Height>10</Height></RectangularGeometry>
  <Opening id="o1"><RectangularGeometry><Width>5</Width><Height>4</Height></RectangularGeometry></Opening>
 </Surface>
 <Surface id="s2" surfaceType="ExteriorWall"><AdjacentSpaceId spaceIdRef="sp2"/>
  <RectangularGeometry><Azimuth>0</Azimuth><Width>10</Width><Height>10</Height></RectangularGeometry>
 </Surface>
 <Surface id="s3" surfaceType="InteriorWall"><AdjacentSpaceId spaceIdRef="sp1"/></Surface>
 </Campus>
</gbXML>
"""


def test_gbxml_check(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    path = tmp_path / "m.xml"
    path.write_text(GBXML, encoding="utf-8")
    assert gbxml.main([str(path), "--format", "json"]) == 1
    r = json.loads(capsys.readouterr().out)
    assert r["units"]["lengthUnit"] == "Feet"
    assert r["wwr"]["S"]["wwr"] == pytest.approx(0.2)
    assert r["wwr"]["S"]["wall_m2"] == pytest.approx(100 * 0.3048**2, abs=0.01)
    assert r["wwr_total"] == pytest.approx(0.1)
    rules = {f["rule"]: f["detail"] for f in r["findings"]}
    assert rules == {"missing-adjacency": ["s3 (InteriorWall, 1 space)"], "space-no-surface": ["sp3"]}
    bad = tmp_path / "bad.xml"
    bad.write_text("<gbXML", encoding="utf-8")
    assert gbxml.main([str(bad)]) == 2


# --- review 2 fixes -------------------------------------------------------------------

grid = load_script("plugins/analysis/skills/daylight-solar/scripts/grid_passing.py")
structural = load_script("plugins/analysis/skills/structural-analysis-exchange/scripts/structural_counts.py")


def test_grid_passing_polygons_and_targets(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    rooms = tmp_path / "rooms.csv"
    rooms.write_text("space,x,y\nA,0,0\nA,2,0\nA,2,2\nA,0,2\nB,2,0\nB,4,0\nB,4,2\nB,2,2\n", encoding="utf-8")
    pts = ["x,y,value"]
    # room A: 4 points, 3 at or above 50; room B: 4 points, 1 above 50
    for (x, y), v in zip([(0.5, 0.5), (1.5, 0.5), (0.5, 1.5), (1.5, 1.5)], [50, 80, 60, 10], strict=True):
        pts.append(f"{x},{y},{v}")
    for (x, y), v in zip([(2.5, 0.5), (3.5, 0.5), (2.5, 1.5), (3.5, 1.5)], [70, 0, 0, 0], strict=True):
        pts.append(f"{x},{y},{v}")
    sda = tmp_path / "sda.csv"
    sda.write_text("\n".join(pts) + "\n", encoding="utf-8")
    args = [str(sda), "--spaces", str(rooms), "--threshold", "50", "--min-percent", "55", "--cell-area", "1"]
    assert grid.main([*args, "--format", "json"]) == 1
    r = {s["space"]: s for s in json.loads(capsys.readouterr().out)["spaces"]}
    assert r["A"]["percent"] == 75.0 and r["A"]["pass"] is True and r["A"]["area_meeting_m2"] == 3
    assert r["B"]["percent"] == 25.0 and r["B"]["pass"] is False
    # ASE style: a point counts when above the threshold, pass when at most 30 %
    assert (
        grid.main(
            [str(sda), "--spaces", str(rooms), "--threshold", "60", "--compare", "gt", "--max-percent", "30"]
        )
        == 0
    )
    out = capsys.readouterr().out
    assert "A: 25.0 %" in out and "B: 25.0 %" in out


def test_grid_passing_space_column_outside_and_errors(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    g = tmp_path / "g.csv"
    g.write_text("x,y,value,space\n0,0,400,R1\n1,0,100,R1\n5,5,900,\n", encoding="utf-8")
    assert grid.main([str(g), "--threshold", "300"]) == 1  # one point in no space
    assert "1 grid point(s) fall in no space" in capsys.readouterr().err
    assert grid.main([str(g), "--threshold", "300", "--space", "room"]) == 2
    bad = tmp_path / "bad.csv"
    bad.write_text("x,y,value,space\n0,0,abc,R1\n", encoding="utf-8")
    assert grid.main([str(bad), "--threshold", "1"]) == 2
    assert "line 2" in capsys.readouterr().err


def _carbon_bq_model(path: Path) -> Path:
    """IFC2X3-style BaseQuantities with a quantity-level unit, a constituent set and a pump."""
    api = ifcopenshell.api
    m = ifcopenshell.file(schema="IFC4")
    api.root.create_entity(m, ifc_class="IfcProject", name="P")
    api.unit.assign_unit(m, length={"is_metric": True, "raw": "MILLIMETERS"})
    concrete = api.material.add_material(m, name="Concrete")
    paint = api.material.add_material(m, name="Paint")
    cset = api.material.add_material_set(m, name="Coated", set_type="IfcMaterialConstituentSet")
    for mat, frac in ((concrete, 0.9), (paint, 0.1)):
        c = api.material.add_constituent(m, constituent_set=cset, material=mat)
        c.Fraction = frac
    wall = api.root.create_entity(m, ifc_class="IfcWall", name="W-1")
    api.material.assign_material(m, products=[wall], type="IfcMaterialConstituentSet", material=cset)
    q = api.pset.add_qto(m, product=wall, name="BaseQuantities")
    m3 = m.createIfcSIUnit(None, "VOLUMEUNIT", None, "CUBIC_METRE")
    m2 = m.createIfcSIUnit(None, "AREAUNIT", None, "SQUARE_METRE")
    q.Quantities = [
        m.createIfcQuantityVolume("NetVolume", None, m3, 2.0),
        m.createIfcQuantityArea("NetSideArea", None, m2, 10.0),
    ]
    api.root.create_entity(m, ifc_class="IfcPump", name="P-1")  # no material
    m.write(str(path))
    return path


def test_carbon_base_quantities_units_modules_and_scope(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    path = _carbon_bq_model(tmp_path / "bq.ifc")
    factors = tmp_path / "f.csv"
    factors.write_text(
        "material,unit,factor,density,source,module,biogenic\n"
        "Concrete,m3,300,,EPD,A1-A3,\nConcrete,m3,10,,est,A4,\nPaint,m2,2,,EPD,A1-A3,-1\n",
        encoding="utf-8",
    )
    assert carbon.main([str(path), str(factors), "--format", "json"]) == 0
    r = json.loads(capsys.readouterr().out)
    # 2 m3 x 0.9 = 1.8 m3 concrete (quantity Unit m3 wins over the mm project);
    # paint m2 factor on 10 % of the 10 m2 area
    assert r["by_module"] == {"A1-A3": pytest.approx(540 + 2.0), "A4": pytest.approx(18.0)}
    assert r["biogenic_kgCO2e"] == pytest.approx(-1.0)
    assert r["total_kgCO2e"] == pytest.approx(560.0)
    assert r["findings"] == [] and r["not_assessed"][0]["detail"] == ["IfcPump P-1"]
    assert carbon.main([str(path), str(factors), "--strict"]) == 1
    capsys.readouterr()
    assert carbon.main([str(path), str(factors), "--class", "IfcBeam"]) == 1
    assert "no element matches" in capsys.readouterr().err
    assert carbon.main([str(path), str(factors), "--class", "IfcNothing"]) == 2
    factors.write_text("material,unit,factor,module\nConcrete,m3,1,A1\nConcrete,m3,2,A1\n", encoding="utf-8")
    assert carbon.main([str(path), str(factors)]) == 2


def test_gbxml_doors_dangling_zero_and_polygon(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    xml = """<?xml version="1.0"?>
<gbXML xmlns="http://www.gbxml.org/schema" lengthUnit="Meters" areaUnit="SquareMeters">
 <Campus id="c"><Building id="b"><Space id="sp1"/></Building>
 <Surface id="s1" surfaceType="ExteriorWall"><AdjacentSpaceId spaceIdRef="sp1"/>
  <RectangularGeometry><Azimuth>180</Azimuth><Width>10</Width><Height>3</Height></RectangularGeometry>
  <Opening id="w" openingType="FixedWindow">
   <RectangularGeometry><Width>3</Width><Height>2</Height></RectangularGeometry></Opening>
  <Opening id="d" openingType="NonSlidingDoor">
   <RectangularGeometry><Width>1</Width><Height>2.1</Height></RectangularGeometry></Opening>
 </Surface>
 <Surface id="s2" surfaceType="ExteriorWall"><AdjacentSpaceId spaceIdRef="spX"/>
  <PlanarGeometry><PolyLoop>
   <CartesianPoint><Coordinate>0</Coordinate><Coordinate>0</Coordinate><Coordinate>0</Coordinate></CartesianPoint>
   <CartesianPoint><Coordinate>4</Coordinate><Coordinate>0</Coordinate><Coordinate>0</Coordinate></CartesianPoint>
   <CartesianPoint><Coordinate>4</Coordinate><Coordinate>0</Coordinate><Coordinate>3</Coordinate></CartesianPoint>
   <CartesianPoint><Coordinate>0</Coordinate><Coordinate>0</Coordinate><Coordinate>3</Coordinate></CartesianPoint>
  </PolyLoop></PlanarGeometry>
 </Surface>
 <Surface id="s3" surfaceType="Shade"><AdjacentSpaceId spaceIdRef="sp1"/>
  <RectangularGeometry><Width>0</Width><Height>2</Height></RectangularGeometry></Surface>
 </Campus>
</gbXML>
"""
    path = tmp_path / "t.xml"
    path.write_text(xml, encoding="utf-8")
    assert gbxml.main([str(path), "--format", "json"]) == 1
    r = json.loads(capsys.readouterr().out)
    # s2 has only a polygon in the y=0 plane, outward normal -y: south, like s1
    assert r["wwr"]["S"]["wall_m2"] == pytest.approx(30.0 + 12.0)
    assert r["wwr"]["S"]["wwr"] == pytest.approx(6 / 42, abs=1e-3)  # the door is not glazing
    assert r["wwr"]["S"]["door_m2"] == pytest.approx(2.1)
    assert "?" not in r["wwr"]
    rules = {f["rule"]: f["detail"] for f in r["findings"]}
    assert rules == {"dangling-space-ref": ["s2 -> spX"], "shade-with-space": ["s3"], "zero-area": ["s3"]}


def test_voltage_drop_batch_resistance_per_row(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    rows = tmp_path / "c.csv"
    rows.write_text(
        "id,current,length,size,r_ohm_km\nA,32,50,6,3.08\nB,32,50,25,0.727\nC,32,50,25,\n", encoding="utf-8"
    )
    assert vdrop.main(["--batch", str(rows), "--format", "json"]) == 0
    a, b, c = json.loads(capsys.readouterr().out)
    expected_a = math.sqrt(3) * 32 * 50 * (3.08e-3 * 0.85 + 0.08e-3 * math.sqrt(1 - 0.85**2))
    assert a["drop_v"] == pytest.approx(expected_a, abs=0.01)
    assert b["drop_v"] < a["drop_v"] / 3
    assert c["drop_v"] == pytest.approx(
        vdrop.drop(32, 50, vdrop.resistance_ohm_m(25, "cu", "pvc"), 0.08e-3, 0.85, 3, 400)[0], abs=0.01
    )
    assert vdrop.main(["--batch", str(rows), "--r-ohm-km", "3.08"]) == 2
    assert "r_ohm_km column" in capsys.readouterr().err
    assert vdrop.main(["--current", "10", "--length", "10", "--r-ohm-km", "3"]) == 2


def test_voltage_drop_annex_g_resistivity(capsys: pytest.CaptureFixture[str]) -> None:
    base = [
        "--current",
        "63",
        "--length",
        "85",
        "--size",
        "16",
        "--x-mohm-m",
        "0",
        "--pf",
        "1",
        "--format",
        "json",
    ]
    vdrop.main(base)
    temp = json.loads(capsys.readouterr().out)[0]["drop_v"]
    vdrop.main([*base, "--rho", "iec-annex-g"])
    annex = json.loads(capsys.readouterr().out)[0]["drop_v"]
    assert annex == pytest.approx(math.sqrt(3) * 63 * 85 * 0.0225 / 16, abs=0.01)
    assert annex / temp == pytest.approx(0.0225 / (0.017241 * (1 + 0.00393 * 50)), rel=1e-3)


def _structural_model(path: Path, members: int) -> Path:
    api = ifcopenshell.api
    m = ifcopenshell.file(schema="IFC4")
    api.root.create_entity(m, ifc_class="IfcProject", name="P")
    api.root.create_entity(m, ifc_class="IfcStructuralAnalysisModel", name="AM")
    for i in range(members):
        api.root.create_entity(m, ifc_class="IfcStructuralCurveMember", name=f"B{i}")
    api.root.create_entity(m, ifc_class="IfcStructuralPointConnection", name="S1")
    lc = api.root.create_entity(m, ifc_class="IfcStructuralLoadCase", name="Dead")
    lc.PredefinedType = "LOAD_CASE"
    m.write(str(path))
    return path


def test_structural_counts_and_compare(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], sample_ifc: Path
) -> None:
    a = _structural_model(tmp_path / "a.ifc", 3)
    b = _structural_model(tmp_path / "b.ifc", 2)
    assert structural.main([str(a), "--format", "json"]) == 0
    r = json.loads(capsys.readouterr().out)
    assert r["counts"]["IfcStructuralCurveMember"] == 3
    assert r["counts"]["IfcStructuralLoadGroup.LOAD_CASE"] == 1
    assert structural.main([str(a), str(a)]) == 0
    capsys.readouterr()
    assert structural.main([str(a), str(b), "--format", "json"]) == 1
    d = json.loads(capsys.readouterr().out)
    assert d["changed"] == {"IfcStructuralCurveMember": {"before": 3, "after": 2}}
    assert d["members_only_before"] == ["B2"]
    assert structural.main([str(sample_ifc)]) == 1
    assert "no structural analysis entities" in capsys.readouterr().err
    assert structural.main([str(tmp_path / "none.ifc")]) == 2


# --- review v0.9.1: severe fixes -------------------------------------------------------


def test_carbon_source_per_module_and_module_gap(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    path = _carbon_bq_model(tmp_path / "bq.ifc")
    factors = tmp_path / "f.csv"
    factors.write_text(
        "material,unit,factor,density,source,module,biogenic\n"
        "Concrete,m3,300,,EPD-A,A1-A3,\nConcrete,m3,10,,transport est,A4,\nPaint,m2,2,,EPD-P,A1-A3,\n",
        encoding="utf-8",
    )
    assert carbon.main([str(path), str(factors), "--format", "json"]) == 0
    r = json.loads(capsys.readouterr().out)
    src = {row["material"]: row["source"] for row in r["by_material"]}
    # the source of every module is kept, not the last one read
    assert src["Concrete"] == {"A1-A3": "EPD-A", "A4": "transport est"}
    assert src["Paint"] == {"A1-A3": "EPD-P"}
    # Paint has no A4 while Concrete has: the A4 total is incomplete, say so
    gaps = {w["rule"]: w["detail"] for w in r["warnings"]}
    assert gaps["module-gap"] == ["Paint: no A4"]
    carbon.main([str(path), str(factors)])
    out = capsys.readouterr().out
    assert "A1-A3: EPD-A; A4: transport est" in out and "module-gap" in out


GBXML_BIG_WINDOW = """<?xml version="1.0"?>
<gbXML xmlns="http://www.gbxml.org/schema" lengthUnit="Meters" areaUnit="SquareMeters">
 <Campus id="c"><Building id="b"><Space id="sp1"/></Building>
 <Surface id="w1" surfaceType="ExteriorWall"><AdjacentSpaceId spaceIdRef="sp1"/>
  <PlanarGeometry><PolyLoop>
   <CartesianPoint><Coordinate>0</Coordinate><Coordinate>0</Coordinate><Coordinate>0</Coordinate></CartesianPoint>
   <CartesianPoint><Coordinate>0</Coordinate><Coordinate>10</Coordinate><Coordinate>0</Coordinate></CartesianPoint>
   <CartesianPoint><Coordinate>0</Coordinate><Coordinate>10</Coordinate><Coordinate>3</Coordinate></CartesianPoint>
   <CartesianPoint><Coordinate>0</Coordinate><Coordinate>0</Coordinate><Coordinate>3</Coordinate></CartesianPoint>
  </PolyLoop></PlanarGeometry>
  <Opening id="o1" openingType="FixedWindow">
   <RectangularGeometry><Width>20</Width><Height>2</Height></RectangularGeometry></Opening>
 </Surface>
 </Campus>
</gbXML>
"""


def test_gbxml_opening_exceeds_host_and_polygon_azimuth(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    path = tmp_path / "big.xml"
    path.write_text(GBXML_BIG_WINDOW, encoding="utf-8")
    assert gbxml.main([str(path), "--format", "json"]) == 1
    r = json.loads(capsys.readouterr().out)
    # wall in the x=0 plane, points counter-clockwise seen from +x: outward normal +x, east
    assert set(r["wwr"]) == {"E"} and r["wwr"]["E"]["wall_m2"] == pytest.approx(30.0)
    rules = {f["rule"]: f["detail"] for f in r["findings"]}
    assert rules["opening-exceeds-host"] == ["w1 (openings 40.0 > surface 30.0)"]


def test_grid_passing_multipart_space_and_area_weighted_total(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    rooms = tmp_path / "rooms.csv"
    # space A in two separate parts; space B is a square with a hole (a core)
    rows = ["space,part,x,y"]
    rows += [f"A,1,{x},{y}" for x, y in ((0, 0), (1, 0), (1, 1), (0, 1))]
    rows += [f"A,2,{x},{y}" for x, y in ((5, 0), (6, 0), (6, 1), (5, 1))]
    rows += [f"B,outer,{x},{y}" for x, y in ((10, 0), (13, 0), (13, 3), (10, 3))]
    rows += [f"B,core,{x},{y}" for x, y in ((11, 1), (12, 1), (12, 2), (11, 2))]
    rooms.write_text("\n".join(rows) + "\n", encoding="utf-8")
    pts = ["x,y,value", "0.5,0.5,80", "5.5,0.5,80"]  # both in A
    pts += ["10.5,0.5,80", "12.5,0.5,0", "10.5,2.5,0", "12.5,2.5,0"]  # B outer ring
    pts += ["11.5,1.5,99"]  # in the core: no space
    grid_csv = tmp_path / "g.csv"
    grid_csv.write_text("\n".join(pts) + "\n", encoding="utf-8")
    args = [str(grid_csv), "--spaces", str(rooms), "--threshold", "50", "--cell-area", "1"]
    assert grid.main([*args, "--format", "json", "--allow-outside", "--scale", "leed-v5"]) == 0
    r = json.loads(capsys.readouterr().out)
    spaces = {s["space"]: s for s in r["spaces"]}
    assert spaces["A"]["points"] == 2 and spaces["A"]["percent"] == 100.0
    assert spaces["B"]["points"] == 4 and spaces["B"]["percent"] == 25.0
    # area-weighted over all spaces: 3 of 6 points, not the mean of 100 % and 25 %
    assert r["total"]["percent"] == 50.0 and r["total"]["mean_of_spaces"] == 62.5
    assert r["total"]["area_m2"] == 6 and r["total"]["points_scored"] == 1  # LEED v5: 40 % -> 1
    assert r["outside"] == 1
    assert grid.main(args) == 1  # a point in no space still fails without --allow-outside


# --- review v0.9.1: moderate fixes -----------------------------------------------------


def test_gbxml_refs_ids_location_and_issues(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    xml = """<?xml version="1.0"?>
<gbXML xmlns="http://www.gbxml.org/schema" lengthUnit="Meters" areaUnit="SquareMeters">
 <Campus id="c"><Building id="b"><Space id="sp1"/></Building>
 <Surface id="s1" surfaceType="ExteriorWall" constructionIdRef="NOPE"><AdjacentSpaceId spaceIdRef="sp1"/>
  <RectangularGeometry><Azimuth>90</Azimuth><Width>10</Width><Height>3</Height></RectangularGeometry>
  <Opening id="s1" windowTypeIdRef="WT1">
   <RectangularGeometry><Width>2</Width><Height>1</Height></RectangularGeometry></Opening>
 </Surface>
 </Campus>
 <Construction id="C1"/><WindowType id="WT1"/>
</gbXML>
"""
    path = tmp_path / "r.xml"
    path.write_text(xml, encoding="utf-8")
    assert gbxml.main([str(path), "--format", "json"]) == 1
    captured = capsys.readouterr()
    r = json.loads(captured.out)
    rules = {f["rule"]: f["detail"] for f in r["findings"]}
    assert rules == {"dangling-construction-ref": ["s1 constructionIdRef=NOPE"], "duplicate-id": ["s1"]}
    assert "no-location" in captured.err
    assert gbxml.main([str(path), "--format", "issues"]) == 1
    issues = json.loads(capsys.readouterr().out)
    assert issues["schema"] == "bim-skills/issues@1" and len(issues["issues"]) == 2
    keys = {i["data"]["key"] for i in issues["issues"]}
    gbxml.main([str(path), "--format", "issues"])
    assert {i["data"]["key"] for i in json.loads(capsys.readouterr().out)["issues"]} == keys


def _deep_structural_model(path: Path, profile: str, end_x: float, load_kn: float) -> Path:
    """One beam B1 between two point connections, an IPE profile set and one point load (mm, N)."""
    api = ifcopenshell.api
    m = ifcopenshell.file(schema="IFC4")
    api.root.create_entity(m, ifc_class="IfcProject", name="P")
    api.unit.assign_unit(m, length={"is_metric": True, "raw": "MILLIMETERS"})
    origin = m.createIfcLocalPlacement(
        None, m.createIfcAxis2Placement3D(m.createIfcCartesianPoint((0.0, 0.0, 0.0)))
    )
    ctx = m.createIfcGeometricRepresentationContext(
        None, "Model", 3, 1e-5, m.createIfcAxis2Placement3D(m.createIfcCartesianPoint((0.0, 0.0, 0.0)))
    )

    def node(name: str, x: float):
        n = api.root.create_entity(m, ifc_class="IfcStructuralPointConnection", name=name)
        n.ObjectPlacement = origin
        vertex = m.createIfcVertexPoint(m.createIfcCartesianPoint((x, 0.0, 0.0)))
        n.Representation = m.createIfcProductDefinitionShape(
            None, None, [m.createIfcTopologyRepresentation(ctx, "Reference", "Vertex", [vertex])]
        )
        return n

    beam = api.root.create_entity(m, ifc_class="IfcStructuralCurveMember", name="B1")
    steel = api.material.add_material(m, name="S355")
    pset = api.material.add_material_set(m, name="B1", set_type="IfcMaterialProfileSet")
    prof = m.createIfcIShapeProfileDef("AREA", profile, None, 200.0, 100.0, 5.6, 8.5)
    api.material.add_profile(m, profile_set=pset, material=steel, profile=prof)
    api.material.assign_material(m, products=[beam], type="IfcMaterialProfileSet", material=pset)
    pinned = m.createIfcBoundaryNodeCondition("Pinned")
    for name, x in (("N1", 0.0), ("N2", end_x)):
        m.createIfcRelConnectsStructuralMember(
            ifcopenshell.guid.new(), None, None, None, beam, node(name, x), pinned, None, None, None
        )
    case = api.root.create_entity(m, ifc_class="IfcStructuralLoadCase", name="Live")
    case.PredefinedType = "LOAD_CASE"
    action = api.root.create_entity(m, ifc_class="IfcStructuralPointAction", name="F1")
    action.AppliedLoad = m.createIfcStructuralLoadSingleForce("F", 0.0, 0.0, -load_kn * 1000.0)
    m.createIfcRelAssignsToGroup(ifcopenshell.guid.new(), None, None, None, [action], None, case)
    m.write(str(path))
    return path


def test_structural_deep_compare_and_issues(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    a = _deep_structural_model(tmp_path / "a.ifc", "IPE200", 6000.0, 10.0)
    same = _deep_structural_model(tmp_path / "same.ifc", "IPE200", 6005.0, 10.0)  # 5 mm: within tol
    b = _deep_structural_model(tmp_path / "b.ifc", "IPE220", 6500.0, 12.0)
    assert structural.main([str(a), str(same), "--deep"]) == 0
    capsys.readouterr()
    assert structural.main([str(a), str(b), "--deep", "--format", "json"]) == 1
    deep = {d["field"]: d for d in json.loads(capsys.readouterr().out)["deep"]}
    assert deep["profile"]["before"] == ["IPE200"] and deep["profile"]["after"] == ["IPE220"]
    assert deep["length_m"]["before"] == pytest.approx(6.0) and deep["length_m"]["after"] == pytest.approx(
        6.5
    )
    assert deep["point loads Live (kN)"]["after"][2] == pytest.approx(-12.0)
    assert structural.main([str(a), str(b), "--deep", "--format", "issues"]) == 1
    issues = json.loads(capsys.readouterr().out)["issues"]
    assert len(issues) == 3 and all(len(i["data"]["key"]) == 12 for i in issues)
    assert structural.main([str(a), "--deep"]) == 2


def test_structural_duplicate_names_are_kept(tmp_path: Path, capsys: pytest.CaptureFixture[str]):
    api = ifcopenshell.api
    m = ifcopenshell.file(schema="IFC4")
    api.root.create_entity(m, ifc_class="IfcProject", name="P")
    for name in ("B1", "B1"):
        api.root.create_entity(m, ifc_class="IfcStructuralCurveMember", name=name)
    for load in (10.0, 12.0):
        case = api.root.create_entity(m, ifc_class="IfcStructuralLoadCase", name="Live")
        case.PredefinedType = "LOAD_CASE"
        action = api.root.create_entity(m, ifc_class="IfcStructuralPointAction", name="F")
        action.AppliedLoad = m.createIfcStructuralLoadSingleForce("F", 0.0, 0.0, -load * 1000.0)
        m.createIfcRelAssignsToGroup(ifcopenshell.guid.new(), None, None, None, [action], None, case)
    path = tmp_path / "dup.ifc"
    m.write(str(path))
    model = ifcopenshell.open(str(path))
    members = structural.member_details(model)
    assert len(members) == 2 and len({v["guid"] for v in members.values()}) == 2
    assert sorted(members) == sorted(
        f"B1 [{entry.GlobalId}]" for entry in model.by_type("IfcStructuralCurveMember")
    )
    totals = structural.load_totals(model)
    assert len(totals) == 2 and sorted(v[2] for v in totals.values()) == [-12.0, -10.0]


def test_carbon_url_floor_area_and_output_path_validation(
    sample_ifc: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    factors = tmp_path / "f.csv"
    factors.write_text("material,unit,factor,density\nConcrete*,m3,300,\n", encoding="utf-8")
    assert carbon.main([str(sample_ifc), str(factors), "--floor-area", "-5"]) == 2
    assert "floor-area" in capsys.readouterr().err
    blocker = tmp_path / "file"
    blocker.write_text("x", encoding="utf-8")
    assert carbon.main([str(sample_ifc), str(factors), "--elements-csv", str(blocker / "el.csv")]) == 2
    assert "cannot write" in capsys.readouterr().err


def test_pipe_water_temperature_preset(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    mep.main(["pipe", "--flow", "2.5", "--format", "json"])
    cold = json.loads(capsys.readouterr().out)[0]
    mep.main(["pipe", "--flow", "2.5", "--fluid", "water-80c", "--format", "json"])
    hot = json.loads(capsys.readouterr().out)[0]
    assert hot["size"] == cold["size"] and hot["dp_pa_m"] < cold["dp_pa_m"]
    assert hot["reynolds"] == pytest.approx(cold["reynolds"] * 1.0e-6 / 0.365e-6, rel=0.01)
    assert mep.main(["duct", "--flow", "100", "--fluid", "water-80c"]) == 2
    rows = tmp_path / "r.csv"
    rows.write_text("id,system,flow\nA,duct,100\n", encoding="utf-8")
    assert mep.main(["batch", str(rows), "--fluid", "water-50c"]) == 2
    assert mep.rect_for(150, 2) == (200, 100)  # 25 mm steps for small ducts, not 400x100


flow = load_script("plugins/analysis/skills/mep-calculations/scripts/fixture_flow.py")
critical = load_script("plugins/analysis/skills/mep-calculations/scripts/critical_path.py")
tracker = load_script("plugins/analysis/skills/green-certification/scripts/credit_tracker_check.py")


def test_fixture_flow_tree_and_largest_du(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    csv_path = tmp_path / "f.csv"
    csv_path.write_text(
        "section,parent,fixture,count,du,continuous_l_s\n"
        "B1,S1,WC,1,2.0,\n"  # one WC: 0.5*sqrt(2) = 0.71 < 2.0, the WC governs
        "B2,S1,Washbasin,16,0.5,\n"  # 0.5*sqrt(8) = 1.41
        "S1,,,,,0.3\n",
        encoding="utf-8",
    )
    assert flow.main([str(csv_path), "--k", "0.5", "--format", "json"]) == 0
    r = {s["section"]: s for s in json.loads(capsys.readouterr().out)["sections"]}
    assert r["B1"]["design_flow_l_s"] == pytest.approx(2.0) and r["B1"]["governs"] == "largest DU"
    assert r["B2"]["design_flow_l_s"] == pytest.approx(0.5 * math.sqrt(8), abs=1e-3)
    # S1: sum DU 10 -> 0.5*sqrt(10) = 1.58 < 2.0 (largest DU), plus 0.3 continuous
    assert r["S1"]["sum_du"] == 10 and r["S1"]["design_flow_l_s"] == pytest.approx(2.3)
    csv_path.write_text("section,parent,fixture,count,du\nB1,X,WC,1,2\n", encoding="utf-8")
    assert flow.main([str(csv_path), "--k", "0.5"]) == 2
    csv_path.write_text("section,parent,fixture,count,du\nA,B,WC,1,2\nB,A,WC,1,2\n", encoding="utf-8")
    assert flow.main([str(csv_path), "--k", "0.5"]) == 2
    assert "loop" in capsys.readouterr().err


def test_critical_path_and_surplus(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    csv_path = tmp_path / "s.csv"
    csv_path.write_text(
        "id,parent,flow,length,diameter_mm,sum_zeta,equip_pa,dp_pa_m\n"
        "S1,,1.0,10,500,0,200,1.0\n"
        "A,S1,0.5,20,400,0,50,1.0\n"
        "B,S1,0.5,5,400,0,30,1.0\n",
        encoding="utf-8",
    )
    assert critical.main([str(csv_path), "--margin", "10", "--format", "json"]) == 0
    r = json.loads(capsys.readouterr().out)
    # S1 210 Pa; A 70 Pa; B 35 Pa -> critical S1>A = 280, B path 245, surplus 35
    assert r["critical_terminal"] == "A" and r["critical_pa"] == pytest.approx(280.0)
    assert r["duty_pa"] == pytest.approx(308.0)
    assert {p["terminal"]: p["surplus_pa"] for p in r["paths"]} == {"A": 0.0, "B": 35.0}
    # fittings: zeta 1 at the section velocity, computed friction when dp_pa_m is empty
    csv_path.write_text("id,parent,flow,length,diameter_mm,sum_zeta\nS1,,1,10,500,1\n", encoding="utf-8")
    critical.main([str(csv_path), "--flow-unit", "m3/s", "--format", "json"])
    sec = json.loads(capsys.readouterr().out)["sections"]["S1"]
    v = 1.0 / (math.pi * 0.25**2)
    assert sec["fittings_pa"] == pytest.approx(1.2 * v**2 / 2, abs=0.01)
    assert sec["friction_pa"] / 10 == pytest.approx(
        mep.evaluate(1.0, 0.5, mep.FLUIDS["duct"])["dp_pa_m"], rel=1e-3
    )
    csv_path.write_text("id,parent,flow,length,diameter_mm\nS1,,1,10,500\nS2,,1,10,500\n", encoding="utf-8")
    assert critical.main([str(csv_path)]) == 2


def test_credit_tracker_check(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    template = Path("plugins/analysis/skills/green-certification/assets/credit-tracker.csv")
    assert tracker.main([str(template), "--today", "2026-12-17", "--format", "json"]) == 1
    r = json.loads(capsys.readouterr().out)
    rules = {f["rule"] for f in r["findings"]}
    assert rules == {"yes-incomplete"}  # the template has no owners or due dates
    ev = tmp_path / "evidence"
    ev.mkdir()
    (ev / "MRp2").mkdir()
    t = tmp_path / "t.csv"
    t.write_text(
        "system,version,credit_code,credit_name,points_available,points_targeted,status,owner,evidence,"
        "evidence_path,due,last_checked\n"
        "LEED,v5 BD+C,MRp2,Embodied carbon,required,,Yes,Ann,LCA,MRp2,2027-01-10,2026-11-01\n"
        "LEED,v5 BD+C,EAp2,Energy,required,,Maybe,,,EAp2,,\n"
        "LEED,v5 BD+C,MRc2,Reduce EC,6,6,Yes,Ann,LCA,MRc2,2026-12-01,2025-01-01\n"
        "LEED,v5 BD+C,EQc2,Daylight,1-4,3,Perhaps,,,,,\n",
        encoding="utf-16",
    )
    assert (
        tracker.main(
            [
                str(t),
                "--today",
                "2026-12-17",
                "--target-level",
                "certified",
                "--evidence-dir",
                str(ev),
                "--format",
                "json",
            ]
        )
        == 1
    )
    r = json.loads(capsys.readouterr().out)
    rules = {f["rule"]: f["detail"] for f in r["findings"]}
    assert set(rules) == {
        "prerequisite-not-yes",
        "overdue",
        "stale-check",
        "evidence-missing",
        "bad-status",
        "below-target",
    }
    assert r["totals"]["LEED v5 BD+C"]["yes"] == 6
    assert tracker.main([str(tmp_path / "none.csv")]) == 2


factors_check = load_script("plugins/analysis/skills/embodied-carbon/scripts/factors_check.py")


def test_carbon_module_d_apart_and_metadata(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    path = _carbon_bq_model(tmp_path / "bq.ifc")
    factors = tmp_path / "f.csv"
    factors.write_text(
        "material,unit,factor,source,module\nConcrete,m3,300,EPD,A1-A3\nConcrete,m3,-20,EPD,D\nPaint,m2,2,EPD,A1-A3\n",
        encoding="utf-8",
    )
    carbon.main([str(path), str(factors), "--format", "json"])
    r = json.loads(capsys.readouterr().out)
    assert r["total_kgCO2e"] == pytest.approx(540 + 2.0)  # D is not subtracted
    assert r["module_d_kgCO2e"] == pytest.approx(-36.0) and "D" not in r["by_module"]
    assert r["elements_in_scope"] == 2 and r["schema"] == "IFC4" and r["generated"].endswith("Z")


def test_factors_check(tmp_path: Path, capsys: pytest.CaptureFixture[str], sample_ifc_copy: Path) -> None:
    path = carbon_model(sample_ifc_copy)
    factors = tmp_path / "f.csv"
    factors.write_text(
        "material,unit,factor,density,source,module,biogenic\n"
        "Concrete*,m3,300,,EPD,A1-A3,\n"
        "Concrete C30*,m3,250,,EPD,A1-A3,\n"  # never used: shadowed
        "Concrete*,m3,10,,,A4,\n"  # no source
        "Mineral wool,kg,1.2,,ICE v4.1,A1-A3,\n"  # kg without density; no A4 (warning)
        "Glulam,m3,150,470,EPD,A1-A3,700\n"  # wrong biogenic sign
        "Steel*,kg,1.5,7850,EPD,D,\n"  # module D is allowed
        "Rebar*,kg,-1.5,7850,EPD,D,\n"  # negative D credit is allowed too
        "Steel*,kg,-2,7850,EPD,A1-A3,\n",  # negative outside D is still bad
        encoding="cp1252",
    )
    assert factors_check.main([str(factors), "--model", str(path), "--format", "json"]) == 1
    r = json.loads(capsys.readouterr().out)
    rules = {f["rule"]: f["detail"] for f in r["findings"]}
    assert set(rules) == {
        "shadowed-pattern",
        "no-source",
        "kg-no-density",
        "biogenic-sign",
        "bad-number",
        "unmatched-material",
    }
    assert "module-d-in-table" not in rules
    assert rules["unmatched-material"] == ["Timber"]
    warnings = {w["rule"]: w["detail"] for w in r["warnings"]}
    assert "'mineral wool': no A4" in warnings["module-gap"]
    good = tmp_path / "ok.csv"
    good.write_text("material,unit,factor,density,source\nConcrete*,m3,300,,EPD\n", encoding="utf-8")
    assert factors_check.main([str(good)]) == 0
    capsys.readouterr()
    bad = tmp_path / "bad.csv"
    bad.write_text("name,factor\nx,1\n", encoding="utf-8")
    assert factors_check.main([str(bad)]) == 2


adiabatic = load_script("plugins/analysis/skills/mep-calculations/scripts/adiabatic_check.py")
calib = load_script("plugins/analysis/skills/energy-modeling/scripts/calibration_stats.py")


def test_adiabatic_check(capsys: pytest.CaptureFixture[str]) -> None:
    # 6 kA for 0.4 s: I2t = 1.44e7; k 115 -> S_min = sqrt(1.44e7) / 115 = 33.0 mm2
    assert (
        adiabatic.main(["--fault-ka", "6", "--time", "0.4", "--size", "16", "--k", "115", "--format", "json"])
        == 1
    )
    r = json.loads(capsys.readouterr().out)
    assert r["s_min_mm2"] == pytest.approx(math.sqrt(36e6 * 0.4) / 115, abs=0.01)
    assert adiabatic.main(["--fault-ka", "6", "--time", "0.4", "--k", "115", "--format", "json"]) == 0
    assert json.loads(capsys.readouterr().out)["size_mm2"] == 35
    assert adiabatic.main(["--let-through", "45000", "--size", "2.5", "--k", "115"]) == 0
    capsys.readouterr()
    adiabatic.main(["--fault-ka", "1", "--time", "0.05", "--size", "2.5", "--k", "115"])
    assert "let-through" in capsys.readouterr().err
    assert adiabatic.main(["--size", "2.5", "--k", "115"]) == 2


def test_calibration_stats(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    rows = ["period,measured,simulated"] + [
        f"{m},100,{s}" for m, s in zip(range(1, 13), [95, 105] * 6, strict=True)
    ]
    path = tmp_path / "c.csv"
    path.write_text("\n".join(rows) + "\n", encoding="utf-8")
    assert calib.main([str(path), "--interval", "monthly", "--format", "json"]) == 0
    r = json.loads(capsys.readouterr().out)
    assert r["nmbe_percent"] == 0.0
    assert r["cvrmse_percent"] == pytest.approx(math.sqrt(12 * 25 / 11) / 100 * 100, abs=0.01)
    path.write_text("period,measured,simulated\n1,100,80\n2,100,80\n3,100,\n", encoding="utf-8")
    assert calib.main([str(path), "--interval", "monthly", "--format", "json"]) == 1
    captured = capsys.readouterr()
    assert json.loads(captured.out)["nmbe_percent"] == pytest.approx(40.0)  # 40 / (1 * 100)
    assert "1 row(s)" in captured.err
    assert calib.main([str(path), "--interval", "hourly", "--measured", "nope"]) == 2
