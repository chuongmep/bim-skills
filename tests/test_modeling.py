"""Tests for the modeling plugin scripts: DXF audit, LandXML summary, Revit warnings summary,
type catalogue check, point cloud header summary, and the Bonsai Pset snippet."""

from __future__ import annotations

import json
import struct
from pathlib import Path

import ezdxf
import pytest
from conftest import load_script

dxf = load_script("plugins/modeling/skills/autocad/scripts/dxf_audit.py")
landxml = load_script("plugins/modeling/skills/civil3d/scripts/landxml_summary.py")
warnings_summary = load_script("plugins/modeling/skills/revit-model-health/scripts/warnings_summary.py")
catalog = load_script("plugins/modeling/skills/revit-families/scripts/catalog_check.py")
cloud = load_script("plugins/modeling/skills/point-cloud-processing/scripts/pointcloud_summary.py")
SKILLS = Path(__file__).resolve().parents[1] / "plugins" / "modeling" / "skills"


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
    assert "far-from-origin" in rules  # unitless, but 2e7 is 20 km even in mm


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
    assert info["surfaces"][0] == {
        "name": "EG",
        "points": 3,
        "faces": 1,
        "z_range": [10.5, 12.25],
        "z_range_m": [10.5, 12.25],
    }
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


def test_landxml_missing_length_uses_geometry_not_zero(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    text = LANDXML.format(
        crs='<CoordinateSystem epsgCode="3405"/>', profile='<Profile><ProfAlign name="FG"/></Profile>'
    ).replace(' length="120.5"', "")
    path = tmp_path / "nolen.xml"
    path.write_text(text, encoding="utf-8")
    assert landxml.main([str(path), "--format", "json"]) == 0
    info = json.loads(capsys.readouterr().out)
    assert info["alignments"][0]["length"] == pytest.approx(120.5)
    assert info["alignments"][0]["length_m"] == pytest.approx(120.5)
    empty = (
        LANDXML.format(
            crs='<CoordinateSystem epsgCode="3405"/>', profile='<Profile><ProfAlign name="FG"/></Profile>'
        )
        .replace(' length="120.5"', "")
        .replace(
            '<CoordGeom><Line length="50"/><Curve length="40"/><Spiral length="30.5"/></CoordGeom>',
            "<CoordGeom/>",
        )
    )
    path2 = tmp_path / "empty.xml"
    path2.write_text(empty, encoding="utf-8")
    assert landxml.main([str(path2), "--format", "json"]) == 1
    rules = {f["rule"] for f in json.loads(capsys.readouterr().out)["findings"]}
    assert rules == {"length-missing"}  # not a false zero-length


# --- dxf_audit: branches not covered above ---------------------------------------------


def test_dxf_relative_windows_xref_path_resolves_on_posix(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    (tmp_path / "xrefs").mkdir()
    (tmp_path / "xrefs" / "arch.dwg").write_bytes(b"fake dwg")
    (tmp_path / "sub").mkdir()
    doc = ezdxf.new("R2018")
    doc.units = ezdxf.units.MM
    doc.layers.add("A-WALL")
    doc.add_xref_def(r"..\xrefs\arch.dwg", "ARCH")
    doc.modelspace().add_blockref("ARCH", (0, 0), dxfattribs={"layer": "A-WALL"})
    path = tmp_path / "sub" / "plan.dxf"
    doc.saveas(path)
    assert dxf.main([str(path), "--format", "json"]) == 0, capsys.readouterr().out


def test_dxf_missing_xref_and_proxy(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    doc = ezdxf.new("R2018")
    doc.units = ezdxf.units.MM
    doc.add_xref_def("missing-site.dwg", "SITE")
    doc.modelspace().add_blockref("SITE", (0, 0))
    path = tmp_path / "xref.dxf"
    doc.saveas(path)
    # add one proxy entity to model space by editing the DXF text
    msp_handle = doc.modelspace().block_record_handle
    proxy = (
        f"  0\nACAD_PROXY_ENTITY\n  5\nFFF1\n330\n{msp_handle}\n"
        "100\nAcDbEntity\n  8\n0\n100\nAcDbProxyEntity\n 90\n498\n"
    )
    text = path.read_text(encoding="utf-8")
    head, tail = text.split("  0\nENDSEC\n  0\nSECTION\n  2\nOBJECTS", 1)
    path.write_text(head + proxy + "  0\nENDSEC\n  0\nSECTION\n  2\nOBJECTS" + tail, encoding="utf-8")
    assert dxf.main([str(path), "--format", "json"]) == 1
    rules = {f["rule"]: f["detail"] for f in json.loads(capsys.readouterr().out)["findings"]}
    assert "missing-site.dwg" in rules["missing-xref"]
    assert rules["proxy-objects"].startswith("1 proxy")


def test_dxf_audit_errors(tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch) -> None:
    path = make_dxf(tmp_path / "ok.dxf", clean=True)
    real_audit = ezdxf.document.Drawing.audit

    def audit_with_error(self):
        auditor = real_audit(self)
        auditor.add_error(1, "synthetic unrecoverable error")
        return auditor

    monkeypatch.setattr(ezdxf.document.Drawing, "audit", audit_with_error)
    assert dxf.main([str(path), "--format", "json"]) == 1
    assert {f["rule"] for f in json.loads(capsys.readouterr().out)["findings"]} == {"audit-errors"}


def test_dxf_bad_regex_is_a_usage_error(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    path = make_dxf(tmp_path / "ok.dxf", clean=True)
    assert dxf.main([str(path), "--layer-pattern", "([A-Z"]) == 2
    assert "invalid --layer-pattern" in capsys.readouterr().err


def test_dxf_far_from_origin_in_other_units(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    doc = ezdxf.new("R2018")
    doc.header["$INSUNITS"] = 14  # decimetres: 200 000 dm = 20 km
    doc.layers.add("A-WALL")
    doc.modelspace().add_line((0, 0), (2e5, 0), dxfattribs={"layer": "A-WALL"})
    path = tmp_path / "dm.dxf"
    doc.saveas(path)
    assert dxf.main([str(path), "--format", "json"]) == 1
    info = json.loads(capsys.readouterr().out)
    assert info["units"] == "decimetres"
    assert {f["rule"] for f in info["findings"]} == {"far-from-origin"}
    doc.header["$INSUNITS"] = 18  # astronomical units: no size known, so a warning, not a finding
    doc.saveas(path)
    assert dxf.main([str(path)]) == 0
    assert "far-from-origin not checked" in capsys.readouterr().err


def test_dxf_us_survey_units(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    doc = ezdxf.new("R2018")
    doc.header["$INSUNITS"] = 23  # US survey yards: 20 000 yd = 18.3 km
    doc.layers.add("A-WALL")
    doc.modelspace().add_line((0, 0), (2e4, 0), dxfattribs={"layer": "A-WALL"})
    path = tmp_path / "yd.dxf"
    doc.saveas(path)
    assert dxf.main([str(path), "--format", "json"]) == 1
    info = json.loads(capsys.readouterr().out)
    assert info["units"] == "US survey yards"
    assert {f["rule"] for f in info["findings"]} == {"far-from-origin"}
    assert dxf.METRES[22] == pytest.approx(0.0254000508)
    assert dxf.METRES[24] == pytest.approx(1609.347219)


# --- landxml_summary: branches not covered above ---------------------------------------


def test_landxml_empty_surface_zero_length_and_pipes(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    text = """<?xml version="1.0"?>
<LandXML xmlns="http://www.landxml.org/schema/LandXML-1.2" version="1.2">
  <CoordinateSystem desc="placeholder"/>
  <Surfaces><Surface name="EMPTY"><Definition surfType="TIN">
    <Pnts><P id="1">0 0 1</P></Pnts></Definition></Surface></Surfaces>
  <Alignments><Alignment name="STUB" length="0" staStart="0">
    <CoordGeom/><Profile><ProfSurf name="EG"/></Profile></Alignment></Alignments>
  <PipeNetworks><PipeNetwork name="STORM" pipeNetType="gravity">
    <Structs><Struct name="MH1"/></Structs>
    <Pipes><Pipe name="P1"/><Pipe name="P2"/></Pipes></PipeNetwork></PipeNetworks>
</LandXML>"""
    path = tmp_path / "stub.xml"
    path.write_text(text, encoding="utf-8")
    assert landxml.main([str(path), "--format", "json"]) == 1
    info = json.loads(capsys.readouterr().out)
    findings = {f["rule"]: f["detail"] for f in info["findings"]}
    assert set(findings) == {
        "coordinate-system-incomplete",
        "empty-surface",
        "alignment-no-profile",
        "zero-length",
    }
    assert findings["empty-surface"] == "EMPTY: 1 points, 0 faces"
    assert "ProfAlign" in findings["alignment-no-profile"]
    assert info["pipe_networks"] == [{"name": "STORM", "pipes": 2, "structures": 1}]
    assert info["surfaces"][0]["z_range"] == [1.0, 1.0]


def test_landxml_large_surface_drops_counted_points(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch
) -> None:
    n = 5000
    pnts = "".join(f'<P id="{i}">{i} {i} {i % 7}</P>' for i in range(1, n + 1))
    faces = "".join(f"<F>{i} {i + 1} {i + 2}</F>" for i in range(1, n - 1))
    text = f"""<?xml version="1.0"?>
<LandXML xmlns="http://www.landxml.org/schema/LandXML-1.2" version="1.2">
  <CoordinateSystem epsgCode="25832"/>
  <Surfaces><Surface name="EG"><Definition surfType="TIN">
    <Pnts>{pnts}</Pnts><Faces>{faces}</Faces></Definition></Surface></Surfaces>
</LandXML>"""
    path = tmp_path / "big.xml"
    path.write_text(text, encoding="utf-8")
    widest = []
    real_iterparse = landxml.ET.iterparse

    def watching(*args, **kwargs):
        for event, elem in real_iterparse(*args, **kwargs):
            if landxml.local(elem.tag) in ("Pnts", "Faces") and event == "end":
                widest.append(len(elem))
            yield event, elem

    monkeypatch.setattr(landxml.ET, "iterparse", watching)
    assert landxml.main([str(path), "--format", "json"]) == 0
    info = json.loads(capsys.readouterr().out)
    assert info["surfaces"][0]["points"] == n and info["surfaces"][0]["faces"] == n - 2
    assert info["surfaces"][0]["z_range"] == [0.0, 6.0]
    assert widest and max(widest) <= 1  # counted children are not kept in memory


# --- warnings_summary (revit-model-health) ---------------------------------------------

WALLS = "Highlighted walls overlap. One of them may be ignored when Revit finds room boundaries."
ROOMS = "Room is not in a properly enclosed region"


def warnings_html(rows: list[tuple[str, list[int]]]) -> str:
    body = "".join(
        f"<tr><td>{msg}  </td><td>"
        + "<br>".join(f"Model.rvt : Walls : Basic Wall : Generic - 200mm : id {i}" for i in ids)
        + "</td></tr>\n"
        for msg, ids in rows
    )
    return (
        "<html><head><title>Error Report</title></head><body><center>"
        "<h1>Model Error Report (17/12/2026 09:30:00)</h1>"
        "<table border=1 cellpadding=2><tr><td><b>Error message</b></td><td><b>Element</b></td></tr>\n"
        f"{body}</table></center></body></html>"
    )


def test_warnings_summary_counts_and_baseline(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    before = tmp_path / "before.html"
    before.write_text(warnings_html([(WALLS, [1, 2]), (WALLS, [3, 4]), (ROOMS, [9])]), encoding="utf-16")
    after = tmp_path / "after.html"
    after.write_text(warnings_html([(WALLS, [1, 2]), (ROOMS, [9]), (ROOMS, [10])]), encoding="utf-8")

    assert warnings_summary.main([str(before), "--format", "json", "--elements", "1000"]) == 1
    info = json.loads(capsys.readouterr().out)
    assert info["title"] == "Model Error Report (17/12/2026 09:30:00)"
    assert (info["warnings"], info["types"], info["elements_involved"]) == (3, 2, 5)
    assert info["per_1000_elements"] == 3.0
    assert info["top"][0] == {"message": WALLS, "count": 2, "severity": "major", "element_ids": [1, 2, 3, 4]}

    # same total, but one message type grew: a regression (type-increase), not a pass
    assert warnings_summary.main([str(after), "--baseline", str(before), "--format", "json"]) == 1
    comparison = json.loads(capsys.readouterr().out)["comparison"]
    assert comparison["fixed"] == {WALLS: 1} and comparison["new_or_more"] == {ROOMS: 1}

    worse = tmp_path / "worse.html"
    worse.write_text(warnings_html([(WALLS, [1, 2])] * 4), encoding="utf-8")
    assert warnings_summary.main([str(worse), "--baseline", str(before), "--format", "json"]) == 1
    assert json.loads(capsys.readouterr().out)["findings"][0]["rule"] == "increase"


def test_warnings_summary_localized_header(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    export = tmp_path / "de.html"
    export.write_text(warnings_html([(WALLS, [1, 2])]).replace("Error message", "Fehlermeldung"), "utf-8")
    assert warnings_summary.main([str(export)]) == 2
    assert "--header-text" in capsys.readouterr().err
    assert warnings_summary.main([str(export), "--header-text", "Fehlermeldung", "--max-warnings", "5"]) == 0
    assert "1 warning(s)" in capsys.readouterr().out
    assert warnings_summary.main([str(export), "--header-text", "  "]) == 2


def test_warnings_summary_thresholds_and_bad_input(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    export = tmp_path / "w.html"
    export.write_text(warnings_html([(WALLS, [1, 2]), (ROOMS, [9])]), encoding="utf-8")
    assert warnings_summary.main([str(export), "--max-warnings", "5"]) == 0
    assert warnings_summary.main([str(export), "--elements", "100", "--max-per-1000", "10"]) == 1
    assert "20.0 per 1000" in capsys.readouterr().out
    assert warnings_summary.main([str(export), "--max-per-1000", "10"]) == 2  # needs --elements
    other = tmp_path / "other.html"
    other.write_text("<html><body><table><tr><td>x</td></tr></table></body></html>", encoding="utf-8")
    assert warnings_summary.main([str(other)]) == 2
    assert "Error message" in capsys.readouterr().err
    assert warnings_summary.main([str(tmp_path / "none.html")]) == 2


# --- catalog_check (revit-families) -----------------------------------------------------


def test_catalog_check_clean(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    (tmp_path / "Door_Single.rfa").write_bytes(b"")
    txt = tmp_path / "Door_Single.txt"
    txt.write_text(
        ",Width##LENGTH##MILLIMETERS,Height##LENGTH##MILLIMETERS,Finish##OTHER##\n"
        '900x2100,900,2100,"Oak, oiled"\n1000x2100,1000,2100,Paint\n',
        encoding="utf-16",
    )
    assert catalog.main([str(txt), "--format", "json"]) == 0
    info = json.loads(capsys.readouterr().out)
    assert info["types"] == 2 and info["encoding"] == "utf-16"
    assert [p["type"] for p in info["parameters"]] == ["LENGTH", "LENGTH", "OTHER"]


def test_catalog_check_findings(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    txt = tmp_path / "Window.txt"  # no Window.rfa next to it
    txt.write_text(
        "Type,Width##LENGTH##MILIMETERS,Width##LENGTH##MILLIMETERS,Height\nA,900,900,x\nA,wide,900\n,1,2,3\n",
        encoding="utf-8",
    )
    assert catalog.main([str(txt), "--format", "json"]) == 1
    rules = [f["rule"] for f in json.loads(capsys.readouterr().out)["findings"]]
    assert set(rules) == {
        "no-family",
        "first-cell",
        "unknown-unit",
        "duplicate-param",
        "bad-header",
        "duplicate-type",
        "column-count",
        "not-a-number",
        "empty-type-name",
    }
    assert catalog.main([str(tmp_path / "none.txt")]) == 2
    empty = tmp_path / "empty.txt"
    empty.write_text("\n", encoding="utf-8")
    assert catalog.main([str(empty)]) == 2


# --- pointcloud_summary (point-cloud-processing) ----------------------------------------


def make_las(
    path: Path,
    *,
    points: list[tuple[float, float, float, int]],
    epsg: int | None = 3405,
    unit: int | None = 9001,
    version: tuple[int, int] = (1, 2),
    fmt: int = 0,
    wkt: str | None = None,
    evlr_wkt: str | None = None,
    scale: float = 0.001,
    offset: tuple[float, float, float] = (0.0, 0.0, 0.0),
) -> Path:
    """Write a minimal uncompressed LAS file (formats 0 or 6) with an optional GeoKey VLR
    (without key 3076 when unit is None), an optional WKT VLR and, for LAS 1.4, an optional
    WKT extended VLR after the points."""
    header_size = 375 if version >= (1, 4) else 227
    rec_len = 20 if fmt == 0 else 30
    vlrs = b""
    n_vlr = 0
    if epsg:
        keys = [1, 1, 0, 1, 3072, 0, 1, epsg]
        if unit is not None:
            keys[3] = 2
            keys += [3076, 0, 1, unit]
        data = struct.pack(f"<{len(keys)}H", *keys)
        vlrs += struct.pack("<H16sHH32s", 0, b"LASF_Projection", 34735, len(data), b"GeoKeys") + data
        n_vlr += 1
    if wkt:
        data = wkt.encode() + b"\0"
        vlrs += struct.pack("<H16sHH32s", 0, b"LASF_Projection", 2112, len(data), b"WKT") + data
        n_vlr += 1
    scales = (scale, scale, scale)
    xs, ys, zs = ([p[i] for p in points] for i in range(3))
    head = bytearray(header_size)
    head[0:4] = b"LASF"
    head[24], head[25] = version
    struct.pack_into("<HII", head, 94, header_size, header_size + len(vlrs), n_vlr)
    struct.pack_into("<BHI", head, 104, fmt, rec_len, len(points) if fmt == 0 else 0)
    struct.pack_into("<3d3d", head, 131, *scales, *offset)
    struct.pack_into("<6d", head, 179, max(xs), min(xs), max(ys), min(ys), max(zs), min(zs))
    if version >= (1, 4):
        struct.pack_into("<Q", head, 247, len(points))
    body = b""
    for x, y, z, cls in points:
        rec = bytearray(rec_len)
        struct.pack_into(
            "<3i", rec, 0, *(round((v - o) / scale) for v, o in zip((x, y, z), offset, strict=True))
        )
        rec[15 if fmt == 0 else 16] = cls
        body += bytes(rec)
    evlrs = b""
    if evlr_wkt:
        data = evlr_wkt.encode() + b"\0"
        evlrs = struct.pack("<H16sHQ32s", 0, b"LASF_Projection", 2112, len(data), b"WKT") + data
        struct.pack_into("<QI", head, 235, header_size + len(vlrs) + len(body), 1)
    path.write_bytes(bytes(head) + vlrs + body + evlrs)
    return path


def test_pointcloud_summary_local_metres(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    pts = [(0, 0, 0, 2), (10, 0, 1, 2), (10, 5, 2, 6), (0, 5, 3, 1)]
    path = make_las(tmp_path / "scan.las", points=pts)
    assert cloud.main([str(path), "--format", "json"]) == 0
    info = json.loads(capsys.readouterr().out)
    assert info["points"] == 4 and info["version"] == "1.2" and not info["compressed"]
    assert info["crs"] == {"epsg": 3405, "linear_unit": "metre"}
    assert info["bbox"] == {"min": [0, 0, 0], "max": [10, 5, 3]}
    assert info["classes"] == {"1 unclassified": 1, "2 ground": 2, "6 building": 1}
    assert info["points_per_m2"] == 0.08


def test_pointcloud_summary_findings(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    far = [(2_000_000, 600_000, 10, 2), (2_000_100, 600_050, 12, 2)]
    feet = make_las(tmp_path / "spcs.las", points=far, epsg=2227, unit=9003, version=(1, 4), fmt=6)
    assert cloud.main([str(feet), "--format", "json"]) == 1
    info = json.loads(capsys.readouterr().out)
    assert info["points"] == 2 and info["classes"] == {"2 ground": 2}
    assert {f["rule"] for f in info["findings"]} == {
        "non-metre-units",
        "large-coordinates",
        "offset-far-from-data",  # 2e9 of 2.1e9 integers used with offset 0
        "geotiff-in-pdrf6+",  # format 6 with GeoTIFF keys only
    }

    no_crs = make_las(tmp_path / "nocrs.las", points=[(0, 0, 0, 1), (1, 1, 1, 1)], epsg=None)
    assert cloud.main([str(no_crs), "--format", "json"]) == 1
    assert {f["rule"] for f in json.loads(capsys.readouterr().out)["findings"]} == {"no-crs"}

    bad = tmp_path / "bad.las"
    bad.write_bytes(b"not a point cloud")
    assert cloud.main([str(bad)]) == 2
    assert cloud.main([str(tmp_path / "none.las")]) == 2


FT_US = 'UNIT["US survey foot",0.304800609601219,AUTHORITY["EPSG","9003"]]'
COMPOUND_WKT = (
    'COMPD_CS["NAD83 / New York Long Island (ftUS) + NAVD88 height",'
    'PROJCS["NAD83 / New York Long Island (ftUS)",GEOGCS["NAD83",DATUM["North_American_Datum_1983",'
    'SPHEROID["GRS 1980",6378137,298.257222101]],UNIT["degree",0.0174532925199433]],'
    'PROJECTION["Lambert_Conformal_Conic_2SP"],PARAMETER["false_easting",984250],'
    f'{FT_US},AXIS["X",EAST],AXIS["Y",NORTH]],'
    'VERT_CS["NAVD88 height",VERT_DATUM["North American Vertical Datum 1988",2005],'
    'UNIT["metre",1],AXIS["Up",UP]]]'
)
FAR_FT = [(1_000_000, 200_000, 10, 2), (1_000_100, 200_050, 12, 2)]


def test_pointcloud_epsg_without_unit_key(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    ny = make_las(tmp_path / "ny.las", points=FAR_FT, epsg=2263, unit=None)
    assert cloud.main([str(ny), "--format", "json"]) == 1
    info = json.loads(capsys.readouterr().out)
    rules = {f["rule"]: f["detail"] for f in info["findings"]}
    assert set(rules) == {"unit-unknown", "large-coordinates"}
    assert "EPSG:2263" in rules["unit-unknown"]

    utm = make_las(tmp_path / "utm.las", points=[(0, 0, 0, 2), (5, 5, 1, 2)], epsg=25832, unit=None)
    assert cloud.main([str(utm), "--format", "json"]) == 0
    assert json.loads(capsys.readouterr().out)["crs"] == {"epsg": 25832, "linear_unit": "metre"}


def test_pointcloud_compound_wkt_uses_horizontal_unit(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    path = make_las(tmp_path / "cmp.las", points=FAR_FT, epsg=None, wkt=COMPOUND_WKT)
    assert cloud.main([str(path), "--format", "json"]) == 1
    info = json.loads(capsys.readouterr().out)
    assert info["crs"]["linear_unit"] == "US survey foot"
    assert {f["rule"] for f in info["findings"]} == {"non-metre-units", "large-coordinates"}
    assert cloud.wkt_linear_unit('VERT_CS["h",VERT_DATUM["d",2005],UNIT["metre",1]]') is None
    wkt2 = (
        'PROJCRS["ETRS89 / UTM zone 32N",BASEGEOGCRS["ETRS89",ANGLEUNIT["degree",0.01745]],'
        'CONVERSION["UTM 32N",PARAMETER["False easting",500000,LENGTHUNIT["metre",1]]],'
        'CS[Cartesian,2],AXIS["(E)",east,LENGTHUNIT["metre",1]],ID["EPSG",25832]]'
    )
    assert cloud.wkt_linear_unit(wkt2) == "metre"
    assert cloud.wkt_linear_unit('GEOGCS["WGS 84",UNIT["degree",0.01745]]') is None


def test_pointcloud_wkt_in_extended_vlr(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    path = make_las(
        tmp_path / "evlr.las", points=FAR_FT, epsg=None, version=(1, 4), fmt=6, evlr_wkt=COMPOUND_WKT
    )
    assert cloud.main([str(path), "--format", "json"]) == 1
    info = json.loads(capsys.readouterr().out)
    assert info["crs"]["name"].startswith("NAD83 / New York")
    assert "no-crs" not in {f["rule"] for f in info["findings"]}
    assert info["classes"] == {"2 ground": 2}


def test_pointcloud_class_names_cover_las14() -> None:
    assert set(range(23)) <= set(cloud.CLASS_NAMES)
    assert cloud.CLASS_NAMES[10] == "rail" and cloud.CLASS_NAMES[22] == "temporal exclusion"


@pytest.mark.parametrize("module", [warnings_summary, catalog, cloud])
def test_new_scripts_have_help(module, capsys: pytest.CaptureFixture[str]) -> None:
    with pytest.raises(SystemExit) as exc:
        module.main(["--help"])
    assert exc.value.code == 0
    assert "usage" in capsys.readouterr().out


# --- the Bonsai snippet must not create a second Pset_WallCommon ------------------------


def test_bonsai_snippet_reuses_existing_pset() -> None:
    import re
    import types

    import ifcopenshell
    import ifcopenshell.api.pset
    import ifcopenshell.api.root
    import ifcopenshell.util.element

    text = (SKILLS / "bonsai-blenderbim" / "SKILL.md").read_text(encoding="utf-8")
    code = re.search(r"```python\n(.*?)```", text, re.S).group(1)
    code = code.replace("import bonsai.tool as tool\n", "")
    code = code.split("obj = tool.Ifc.get_object")[0]  # Blender-only lines

    model = ifcopenshell.file(schema="IFC4")
    ifcopenshell.api.root.create_entity(model, ifc_class="IfcProject")
    with_pset = ifcopenshell.api.root.create_entity(model, ifc_class="IfcWall")
    pset = ifcopenshell.api.pset.add_pset(model, product=with_pset, name="Pset_WallCommon")
    ifcopenshell.api.pset.edit_pset(model, pset=pset, properties={"IsExternal": True})
    bare = ifcopenshell.api.root.create_entity(model, ifc_class="IfcWall")

    tool = types.SimpleNamespace(Ifc=types.SimpleNamespace(get=lambda: model))
    exec(code, {"tool": tool})
    for wall in (with_pset, bare):
        definitions = [
            r.RelatingPropertyDefinition
            for r in wall.IsDefinedBy
            if r.RelatingPropertyDefinition.Name == "Pset_WallCommon"
        ]
        assert len(definitions) == 1
        assert ifcopenshell.util.element.get_pset(wall, "Pset_WallCommon", "FireRating") == "REI 60"
    assert ifcopenshell.util.element.get_pset(with_pset, "Pset_WallCommon", "IsExternal") is True


def test_cad_interop_does_not_square_the_length_factor() -> None:
    """cad-interop is the units home other skills link to; it must not tell readers to
    square or cube a length factor for IFC/Revit quantities (docs/conventions.md section 3)."""
    text = (SKILLS / "cad-interop" / "SKILL.md").read_text(encoding="utf-8")
    assert "square and cube of the length factor" not in text
    assert "AREAUNIT" in text and "VOLUMEUNIT" in text


# --- v0.9.1 review fixes ------------------------------------------------------------------


def test_warnings_summary_flags_new_type_at_equal_total(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    before = tmp_path / "before.html"
    before.write_text(warnings_html([(WALLS, [1, 2]), (WALLS, [3, 4]), (ROOMS, [9])]), encoding="utf-8")
    after = tmp_path / "after.html"
    after.write_text(warnings_html([(WALLS, [1, 2]), (ROOMS, [9]), (ROOMS, [10])]), encoding="utf-8")
    assert warnings_summary.main([str(after), "--baseline", str(before), "--format", "json"]) == 1
    rules = {f["rule"] for f in json.loads(capsys.readouterr().out)["findings"]}
    assert rules == {"type-increase"}
    assert warnings_summary.main([str(after), "--baseline", str(before), "--totals-only"]) == 0
    capsys.readouterr()
    new = tmp_path / "new.html"
    new.write_text(warnings_html([(WALLS, [1, 2]), ("Elements have duplicate Mark values", [5, 6])]), "utf-8")
    assert warnings_summary.main([str(new), "--baseline", str(before), "--format", "json"]) == 1
    rules = {f["rule"] for f in json.loads(capsys.readouterr().out)["findings"]}
    assert rules == {"new-type"}


def test_warnings_summary_issues_and_severity(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    export = tmp_path / "w.html"
    export.write_text(warnings_html([(WALLS, [2, 1]), ("Wall and floor joined", [7])]), encoding="utf-8")
    assert warnings_summary.main([str(export), "--format", "issues"]) == 1
    first = json.loads(capsys.readouterr().out)
    assert first["schema"] == "bim-skills/issues@1"
    by_title = {i["title"]: i for i in first["issues"]}
    assert by_title[WALLS]["severity"] == "major" and by_title[WALLS]["data"]["element_ids"] == [1, 2]
    assert by_title["Wall and floor joined"]["severity"] == "minor"
    assert all(i["category"] == "model-health" for i in first["issues"])
    assert warnings_summary.main([str(export), "--format", "issues"]) == 1
    again = json.loads(capsys.readouterr().out)
    assert [i["data"]["key"] for i in again["issues"]] == [i["data"]["key"] for i in first["issues"]]

    rules = tmp_path / "sev.json"
    rules.write_text('{"floor joined": "critical"}', encoding="utf-8")
    assert warnings_summary.main([str(export), "--severity-map", str(rules), "--format", "json"]) == 1
    top = {t["message"]: t["severity"] for t in json.loads(capsys.readouterr().out)["top"]}
    assert top["Wall and floor joined"] == "critical"
    rules.write_text('{"x": "urgent"}', encoding="utf-8")
    assert warnings_summary.main([str(export), "--severity-map", str(rules)]) == 2
    bad = tmp_path / "bad.html"
    bad.write_bytes(b"\x81\x8d\x8f")  # undefined in cp1252 and not UTF-8
    assert warnings_summary.main([str(bad)]) == 2


def test_dxf_unitless_far_from_origin_and_extents_m(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    path = make_dxf(tmp_path / "bad.dxf", clean=False)  # unitless, a 2e7-unit line
    assert dxf.main([str(path), "--format", "json"]) == 1
    info = json.loads(capsys.readouterr().out)
    rules = {f["rule"]: f["detail"] for f in info["findings"]}
    assert "far-from-origin" in rules and "unitless" in rules["far-from-origin"]
    assert info["extents_m"] is None  # no unit, no metres
    ok = make_dxf(tmp_path / "ok.dxf", clean=True)
    assert dxf.main([str(ok), "--format", "json"]) == 0
    info = json.loads(capsys.readouterr().out)
    assert info["extents_m"][1][0] == pytest.approx(5.0)  # 5000 mm


def test_dxf_bloat_overrides_and_zero_length(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    doc = ezdxf.new("R2018")
    doc.units = ezdxf.units.MM
    doc.layers.add("A-WALL")
    msp = doc.modelspace()
    msp.add_line((0, 0), (1, 0), dxfattribs={"layer": "A-WALL", "color": 1})
    msp.add_line((0, 0), (1, 0), dxfattribs={"layer": "A-WALL", "lineweight": 50})
    msp.add_line((5, 5), (5, 5), dxfattribs={"layer": "A-WALL"})
    for i in range(120):
        doc.appids.new(f"JUNK_APP_{i}")
    path = tmp_path / "bloat.dxf"
    doc.saveas(path)
    assert dxf.main([str(path), "--format", "json"]) == 1
    rules = {f["rule"]: f["detail"] for f in json.loads(capsys.readouterr().out)["findings"]}
    assert set(rules) == {"bylayer-overrides", "regapps", "zero-length"}
    assert rules["bylayer-overrides"].startswith("2 ")
    assert dxf.main([str(path), "--max-regapps", "500", "--format", "issues"]) == 1
    issues = json.loads(capsys.readouterr().out)
    assert issues["schema"] == "bim-skills/issues@1"
    assert {i["data"]["rule"] for i in issues["issues"]} == {"bylayer-overrides", "zero-length"}
    assert all(len(i["data"]["key"]) == 12 for i in issues["issues"])


def test_landxml_si_and_ambiguous_foot(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    text = LANDXML.format(
        crs='<CoordinateSystem epsgCode="2227"/>', profile='<Profile><ProfAlign name="FG"/></Profile>'
    ).replace(
        '<Metric linearUnit="meter" areaUnit="squareMeter" volumeUnit="cubicMeter"/>',
        '<Imperial linearUnit="foot" areaUnit="squareFoot" volumeUnit="cubicFeet"/>',
    )
    path = tmp_path / "ft.xml"
    path.write_text(text, encoding="utf-8")
    assert landxml.main([str(path), "--format", "json"]) == 1
    info = json.loads(capsys.readouterr().out)
    assert {f["rule"] for f in info["findings"]} == {"ambiguous-foot"}
    assert info["alignments"][0]["length_m"] == pytest.approx(120.5 * 0.3048)
    assert info["surfaces"][0]["z_range_m"] == pytest.approx([10.5 * 0.3048, 12.25 * 0.3048])
    survey = tmp_path / "usft.xml"
    survey.write_text(text.replace('linearUnit="foot"', 'linearUnit="USSurveyFoot"'), encoding="utf-8")
    assert landxml.main([str(survey), "--format", "issues"]) == 0
    assert json.loads(capsys.readouterr().out)["issues"] == []
    assert landxml.main([str(survey), "--format", "json"]) == 0
    info = json.loads(capsys.readouterr().out)
    assert info["alignments"][0]["length_m"] == pytest.approx(120.5 * 1200 / 3937)


def test_landxml_metres_si_fields(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    good = tmp_path / "good.xml"
    good.write_text(LANDXML.format(crs="", profile=""), encoding="utf-8")
    assert landxml.main([str(good), "--format", "issues"]) == 1
    issues = json.loads(capsys.readouterr().out)["issues"]
    assert {i["data"]["rule"] for i in issues} == {"no-coordinate-system", "alignment-no-profile"}
    assert len({i["data"]["key"] for i in issues}) == 2


def test_pointcloud_scale_offset_and_pdrf6_crs(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    pts = [(0, 0, 0, 2), (10, 0, 1, 2), (10, 5, 2, 6)]
    coarse = make_las(tmp_path / "coarse.las", points=pts, scale=0.01)
    assert cloud.main([str(coarse), "--format", "json"]) == 1
    info = json.loads(capsys.readouterr().out)
    assert {f["rule"] for f in info["findings"]} == {"coarse-scale"}
    assert cloud.main([str(coarse), "--max-scale", "0.01"]) == 0  # airborne survey: 1 cm is fine
    capsys.readouterr()

    far = [(500_000, 6_000_000, 10, 2), (500_100, 6_000_050, 12, 2)]
    near = make_las(tmp_path / "near.las", points=far, epsg=25832, offset=(500_000, 6_000_000, 0))
    assert cloud.main([str(near), "--format", "json"]) == 1
    assert {f["rule"] for f in json.loads(capsys.readouterr().out)["findings"]} == {"large-coordinates"}
    zero = make_las(tmp_path / "zero.las", points=[(0, 1_500_000, 0, 2), (5, 1_500_005, 1, 2)], epsg=25832)
    assert cloud.main([str(zero), "--format", "json"]) == 1
    rules = {f["rule"] for f in json.loads(capsys.readouterr().out)["findings"]}
    assert "offset-far-from-data" in rules

    geotiff = make_las(tmp_path / "g6.las", points=pts, epsg=25832, version=(1, 4), fmt=6)
    assert cloud.main([str(geotiff), "--format", "issues"]) == 1
    issues = json.loads(capsys.readouterr().out)["issues"]
    assert [i["data"]["rule"] for i in issues] == ["geotiff-in-pdrf6+"]
    assert issues[0]["category"] == "data" and len(issues[0]["data"]["key"]) == 12


def test_pointcloud_density_in_square_metres(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    pts = [(0, 0, 0, 2), (100, 0, 0, 2), (100, 50, 0, 2), (0, 50, 0, 2)]  # 5000 ft2 = 464.5 m2
    path = make_las(tmp_path / "ft.las", points=pts, epsg=2227, unit=9002)
    assert cloud.main([str(path), "--format", "json"]) == 1
    info = json.loads(capsys.readouterr().out)
    assert info["points_per_m2"] == pytest.approx(4 / (5000 * 0.3048**2), rel=1e-3)


def test_catalog_check_semicolon_and_decimal_comma(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    (tmp_path / "Door.rfa").write_bytes(b"")
    txt = tmp_path / "Door.txt"
    txt.write_text(
        ";Width##LENGTH##MILLIMETERS;Height##LENGTH##MILLIMETERS\nD1;900;2100,5\n", encoding="utf-8"
    )
    assert catalog.main([str(txt), "--format", "json"]) == 1
    info = json.loads(capsys.readouterr().out)
    rules = {f["rule"] for f in info["findings"]}
    assert rules == {"delimiter", "decimal-comma"}  # no misleading first-cell finding
    assert len(info["parameters"]) == 2

    txt.write_text(
        ',Width##LENGTH##MILLIMETERS,Finish##OTHER##\nD1,900,Oak, oiled\nD2,"1000,5",Paint\n',
        encoding="utf-8",
    )
    assert catalog.main([str(txt), "--format", "issues"]) == 1
    issues = json.loads(capsys.readouterr().out)["issues"]
    by_rule = {i["data"]["rule"]: i for i in issues}
    assert set(by_rule) == {"column-count", "decimal-comma"}
    assert "double quotes" in by_rule["column-count"]["description"]


# --- issue_set_check (revit-documentation) and loin_matrix_check (lod-loin-guide) ------

issue_set = load_script("plugins/modeling/skills/revit-documentation/scripts/issue_set_check.py")
loin = load_script("plugins/modeling/skills/lod-loin-guide/scripts/loin_matrix_check.py")

REGISTER = (
    "Sheet Number;Sheet Name;Current Revision\n"
    "A-101;Ground Floor Plan;P02\nA-102;First Floor Plan;P01\nA-201;Sections;P01\n"
)


def test_issue_set_check(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    register = tmp_path / "register.csv"
    register.write_text(REGISTER, encoding="utf-8-sig")
    issue = tmp_path / "issue"
    issue.mkdir()
    for name in (
        "A-101_P02_Ground_Floor_Plan.pdf",
        "A-102_P01_First Floor Plan.pdf",
        "A-201_P01_Sections.pdf",
    ):
        (issue / name).write_bytes(b"%PDF")
    assert issue_set.main([str(issue), "--register", str(register)]) == 0
    capsys.readouterr()
    (issue / "A-201_P01_Sections.pdf").rename(issue / "A-201_P02_Section.pdf")
    (issue / "A-101_P02_Ground Floor Plan.pdf").write_bytes(b"%PDF")  # second copy
    (issue / "Z-999_P01_Old.pdf").write_bytes(b"%PDF")
    (issue / "notes.pdf").write_bytes(b"%PDF")
    assert (
        issue_set.main([str(issue), "--register", str(register), "--ext", "pdf,dwg", "--format", "json"]) == 1
    )
    info = json.loads(capsys.readouterr().out)
    rules = [f["rule"] for f in info["findings"]]
    assert rules.count("missing") == 3  # no DWG for any sheet
    assert {"rev-mismatch", "name-mismatch", "duplicate", "extra"} <= set(rules)
    assert rules.count("extra") == 2
    assert issue_set.main([str(issue), "--register", str(register), "--format", "issues"]) == 1
    keys = [i["data"]["key"] for i in json.loads(capsys.readouterr().out)["issues"]]
    assert len(keys) == len(set(keys))


def test_issue_set_check_bad_input(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    register = tmp_path / "register.csv"
    register.write_text("Number,Title\nA-101,Plan\n", encoding="utf-8")
    assert issue_set.main([str(tmp_path), "--register", str(register)]) == 2
    assert "Sheet Number" in capsys.readouterr().err
    assert (
        issue_set.main(
            [
                str(tmp_path),
                "--register",
                str(register),
                "--number-col",
                "Number",
                "--pattern",
                "{rev}_{name}",
            ]
        )
        == 2
    )
    assert issue_set.main([str(tmp_path / "none"), "--register", str(register)]) == 2
    assert (
        issue_set.main(
            [str(tmp_path), "--register", str(register), "--number-col", "Number", "--pattern", "{number}"]
        )
        == 1
    )  # no files: every sheet missing
    assert "no .pdf files" in capsys.readouterr().err


def test_loin_matrix_asset_is_clean_and_checker_finds_gaps(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    asset = SKILLS / "lod-loin-guide" / "assets" / "loin-matrix.csv"
    assert loin.main([str(asset)]) == 0
    header = asset.read_text(encoding="utf-8").splitlines()[0]
    for aspect in ("Detail", "Dimensionality", "Location", "Appearance", "Parametric behaviour"):
        assert aspect in header
    capsys.readouterr()
    bad = tmp_path / "m.csv"
    bad.write_text(
        "Element,Classification,Stage,Purpose,Supplier,LOD,Property sets and properties,IDS file\n"
        "Door,EF_25_30,Handover,,Contractor,300,Pset_DoorCommon.FireRating,\n"
        "Door,EF_25_30,Handover,FM,Contractor,high,FireRating,doors.ids\n",
        encoding="cp1252",
    )
    ids = tmp_path / "ids"
    ids.mkdir()
    assert loin.main([str(bad), "--ids-dir", str(ids), "--format", "json"]) == 1
    rules = {f["rule"] for f in json.loads(capsys.readouterr().out)["findings"]}
    assert rules == {
        "missing-column",
        "empty-required",
        "no-ids",
        "duplicate-row",
        "property-name",
        "ids-not-found",
        "lod-value",
    }
    other = tmp_path / "o.csv"
    other.write_text("a,b\n1,2\n", encoding="utf-8")
    assert loin.main([str(other)]) == 2
    assert loin.main([str(tmp_path / "none.csv")]) == 2
    l250 = tmp_path / "l250.csv"
    l250.write_text(
        "Element,Stage,Purpose,Supplier,Receiver,LOD,Property sets and properties,IDS file\n"
        "Duct,Developed design,Space allocation,MEP engineer,Lead appointed party,250,"
        "Pset_DuctSegmentTypeCommon.Reference,ducts.ids\n",
        encoding="utf-8",
    )
    assert loin.main([str(l250)]) == 0  # LOD 250 is a valid VDCForum value


@pytest.mark.parametrize("module", [issue_set, loin, dxf, landxml])
def test_more_scripts_have_help(module, capsys: pytest.CaptureFixture[str]) -> None:
    with pytest.raises(SystemExit) as exc:
        module.main(["--help"])
    assert exc.value.code == 0
    assert "usage" in capsys.readouterr().out


@pytest.mark.parametrize(
    "path", sorted(SKILLS.glob("*/evals/evals.json")), ids=lambda p: p.parent.parent.name
)
def test_quality_evals_shape(path: Path) -> None:
    data = json.loads(path.read_text(encoding="utf-8"))
    assert data["skill_name"] == path.parent.parent.name
    assert data["evals"], "at least one eval"
    for case in data["evals"]:
        assert set(case) == {"id", "prompt", "expected_output", "files", "assertions"}
        assert case["prompt"].strip() and case["expected_output"].strip() and case["assertions"]


def test_every_modeling_skill_states_its_limits() -> None:
    for skill_md in SKILLS.glob("*/SKILL.md"):
        assert "\n## Limits\n" in skill_md.read_text(encoding="utf-8"), skill_md.parent.name
