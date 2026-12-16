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


def vertical_model(path: Path, segments: list[tuple]) -> Path:
    """Alignment with one horizontal line and the given vertical segments.

    Each segment is (start, length, height, g1, g2, kind, radius).
    """
    f = ifcopenshell.file(schema="IFC4X3_ADD2")
    g = ifcopenshell.guid.new
    al = f.createIfcAlignment(GlobalId=g(), Name="V1")
    h = f.createIfcAlignmentHorizontal(GlobalId=g())
    v = f.createIfcAlignmentVertical(GlobalId=g())
    total = sum(s[1] for s in segments)
    line = f.createIfcAlignmentHorizontalSegment(
        StartPoint=f.createIfcCartesianPoint((0.0, 0.0)),
        StartDirection=0.0,
        StartRadiusOfCurvature=0.0,
        EndRadiusOfCurvature=0.0,
        SegmentLength=total,
        PredefinedType="LINE",
    )
    vsegs = [
        f.createIfcAlignmentSegment(
            GlobalId=g(),
            DesignParameters=f.createIfcAlignmentVerticalSegment(
                StartDistAlong=start,
                HorizontalLength=length,
                StartHeight=height,
                StartGradient=g1,
                EndGradient=g2,
                RadiusOfCurvature=radius,
                PredefinedType=kind,
            ),
        )
        for start, length, height, g1, g2, kind, radius in segments
    ]
    f.createIfcRelNests(
        GlobalId=g(),
        RelatingObject=h,
        RelatedObjects=[f.createIfcAlignmentSegment(GlobalId=g(), DesignParameters=line)],
    )
    f.createIfcRelNests(GlobalId=g(), RelatingObject=v, RelatedObjects=vsegs)
    f.createIfcRelNests(GlobalId=g(), RelatingObject=al, RelatedObjects=[h, v])
    f.write(str(path))
    return path


@pytest.mark.parametrize(("g1", "g2"), [(0.3, -0.2), (-0.25, 0.15), (0.0, 0.1)])
def test_alignment_vertical_circular_arc_is_continuous(
    g1: float, g2: float, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    # Explicit circle z = zc -/+ sqrt(R^2 - (x - xc)^2): sag when the grade rises, crest otherwise.
    radius = 500.0
    sag = 1.0 if g2 > g1 else -1.0
    x1 = sag * radius * g1 / math.sqrt(1 + g1 * g1)  # x - xc where the slope is g1
    x2 = sag * radius * g2 / math.sqrt(1 + g2 * g2)
    length = x2 - x1
    rise = -sag * (math.sqrt(radius**2 - x2**2) - math.sqrt(radius**2 - x1**2))
    assert abs(rise - length * (g1 + g2) / 2) > 1e-3  # the parabola formula would be wrong here
    path = vertical_model(
        tmp_path / "arc.ifc",
        [
            (0.0, length, 10.0, g1, g2, "CIRCULARARC", radius),
            (length, 50.0, 10.0 + rise, g2, g2, "CONSTANTGRADIENT", None),
        ],
    )
    assert align.main([str(path), "--format", "json"]) == 0, capsys.readouterr().out


def test_alignment_vertical_clothoid_skips_height_check(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    clothoid = (0.0, 60.0, 10.0, 0.0, 0.04, "CLOTHOID", None)
    ok = vertical_model(
        tmp_path / "ok.ifc", [clothoid, (60.0, 40.0, 11.0, 0.04, 0.04, "CONSTANTGRADIENT", None)]
    )
    assert align.main([str(ok), "--format", "json"]) == 0
    capsys.readouterr()
    gap = vertical_model(
        tmp_path / "gap.ifc", [clothoid, (61.0, 39.0, 11.0, 0.04, 0.04, "CONSTANTGRADIENT", None)]
    )
    assert align.main([str(gap), "--format", "json"]) == 1
    assert [f["rule"] for f in json.loads(capsys.readouterr().out)["findings"]] == ["vertical-continuity"]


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


def georeferenced_in(src: Path, dst: Path, eastings: float, unit: str | None, rotation: float = 0.1) -> Path:
    """Georeference with an explicit map unit: None (metre), a SI prefix, or "FOOT"."""
    m = ifcopenshell.open(str(src))
    ctx = m.by_type("IfcGeometricRepresentationContext")[0]
    metre = m.createIfcSIUnit(UnitType="LENGTHUNIT", Name="METRE")
    if unit == "FOOT":
        factor = m.createIfcMeasureWithUnit(m.createIfcLengthMeasure(0.3048), metre)
        dims = m.createIfcDimensionalExponents(1, 0, 0, 0, 0, 0, 0)
        map_unit = m.createIfcConversionBasedUnit(dims, "LENGTHUNIT", "FOOT", factor)
    else:
        map_unit = m.createIfcSIUnit(UnitType="LENGTHUNIT", Prefix=unit, Name="METRE") if unit else metre
    crs = m.createIfcProjectedCRS(Name="EPSG:3405", MapUnit=map_unit)
    m.createIfcMapConversion(
        SourceCRS=ctx,
        TargetCRS=crs,
        Eastings=eastings,
        Northings=0.0,
        OrthogonalHeight=0.0,
        XAxisAbscissa=math.cos(rotation),
        XAxisOrdinate=math.sin(rotation),
    )
    m.write(str(dst))
    return dst


def test_georef_compares_offsets_in_metres(
    sample_ifc: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    m = georeferenced_in(sample_ifc, tmp_path / "m.ifc", 580_000.0, None)
    mm = georeferenced_in(sample_ifc, tmp_path / "mm.ifc", 580_000_000.0, "MILLI")
    ft = georeferenced_in(sample_ifc, tmp_path / "ft.ifc", 580_000.0 / 0.3048, "FOOT")
    assert georef.main([str(m), str(mm), str(ft), "--format", "json"]) == 0
    crs = [f["crs"] for f in json.loads(capsys.readouterr().out)["files"]]
    assert [c["map_unit"] for c in crs] == ["METRE", "MILLIMETRE", "FOOT"]
    assert [c["map_unit_in_metres"] for c in crs] == pytest.approx([1.0, 0.001, 0.3048])
    off = georeferenced_in(sample_ifc, tmp_path / "off.ifc", 580_000_500.0, "MILLI")  # 0.5 m east
    assert georef.main([str(m), str(off), "--format", "json"]) == 1
    findings = json.loads(capsys.readouterr().out)["findings"]
    assert [f["rule"] for f in findings] == ["offset-mismatch"]
    assert "0.5000 m" in findings[0]["detail"]


def test_georef_rotation_wraps_at_180(
    sample_ifc: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    a = georeferenced_in(sample_ifc, tmp_path / "a.ifc", 580_000.0, None, rotation=math.pi - 1e-7)
    b = georeferenced_in(sample_ifc, tmp_path / "b.ifc", 580_000.0, None, rotation=-math.pi + 1e-7)
    assert georef.main([str(a), str(b), "--format", "json"]) == 0
    rotations = [f["map_conversion"]["rotation_deg"] for f in json.loads(capsys.readouterr().out)["files"]]
    assert rotations[0] == pytest.approx(-rotations[1]) and rotations[0] > 179.99
    c = georeferenced_in(sample_ifc, tmp_path / "c.ifc", 580_000.0, None, rotation=-math.pi + 0.01)
    assert georef.main([str(a), str(c), "--format", "json"]) == 1
    assert [f["rule"] for f in json.loads(capsys.readouterr().out)["findings"]] == ["rotation-mismatch"]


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


@pytest.mark.parametrize("rot", ["ccw", "cw"])
def test_landxml_curve_by_centre_is_tangent(rot: str, tmp_path: Path) -> None:
    # Line east, then a quarter curve R 50 given only by its centre (no PI): left (ccw)
    # around a centre north of the line, right (cw) around one to the south.
    north = 50 if rot == "ccw" else -50
    xml = tmp_path / f"{rot}.xml"
    xml.write_text(
        f"""<?xml version="1.0"?>
<LandXML xmlns="http://www.landxml.org/schema/LandXML-1.2" version="1.2">
 <Alignments><Alignment name="ML" length="{100 + 25 * math.pi:.6f}" staStart="0">
  <CoordGeom>
   <Line><Start>0 0</Start><End>0 100</End></Line>
   <Curve rot="{rot}" radius="50" length="{25 * math.pi:.6f}">
     <Start>0 100</Start><Center>{north} 100</Center><End>{north} 150</End></Curve>
  </CoordGeom></Alignment></Alignments>
</LandXML>""",
        encoding="utf-8",
    )
    assert lxa.main([str(xml)]) == 0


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
