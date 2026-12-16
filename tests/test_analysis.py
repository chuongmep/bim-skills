"""Tests for the analysis plugin scripts (embodied carbon and MEP sizing)."""

from __future__ import annotations

import json
import math
from pathlib import Path

import ifcopenshell
import ifcopenshell.api.material
import ifcopenshell.api.pset
import pytest
from conftest import load_script

carbon = load_script("plugins/analysis/skills/embodied-carbon/scripts/carbon_from_ifc.py")
mep = load_script("plugins/analysis/skills/mep-calculations/scripts/mep_sizing.py")

FACTORS = """material,unit,factor,density,source
Concrete C30*,m3,300,,EPD-123
Mineral wool,kg,1.2,30,ICE v3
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
