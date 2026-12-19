"""Edge cases for the civil plugin: zeros, missing attributes, partial data, odd units."""

from __future__ import annotations

import csv
import json
import math
from pathlib import Path

import ifcopenshell
import pytest
from conftest import load_script
from test_civil import (
    add_units,
    alignment_model,
    compare_files,
    georef_rigid,
    georeferenced_in,
    plane_surface,
    write_landxml,
)

align = load_script("plugins/civil/skills/ifc-infrastructure/scripts/ifc_alignment_info.py")
georef = load_script("plugins/civil/skills/gis-bim/scripts/georef_check.py")
probe = load_script("plugins/civil/skills/gis-bim/scripts/crs_probe.py")
lxa = load_script("plugins/civil/skills/alignment-corridor/scripts/landxml_alignment.py")
cmp = load_script("plugins/civil/skills/alignment-corridor/scripts/alignment_compare.py")
cutfill = load_script("plugins/civil/skills/earthworks/scripts/cut_fill.py")
haul = load_script("plugins/civil/skills/earthworks/scripts/mass_haul.py")
station = load_script("plugins/civil/skills/bridge-bim/scripts/place_by_station.py")

US_FT = 1200 / 3937
LINE200 = "<Line><Start>0 0</Start><End>0 200</End></Line>"


def run(module, capsys, *args) -> tuple[int, dict]:
    code = module.main([*map(str, args), "--format", "json"])
    return code, json.loads(capsys.readouterr().out)


def rules(report: dict, key: str = "findings") -> list[str]:
    return sorted(f["rule"] for f in report[key])


def profile(*items: str) -> str:
    return f'<Profile name="P"><ProfAlign name="FG">{"".join(items)}</ProfAlign></Profile>'


# --------------------------------------------------------------------------- rotation of exactly 90 deg
def test_rotation_of_90_degrees_is_not_read_as_45(sample_ifc: Path, tmp_path: Path, capsys) -> None:
    path = georeferenced_in(sample_ifc, tmp_path / "r.ifc", 580_000.0, None)
    m = ifcopenshell.open(str(path))
    op = m.by_type("IfcMapConversion")[0]
    for abscissa, ordinate, expected in ((0.0, 1.0, 90.0), (0.0, -1.0, -90.0), (-1.0, 0.0, 180.0)):
        op.XAxisAbscissa, op.XAxisOrdinate = abscissa, ordinate
        m.write(str(path))
        _, r = run(georef, capsys, path)
        assert r["files"][0]["map_conversion"]["rotation_deg"] == expected
    op.XAxisAbscissa = op.XAxisOrdinate = None  # optional: no rotation
    m.write(str(path))
    assert run(georef, capsys, path)[1]["files"][0]["map_conversion"]["rotation_deg"] == 0.0
    op.XAxisAbscissa = op.XAxisOrdinate = 0.0  # a zero vector has no direction
    m.write(str(path))
    code, r = run(georef, capsys, path)
    assert code == 1 and "rotation-undefined" in rules(r)


def test_compare_applies_a_90_degree_map_rotation(tmp_path: Path, capsys) -> None:
    _, ifc = compare_files(tmp_path)
    m = ifcopenshell.open(str(ifc))
    op = m.by_type("IfcMapConversion")[0]
    op.XAxisAbscissa, op.XAxisOrdinate = 0.0, 1.0
    m.write(str(ifc))
    # local (x, y) turned 90 deg ccw about E 1000, N 2000: E = 1000 - y, N = 2000 + x
    lx = write_landxml(
        tmp_path / "north.xml",
        """<Line><Start>2000 1000</Start><End>2100 1000</End></Line>
   <Spiral length="50" radiusStart="INF" radiusEnd="100" rot="ccw" spiType="clothoid">
     <Start>2100 1000</Start><End>2149.68840 995.85190</End></Spiral>""",
        profile("<PVI>0 10</PVI>", '<ParaCurve length="40">75 11.5</ParaCurve>', "<PVI>150 10</PVI>"),
    )
    code, r = run(cmp, capsys, lx, ifc)
    assert code == 0, r["findings"]
    assert r["max"]["position"][0] < 1e-3 and r["max"]["direction"][0] < 1e-6


def test_georef_scale_zero_is_not_one(sample_ifc: Path, tmp_path: Path, capsys) -> None:
    path = georeferenced_in(sample_ifc, tmp_path / "s.ifc", 580_000.0, None)
    m = ifcopenshell.open(str(path))
    m.by_type("IfcMapConversion")[0].Scale = 0.0
    m.write(str(path))
    code, r = run(georef, capsys, path)
    assert code == 1 and rules(r) == ["unit-scale"]


def ifc2x3_georef(path: Path, conversion: dict, crs: dict) -> Path:
    f = ifcopenshell.file(schema="IFC2X3")
    add = ifcopenshell.guid.new
    metre = f.createIfcSIUnit(UnitType="LENGTHUNIT", Name="METRE")
    person = f.createIfcPersonAndOrganization(f.createIfcPerson(), f.createIfcOrganization(Name="o"))
    app = f.createIfcApplication(person.TheOrganization, "1", "app", "app")
    owner = f.createIfcOwnerHistory(person, app, None, "ADDED", None, None, None, 0)
    project = f.createIfcProject(add(), owner, "P", UnitsInContext=f.createIfcUnitAssignment([metre]))
    site = f.createIfcSite(GlobalId=add(), OwnerHistory=owner, CompositionType="ELEMENT")
    f.createIfcRelAggregates(
        GlobalId=add(), OwnerHistory=owner, RelatingObject=project, RelatedObjects=[site]
    )
    for name, values in (("ePSet_MapConversion", conversion), ("ePSet_ProjectedCRS", crs)):
        props = [
            f.createIfcPropertySingleValue(
                k, None, f.createIfcLabel(v) if isinstance(v, str) else f.createIfcReal(v)
            )
            for k, v in values.items()
        ]
        pset = f.createIfcPropertySet(add(), owner, name, None, props)
        f.createIfcRelDefinesByProperties(add(), owner, None, None, [site], pset)
    f.write(str(path))
    return path


def test_georef_ifc2x3_psets_with_zero_text_and_missing_values(tmp_path: Path, capsys) -> None:
    crs = {"Name": "EPSG:25832", "MapUnit": "METRE"}
    good = {"Eastings": "500000.5", "Northings": 5.0e6, "XAxisAbscissa": 0.0, "XAxisOrdinate": 1.0}
    a = ifc2x3_georef(tmp_path / "a.ifc", good, crs)  # Eastings written as text
    b = ifc2x3_georef(tmp_path / "b.ifc", {**good, "Eastings": 500000.5}, crs)
    code, r = run(georef, capsys, a, b)
    assert code == 0 and r["files"][0]["map_conversion"]["rotation_deg"] == 90.0
    c = ifc2x3_georef(tmp_path / "c.ifc", {"Northings": 5.0e6}, {**crs, "MapUnit": "furlong"})
    code, r = run(georef, capsys, c)
    assert code == 1 and rules(r) == ["map-unit-unknown", "missing-offset"]
    bad = ifc2x3_georef(tmp_path / "d.ifc", {**good, "Eastings": "approx. 500 km"}, crs)
    assert georef.main([str(bad)]) == 2


def test_grf001_compares_values_not_instances(tmp_path: Path, capsys) -> None:
    # One operation has one SourceCRS, so two contexts always carry two instances.
    path = georef_rigid(tmp_path / "two.ifc", contexts=2, shared=False)
    code, r = run(georef, capsys, path)
    assert code == 0, r["findings"]
    m = ifcopenshell.open(str(path))
    m.by_type("IfcRigidOperation")[1].Height = 101.0
    m.write(str(path))
    code, r = run(georef, capsys, path)
    assert code == 1 and rules(r) == ["context-operations"]


def test_georef_reports_different_vertical_datums(sample_ifc: Path, tmp_path: Path, capsys) -> None:
    def model(name: str, vertical: str | None, geodetic: str | None = "EPSG:6258") -> Path:
        path = georeferenced_in(sample_ifc, tmp_path / name, 580_000.0, None)
        m = ifcopenshell.open(str(path))
        crs = m.by_type("IfcProjectedCRS")[0]
        crs.VerticalDatum, crs.GeodeticDatum = vertical, geodetic
        m.write(str(path))
        return path

    a = model("a.ifc", "EPSG:5783")
    code, r = run(georef, capsys, a, model("b.ifc", "EPSG:7837"))
    assert code == 1 and rules(r) == ["vertical-datum-mismatch"]
    assert "EPSG:7837" in r["findings"][0]["detail"] and "EPSG:5783" in r["findings"][0]["detail"]
    code, r = run(georef, capsys, a, model("c.ifc", None))
    assert code == 0 and rules(r, "warnings") == ["vertical-datum-missing"]
    code, r = run(georef, capsys, a, model("same.ifc", "epsg:5783 "))
    assert code == 0 and not r["warnings"]
    code, r = run(georef, capsys, a, model("g.ifc", "EPSG:5783", "EPSG:6326"))
    assert code == 1 and rules(r) == ["geodetic-datum-mismatch"]
    # a datum name against a code: the shared EPSG CRS code settles it, so only a warning
    code, r = run(georef, capsys, a, model("n.ifc", "EPSG:5783", "ETRS89"))
    assert code == 0 and rules(r, "warnings") == ["geodetic-datum-text"]


# --------------------------------------------------------------------------- crs_probe
def test_crs_probe_site_distance_in_metres_for_a_foot_crs(capsys) -> None:
    pyproj = pytest.importorskip("pyproj")
    crs = pyproj.CRS("EPSG:2263")  # US survey feet
    to_geo = pyproj.Transformer.from_crs(crs, crs.geodetic_crs, always_xy=True)
    lon, lat = to_geo.transform(985_000 + 112.95, 200_000)
    args = ["EPSG:2263", "--origin", "985000", "200000", "--site-lat", lat, "--site-lon", lon]
    code, r = run(probe, capsys, *args)
    assert code == 0, r["findings"]
    assert r["site"]["distance_m"] == pytest.approx(112.95 * US_FT, abs=2e-3)  # 34.427 m, not 112.95
    code, r = run(probe, capsys, *args, "--site-tolerance", 30)
    assert code == 1 and rules(r) == ["site-offset"]


def test_crs_probe_non_conformal_and_distorted_crs(capsys) -> None:
    pytest.importorskip("pyproj")
    # ETRS89 LAEA (equal area): the scales along the meridian and the parallel multiply to 1
    code, r = run(probe, capsys, "EPSG:3035", "--origin", 4_000_000, 2_500_000)
    o = r["origin"]
    assert o["point_scale_factor"] is None and o["combined_scale_factor"] is None
    assert any("not conformal" in w for w in r["warnings"])
    assert o["meridional_scale"] * o["parallel_scale"] == pytest.approx(1.0, abs=1e-5)
    assert probe.main(["EPSG:3035", "--origin", "4000000", "2500000"]) == 0  # the table prints too
    assert "parallel" in capsys.readouterr().out
    # Web Mercator at 50 deg north (y = 6 446 275.841): scale 1 / cos 50 = 1.55572
    code, r = run(probe, capsys, "EPSG:3857", "--origin", 0, 6_446_275.841)
    assert code == 1 and rules(r) == ["scale-distortion"]
    assert r["origin"]["parallel_scale"] == pytest.approx(1.55572, abs=1e-5)
    code, r = run(probe, capsys, "EPSG:25832", "--origin", 500_000, 5_600_000)
    assert code == 0 and r["origin"]["point_scale_factor"] == pytest.approx(0.9996, abs=1e-9)


def test_crs_probe_incomplete_site_and_sphere(capsys) -> None:
    pytest.importorskip("pyproj")
    assert probe.main(["EPSG:25832", "--origin", "500000", "5600000", "--site-lat", "50.5"]) == 2
    capsys.readouterr()
    _, r = run(probe, capsys, "EPSG:25832", "--site-lat", 50.5, "--site-lon", 9.0)
    assert any("--site-lat" in w for w in r["warnings"])
    assert probe.gaussian_radius(45.0, 6_370_997.0, 0.0) == pytest.approx(6_370_997.0)  # a sphere


# --------------------------------------------------------------------------- LandXML horizontal
def test_min_radius_uses_the_geometry(tmp_path: Path, capsys) -> None:
    def curve(attrs: str, centre: str = "<Center>100 100</Center>") -> Path:
        geom = f'<Curve rot="ccw" {attrs}><Start>0 100</Start>{centre}<End>100 200</End></Curve>'
        return write_landxml(tmp_path / "c.xml", geom)

    arc = f'length="{50 * math.pi:.4f}"'  # quarter circle, R 100
    code, r = run(lxa, capsys, curve(arc), "--min-radius", 250)
    assert code == 1 and rules(r) == ["min-radius"]
    assert r["alignments"][0]["elements"][0]["radius"] == 100.0
    code, r = run(lxa, capsys, curve(f'{arc} radius="500"'), "--min-radius", 250)
    assert code == 1 and rules(r) == ["min-radius", "radius-mismatch"]
    # by PI: tangent 100, deflection 90 deg -> R 100
    code, r = run(lxa, capsys, curve(f'{arc} radius="500"', "<PI>0 200</PI>"), "--min-radius", 250)
    assert code == 1 and rules(r) == ["min-radius", "radius-mismatch"]
    code, r = run(lxa, capsys, curve(f'{arc} radius="100.0004"'), "--min-radius", 100)
    assert code == 0  # coordinate rounding
    code, r = run(lxa, capsys, curve(arc, ""), "--min-radius", 250)
    assert code == 1 and "no-radius" in rules(r)


def test_declared_lengths_are_checked_against_the_geometry(tmp_path: Path, capsys) -> None:
    geom = """<Line length="500"><Start>0 0</Start><End>0 100</End></Line>
   <Curve rot="ccw" radius="100" length="{}"><Start>0 100</Start><Center>100 100</Center>
   <End>100 200</End></Curve>"""
    xml = write_landxml(tmp_path / "l.xml", geom.format("200"))
    code, r = run(lxa, capsys, xml)
    assert code == 1 and rules(r) == ["length-mismatch", "length-mismatch"]
    a = r["alignments"][0]
    assert a["elements"][1]["station"] == 100.0  # the geometry, not the declared 500
    assert a["length"] == pytest.approx(100 + 50 * math.pi, abs=1e-3)
    pts = tmp_path / "p.csv"
    pts.write_text("id,station,offset\nA,50,0\n", encoding="utf-8")
    assert station.main([str(xml), str(pts)]) == 2
    assert "length" in capsys.readouterr().err
    assert cmp.main([str(xml), str(compare_files(tmp_path)[1])]) == 2


def test_alignment_without_geometry_is_a_finding(tmp_path: Path, capsys) -> None:
    empty = tmp_path / "e.xml"
    empty.write_text('<LandXML xmlns="http://www.landxml.org/schema/LandXML-1.2"/>', encoding="utf-8")
    code, r = run(lxa, capsys, empty)
    assert code == 1 and rules(r) == ["no-alignment"]
    hollow = write_landxml(tmp_path / "h.xml", "")
    code, r = run(lxa, capsys, hollow)
    assert code == 1 and rules(r) == ["no-geometry"]
    assert cmp.main([str(hollow), str(compare_files(tmp_path)[1])]) == 2


def test_irregular_line_is_not_skipped_silently(tmp_path: Path, capsys) -> None:
    chain = "<IrregularLine><Start>0 200</Start><End>0 250</End></IrregularLine>"
    xml = write_landxml(tmp_path / "i.xml", LINE200 + chain)
    code, r = run(lxa, capsys, xml)
    assert code == 1 and rules(r) == ["unsupported-element"]
    pts = tmp_path / "p.csv"
    pts.write_text("id,station,offset\nA,50,0\n", encoding="utf-8")
    assert station.main([str(xml), str(pts)]) == 2
    assert cmp.main([str(xml), str(compare_files(tmp_path)[1])]) == 2


def test_us_survey_foot_as_the_schema_spells_it(tmp_path: Path, capsys) -> None:
    xml = write_landxml(tmp_path / "u.xml", LINE200)
    text = xml.read_text(encoding="utf-8").replace('"meter"', '"USSurveyFoot"')
    xml.write_text(text, encoding="utf-8")
    code, r = run(lxa, capsys, xml)
    assert code == 0 and r["alignments"][0]["length_m"] == pytest.approx(200 * US_FT, abs=1e-4)
    assert cmp.read_landxml(xml, None)["length"] == pytest.approx(200 * US_FT)
    site = tmp_path / "s.xml"
    site.write_text(
        '<LandXML><Units><Imperial linearUnit="USSurveyFoot"/></Units><Surfaces>'
        + plane_surface("EG", lambda e, n: 10.0)
        + plane_surface("FG", lambda e, n: 11.0)
        + "</Surfaces></LandXML>",
        encoding="utf-8",
    )
    names = ["--existing-surface", "EG", "--design-surface", "FG"]
    code, r = run(cutfill, capsys, site, site, *names)  # 10 x 10 x 1 ft
    assert code == 0 and r["fill_compacted_m3"] == pytest.approx(100 * US_FT**3, abs=1e-3)
    site.write_text(site.read_text(encoding="utf-8").replace("USSurveyFoot", "cubit"), encoding="utf-8")
    assert cutfill.main([str(site), str(site), *names]) == 2
    xml.write_text(text.replace("USSurveyFoot", "cubit"), encoding="utf-8")
    code, r = run(lxa, capsys, xml)
    assert code == 1 and rules(r) == ["unknown-unit"]


# --------------------------------------------------------------------------- LandXML vertical
def test_unsymmetrical_curve_uses_the_sharper_branch(tmp_path: Path, capsys) -> None:
    # A = 4 %, l1 40, l2 80, L 120: K_in = L l1 / (A l2) = 15, K_out = L l2 / (A l1) = 60, L / A = 30
    prof = profile(
        "<PVI>0 10</PVI>",
        '<UnsymParaCurve lengthIn="40" lengthOut="80">100 12</UnsymParaCurve>',
        "<PVI>200 10</PVI>",
    )
    xml = write_landxml(tmp_path / "u.xml", LINE200, prof)
    code, r = run(lxa, capsys, xml, "--min-k-crest", 25)
    assert code == 1 and rules(r) == ["min-k-crest"]
    assert r["alignments"][0]["profiles"][0]["curves"][0]["K"] == 15.0
    assert run(lxa, capsys, xml, "--min-k-crest", 15)[0] == 0


def test_duplicate_pvi_stations(tmp_path: Path, capsys) -> None:
    prof = profile("<PVI>0 10</PVI>", "<PVI>100 12</PVI>", "<PVI>100 13</PVI>", "<PVI>200 10</PVI>")
    xml = write_landxml(tmp_path / "d.xml", LINE200, prof)
    code, r = run(lxa, capsys, xml)
    assert code == 1 and rules(r) == ["duplicate-pvi"]
    pts = tmp_path / "p.csv"
    pts.write_text("id,station,offset\nA,50,0\n", encoding="utf-8")
    assert station.main([str(xml), str(pts)]) == 2
    assert "PVI" in capsys.readouterr().err
    assert cmp.main([str(xml), str(compare_files(tmp_path)[1])]) == 2
    assert "PVI" in capsys.readouterr().err


def test_vertical_curve_without_length(tmp_path: Path, capsys) -> None:
    prof = profile("<PVI>0 10</PVI>", "<ParaCurve>100 12</ParaCurve>", "<PVI>200 10</PVI>")
    xml = write_landxml(tmp_path / "n.xml", LINE200, prof)
    code, r = run(lxa, capsys, xml, "--min-k-crest", 25)
    assert code == 1 and rules(r) == ["no-curve-length"]
    pts = tmp_path / "p.csv"
    pts.write_text("id,station,offset\nA,100,0\n", encoding="utf-8")
    assert station.main([str(xml), str(pts)]) == 2


def test_compare_reports_a_profile_that_covers_part_of_the_alignment(tmp_path: Path, capsys) -> None:
    lx, ifc = compare_files(tmp_path)
    m = ifcopenshell.open(str(ifc))
    vertical = m.by_type("IfcAlignmentVertical")[0]
    rel = vertical.IsNestedBy[0]
    rel.RelatedObjects = rel.RelatedObjects[:1]  # only the first gradient, 0 to 55 m
    m.write(str(ifc))
    code, r = run(cmp, capsys, lx, ifc)
    assert code == 1 and rules(r) == ["profile-coverage"]
    assert "IFC" in r["findings"][0]["detail"] and "55.000 to 150.000" in r["findings"][0]["detail"]
    assert r["max"]["elevation"][0] == pytest.approx(0.0, abs=1e-9)


def test_decreasing_station_equation(tmp_path: Path, capsys) -> None:
    # Internal 100 is displayed as 1000; stations then fall: internal 150 = displayed 950.
    eq = '<StaEquation staInternal="100" staAhead="1000" staBack="100" staIncrement="decreasing"/>'
    geom = (
        """<Line><Start>0 0</Start><End>0 150</End></Line><Line><Start>0 150</Start><End>0 200</End></Line>"""
    )
    xml = write_landxml(tmp_path / "q.xml", geom, eq)
    code, r = run(lxa, capsys, xml)
    assert code == 0 and [e["station"] for e in r["alignments"][0]["elements"]] == [0.0, 950.0]
    pts, out = tmp_path / "p.csv", tmp_path / "o.csv"
    pts.write_text("id,station,offset\nA,950,0\nB,50,0\n", encoding="utf-8")
    assert station.main([str(xml), str(pts), "--station-equations", "--output", str(out)]) == 0
    rows = list(csv.DictReader(out.open(encoding="utf-8")))
    assert [float(x["easting"]) for x in rows] == [150.0, 50.0]


def test_every_full_superelevation_is_checked(tmp_path: Path, capsys) -> None:
    se = """<Superelevation staStart="0" staEnd="200">
   <BeginRunoffSta>0</BeginRunoffSta><FullSuperSta>50</FullSuperSta><FullSuperelev>4</FullSuperelev>
   <BeginRunoffSta>100</BeginRunoffSta><FullSuperSta>120</FullSuperSta><FullSuperelev>-9</FullSuperelev>
   </Superelevation>"""
    xml = write_landxml(tmp_path / "se.xml", LINE200, se)
    code, r = run(lxa, capsys, xml, "--max-superelevation", 7, "--min-runoff", 40)
    assert code == 1 and rules(r) == ["max-superelevation", "short-runoff"]
    block = r["alignments"][0]["superelevation"][0]
    assert block["full_superelevation_percent"] == -9.0 and block["runoff_length"] == 20.0


def test_place_by_station_rejects_nan(tmp_path: Path, capsys) -> None:
    xml = write_landxml(tmp_path / "x.xml", LINE200)
    pts = tmp_path / "p.csv"
    pts.write_text("id,station,offset\nA,50,nan\n", encoding="utf-8")
    assert station.main([str(xml), str(pts)]) == 1


# --------------------------------------------------------------------------- mass haul
def rows_of(*ordinates: float, step: float = 100.0) -> list[dict]:
    return [{"station": i * step, "ordinate": y} for i, y in enumerate(ordinates)]


def test_mass_haul_does_not_haul_an_unbalanced_stretch(tmp_path: Path, capsys) -> None:
    sections = tmp_path / "s.csv"
    sections.write_text("station,cut_area,fill_area\n0,10,0\n100,10,0\n200,10,0\n", encoding="utf-8")
    code, r = run(haul, capsys, sections, "--free-haul", 50)
    assert code == 0 and r["final_ordinate"] == 2000.0
    (part,) = r["stretches"]
    assert part["balanced"] is False and part["unbalanced_volume"] == 2000.0
    assert part["volume"] is None and part["overhaul_estimate"] is None
    assert haul.main([str(sections), "--free-haul", "50"]) == 0
    assert "unbalanced" in capsys.readouterr().out


def test_mass_haul_volume_of_a_stretch_with_two_peaks() -> None:
    # moved: 100 up + 50 up again = 150; haul = 5000 + 7500 + 7500 + 5000 = 25 000; average 166.667
    points, parts = haul.stretches(rows_of(0, 100, 50, 100, 0), 100.0)
    (p,) = parts
    assert (p["volume"], p["haul"], p["average_haul"]) == (150.0, 25_000.0, 166.667)
    assert p["overhaul_estimate"] == pytest.approx(10_000.0)  # 150 x 66.667
    # the mirrored curve moves the same volume back
    (q,) = haul.stretches(rows_of(0, -100, -50, -100, 0), 100.0)[1]
    assert q["direction"] == "back" and q["volume"] == 150.0 and q["haul"] == 25_000.0


def test_mass_haul_crossing_and_flat_parts() -> None:
    assert haul.stretches(rows_of(0, 0, 0), None) == ([], [])  # no work: no balance point
    # 0 -> 100 -> -100 crosses zero at 150: forward 0-150 balanced, then 150-300 with 100 to import
    points, parts = haul.stretches(rows_of(0, 100, -100, -100), None)
    assert points == [150.0]
    assert [(p["from"], p["to"], p["balanced"]) for p in parts] == [(0, 150, True), (150, 300, False)]
    assert parts[0]["volume"] == 100.0 and parts[0]["haul"] == 7500.0
    assert parts[1]["unbalanced_volume"] == -100.0
    # flat at zero between two stretches
    points, parts = haul.stretches(rows_of(0, 10, 0, 0, 10, 0), None)
    assert [(p["from"], p["to"]) for p in parts] == [(0, 200), (300, 500)]


def test_mass_haul_rounding_residue_is_balanced(tmp_path: Path, capsys) -> None:
    sections = tmp_path / "s.csv"
    # cut 0.1 + 0.1 + 0.1, fill 0.15 + 0.15: the float sum leaves 5.6e-17
    rows = haul.mass_haul([(0, 0.2, 0), (1, 0, 0), (2, 0.2, 0), (3, 0, 0), (4, 0, 0.3), (5, 0, 0)])
    assert rows[-1]["ordinate"] == 0.0
    sections.write_text("station,cut_area,fill_area\n,10,0\n100,10,0\n", encoding="utf-8")
    assert haul.main([str(sections)]) == 2  # a blank station is not station 0
    sections.write_text("station,cut_area,fill_area\n0,nan,0\n100,10,0\n", encoding="utf-8")
    assert haul.main([str(sections)]) == 2
    sections.write_text("station,cut_area,fill_area\n0,,0\n100,10,0\n", encoding="utf-8")
    assert haul.main([str(sections)]) == 0
    assert "blank" in capsys.readouterr().err


# --------------------------------------------------------------------------- cut and fill
def test_cut_fill_boundary_outside_the_surfaces(tmp_path: Path, capsys) -> None:
    site = tmp_path / "s.xml"
    site.write_text(
        '<LandXML><Units><Metric linearUnit="meter"/></Units><Surfaces>'
        + plane_surface("EG", lambda e, n: 10.0)
        + plane_surface("FG", lambda e, n: 11.0)
        + "</Surfaces></LandXML>",
        encoding="utf-8",
    )
    args = [site, site, "--existing-surface", "EG", "--design-surface", "FG", "--boundary"]
    big = tmp_path / "big.csv"  # 20 x 20 m around 10 x 10 m surfaces: 25 % covered
    big.write_text("easting,northing\n0,0\n20,0\n20,20\n0,20\n", encoding="utf-8")
    code, r = run(cutfill, capsys, *args, big)
    assert code == 1 and r["boundary_coverage_percent"] == pytest.approx(25.0, abs=0.5)
    assert cutfill.main([*map(str, args), str(big)]) == 1
    assert "covers only 25" in capsys.readouterr().err
    inner = tmp_path / "in.csv"
    inner.write_text("0,0\n10,0\n10,10\n0,10\n", encoding="utf-8")
    code, r = run(cutfill, capsys, *args, inner)
    assert code == 0 and r["boundary_coverage_percent"] == 100.0
    inner.write_text("easting,northing\n1O,0\n0,0\n10,0\n10,10\n0,10\n", encoding="utf-8")
    assert cutfill.main([*map(str, args), str(inner)]) == 2  # letter O in the first vertex


# --------------------------------------------------------------------------- IFC alignment rules
def test_alb012_below_1mm_is_information_in_a_mm_file(tmp_path: Path, capsys) -> None:
    path = alignment_model(tmp_path / "mm.ifc", mm=True)
    code, r = run(align, capsys, path)
    assert code == 0 and "vertical-radius-service" not in rules(r, "info")
    m = ifcopenshell.open(str(path))
    arc = next(x for x in m.by_type("IfcAlignmentVerticalSegment") if x.PredefinedType == "PARABOLICARC")
    arc.RadiusOfCurvature += 0.5  # 0.5 mm: 500 times the service's 1e-3 model units
    m.write(str(path))
    code, r = run(align, capsys, path)
    assert code == 0 and "vertical-radius-service" in rules(r, "info")
    arc.EndGradient = arc.StartGradient  # the rule divides by zero
    m.write(str(path))
    _, r = run(align, capsys, path)
    assert "vertical-radius-service" in rules(r, "info")


def represented(path: Path, edit) -> Path:
    import ifcopenshell.api.alignment as api

    f = ifcopenshell.file(schema="IFC4X3_ADD2")
    add_units(f, mm=False, degrees=False)
    origin = f.createIfcAxis2Placement3D(f.createIfcCartesianPoint((0.0, 0.0, 0.0)))
    ctx = f.createIfcGeometricRepresentationContext(
        ContextType="Model", CoordinateSpaceDimension=3, Precision=1e-5, WorldCoordinateSystem=origin
    )
    f.by_type("IfcProject")[0].RepresentationContexts = [ctx]
    vertical = [(0.0, 100.0), (500.0, 110.0), (1000.0, 105.0)]
    api.create_by_pi_method(f, "PI", [(0.0, 0.0), (1000.0, 0.0)], [], vertical, [80.0])
    edit(
        f,
        {r.RepresentationIdentifier: r for r in f.by_type("IfcAlignment")[0].Representation.Representations},
    )
    f.write(str(path))
    return path


def test_alb021_is_about_curve_types_only(tmp_path: Path, capsys) -> None:
    def axis_only(f, reps):
        f.by_type("IfcAlignment")[0].Representation.Representations = [reps["Axis"]]

    code, r = run(align, capsys, represented(tmp_path / "axis.ifc", axis_only))
    assert code == 0, r["findings"]
    assert "representation-template" in rules(r, "info")

    def wrong_type(f, reps):
        reps["Axis"].RepresentationType = "Curve2D"  # IfcGradientCurve is not a Curve2D item

    code, r = run(align, capsys, represented(tmp_path / "type.ifc", wrong_type))
    assert code == 1 and [f["rule_id"] for f in r["findings"]] == ["ALS005"]

    def composite_axis(f, reps):
        reps["Axis"].Items, reps["Axis"].RepresentationType = reps["FootPrint"].Items, "Curve2D"

    code, r = run(align, capsys, represented(tmp_path / "comp.ifc", composite_axis))
    assert code == 1 and "ALB021" in [f["rule_id"] for f in r["findings"]]

    def no_vertical(f, reps):
        rel = f.by_type("IfcAlignment")[0].IsNestedBy[0]
        f.remove(f.by_type("IfcAlignmentVertical")[0])
        assert rel

    code, r = run(align, capsys, represented(tmp_path / "noV.ifc", no_vertical))
    assert code == 1 and "ALB021" in [f.get("rule_id") for f in r["findings"]]
