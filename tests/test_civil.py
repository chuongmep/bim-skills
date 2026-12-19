"""Tests for the civil plugin scripts (IFC 4.3 alignments, georeferencing, LandXML, earthworks)."""

from __future__ import annotations

import csv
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
station = load_script("plugins/civil/skills/bridge-bim/scripts/place_by_station.py")


# --------------------------------------------------------------------------- IFC 4.3 alignment
def add_units(f: ifcopenshell.file, *, mm: bool, degrees: bool) -> None:
    """Project with LENGTHUNIT metre or millimetre and PLANEANGLEUNIT radian or degree."""
    length = f.createIfcSIUnit(UnitType="LENGTHUNIT", Prefix="MILLI" if mm else None, Name="METRE")
    radian = f.createIfcSIUnit(UnitType="PLANEANGLEUNIT", Name="RADIAN")
    angle = radian
    if degrees:
        dims = f.createIfcDimensionalExponents(0, 0, 0, 0, 0, 0, 0)
        factor = f.createIfcMeasureWithUnit(f.createIfcPlaneAngleMeasure(math.pi / 180), radian)
        angle = f.createIfcConversionBasedUnit(dims, "PLANEANGLEUNIT", "DEGREE", factor)
    f.createIfcProject(
        GlobalId=ifcopenshell.guid.new(), Name="P", UnitsInContext=f.createIfcUnitAssignment([length, angle])
    )


def alignment_model(
    path: Path,
    *,
    kink: bool = False,
    gap: bool = False,
    zero_end: bool = True,
    mm: bool = False,
    degrees: bool = False,
    in_project: bool = True,
) -> Path:
    f = ifcopenshell.file(schema="IFC4X3_ADD2")
    add_units(f, mm=mm, degrees=degrees)
    g = ifcopenshell.guid.new
    ls = 1000.0 if mm else 1.0  # file units per metre
    ang = 180 / math.pi if degrees else 1.0  # file units per radian
    road = f.createIfcRoad(GlobalId=g(), Name="Road 1")
    al = f.createIfcAlignment(GlobalId=g(), Name="A1")
    h = f.createIfcAlignmentHorizontal(GlobalId=g())
    v = f.createIfcAlignmentVertical(GlobalId=g())

    def hseg(point, direction, r1, r2, length, kind):
        p = f.createIfcAlignmentHorizontalSegment(
            StartPoint=f.createIfcCartesianPoint((point[0] * ls, point[1] * ls)),
            StartDirection=direction * ang,
            StartRadiusOfCurvature=r1 * ls,
            EndRadiusOfCurvature=r2 * ls,
            SegmentLength=length * ls,
            PredefinedType=kind,
        )
        return f.createIfcAlignmentSegment(GlobalId=g(), DesignParameters=p)

    arc_len = 100 * math.pi / 4  # a 45 degree left turn on R 100
    third_dir = math.pi / 4 + (0.2 if kink else 0.0)
    arc_end = (100 + 100 * math.sin(math.pi / 4), 100 - 100 * math.cos(math.pi / 4))
    third_start = (arc_end[0] + (0.5 if gap else 0.0), arc_end[1])
    end = (third_start[0] + 50 * math.cos(third_dir), third_start[1] + 50 * math.sin(third_dir))
    hsegs = [
        hseg((0.0, 0.0), 0.0, 0.0, 0.0, 100.0, "LINE"),
        hseg((100.0, 0.0), 0.0, 100.0, 100.0, arc_len, "CIRCULARARC"),
        hseg(third_start, third_dir, 0.0, 0.0, 50.0, "LINE"),
    ]
    if zero_end:
        hsegs.append(hseg(end, third_dir, 0.0, 0.0, 0.0, "LINE"))

    def vseg(start, length, height, g1, g2, kind):
        p = f.createIfcAlignmentVerticalSegment(
            StartDistAlong=start * ls,
            HorizontalLength=length * ls,
            StartHeight=height * ls,
            StartGradient=g1,
            EndGradient=g2,
            RadiusOfCurvature=length * ls / (g2 - g1) if kind == "PARABOLICARC" else None,  # ALB012
            PredefinedType=kind,
        )
        return f.createIfcAlignmentSegment(GlobalId=g(), DesignParameters=p)

    total = 150.0 + arc_len
    vsegs = [
        vseg(0.0, 100.0, 10.0, 0.02, 0.02, "CONSTANTGRADIENT"),
        vseg(100.0, 50.0, 12.0, 0.02, -0.02, "PARABOLICARC"),
        vseg(150.0, total - 150.0, 12.0, -0.02, -0.02, "CONSTANTGRADIENT"),
    ]
    if zero_end:
        vsegs.append(vseg(total, 0.0, 12.0 - 0.02 * (total - 150.0), -0.02, -0.02, "CONSTANTGRADIENT"))
    f.createIfcRelNests(GlobalId=g(), RelatingObject=h, RelatedObjects=hsegs)
    f.createIfcRelNests(GlobalId=g(), RelatingObject=v, RelatedObjects=vsegs)
    f.createIfcRelNests(GlobalId=g(), RelatingObject=al, RelatedObjects=[h, v])
    if in_project:  # ALB004
        f.createIfcRelAggregates(GlobalId=g(), RelatingObject=f.by_type("IfcProject")[0], RelatedObjects=[al])
    f.createIfcRelAggregates(
        GlobalId=g(),
        RelatingObject=road,
        RelatedObjects=[f.createIfcRoadPart(GlobalId=g(), Name="Carriageway", PredefinedType="CARRIAGEWAY")],
    )
    f.write(str(path))
    return path


def test_alignment_clean(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    path = alignment_model(tmp_path / "road.ifc")
    assert align.main([str(path), "--format", "json"]) == 0, capsys.readouterr().out
    r = json.loads(capsys.readouterr().out)
    a = r["alignments"][0]
    assert a["horizontal"]["segments"] == {"LINE": 3, "CIRCULARARC": 1}
    assert a["horizontal"]["min_radius"] == 100.0
    assert a["horizontal"]["unchecked_joints"] == 0
    assert a["vertical"]["grade_range_ratio"] == [-0.02, 0.02]
    assert r["facilities"] == [{"class": "IfcRoad", "name": "Road 1", "parts": 1}]


@pytest.mark.parametrize(("mm", "degrees"), [(True, False), (False, True), (True, True)])
def test_alignment_units_mm_and_degrees(
    mm: bool, degrees: bool, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    # Regression: angles in degrees were read as radians and tolerances were in file units.
    clean = alignment_model(tmp_path / "clean.ifc", mm=mm, degrees=degrees)
    assert align.main([str(clean), "--format", "json"]) == 0, capsys.readouterr().out
    r = json.loads(capsys.readouterr().out)
    h = r["alignments"][0]["horizontal"]
    assert h["min_radius"] == pytest.approx(100.0)
    assert h["length"] == pytest.approx(150 + 25 * math.pi)
    kinked = alignment_model(tmp_path / "kink.ifc", kink=True, mm=mm, degrees=degrees)
    assert align.main([str(kinked), "--format", "json"]) == 1
    detail = json.loads(capsys.readouterr().out)["findings"][0]["detail"]
    assert f"{math.degrees(0.2):.4f} deg" in detail


def test_alignment_findings(tmp_path: Path, sample_ifc: Path, capsys: pytest.CaptureFixture[str]) -> None:
    path = alignment_model(tmp_path / "road.ifc", kink=True)
    assert align.main([str(path), "--format", "json"]) == 1
    rules = {f["rule"] for f in json.loads(capsys.readouterr().out)["findings"]}
    assert rules == {"tangency"}
    path = alignment_model(tmp_path / "gap.ifc", gap=True, mm=True)
    assert align.main([str(path), "--format", "json"]) == 1
    findings = json.loads(capsys.readouterr().out)["findings"]
    assert [f["rule"] for f in findings] == ["gap"] and "0.5000 m" in findings[0]["detail"]
    path = alignment_model(tmp_path / "open.ifc", zero_end=False)
    assert align.main([str(path), "--format", "json"]) == 1
    findings = json.loads(capsys.readouterr().out)["findings"]
    assert [f["rule"] for f in findings] == ["no-zero-length-end", "no-zero-length-end"]
    assert align.main([str(sample_ifc), "--format", "json"]) == 1  # IFC4 file
    assert json.loads(capsys.readouterr().out)["findings"][0]["rule"] == "schema"
    assert align.main([str(tmp_path / "none.ifc")]) == 2


def vertical_model(path: Path, segments: list[tuple]) -> Path:
    """Alignment with one horizontal line and the given vertical segments.

    Each segment is (start, length, height, g1, g2, kind, radius).
    """
    f = ifcopenshell.file(schema="IFC4X3_ADD2")
    add_units(f, mm=False, degrees=False)
    g = ifcopenshell.guid.new
    al = f.createIfcAlignment(GlobalId=g(), Name="V1")
    f.createIfcRelAggregates(GlobalId=g(), RelatingObject=f.by_type("IfcProject")[0], RelatedObjects=[al])
    h = f.createIfcAlignmentHorizontal(GlobalId=g())
    v = f.createIfcAlignmentVertical(GlobalId=g())
    total = sum(s[1] for s in segments)
    start, length, height, g1, g2, kind, radius = segments[-1]
    assert kind == "CONSTANTGRADIENT"  # so the zero-length end height is known
    segments = [*segments, (start + length, 0.0, height + length * g2, g2, g2, kind, None)]

    def line(x: float, length: float):
        return f.createIfcAlignmentSegment(
            GlobalId=g(),
            DesignParameters=f.createIfcAlignmentHorizontalSegment(
                StartPoint=f.createIfcCartesianPoint((x, 0.0)),
                StartDirection=0.0,
                StartRadiusOfCurvature=0.0,
                EndRadiusOfCurvature=0.0,
                SegmentLength=length,
                PredefinedType="LINE",
            ),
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
        RelatedObjects=[line(0.0, total), line(total, 0.0)],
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
def georeferenced(src: Path, dst: Path, eastings: float, crs_name: str = "EPSG:25831") -> Path:
    m = ifcopenshell.open(str(src))
    ctx = m.by_type("IfcGeometricRepresentationContext")[0]
    crs = m.createIfcProjectedCRS(Name=crs_name, GeodeticDatum="ETRS89")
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
    assert info["crs"]["name"] == "EPSG:25831"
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
    crs = m.createIfcProjectedCRS(Name="EPSG:25831", MapUnit=map_unit)
    per_metre = {None: 1.0, "MILLI": 1000.0, "FOOT": 1 / 0.3048}[unit]
    m.createIfcMapConversion(
        SourceCRS=ctx,
        TargetCRS=crs,
        Eastings=eastings,
        Northings=0.0,
        OrthogonalHeight=0.0,
        XAxisAbscissa=math.cos(rotation),
        XAxisOrdinate=math.sin(rotation),
        Scale=per_metre,  # the model is in metres: Scale converts metres to map units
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


def georef_4x3(
    path: Path,
    *,
    factor: float = 1.0,
    crs_name: str = "ETRS89 / Local TM 3-01",
    wkt: bool = False,
    site_x: float = 0.0,
) -> Path:
    """IFC4X3 model in mm with IfcMapConversionScaled and a site placed at site_x metres."""
    f = ifcopenshell.file(schema="IFC4X3_ADD2")
    add_units(f, mm=True, degrees=False)
    origin = f.createIfcAxis2Placement3D(f.createIfcCartesianPoint((0.0, 0.0, 0.0)))
    ctx = f.createIfcGeometricRepresentationContext(
        ContextType="Model", CoordinateSpaceDimension=3, Precision=1e-5, WorldCoordinateSystem=origin
    )
    f.by_type("IfcProject")[0].RepresentationContexts = [ctx]
    placement = f.createIfcLocalPlacement(
        RelativePlacement=f.createIfcAxis2Placement3D(f.createIfcCartesianPoint((site_x * 1000, 0.0, 0.0)))
    )
    f.createIfcSite(GlobalId=ifcopenshell.guid.new(), Name="Site", ObjectPlacement=placement)
    crs = f.createIfcProjectedCRS(Name=crs_name, GeodeticDatum="ETRS89", MapProjection="TM-3", MapZone="3-01")
    if wkt:
        f.createIfcWellKnownText(
            WellKnownText='PROJCRS["ETRS89 / Local TM 3-01", ...]', CoordinateReferenceSystem=crs
        )
    f.createIfcMapConversionScaled(
        SourceCRS=ctx,
        TargetCRS=crs,
        Eastings=500_000.0,
        Northings=1_200_000.0,
        OrthogonalHeight=0.0,
        XAxisAbscissa=1.0,
        XAxisOrdinate=0.0,
        Scale=1.0,
        FactorX=factor,
        FactorY=factor,
        FactorZ=1.0,
    )
    f.write(str(path))
    return path


def test_georef_ifc4x3_scaled_custom_crs_and_site(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    a = georef_4x3(tmp_path / "a.ifc", factor=0.9999)
    b = georef_4x3(tmp_path / "b.ifc", factor=0.9999)
    name = "ETRS89 / Local TM 3-01"
    assert georef.main([str(a), str(b), "--allow-crs-name", name, "--format", "json"]) == 0
    out = json.loads(capsys.readouterr().out)
    # an allowed name is a warning, not a pass: the validation service still fails it
    assert {w["rule"] for w in out["warnings"]} == {"crs-name-allowed"}
    info = out["files"][0]
    assert info["map_conversion"]["scale_xyz"] == pytest.approx([0.9999, 0.9999, 1.0])
    assert info["crs"]["map_projection"] == "TM-3" and info["crs"]["map_zone"] == "3-01"
    # Without --allow-crs-name a custom name fails GRF006: Name 'WKT' with IfcWellKnownText.
    assert georef.main([str(a), "--format", "json"]) == 1
    out = json.loads(capsys.readouterr().out)
    assert [(f["rule"], f["rule_id"]) for f in out["findings"]] == [("no-crs-code", "GRF006")]
    w = georef_4x3(tmp_path / "w.ifc", factor=0.9999, wkt=True, crs_name="WKT")
    assert georef.main([str(w), "--format", "json"]) == 0
    capsys.readouterr()
    # WKT attached but Name is not 'WKT' (GRF006 scenario 3); 'WKT' without the text (scenario 2)
    named = georef_4x3(tmp_path / "named.ifc", factor=0.9999, wkt=True)
    bare = georef_4x3(tmp_path / "bare.ifc", factor=0.9999, crs_name="WKT")
    for path, rule in ((named, "crs-name-form"), (bare, "no-crs-wkt")):
        assert georef.main([str(path), "--format", "json"]) == 1
        assert [f["rule"] for f in json.loads(capsys.readouterr().out)["findings"]] == [rule]
    c = georef_4x3(tmp_path / "c.ifc", factor=1.0, site_x=2.0)
    assert georef.main([str(a), str(c), "--allow-crs-name", name, "--format", "json"]) == 1
    out = json.loads(capsys.readouterr().out)
    assert [f["rule"] for f in out["findings"]] == ["scale-mismatch", "site-mismatch"]
    assert out["files"][1]["site"]["origin_m"] == [2.0, 0.0, 0.0]  # mm file, reported in metres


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


PROFILE = """<Profile name="P1"><ProfAlign name="FG">
   <PVI>0 100</PVI><ParaCurve length="100">200 104</ParaCurve>
   <ParaCurve length="80">400 100</ParaCurve><PVI>600 104</PVI>
  </ProfAlign></Profile>"""


def write_landxml(path: Path, coord_geom: str, extra: str = "", sta_start: float = 0.0) -> Path:
    path.write_text(
        f"""<?xml version="1.0"?>
<LandXML xmlns="http://www.landxml.org/schema/LandXML-1.2" version="1.2">
 <Units><Metric linearUnit="meter" areaUnit="squareMeter" volumeUnit="cubicMeter"/></Units>
 <Alignments><Alignment name="ML" staStart="{sta_start}">
  <CoordGeom>{coord_geom}</CoordGeom>{extra}</Alignment></Alignments>
</LandXML>""",
        encoding="utf-8",
    )
    return path


def test_landxml_profile_grades_and_k(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    xml = write_landxml(tmp_path / "p.xml", "<Line><Start>0 0</Start><End>0 600</End></Line>", PROFILE)
    assert (
        lxa.main(
            [str(xml), "--max-grade", "2.5", "--min-k-crest", "20", "--min-k-sag", "15", "--format", "json"]
        )
        == 0
    )
    r = json.loads(capsys.readouterr().out)
    assert r["units"]["linear"] == "meter"
    prof = r["alignments"][0]["profiles"][0]
    assert prof["grades_percent"] == [2.0, -2.0, 2.0]
    # crest: A = -4 %, L 100 -> K 25; sag: A = +4 %, L 80 -> K 20
    assert [(c["kind"], c["K"]) for c in prof["curves"]] == [("crest", 25.0), ("sag", 20.0)]
    assert (
        lxa.main(
            [str(xml), "--max-grade", "1.5", "--min-k-crest", "30", "--min-k-sag", "25", "--format", "json"]
        )
        == 1
    )
    rules = [f["rule"] for f in json.loads(capsys.readouterr().out)["findings"]]
    assert sorted(rules) == ["max-grade", "max-grade", "max-grade", "min-k-crest", "min-k-sag"]


def test_landxml_missing_length_and_station_equation(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    # Curve without length: R 100 quarter turn = 50 pi, computed from its centre.
    geom = """<Line><Start>0 0</Start><End>0 100</End></Line>
   <Curve rot="ccw" radius="100"><Start>0 100</Start><Center>100 100</Center><End>100 200</End></Curve>
   <Line><Start>100 200</Start><End>150 200</End></Line>"""
    eq = '<StaEquation staInternal="1050" staAhead="2000" staBack="1050"/>'
    xml = write_landxml(tmp_path / "a.xml", geom, eq, sta_start=1000)
    assert lxa.main([str(xml), "--format", "json"]) == 1
    r = json.loads(capsys.readouterr().out)
    assert [f["rule"] for f in r["findings"]] == ["no-length"]
    els = r["alignments"][0]["elements"]
    assert els[1]["length"] == pytest.approx(50 * math.pi, abs=1e-4)
    # internal 1100 -> 2050 after the equation at 1050; the third element starts 50 pi later
    assert [e["station"] for e in els] == [1000.0, 2050.0, pytest.approx(2050 + 50 * math.pi, abs=1e-4)]


def test_landxml_spiral_without_pi_is_integrated(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    # Regression: joints after a spiral without PI were never checked; a clothoid is now integrated.
    # Clothoid L 50 from tangent to R 100 turning left: end (E 149.68840, N 4.14810), heading 0.25 rad.

    def geom(end_n: float = 4.14810, spi: str = "clothoid", bend: float = 0.0) -> str:
        e3, n3 = 149.68840 + 40 * math.cos(0.25 + bend), end_n + 40 * math.sin(0.25 + bend)
        return f"""<Line><Start>0 0</Start><End>0 100</End></Line>
   <Spiral length="50" radiusStart="INF" radiusEnd="100" rot="ccw" spiType="{spi}">
     <Start>0 100</Start><End>{end_n} 149.68840</End></Spiral>
   <Line><Start>{end_n} 149.68840</Start><End>{n3} {e3}</End></Line>"""

    good = write_landxml(tmp_path / "s.xml", geom())
    assert lxa.main([str(good), "--format", "json"]) == 0, capsys.readouterr().out
    r = json.loads(capsys.readouterr().out)
    assert r["alignments"][0]["unchecked_joints"] == 0
    assert r["alignments"][0]["elements"][1]["radius_end"] == "100"
    kinked = write_landxml(tmp_path / "k.xml", geom(bend=0.05))
    assert lxa.main([str(kinked), "--format", "json"]) == 1
    assert [f["rule"] for f in json.loads(capsys.readouterr().out)["findings"]] == ["tangency"]
    off = write_landxml(tmp_path / "o.xml", geom(end_n=4.5))
    assert lxa.main([str(off), "--format", "json"]) == 1
    assert "spiral-closure" in {f["rule"] for f in json.loads(capsys.readouterr().out)["findings"]}
    bloss = write_landxml(tmp_path / "b.xml", geom(spi="bloss"))
    assert lxa.main([str(bloss), "--format", "json"]) == 0
    captured = capsys.readouterr()
    assert json.loads(captured.out)["alignments"][0]["unchecked_joints"] == 2
    assert "bloss is not integrated" in captured.err


def test_landxml_si_fields_and_issues(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    xml = write_landxml(tmp_path / "p.xml", "<Line><Start>0 0</Start><End>0 600</End></Line>", PROFILE)
    xml.write_text(
        xml.read_text(encoding="utf-8").replace('linearUnit="meter"', 'linearUnit="foot"'), encoding="utf-8"
    )
    assert lxa.main([str(xml), "--format", "json"]) == 0
    r = json.loads(capsys.readouterr().out)
    assert r["units"]["metres_per_unit"] == 0.3048
    assert r["alignments"][0]["length_m"] == pytest.approx(600 * 0.3048)
    assert r["alignments"][0]["profiles"][0]["curves"][0]["K_m_per_percent"] == pytest.approx(
        25 * 0.3048, abs=1e-3
    )
    keys = []
    for _ in range(2):
        assert lxa.main([str(xml), "--min-k-crest", "30", "--format", "issues"]) == 1
        doc = json.loads(capsys.readouterr().out)
        keys.append([i["data"]["key"] for i in doc["issues"]])
    assert doc["schema"] == "bim-skills/issues@1" and keys[0] == keys[1] and len(keys[0]) == 1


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


def test_cut_fill_boundary_units_and_grid(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    xml = (
        '<LandXML xmlns="http://www.landxml.org/schema/LandXML-1.2">'
        '<Units><Metric linearUnit="meter"/></Units><Surfaces>'
        + plane_surface("EG", lambda e, n: 10.0)
        + plane_surface("FG", lambda e, n: 10.0 + 0.2 * (e - 5))
        + "</Surfaces></LandXML>"
    )
    site = tmp_path / "site.xml"
    site.write_text(xml, encoding="utf-8")
    boundary = tmp_path / "b.csv"
    boundary.write_text("easting,northing\n0,0\n5,0\n5,10\n0,10\n", encoding="utf-8")
    grid = tmp_path / "cells.csv"
    args = [str(site), str(site), "--existing-surface", "EG", "--design-surface", "FG"]
    assert (
        cutfill.main([*args, "--boundary", str(boundary), "--grid-csv", str(grid), "--format", "json"]) == 0
    )
    r = json.loads(capsys.readouterr().out)
    assert r["linear_unit"] == "meter"
    assert r["area"] == pytest.approx(50.0)
    assert r["cut_bank"] == pytest.approx(25.0) and r["fill_compacted"] == pytest.approx(0.0)
    assert r["fill_minus_cut"] == pytest.approx(-25.0) and "net" not in r
    rows = grid.read_text(encoding="utf-8").splitlines()
    assert rows[0] == "easting,northing,dz" and len(rows) == 51
    boundary.write_text("0,0\n5,0\n", encoding="utf-8")
    assert cutfill.main([*args, "--boundary", str(boundary)]) == 2


def test_cut_fill_long_narrow_surface_buckets() -> None:
    # A 10 km x 20 m strip: buckets follow the triangle size, not the long side.
    pts = {}
    faces = []
    for i in range(1001):
        pts[f"a{i}"] = (i * 10.0, 0.0, 0.0)
        pts[f"b{i}"] = (i * 10.0, 20.0, 0.0)
    for i in range(1000):
        faces += [(f"a{i}", f"a{i + 1}", f"b{i + 1}"), (f"a{i}", f"b{i + 1}", f"b{i}")]
    tin = cutfill.Tin(pts, faces)
    assert tin.bucket < 20.0
    assert max(len(v) for v in tin.index.values()) < 20
    assert tin.z(5005.0, 10.0) == pytest.approx(0.0)


# --------------------------------------------------------------------------- place by station
def test_place_by_station(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    xml = tmp_path / "road.xml"
    xml.write_text(landxml_alignment(kink=False), encoding="utf-8")  # starts at sta 1000
    pts = tmp_path / "piers.csv"
    half_arc = 1100 + 25 * math.pi
    pts.write_text(
        "id,station,offset,desc\n"
        "P1,1050,0,line\nP2,1050,5,right of east\n"
        f"P3,{half_arc},0,mid curve\nP4,{1100 + 50 * math.pi + 20},3,right of north\n",
        encoding="utf-8",
    )
    out = tmp_path / "xy.csv"
    assert station.main([str(xml), str(pts), "--output", str(out)]) == 0

    rows = {r["id"]: r for r in csv.DictReader(out.open(encoding="utf-8"))}
    xy = {k: (float(r["easting"]), float(r["northing"])) for k, r in rows.items()}
    assert xy["P1"] == pytest.approx((50.0, 0.0))
    assert xy["P2"] == pytest.approx((50.0, -5.0))
    c = 100 * math.sqrt(0.5)
    assert xy["P3"] == pytest.approx((100 + c, 100 - c), abs=1e-3)
    assert float(rows["P3"]["bearing_deg"]) == pytest.approx(45.0, abs=1e-4)
    assert xy["P4"] == pytest.approx((203.0, 120.0), abs=1e-3)
    assert rows["P4"]["desc"] == "right of north"
    pts.write_text("id,station,offset\nX,5000,0\n", encoding="utf-8")
    assert station.main([str(xml), str(pts)]) == 1
    assert "outside" in capsys.readouterr().out
    pts.write_text("name,sta\nX,1\n", encoding="utf-8")
    assert station.main([str(xml), str(pts)]) == 2


# --------------------------------------------------------------------------- review 2 fixes
def test_georef_unit_scale_and_effective_scales(
    sample_ifc_mm: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """A mm model on a metre CRS needs Scale 0.001: compared as effective scale, not raw."""

    def mm_georef(dst: Path, scale: float, name: str = "EPSG:27700") -> Path:
        m = ifcopenshell.open(str(sample_ifc_mm))
        ctx = m.by_type("IfcGeometricRepresentationContext")[0]
        metre = m.createIfcSIUnit(UnitType="LENGTHUNIT", Name="METRE")
        crs = m.createIfcProjectedCRS(Name=name, MapUnit=metre)
        m.createIfcMapConversion(
            SourceCRS=ctx,
            TargetCRS=crs,
            Eastings=530_000.0,
            Northings=180_000.0,
            OrthogonalHeight=0.0,
            Scale=scale,
        )
        m.write(str(dst))
        return dst

    good = mm_georef(tmp_path / "good.ifc", 0.001)
    wrong = mm_georef(tmp_path / "wrong.ifc", 1.0)
    assert georef.main([str(good), "--format", "json"]) == 0
    info = json.loads(capsys.readouterr().out)["files"][0]
    assert info["map_conversion"]["effective_scale"] == pytest.approx(1.0)
    assert georef.main([str(wrong), "--format", "json"]) == 1
    findings = json.loads(capsys.readouterr().out)["findings"]
    assert [f["rule"] for f in findings] == ["unit-scale"] and "expected Scale 0.001" in findings[0]["detail"]
    # Regression: URN and URI forms passed, but GRF004/GRF006 accept only 'EPSG:n'
    urn = mm_georef(tmp_path / "urn.ifc", 0.001, "urn:ogc:def:crs:EPSG::27700")
    uri = mm_georef(tmp_path / "uri.ifc", 0.001, "http://www.opengis.net/def/crs/EPSG/0/27700")
    two = mm_georef(tmp_path / "two.ifc", 0.001, "EPSG:2056,EPSG:5728")
    for path in (urn, uri, two):
        assert georef.main([str(path), "--format", "json"]) == 1
        findings = json.loads(capsys.readouterr().out)["findings"]
        assert [f["rule"] for f in findings] == ["crs-name-form"]
    assert "EPSG:27700" in georef.crs_name_problem(georef.read(urn)["crs"], "IFC4", set())[1]


def test_georef_true_north_mismatch(
    sample_ifc: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    def with_north(dst: Path, north_deg: float) -> Path:
        path = georeferenced_in(sample_ifc, dst, 580_000.0, None, rotation=math.radians(30))
        m = ifcopenshell.open(str(path))
        ctx = m.by_type("IfcMapConversion")[0].SourceCRS
        r = math.radians(north_deg)
        ctx.TrueNorth = m.createIfcDirection((math.sin(r), math.cos(r)))
        m.write(str(path))
        return path

    ok = with_north(tmp_path / "ok.ifc", 31.0)  # 1 degree of convergence is normal
    assert georef.main([str(ok), "--format", "json"]) == 0
    assert json.loads(capsys.readouterr().out)["files"][0]["true_north_deg"] == pytest.approx(31.0)
    bad = with_north(tmp_path / "bad.ifc", -30.0)  # rotation applied with the wrong sign
    assert georef.main([str(bad), "--format", "json"]) == 1
    assert [f["rule"] for f in json.loads(capsys.readouterr().out)["findings"]] == ["north-mismatch"]


def spiral_alignment(rot: str = "ccw") -> str:
    # Line east 100 m, then a clothoid L 50 from tangent to R 100 turning left.
    # Fresnel series: x = 49.68840, y = 4.14810 at the end (A^2 = R L = 5000).
    return f"""<Line><Start>0 0</Start><End>0 100</End></Line>
   <Spiral length="50" radiusStart="INF" radiusEnd="100" rot="{rot}" spiType="clothoid">
     <Start>0 100</Start><PI>0 133.3399</PI><End>4.14810 149.68840</End></Spiral>"""


def test_place_by_station_on_clothoid_with_profile(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    profile = """<Profile name="P"><ProfAlign name="FG">
   <PVI>0 10</PVI><UnsymParaCurve lengthIn="20" lengthOut="40">100 12</UnsymParaCurve><PVI>150 11</PVI>
   </ProfAlign></Profile>"""
    xml = write_landxml(tmp_path / "s.xml", spiral_alignment(), profile)
    pts = tmp_path / "p.csv"
    pts.write_text("id,station,offset\nA,125,0\nB,150,0\nC,50,0\nD,90,0\nE,120,0\n", encoding="utf-8")
    out = tmp_path / "o.csv"
    assert station.main([str(xml), str(pts), "--output", str(out)]) == 0
    rows = {r["id"]: r for r in csv.DictReader(out.open(encoding="utf-8"))}
    # mid spiral s = 25: x = 25 - 25^5/(40 A^4), y = 25^3/(6 A^2) - 25^7/(336 A^6)
    assert float(rows["A"]["easting"]) == pytest.approx(124.99023, abs=1e-4)
    assert float(rows["A"]["northing"]) == pytest.approx(0.520688, abs=1e-4)
    assert float(rows["B"]["easting"]) == pytest.approx(149.6884, abs=1e-3)
    # heading at the end: L / (2 R) = 0.25 rad left of east
    assert float(rows["B"]["bearing_deg"]) == pytest.approx(90 - math.degrees(0.25), abs=1e-3)
    # profile: tangent 2 % before the curve, unsymmetrical curve 80-140, g1 2 %, g2 -2 %
    assert float(rows["C"]["design_z"]) == pytest.approx(11.0)
    e = (-0.02 - 0.02) * 20 * 40 / (2 * 60)
    assert float(rows["D"]["design_z"]) == pytest.approx(11.6 + 0.02 * 10 + e * (10 / 20) ** 2, abs=1e-4)
    assert float(rows["E"]["design_z"]) == pytest.approx(11.2 - (-0.02) * 20 + e * (20 / 40) ** 2, abs=1e-4)
    # the wrong rotation does not close at End: its stations become error rows
    bad = write_landxml(tmp_path / "b.xml", spiral_alignment("cw"))
    pts.write_text("id,station,offset\nA,125,0\nL,50,0\n", encoding="utf-8")
    assert station.main([str(bad), str(pts)]) == 1
    assert "does not close" in capsys.readouterr().out


def test_landxml_spiral_superelevation_and_unsym_overlap(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    superelevation = """<Superelevation staStart="80" staEnd="300">
   <BeginRunoffSta>90</BeginRunoffSta><FullSuperSta>120</FullSuperSta><FullSuperelev>8</FullSuperelev>
   </Superelevation>
   <Profile name="P"><ProfAlign name="FG">
   <PVI>0 10</PVI><UnsymParaCurve lengthIn="10" lengthOut="70">100 12</UnsymParaCurve>
   <ParaCurve length="20">150 11</ParaCurve><PVI>300 12</PVI>
   </ProfAlign></Profile>"""
    xml = write_landxml(tmp_path / "s.xml", spiral_alignment(), superelevation)
    args = [str(xml), "--min-spiral-length", "60", "--max-superelevation", "7", "--min-runoff", "40"]
    assert lxa.main([*args, "--format", "json"]) == 1
    r = json.loads(capsys.readouterr().out)
    rules = sorted(f["rule"] for f in r["findings"])
    # lengthOut 70 + half of 20 = 80 > 50 m spacing; with symmetric halves (40 + 10) it would not overlap
    assert rules == ["curve-overlap", "max-superelevation", "short-runoff", "short-spiral"]
    assert r["alignments"][0]["superelevation"] == [
        {"station": 80.0, "full_superelevation_percent": 8.0, "runoff_length": 30.0}
    ]


def test_landxml_profile_stations_follow_equations(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    extra = """<StaEquation staInternal="50" staAhead="1050" staBack="50"/>
   <Profile name="P"><ProfAlign name="FG">
   <PVI>0 10</PVI><ParaCurve length="20">100 12</ParaCurve><PVI>200 10</PVI></ProfAlign></Profile>"""
    xml = write_landxml(tmp_path / "e.xml", "<Line><Start>0 0</Start><End>0 200</End></Line>", extra)
    assert lxa.main([str(xml), "--format", "json"]) == 0
    curves = json.loads(capsys.readouterr().out)["alignments"][0]["profiles"][0]["curves"]
    assert curves[0]["station"] == 1100.0


def test_cut_fill_strip_depth_and_boundary_area(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    xml = (
        '<LandXML xmlns="http://www.landxml.org/schema/LandXML-1.2"><Surfaces>'
        + plane_surface("EG", lambda e, n: 10.0)
        + plane_surface("FG", lambda e, n: 10.0 + 0.2 * (e - 5))
        + "</Surfaces></LandXML>"
    )
    site = tmp_path / "site.xml"
    site.write_text(xml, encoding="utf-8")
    args = [str(site), str(site), "--existing-surface", "EG", "--design-surface", "FG", "--format", "json"]
    assert cutfill.main([*args, "--strip-depth", "0.2"]) == 0
    r = json.loads(capsys.readouterr().out)
    # 100 m2 x 0.2 m strip; FG minus stripped EG runs from -0.8 to +1.2 over 10 m (zero at e = 4)
    assert r["topsoil_strip"] == pytest.approx(20.0)
    assert r["cut_bank"] == pytest.approx(10 * 0.8 * 4 / 2)
    assert r["fill_compacted"] == pytest.approx(10 * 1.2 * 6 / 2)
    boundary = tmp_path / "tri.csv"
    boundary.write_text("0,0\n10,0\n0,10\n", encoding="utf-8")  # 50 m2 triangle, cells kept by centre
    assert cutfill.main([*args, "--boundary", str(boundary), "--cell", "2"]) == 0
    r = json.loads(capsys.readouterr().out)
    assert r["boundary_area"] == pytest.approx(50.0)
    assert r["area_difference_percent"] == pytest.approx(100 * (r["area"] - 50) / 50)
    assert r["area"] != pytest.approx(50.0)
    assert cutfill.main([*args, "--strip-depth", "-1"]) == 2


def test_alignment_project_referents_and_none(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    path = alignment_model(tmp_path / "road.ifc")
    assert align.main([str(path), "--format", "json"]) == 0
    info = {f["rule"] for f in json.loads(capsys.readouterr().out)["info"]}
    assert info == {"no-referents", "no-representation"}
    m = ifcopenshell.open(str(path))
    al = m.by_type("IfcAlignment")[0]
    ref = m.createIfcReferent(GlobalId=ifcopenshell.guid.new(), Name="0+000", PredefinedType="STATION")
    m.createIfcRelNests(GlobalId=ifcopenshell.guid.new(), RelatingObject=al, RelatedObjects=[ref])
    m.write(str(path))
    assert align.main([str(path), "--format", "json"]) == 0
    r = json.loads(capsys.readouterr().out)
    assert [i["rule"] for i in r["info"]] == ["referent-station", "no-representation"] and r["alignments"][0][
        "referents"
    ] == 1
    empty = ifcopenshell.file(schema="IFC4X3_ADD2")
    add_units(empty, mm=False, degrees=False)
    empty.write(str(tmp_path / "empty.ifc"))
    assert align.main([str(tmp_path / "empty.ifc")]) == 1
    assert "no IfcAlignment" in capsys.readouterr().err


# --------------------------------------------------------------------------- review v0.9.1 fixes
def georef_rigid(path: Path, *, geographic: bool = False, contexts: int = 1, shared: bool = True) -> Path:
    """IFC4X3 model in metres placed with IfcRigidOperation (IFC 4.3) on a projected or geographic CRS."""
    f = ifcopenshell.file(schema="IFC4X3_ADD2")
    add_units(f, mm=False, degrees=False)
    origin = f.createIfcAxis2Placement3D(f.createIfcCartesianPoint((0.0, 0.0, 0.0)))
    ctxs = [
        f.createIfcGeometricRepresentationContext(
            ContextType=kind, CoordinateSpaceDimension=3, Precision=1e-5, WorldCoordinateSystem=origin
        )
        for kind in ("Model", "Plan")[:contexts]
    ]
    f.by_type("IfcProject")[0].RepresentationContexts = ctxs
    if geographic:
        crs = f.createIfcGeographicCRS(Name="EPSG:4326")
        first, second = f.createIfcPlaneAngleMeasure(0.1), f.createIfcPlaneAngleMeasure(0.8)
    else:
        crs = f.createIfcProjectedCRS(Name="EPSG:25832")
        first, second = f.createIfcLengthMeasure(500_000.0), f.createIfcLengthMeasure(5_600_000.0)
    for ctx in ctxs if not shared else ctxs[:1]:
        f.createIfcRigidOperation(
            SourceCRS=ctx, TargetCRS=crs, FirstCoordinate=first, SecondCoordinate=second, Height=100.0
        )
    f.write(str(path))
    return path


def test_georef_rigid_operation_geographic_and_contexts(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    # Regression: IfcRigidOperation was reported as no-georef.
    rigid = georef_rigid(tmp_path / "rigid.ifc")
    assert georef.main([str(rigid), "--format", "json"]) == 0, capsys.readouterr().out
    mc = json.loads(capsys.readouterr().out)["files"][0]["map_conversion"]
    assert mc["kind"] == "IfcRigidOperation" and mc["eastings"] == 500_000.0 and mc["height"] == 100.0
    geo = georef_rigid(tmp_path / "geo.ifc", geographic=True)
    assert georef.main([str(geo), "--format", "json"]) == 0
    out = json.loads(capsys.readouterr().out)
    assert [w["rule"] for w in out["warnings"]] == ["geographic-crs"]
    assert out["files"][0]["crs"]["map_unit_in_metres"] is None
    # GRF001: a Model and a Plan context, only one carrying the operation
    split = georef_rigid(tmp_path / "split.ifc", contexts=2)
    assert georef.main([str(split), "--format", "json"]) == 1
    findings = json.loads(capsys.readouterr().out)["findings"]
    assert [(f["rule"], f["rule_id"]) for f in findings] == [("context-operations", "GRF001")]


def test_georef_issues_format_has_stable_keys(
    sample_ifc: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    a = georeferenced(sample_ifc, tmp_path / "a.ifc", 580_000.0)
    c = georeferenced(sample_ifc, tmp_path / "c.ifc", 580_000.5)
    keys = []
    for _ in range(2):
        assert georef.main([str(a), str(c), "--format", "issues"]) == 1
        doc = json.loads(capsys.readouterr().out)
        assert doc["schema"] == "bim-skills/issues@1"
        keys.append([i["data"]["key"] for i in doc["issues"]])
    assert keys[0] == keys[1] and len(keys[0]) == 1
    assert doc["issues"][0]["data"]["rule"] == "offset-mismatch"


def test_alignment_alb004_requires_aggregation_to_project(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    # Regression: an alignment only referenced in a facility was accepted (info); ALB004 fails it.
    path = alignment_model(tmp_path / "loose.ifc", in_project=False)
    m = ifcopenshell.open(str(path))
    m.createIfcRelReferencedInSpatialStructure(
        GlobalId=ifcopenshell.guid.new(),
        RelatedElements=m.by_type("IfcAlignment"),
        RelatingStructure=m.by_type("IfcRoad")[0],
    )
    m.write(str(path))
    assert align.main([str(path), "--format", "json"]) == 1
    findings = json.loads(capsys.readouterr().out)["findings"]
    assert [(f["rule"], f["rule_id"]) for f in findings] == [("not-in-project", "ALB004")]


def child_alignment_model(path: Path, *, child_horizontal: bool = False) -> Path:
    """Parent alignment with the horizontal layout, child with a vertical one (ALB032)."""
    path = alignment_model(path)
    m = ifcopenshell.open(str(path))
    g = ifcopenshell.guid.new
    parent = m.by_type("IfcAlignment")[0]
    vertical = next(o for r in parent.IsNestedBy for o in r.RelatedObjects if o.is_a("IfcAlignmentVertical"))
    rel = next(r for r in parent.IsNestedBy if vertical in r.RelatedObjects)
    rel.RelatedObjects = [o for o in rel.RelatedObjects if o != vertical]
    child = m.createIfcAlignment(GlobalId=g(), Name="A1 profile")
    layouts = [vertical]
    if child_horizontal:
        layouts.append(m.createIfcAlignmentHorizontal(GlobalId=g()))
    m.createIfcRelNests(GlobalId=g(), RelatingObject=child, RelatedObjects=layouts)
    m.createIfcRelAggregates(GlobalId=g(), RelatingObject=parent, RelatedObjects=[child])
    m.write(str(path))
    return path


def test_alignment_alb031_alb032_layouts(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    # Regression: a horizontal-only alignment was a finding (no-vertical) and a child alignment
    # reusing its parent's horizontal was reported as no-horizontal.
    path = alignment_model(tmp_path / "road.ifc")
    m = ifcopenshell.open(str(path))
    al = m.by_type("IfcAlignment")[0]
    rel = next(r for r in al.IsNestedBy if any(o.is_a("IfcAlignmentVertical") for o in r.RelatedObjects))
    rel.RelatedObjects = [o for o in rel.RelatedObjects if not o.is_a("IfcAlignmentVertical")]
    m.write(str(path))
    assert align.main([str(path), "--format", "json"]) == 0
    assert "no-vertical" in {i["rule"] for i in json.loads(capsys.readouterr().out)["info"]}
    child = child_alignment_model(tmp_path / "child.ifc")
    assert align.main([str(child), "--format", "json"]) == 0, capsys.readouterr().out
    r = json.loads(capsys.readouterr().out)
    assert sorted(a["role"] for a in r["alignments"]) == ["child", "parent"]
    bad = child_alignment_model(tmp_path / "bad.ifc", child_horizontal=True)
    assert align.main([str(bad), "--format", "json"]) == 1
    findings = json.loads(capsys.readouterr().out)["findings"]
    assert [(f["rule"], f["rule_id"]) for f in findings] == [("layouts", "ALB032")]


def test_alignment_alb012_vertical_radius_and_schema(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    path = alignment_model(tmp_path / "road.ifc")
    m = ifcopenshell.open(str(path))
    arc = next(p for p in m.by_type("IfcAlignmentVerticalSegment") if p.PredefinedType == "PARABOLICARC")
    arc.RadiusOfCurvature = 1250.0  # sign wrong: this is a crest (grade falls), R must be negative
    m.by_type("IfcAlignmentVerticalSegment")[0].RadiusOfCurvature = 10.0  # not allowed on a gradient
    m.write(str(path))
    assert align.main([str(path), "--format", "json"]) == 1
    findings = json.loads(capsys.readouterr().out)["findings"]
    assert [(f["rule"], f["rule_id"]) for f in findings] == [("vertical-radius", "ALB012")] * 2
    assert "-1250.0000" in findings[1]["detail"]


def test_alignment_clothoid_gap_is_checked(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    # Regression: positions after a CLOTHOID were neither checked nor counted as unchecked.
    def model(miss: float) -> Path:
        f = ifcopenshell.file(schema="IFC4X3_ADD2")
        add_units(f, mm=False, degrees=False)
        g = ifcopenshell.guid.new
        al = f.createIfcAlignment(GlobalId=g(), Name="S")
        f.createIfcRelAggregates(GlobalId=g(), RelatingObject=f.by_type("IfcProject")[0], RelatedObjects=[al])
        h = f.createIfcAlignmentHorizontal(GlobalId=g())

        def seg(pt, d, r1, r2, length, kind):
            return f.createIfcAlignmentSegment(
                GlobalId=g(),
                DesignParameters=f.createIfcAlignmentHorizontalSegment(
                    StartPoint=f.createIfcCartesianPoint(pt),
                    StartDirection=d,
                    StartRadiusOfCurvature=r1,
                    EndRadiusOfCurvature=r2,
                    SegmentLength=length,
                    PredefinedType=kind,
                ),
            )

        # clothoid L 50 from tangent to R 100 (left): end (49.68840, 4.14810), heading 0.25 rad
        end = (49.68840 + miss, 4.14810)
        segs = [seg((0.0, 0.0), 0.0, 0.0, 100.0, 50.0, "CLOTHOID"), seg(end, 0.25, 0.0, 0.0, 0.0, "LINE")]
        f.createIfcRelNests(GlobalId=g(), RelatingObject=h, RelatedObjects=segs)
        f.createIfcRelNests(GlobalId=g(), RelatingObject=al, RelatedObjects=[h])
        path = tmp_path / f"s{miss}.ifc"
        f.write(str(path))
        return path

    assert align.main([str(model(0.0)), "--format", "json"]) == 0
    assert json.loads(capsys.readouterr().out)["alignments"][0]["horizontal"]["unchecked_joints"] == 0
    assert align.main([str(model(0.2)), "--format", "json"]) == 1
    assert [f["rule"] for f in json.loads(capsys.readouterr().out)["findings"]] == ["gap"]


def test_alignment_representation_rules(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    """ALB021-023 and ALS015 against a representation built by IfcOpenShell."""
    import ifcopenshell.api.alignment as api

    f = ifcopenshell.file(schema="IFC4X3_ADD2")
    add_units(f, mm=False, degrees=False)
    origin = f.createIfcAxis2Placement3D(f.createIfcCartesianPoint((0.0, 0.0, 0.0)))
    ctx = f.createIfcGeometricRepresentationContext(
        ContextType="Model", CoordinateSpaceDimension=3, Precision=1e-5, WorldCoordinateSystem=origin
    )
    f.by_type("IfcProject")[0].RepresentationContexts = [ctx]
    # A straight horizontal: IfcOpenShell 0.8.5 writes the final zero-length segment's StartDirection
    # as the tangent's slope, not its angle, which the tangency check rightly reports on bends.
    api.create_by_pi_method(
        f, "PI", [(0.0, 0.0), (1000.0, 0.0)], [], [(0.0, 100.0), (500.0, 110.0), (1000.0, 105.0)], [80.0]
    )
    path = tmp_path / "pi.ifc"
    f.write(str(path))
    assert align.main([str(path), "--format", "json"]) == 0, capsys.readouterr().out
    capsys.readouterr()
    gradient = f.by_type("IfcGradientCurve")[0]
    last = gradient.Segments[-1]
    last.Transition = "CONTINUOUS"
    gradient.Segments = list(gradient.Segments)[:-2] + [last]  # one segment short, wrong end
    f.write(str(path))
    assert align.main([str(path), "--format", "json"]) == 1
    rules = sorted(f["rule_id"] for f in json.loads(capsys.readouterr().out)["findings"])
    assert rules == ["ALB022", "ALS015"]


cmp = load_script("plugins/civil/skills/alignment-corridor/scripts/alignment_compare.py")
haul = load_script("plugins/civil/skills/earthworks/scripts/mass_haul.py")
probe = load_script("plugins/civil/skills/gis-bim/scripts/crs_probe.py")


def test_cut_fill_honours_surface_boundaries_and_reports_si(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    # Regression: Boundaries of the TIN were ignored, so a void was counted as fill.
    void = (
        '<SourceData><Boundaries><Boundary bndType="void" name="pond"><PntList2D>'
        "0 0 0 5 10 5 10 0</PntList2D></Boundary></Boundaries></SourceData>"
    )
    eg = plane_surface("EG", lambda e, n: 10.0).replace("</Definition>", "</Definition>" + void)
    xml = (
        '<LandXML xmlns="http://www.landxml.org/schema/LandXML-1.2">'
        '<Units><Imperial linearUnit="foot"/></Units><Surfaces>'
        + eg
        + plane_surface("FG", lambda e, n: 11.0)
        + "</Surfaces></LandXML>"
    )
    site = tmp_path / "site.xml"
    site.write_text(xml, encoding="utf-8")
    args = [str(site), str(site), "--existing-surface", "EG", "--design-surface", "FG"]
    assert cutfill.main([*args, "--format", "json", "--check-convergence"]) == 0
    r = json.loads(capsys.readouterr().out)
    assert r["area"] == pytest.approx(50.0) and r["fill_compacted"] == pytest.approx(50.0)
    assert r["fill_compacted_m3"] == pytest.approx(50.0 * 0.3048**3, abs=1e-3)
    assert r["area_m2"] == pytest.approx(50.0 * 0.3048**2, abs=1e-3)
    assert r["convergence"]["change_percent"]["fill"] == pytest.approx(0.0, abs=1e-6)


def test_mass_haul_balance_points_and_haul(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    sections = tmp_path / "s.csv"
    # 0-100 cut 10 m2, 100-200 fill 10 m2: one balanced stretch, balance point at 200
    sections.write_text(
        "station,cut_area,fill_area\n0,10,0\n100,10,0\n100.001,0,10\n200,0,10\n300,0,0\n", encoding="utf-8"
    )
    out = tmp_path / "o.csv"
    assert haul.main([str(sections), "--format", "json", "--free-haul", "50", "--output", str(out)]) == 0
    r = json.loads(capsys.readouterr().out)
    assert r["cut_usable_total"] == pytest.approx(1000.0, abs=0.1)
    assert r["fill_bank_total"] == pytest.approx(1000.0 + 500.0, abs=0.1)  # 200-300 tapers to 0
    assert r["outcome"] == "import (borrow)" and r["final_ordinate"] == pytest.approx(-500.0, abs=0.1)
    first = r["stretches"][0]
    assert first["volume"] == pytest.approx(1000.0, abs=0.1)
    assert first["average_haul"] == pytest.approx(100.0, abs=0.5)  # triangle: centroid to centroid
    assert first["overhaul_estimate"] == pytest.approx(1000.0 * 50.0, rel=0.01)
    assert out.read_text(encoding="utf-8").splitlines()[0] == "station,cut_usable,fill_bank,ordinate"
    sections.write_text("station,cut_area,fill_area\n0,1,0\n0,1,0\n", encoding="utf-8")
    assert haul.main([str(sections)]) == 2
    sections.write_text("sta,cut\n0,1\n", encoding="utf-8")
    assert haul.main([str(sections)]) == 2


def test_place_by_station_skew_crossfall_and_equations(tmp_path: Path) -> None:
    xml = tmp_path / "road.xml"
    xml.write_text(landxml_alignment(kink=False), encoding="utf-8")  # line east from sta 1000
    pts = tmp_path / "p.csv"
    pts.write_text(
        "id,station,offset,skew_deg,width,crossfall_pct\nA,1050,0,0,10,\nB,1050,0,30,10,\nC,1050,4,,,-2.5\n",
        encoding="utf-8",
    )
    out = tmp_path / "o.csv"
    assert station.main([str(xml), str(pts), "--output", str(out)]) == 0
    rows = {r["id"]: r for r in csv.DictReader(out.open(encoding="utf-8"))}
    a = rows["A"]  # square to an eastbound line: right end south, left end north
    assert (float(a["right_easting"]), float(a["right_northing"])) == pytest.approx((50.0, -5.0))
    assert (float(a["left_easting"]), float(a["left_northing"])) == pytest.approx((50.0, 5.0))
    b = rows["B"]  # skewed 30 degrees clockwise: the right end swings west
    assert float(b["right_easting"]) == pytest.approx(50 - 5 * math.sin(math.radians(30)), abs=1e-4)
    assert float(b["right_northing"]) == pytest.approx(-5 * math.cos(math.radians(30)), abs=1e-4)
    # station equation: displayed 2000 is internal 1050 (equation at internal 1040, ahead 1990)
    text = xml.read_text(encoding="utf-8").replace(
        "<CoordGeom>", '<StaEquation staInternal="1040" staAhead="1990" staBack="1040"/><CoordGeom>'
    )
    xml.write_text(text, encoding="utf-8")
    pts.write_text("id,station,offset\nD,2000,0\nE,1020,0\nF,1500,0\n", encoding="utf-8")
    assert station.main([str(xml), str(pts), "--output", str(out), "--station-equations"]) == 1
    rows = {r["id"]: r for r in csv.DictReader(out.open(encoding="utf-8"))}
    assert float(rows["D"]["internal_station"]) == pytest.approx(1050.0)
    assert float(rows["D"]["easting"]) == pytest.approx(50.0)
    assert float(rows["E"]["easting"]) == pytest.approx(20.0)
    assert "gap" in rows["F"]["error"]


def test_place_by_station_deck_z(tmp_path: Path) -> None:
    profile = (
        """<Profile name="P"><ProfAlign name="FG"><PVI>0 10</PVI><PVI>150 13</PVI></ProfAlign></Profile>"""
    )
    xml = write_landxml(tmp_path / "s.xml", spiral_alignment(), profile)
    pts = tmp_path / "p.csv"
    pts.write_text("id,station,offset\nA,50,4\nB,50,-4\n", encoding="utf-8")
    out = tmp_path / "o.csv"
    assert station.main([str(xml), str(pts), "--output", str(out), "--crossfall", "-2.5"]) == 0
    rows = {r["id"]: r for r in csv.DictReader(out.open(encoding="utf-8"))}
    assert float(rows["A"]["design_z"]) == pytest.approx(11.0)
    assert float(rows["A"]["deck_z"]) == pytest.approx(11.0 - 0.1) == float(rows["B"]["deck_z"])


def compare_files(tmp_path: Path, shift: float = 0.0) -> tuple[Path, Path]:
    """The same alignment as LandXML (map grid) and IFC (local, placed by IfcMapConversion)."""
    lx = write_landxml(
        tmp_path / "c.xml",
        """<Line><Start>2000 1000</Start><End>2000 1100</End></Line>
   <Spiral length="50" radiusStart="INF" radiusEnd="100" rot="ccw" spiType="clothoid">
     <Start>2000 1100</Start><End>2004.14810 1149.68840</End></Spiral>""",
        """<Profile name="P"><ProfAlign name="FG"><PVI>0 10</PVI><ParaCurve length="40">75 11.5</ParaCurve>
   <PVI>150 10</PVI></ProfAlign></Profile>""",
    )
    f = ifcopenshell.file(schema="IFC4X3_ADD2")
    add_units(f, mm=False, degrees=False)
    g = ifcopenshell.guid.new
    origin = f.createIfcAxis2Placement3D(f.createIfcCartesianPoint((0.0, 0.0, 0.0)))
    ctx = f.createIfcGeometricRepresentationContext(
        ContextType="Model", CoordinateSpaceDimension=3, Precision=1e-5, WorldCoordinateSystem=origin
    )
    f.by_type("IfcProject")[0].RepresentationContexts = [ctx]
    f.createIfcMapConversion(
        SourceCRS=ctx,
        TargetCRS=f.createIfcProjectedCRS(Name="EPSG:25832"),
        Eastings=1000.0 + shift,
        Northings=2000.0,
        OrthogonalHeight=0.0,
    )
    al = f.createIfcAlignment(GlobalId=g(), Name="ML")
    f.createIfcRelAggregates(GlobalId=g(), RelatingObject=f.by_type("IfcProject")[0], RelatedObjects=[al])

    def h(pt, d, r2, length, kind):
        return f.createIfcAlignmentSegment(
            GlobalId=g(),
            DesignParameters=f.createIfcAlignmentHorizontalSegment(
                StartPoint=f.createIfcCartesianPoint(pt),
                StartDirection=d,
                StartRadiusOfCurvature=0.0,
                EndRadiusOfCurvature=r2,
                SegmentLength=length,
                PredefinedType=kind,
            ),
        )

    def v(start, length, height, g1, g2, kind):
        return f.createIfcAlignmentSegment(
            GlobalId=g(),
            DesignParameters=f.createIfcAlignmentVerticalSegment(
                StartDistAlong=start,
                HorizontalLength=length,
                StartHeight=height,
                StartGradient=g1,
                EndGradient=g2,
                RadiusOfCurvature=-1000.0 if kind == "PARABOLICARC" else None,
                PredefinedType=kind,
            ),
        )

    hz = f.createIfcAlignmentHorizontal(GlobalId=g())
    vt = f.createIfcAlignmentVertical(GlobalId=g())
    hsegs = [
        h((0.0, 0.0), 0.0, 0.0, 100.0, "LINE"),
        h((100.0, 0.0), 0.0, 100.0, 50.0, "CLOTHOID"),
        h((149.68840, 4.14810), 0.25, 0.0, 0.0, "LINE"),
    ]
    vsegs = [
        v(0.0, 55.0, 10.0, 0.02, 0.02, "CONSTANTGRADIENT"),
        v(55.0, 40.0, 11.1, 0.02, -0.02, "PARABOLICARC"),
        v(95.0, 55.0, 11.1, -0.02, -0.02, "CONSTANTGRADIENT"),
        v(150.0, 0.0, 10.0, -0.02, -0.02, "CONSTANTGRADIENT"),
    ]
    f.createIfcRelNests(GlobalId=g(), RelatingObject=hz, RelatedObjects=hsegs)
    f.createIfcRelNests(GlobalId=g(), RelatingObject=vt, RelatedObjects=vsegs)
    f.createIfcRelNests(GlobalId=g(), RelatingObject=al, RelatedObjects=[hz, vt])
    ifc = tmp_path / f"c{shift}.ifc"
    f.write(str(ifc))
    return lx, ifc


def test_alignment_compare_landxml_and_ifc(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    lx, ifc = compare_files(tmp_path)
    assert cmp.main([str(lx), str(ifc), "--step", "5", "--format", "json"]) == 0, capsys.readouterr().out
    r = json.loads(capsys.readouterr().out)
    assert r["samples_compared"] >= 31 and r["ifc"]["map_conversion"] is True
    assert r["max"]["position"][0] < 1e-3 and r["max"]["elevation"][0] < 1e-6
    _, moved = compare_files(tmp_path, shift=0.05)
    assert cmp.main([str(lx), str(moved), "--format", "issues"]) == 1
    doc = json.loads(capsys.readouterr().out)
    assert [i["data"]["rule"] for i in doc["issues"]] == ["position"]
    assert cmp.main([str(lx), str(tmp_path / "none.ifc")]) == 2


def test_landxml_pi_curve_without_center_is_accepted(tmp_path: Path, capsys: pytest.CaptureFixture[str]):
    """LandXML 1.2 allows Start + PI + End without Center; both scripts must evaluate it."""
    xml = write_landxml(
        tmp_path / "pi.xml",
        """<Line length="100"><Start>2000 900</Start><End>2000 1000</End></Line>
   <Curve length="157.0796" radius="100" rot="ccw"><Start>2000 1000</Start>
     <PI>2000 1100</PI><End>2100 1100</End></Curve>
   <Line length="100"><Start>2100 1100</Start><End>2200 1100</End></Line>""",
    )
    assert lxa.main([str(xml), "--format", "json"]) == 0, capsys.readouterr().out
    capsys.readouterr()
    f = ifcopenshell.file(schema="IFC4X3_ADD2")
    add_units(f, mm=False, degrees=False)
    g = ifcopenshell.guid.new
    origin = f.createIfcAxis2Placement3D(f.createIfcCartesianPoint((0.0, 0.0, 0.0)))
    ctx = f.createIfcGeometricRepresentationContext(
        ContextType="Model", CoordinateSpaceDimension=3, Precision=1e-5, WorldCoordinateSystem=origin
    )
    f.by_type("IfcProject")[0].RepresentationContexts = [ctx]
    f.createIfcMapConversion(
        SourceCRS=ctx,
        TargetCRS=f.createIfcProjectedCRS(Name="EPSG:25832"),
        Eastings=900.0,
        Northings=2000.0,
        OrthogonalHeight=0.0,
    )
    al = f.createIfcAlignment(GlobalId=g(), Name="ML")
    f.createIfcRelAggregates(GlobalId=g(), RelatingObject=f.by_type("IfcProject")[0], RelatedObjects=[al])

    def h(pt, d, r1, r2, length, kind):
        return f.createIfcAlignmentSegment(
            GlobalId=g(),
            DesignParameters=f.createIfcAlignmentHorizontalSegment(
                StartPoint=f.createIfcCartesianPoint(pt),
                StartDirection=d,
                StartRadiusOfCurvature=r1,
                EndRadiusOfCurvature=r2,
                SegmentLength=length,
                PredefinedType=kind,
            ),
        )

    hz = f.createIfcAlignmentHorizontal(GlobalId=g())
    f.createIfcRelNests(
        GlobalId=g(),
        RelatingObject=hz,
        RelatedObjects=[
            h((0.0, 0.0), 0.0, 0.0, 0.0, 100.0, "LINE"),
            h((100.0, 0.0), 0.0, 100.0, 100.0, 157.0796, "CIRCULARARC"),
            h((200.0, 100.0), math.pi / 2, 0.0, 0.0, 100.0, "LINE"),
            h((200.0, 200.0), math.pi / 2, 0.0, 0.0, 0.0, "LINE"),
        ],
    )
    f.createIfcRelNests(GlobalId=g(), RelatingObject=al, RelatedObjects=[hz])
    ifc = tmp_path / "pi.ifc"
    f.write(str(ifc))
    assert cmp.main([str(xml), str(ifc), "--step", "10"]) == 0, capsys.readouterr().out
    capsys.readouterr()
    pts = tmp_path / "p.csv"
    pts.write_text("id,station,offset\nA,150,0\n", encoding="utf-8")
    out = tmp_path / "p-out.csv"
    assert station.main([str(xml), str(pts), "--output", str(out)]) == 0
    row = next(csv.DictReader(out.open(encoding="utf-8")))
    assert float(row["easting"]) == pytest.approx(1047.942, abs=0.01)
    assert float(row["northing"]) == pytest.approx(2012.242, abs=0.01)


def test_alignment_compare_reports_missing_profile(tmp_path: Path, capsys: pytest.CaptureFixture[str]):
    lx, ifc = compare_files(tmp_path)
    m = ifcopenshell.open(str(ifc))
    al = m.by_type("IfcAlignment")[0]
    for rel in list(al.IsNestedBy):
        rel.RelatedObjects = [o for o in rel.RelatedObjects if not o.is_a("IfcAlignmentVertical")]
    if al.Representation:
        for rep in al.Representation.Representations:
            rep.Items = [i for i in rep.Items if not i.is_a("IfcGradientCurve")]
    m.write(str(ifc))
    assert cmp.main([str(lx), str(ifc), "--format", "issues"]) == 1
    issues = json.loads(capsys.readouterr().out)["issues"]
    assert [i["data"]["rule"] for i in issues] == ["no-profile"]


def test_landxml_profile_finding_keys_are_unique(tmp_path: Path, capsys: pytest.CaptureFixture[str]):
    profile = """<Profile name="P"><ProfAlign name="prof">
      <PVI>0 10</PVI><ParaCurve length="50">100 20</ParaCurve>
      <PVI>200 10</PVI><ParaCurve length="50">300 20</ParaCurve>
      <PVI>400 10</PVI><ParaCurve length="50">500 20</ParaCurve>
      <PVI>600 10</PVI></ProfAlign></Profile>"""
    xml = write_landxml(tmp_path / "k.xml", "<Line><Start>0 0</Start><End>0 600</End></Line>", profile)
    assert lxa.main([str(xml), "--min-k-crest", "20", "--format", "issues"]) == 1
    issues = json.loads(capsys.readouterr().out)["issues"]
    assert len(issues) == 3 and len({i["data"]["key"] for i in issues}) == 3


def test_spiral_zero_radius_does_not_crash(tmp_path: Path, capsys: pytest.CaptureFixture[str]):
    xml = write_landxml(
        tmp_path / "zero.xml",
        """<Line length="100"><Start>0 0</Start><End>0 100</End></Line>
   <Spiral length="50" radiusStart="0" radiusEnd="100" rot="ccw">
     <Start>0 100</Start><PI>50 100</PI><End>50 150</End></Spiral>""",
    )
    assert lxa.main([str(xml), "--format", "json"]) in (0, 1)
    capsys.readouterr()
    pts = tmp_path / "p.csv"
    pts.write_text("id,station,offset\nA,125,0\n", encoding="utf-8")
    assert station.main([str(xml), str(pts)]) in (0, 1)


def test_ifc_alignment_alb012_mm_tolerance_and_missing_axis(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
):
    path = alignment_model(tmp_path / "mm.ifc", mm=True)
    m = ifcopenshell.open(str(path))
    arc = next(x for x in m.by_type("IfcAlignmentVerticalSegment") if x.PredefinedType == "PARABOLICARC")
    arc.RadiusOfCurvature = arc.RadiusOfCurvature + 0.5  # 0.5 mm: inside the 1 mm tolerance
    m.write(str(path))
    assert align.main([str(path)]) == 0
    capsys.readouterr()
    arc.RadiusOfCurvature = arc.RadiusOfCurvature + 2.0  # 2.5 mm: outside the 1 mm tolerance
    m.write(str(path))
    assert align.main([str(path), "--format", "json"]) == 1
    assert [f["rule"] for f in json.loads(capsys.readouterr().out)["findings"]] == ["vertical-radius"]

    import ifcopenshell.api.alignment as api

    f = ifcopenshell.file(schema="IFC4X3_ADD2")
    add_units(f, mm=False, degrees=False)
    origin = f.createIfcAxis2Placement3D(f.createIfcCartesianPoint((0.0, 0.0, 0.0)))
    ctx = f.createIfcGeometricRepresentationContext(
        ContextType="Model", CoordinateSpaceDimension=3, Precision=1e-5, WorldCoordinateSystem=origin
    )
    f.by_type("IfcProject")[0].RepresentationContexts = [ctx]
    api.create_by_pi_method(
        f, "PI", [(0.0, 0.0), (1000.0, 0.0)], [], [(0.0, 100.0), (500.0, 110.0), (1000.0, 105.0)], [80.0]
    )
    al = f.by_type("IfcAlignment")[0]
    al.Representation.Representations = [
        r for r in al.Representation.Representations if r.RepresentationIdentifier != "Axis"
    ]
    path = tmp_path / "no-axis.ifc"
    f.write(str(path))
    assert align.main([str(path), "--format", "issues"]) == 1
    issues = json.loads(capsys.readouterr().out)["issues"]
    # ALB021 compares curve types only; the Axis comes from the IFC 4.3 concept templates
    assert [(i["data"]["rule"], i["data"]["rule_id"]) for i in issues] == [
        ("no-axis", "IFC 4.3 concept template")
    ]


def test_georef_geographic_offsets_compare_in_metres(tmp_path: Path, capsys: pytest.CaptureFixture[str]):
    a = georef_rigid(tmp_path / "a.ifc", geographic=True)
    b = georef_rigid(tmp_path / "b.ifc", geographic=True)
    assert georef.main([str(a), str(b)]) == 0
    capsys.readouterr()
    m = ifcopenshell.open(str(b))
    op = m.by_type("IfcRigidOperation")[0]
    op.FirstCoordinate = m.createIfcPlaneAngleMeasure(op.FirstCoordinate.wrappedValue + 0.00005)
    m.write(str(b))
    assert georef.main([str(a), str(b), "--format", "json"]) == 1
    findings = json.loads(capsys.readouterr().out)["findings"]
    assert [f["rule"] for f in findings] == ["offset-mismatch"]
    assert "approx from degrees" in findings[0]["detail"]


def test_crs_probe_factors() -> None:
    # Elevation factor R / (R + h): 100 m above the ellipsoid shortens grid distances by ~15.7 mm/km.
    r = probe.gaussian_radius(51.5)
    assert 6.37e6 < r < 6.40e6
    elev = probe.elevation_factor(100.0, r)
    assert (1 - elev) * 1e6 == pytest.approx(100.0 / r * 1e6, rel=1e-3)
    assert probe.combined_factor(0.9996, elev) == pytest.approx(0.9996 * elev)


def test_crs_probe_with_pyproj(capsys: pytest.CaptureFixture[str]) -> None:
    pytest.importorskip("pyproj")
    assert probe.main(["EPSG:25832", "--origin", "500000", "5600000", "--format", "json"]) == 0
    r = json.loads(capsys.readouterr().out)
    assert r["origin"]["point_scale_factor"] == pytest.approx(0.9996, abs=1e-6)
    assert probe.main(["EPSG:999999"]) == 1
    assert "crs-unknown" in capsys.readouterr().out


def test_civil_output_path_errors_return_two(tmp_path: Path, capsys: pytest.CaptureFixture[str]):
    blocker = tmp_path / "file"
    blocker.write_text("x", encoding="utf-8")
    xml = (
        '<LandXML xmlns="http://www.landxml.org/schema/LandXML-1.2"><Surfaces>'
        + plane_surface("EG", lambda e, n: 10.0)
        + plane_surface("FG", lambda e, n: 11.0)
        + "</Surfaces></LandXML>"
    )
    site = tmp_path / "site.xml"
    site.write_text(xml, encoding="utf-8")
    assert (
        cutfill.main(
            [
                str(site),
                str(site),
                "--existing-surface",
                "EG",
                "--design-surface",
                "FG",
                "--grid-csv",
                str(blocker / "cells.csv"),
            ]
        )
        == 2
    )
    assert "cannot write" in capsys.readouterr().err
    sections = tmp_path / "s.csv"
    sections.write_text("station,cut_area,fill_area\n0,10,0\n100,0,10\n", encoding="utf-8")
    assert haul.main([str(sections), "--output", str(blocker / "ordinates.csv")]) == 2
    assert "cannot write" in capsys.readouterr().err
    lx, ifc = compare_files(tmp_path)
    assert cmp.main([str(lx), str(ifc), "--output", str(blocker / "samples.csv")]) == 2
    assert "cannot write" in capsys.readouterr().err
    road = write_landxml(tmp_path / "r.xml", "<Line><Start>0 0</Start><End>100 0</End></Line>")
    pts = tmp_path / "p.csv"
    pts.write_text("id,station,offset\nA,50,0\n", encoding="utf-8")
    assert station.main([str(road), str(pts), "--output", str(blocker / "out.csv")]) == 2
    assert "cannot write" in capsys.readouterr().err
