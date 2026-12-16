"""Tests for the civil plugin scripts (IFC 4.3 alignments, georeferencing, LandXML, earthworks)."""

from __future__ import annotations

import json
import math
from pathlib import Path

import ifcopenshell
import ifcopenshell.guid
import pytest
from conftest import load_script

align = load_script("plugins/civil/skills/ifc-infrastructure/scripts/ifc_alignment_info.py")
georef = load_script("plugins/civil/skills/gis-bim/scripts/georef_check.py")
lxa = load_script("plugins/civil/skills/alignment-corridor/scripts/landxml_alignment.py")
cutfill = load_script("plugins/civil/skills/earthworks/scripts/cut_fill.py")


# --------------------------------------------------------------------------- IFC 4.3 alignment
def alignment_model(path: Path, *, kink: bool) -> Path:
    f = ifcopenshell.file(schema="IFC4X3_ADD2")
    g = ifcopenshell.guid.new
    road = f.createIfcRoad(GlobalId=g(), Name="Road 1")
    al = f.createIfcAlignment(GlobalId=g(), Name="A1")
    h = f.createIfcAlignmentHorizontal(GlobalId=g())
    v = f.createIfcAlignmentVertical(GlobalId=g())

    def hseg(direction, r1, r2, length, kind):
        p = f.createIfcAlignmentHorizontalSegment(
            StartPoint=f.createIfcCartesianPoint((0.0, 0.0)),
            StartDirection=direction,
            StartRadiusOfCurvature=r1,
            EndRadiusOfCurvature=r2,
            SegmentLength=length,
            PredefinedType=kind,
        )
        return f.createIfcAlignmentSegment(GlobalId=g(), DesignParameters=p)

    arc_len = 100 * math.pi / 4  # a 45 degree left turn on R 100
    third_dir = math.pi / 4 + (0.2 if kink else 0.0)
    hsegs = [
        hseg(0.0, 0.0, 0.0, 100.0, "LINE"),
        hseg(0.0, 100.0, 100.0, arc_len, "CIRCULARARC"),
        hseg(third_dir, 0.0, 0.0, 50.0, "LINE"),
    ]

    def vseg(start, length, height, g1, g2, kind):
        p = f.createIfcAlignmentVerticalSegment(
            StartDistAlong=start,
            HorizontalLength=length,
            StartHeight=height,
            StartGradient=g1,
            EndGradient=g2,
            PredefinedType=kind,
        )
        return f.createIfcAlignmentSegment(GlobalId=g(), DesignParameters=p)

    total = 150.0 + arc_len
    vsegs = [
        vseg(0.0, 100.0, 10.0, 0.02, 0.02, "CONSTANTGRADIENT"),
        vseg(100.0, 50.0, 12.0, 0.02, -0.02, "PARABOLICARC"),
        vseg(150.0, total - 150.0, 12.0, -0.02, -0.02, "CONSTANTGRADIENT"),
    ]
    f.createIfcRelNests(GlobalId=g(), RelatingObject=h, RelatedObjects=hsegs)
    f.createIfcRelNests(GlobalId=g(), RelatingObject=v, RelatedObjects=vsegs)
    f.createIfcRelNests(GlobalId=g(), RelatingObject=al, RelatedObjects=[h, v])
    f.createIfcRelAggregates(
        GlobalId=g(),
        RelatingObject=road,
        RelatedObjects=[f.createIfcFacilityPart(GlobalId=g(), Name="Carriageway")],
    )
    f.write(str(path))
    return path


def test_alignment_clean(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    path = alignment_model(tmp_path / "road.ifc", kink=False)
    assert align.main([str(path), "--format", "json"]) == 0
    r = json.loads(capsys.readouterr().out)
    a = r["alignments"][0]
    assert a["horizontal"]["segments"] == {"LINE": 2, "CIRCULARARC": 1}
    assert a["horizontal"]["min_radius"] == 100.0
    assert a["vertical"]["grade_range"] == [-0.02, 0.02]
    assert r["facilities"] == [{"class": "IfcRoad", "name": "Road 1", "parts": 1}]


def test_alignment_findings(tmp_path: Path, sample_ifc: Path, capsys: pytest.CaptureFixture[str]) -> None:
    path = alignment_model(tmp_path / "road.ifc", kink=True)
    assert align.main([str(path), "--format", "json"]) == 1
    rules = {f["rule"] for f in json.loads(capsys.readouterr().out)["findings"]}
    assert rules == {"tangency"}
    assert align.main([str(sample_ifc), "--format", "json"]) == 1  # IFC4 file
    assert json.loads(capsys.readouterr().out)["findings"][0]["rule"] == "schema"
    assert align.main([str(tmp_path / "none.ifc")]) == 2


# --------------------------------------------------------------------------- georeferencing
def georeferenced(src: Path, dst: Path, eastings: float, crs_name: str = "EPSG:3405") -> Path:
    m = ifcopenshell.open(str(src))
    ctx = m.by_type("IfcGeometricRepresentationContext")[0]
    crs = m.createIfcProjectedCRS(Name=crs_name, GeodeticDatum="VN-2000")
    m.createIfcMapConversion(
        SourceCRS=ctx,
        TargetCRS=crs,
        Eastings=eastings,
        Northings=1_200_000.0,
        OrthogonalHeight=5.0,
        XAxisAbscissa=math.cos(0.1),
        XAxisOrdinate=math.sin(0.1),
    )
    m.write(str(dst))
    return dst


def test_georef_consistent_and_mismatch(
    sample_ifc: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    a = georeferenced(sample_ifc, tmp_path / "a.ifc", 580_000.0)
    b = georeferenced(sample_ifc, tmp_path / "b.ifc", 580_000.0)
    assert georef.main([str(a), str(b), "--format", "json"]) == 0
    info = json.loads(capsys.readouterr().out)["files"][0]
    assert info["map_conversion"]["rotation_deg"] == pytest.approx(math.degrees(0.1))
    assert info["crs"]["name"] == "EPSG:3405"
    c = georeferenced(sample_ifc, tmp_path / "c.ifc", 580_000.5, crs_name="Local grid")
    assert georef.main([str(a), str(c), str(sample_ifc), "--format", "json"]) == 1
    rules = {f["rule"] for f in json.loads(capsys.readouterr().out)["findings"]}
    assert rules == {"no-crs-code", "crs-mismatch", "offset-mismatch", "no-georef"}
    assert georef.main([str(tmp_path / "none.ifc")]) == 2


# --------------------------------------------------------------------------- LandXML alignment
def landxml_alignment(kink: bool, radius: float = 100.0) -> str:
    # Line east 100 m, then a 90 degree left curve R 100 (ccw), then a line north.
    # LandXML points are "northing easting".
    end_e = 200.0 if not kink else 210.0
    return f"""<?xml version="1.0"?>
<LandXML xmlns="http://www.landxml.org/schema/LandXML-1.2" version="1.2">
 <Alignments><Alignment name="ML" length="{100 + 50 * math.pi + 50:.6f}" staStart="1000">
  <CoordGeom>
   <Line><Start>0 0</Start><End>0 100</End></Line>
   <Curve rot="ccw" radius="{radius}" length="{50 * math.pi:.6f}">
     <Start>0 100</Start><Center>100 100</Center><End>100 200</End><PI>0 200</PI></Curve>
   <Line><Start>100 {end_e}</Start><End>150 {end_e}</End></Line>
  </CoordGeom></Alignment></Alignments>
</LandXML>"""


def test_landxml_alignment(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    good = tmp_path / "good.xml"
    good.write_text(landxml_alignment(kink=False), encoding="utf-8")
    assert lxa.main([str(good), "--min-radius", "50", "--format", "json"]) == 0
    r = json.loads(capsys.readouterr().out)["alignments"][0]
    assert [e["station"] for e in r["elements"]] == [1000.0, 1100.0, round(1100 + 50 * math.pi, 4)]
    bad = tmp_path / "bad.xml"
    bad.write_text(landxml_alignment(kink=True), encoding="utf-8")
    assert lxa.main([str(bad), "--min-radius", "250", "--format", "json"]) == 1
    rules = {f["rule"] for f in json.loads(capsys.readouterr().out)["findings"]}
    assert rules == {"gap", "min-radius"}
    assert lxa.main([str(tmp_path / "none.xml")]) == 2


# --------------------------------------------------------------------------- cut and fill
def plane_surface(name: str, z) -> str:
    pts = [(1, 0, 0), (2, 10, 0), (3, 10, 10), (4, 0, 10)]  # (id, easting, northing)
    p = "".join(f'<P id="{i}">{n} {e} {z(e, n)}</P>' for i, e, n in pts)
    faces = "<Faces><F>1 2 3</F><F>1 3 4</F></Faces>"
    return f'<Surface name="{name}"><Definition surfType="TIN"><Pnts>{p}</Pnts>{faces}</Definition></Surface>'


def test_cut_fill(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    xml = (
        '<LandXML xmlns="http://www.landxml.org/schema/LandXML-1.2"><Surfaces>'
        + plane_surface("EG", lambda e, n: 10.0)
        + plane_surface("FG", lambda e, n: 10.0 + 0.2 * (e - 5))
        + plane_surface("RAISED", lambda e, n: 11.0)
        + "</Surfaces></LandXML>"
    )
    site = tmp_path / "site.xml"
    site.write_text(xml, encoding="utf-8")
    assert (
        cutfill.main(
            [str(site), str(site), "--existing-surface", "EG", "--design-surface", "FG", "--format", "json"]
        )
        == 0
    )
    r = json.loads(capsys.readouterr().out)
    assert r["area"] == pytest.approx(100.0)
    assert r["cut_bank"] == pytest.approx(25.0) and r["fill_compacted"] == pytest.approx(25.0)
    assert (
        cutfill.main(
            [
                str(site),
                str(site),
                "--existing-surface",
                "EG",
                "--design-surface",
                "RAISED",
                "--swell",
                "1.25",
                "--fill-factor",
                "1.1",
                "--format",
                "json",
            ]
        )
        == 0
    )
    r = json.loads(capsys.readouterr().out)
    assert r["fill_compacted"] == pytest.approx(100.0) and r["fill_bank_needed"] == pytest.approx(110.0)
    assert r["balance"] == pytest.approx(-110.0)
    assert cutfill.main([str(site), str(site), "--design-surface", "NOPE"]) == 2
