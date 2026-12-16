"""Tests for the modeling plugin scripts (DXF audit and LandXML summary)."""

from __future__ import annotations

import json
from pathlib import Path

import ezdxf
import pytest
from conftest import load_script

dxf = load_script("plugins/modeling/skills/autocad/scripts/dxf_audit.py")
landxml = load_script("plugins/modeling/skills/civil3d/scripts/landxml_summary.py")


def make_dxf(path: Path, *, clean: bool) -> Path:
    doc = ezdxf.new("R2018")
    doc.units = ezdxf.units.MM
    doc.layers.add("A-WALL")
    msp = doc.modelspace()
    msp.add_line((0, 0), (5000, 0), dxfattribs={"layer": "A-WALL"})
    door = doc.blocks.new("A-DOOR")
    door.add_line((0, 0), (900, 0), dxfattribs={"layer": "A-WALL"})
    msp.add_blockref("A-DOOR", (1000, 0), dxfattribs={"layer": "A-WALL"})
    if not clean:
        doc.header["$INSUNITS"] = 0
        doc.layers.add("walls new")  # unused and badly named
        doc.blocks.new("OLD-BLOCK").add_circle((0, 0), 10)
        msp.add_line((0, 0), (0, 1000))  # layer 0
        msp.add_line((0, 0), (2e7, 0), dxfattribs={"layer": "A-WALL"})
    doc.saveas(path)
    return path


def test_dxf_findings(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    path = make_dxf(tmp_path / "bad.dxf", clean=False)
    assert dxf.main([str(path), "--layer-pattern", r"^[A-Z]-[A-Z]{4}$", "--format", "json"]) == 1
    info = json.loads(capsys.readouterr().out)
    rules = {f["rule"] for f in info["findings"]}
    assert {"units-unset", "objects-on-layer-0", "layer-name", "unused-layers", "unused-blocks"} <= rules
    assert "far-from-origin" not in rules  # units unset, so distance cannot be judged


def test_dxf_far_from_origin_and_clean(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    path = make_dxf(tmp_path / "ok.dxf", clean=True)
    assert dxf.main([str(path), "--layer-pattern", r"^[A-Z]-[A-Z]{4}$"]) == 0
    doc = ezdxf.readfile(path)
    doc.modelspace().add_line((0, 0), (2e7, 0), dxfattribs={"layer": "A-WALL"})  # 20 km in mm
    doc.saveas(path)
    capsys.readouterr()
    assert dxf.main([str(path), "--format", "json"]) == 1
    assert {f["rule"] for f in json.loads(capsys.readouterr().out)["findings"]} == {"far-from-origin"}


def test_dxf_no_false_purge_candidates(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    doc = ezdxf.new("R2018")
    doc.units = ezdxf.units.MM
    msp = doc.modelspace()
    doc.layers.add("Walls")
    doc.layers.add("Doors")
    doc.layers.get("Defpoints").dxf.name = "DEFPOINTS"  # system layer, whatever its case
    msp.add_line((0, 0), (1, 0), dxfattribs={"layer": "DOORS"})  # layer names ignore case
    doc.blocks.new("INNER").add_circle((0, 0), 1)
    doc.blocks.new("OUTER").add_blockref("inner", (0, 0))  # block names ignore case too
    msp.add_blockref("OUTER", (0, 0), dxfattribs={"layer": "Walls"})
    nested = doc.blocks.new("NESTED")
    nested.add_circle((0, 0), 1)
    anonymous = doc.blocks.new_anonymous_block("U")  # used only through an anonymous block
    anonymous.add_blockref("NESTED", (0, 0))
    msp.add_blockref(anonymous.name, (5, 0), dxfattribs={"layer": "Walls"})
    for appid in ("AcDbDynamicBlockGUID", "AcDbBlockRepBTag"):
        doc.appids.new(appid)
    dynamic = doc.blocks.new("DYN-DOOR")  # dynamic block, referenced only via a *U copy
    dynamic.add_circle((0, 0), 1)
    dynamic.block_record.set_xdata("AcDbDynamicBlockGUID", [(1000, "{GUID}")])
    representation = doc.blocks.new_anonymous_block("U")
    representation.add_circle((0, 0), 1)
    representation.block_record.set_xdata(
        "AcDbBlockRepBTag", [(1070, 1), (1005, dynamic.block_record.dxf.handle)]
    )
    msp.add_blockref(representation.name, (10, 0), dxfattribs={"layer": "Walls"})
    path = tmp_path / "used.dxf"
    doc.saveas(path)
    assert dxf.main([str(path), "--format", "json"]) == 0, capsys.readouterr().out
    info = json.loads(capsys.readouterr().out)
    assert {la["name"]: la["objects"] for la in info["layers"]}["Doors"] == 1


def test_dxf_bad_input(tmp_path: Path) -> None:
    assert dxf.main([str(tmp_path / "missing.dxf")]) == 2
    bad = tmp_path / "bad.dxf"
    bad.write_text("not a dxf", encoding="utf-8")
    assert dxf.main([str(bad)]) == 2


LANDXML = """<?xml version="1.0"?>
<LandXML xmlns="http://www.landxml.org/schema/LandXML-1.2" version="1.2">
  <Units><Metric linearUnit="meter" areaUnit="squareMeter" volumeUnit="cubicMeter"/></Units>
  {crs}
  <Surfaces><Surface name="EG"><Definition surfType="TIN"><Pnts>
    <P id="1">0 0 10.5</P><P id="2">0 10 11.0</P><P id="3">10 0 12.25</P></Pnts>
    <Faces><F>1 2 3</F></Faces></Definition></Surface></Surfaces>
  <Alignments><Alignment name="ROAD-1" length="120.5" staStart="0">
    <CoordGeom><Line length="50"/><Curve length="40"/><Spiral length="30.5"/></CoordGeom>
    {profile}
  </Alignment></Alignments>
</LandXML>"""


def test_landxml_summary(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    good = tmp_path / "good.xml"
    good.write_text(
        LANDXML.format(
            crs='<CoordinateSystem epsgCode="3405"/>', profile='<Profile><ProfAlign name="FG"/></Profile>'
        ),
        encoding="utf-8",
    )
    assert landxml.main([str(good), "--format", "json"]) == 0
    info = json.loads(capsys.readouterr().out)
    assert info["surfaces"][0] == {"name": "EG", "points": 3, "faces": 1, "z_range": [10.5, 12.25]}
    assert info["alignments"][0]["elements"] == {"Curve": 1, "Line": 1, "Spiral": 1}
    assert info["coordinate_system"] == {"epsgCode": "3405"}

    bad = tmp_path / "bad.xml"
    bad.write_text(LANDXML.format(crs="", profile=""), encoding="utf-8")
    assert landxml.main([str(bad), "--format", "json"]) == 1
    rules = {f["rule"] for f in json.loads(capsys.readouterr().out)["findings"]}
    assert rules == {"no-coordinate-system", "alignment-no-profile"}


def test_landxml_bad_input(tmp_path: Path) -> None:
    assert landxml.main([str(tmp_path / "none.xml")]) == 2
    other = tmp_path / "other.xml"
    other.write_text("<Root/>", encoding="utf-8")
    assert landxml.main([str(other)]) == 2
