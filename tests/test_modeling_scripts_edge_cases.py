"""Edge cases from the v0.10.1 review: modeling scripts that gave a clean result on bad input."""

from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

import ezdxf
import pytest
from conftest import load_script
from test_modeling import LANDXML, SKILLS, make_las, warnings_html

dxf = load_script("plugins/modeling/skills/autocad/scripts/dxf_audit.py")
landxml = load_script("plugins/modeling/skills/civil3d/scripts/landxml_summary.py")
warn = load_script("plugins/modeling/skills/revit-model-health/scripts/warnings_summary.py")
catalog = load_script("plugins/modeling/skills/revit-families/scripts/catalog_check.py")
cloud = load_script("plugins/modeling/skills/point-cloud-processing/scripts/pointcloud_summary.py")
issue_set = load_script("plugins/modeling/skills/revit-documentation/scripts/issue_set_check.py")
loin = load_script("plugins/modeling/skills/lod-loin-guide/scripts/loin_matrix_check.py")

Capture = pytest.CaptureFixture[str]


def run(module, capsys: Capture, *args: object) -> tuple[int, dict]:
    code = module.main([*map(str, args), "--format", "json"])
    return code, json.loads(capsys.readouterr().out)


def rules(info: dict) -> list[str]:
    return [f["rule"] for f in info["findings"]]


# --- warnings_summary -------------------------------------------------------------------


def test_warnings_default_severity_matches_revit_texts(tmp_path: Path, capsys: Capture) -> None:
    identical = (
        "There are identical instances in the same place. This will result in double counting in schedules."
    )
    multiple = "Multiple Rooms are in the same enclosed region."
    export = tmp_path / "w.html"
    export.write_text(warnings_html([(identical, [1, 2]), (multiple, [3, 4])]), encoding="utf-8")
    _, info = run(warn, capsys, export)
    assert {t["message"]: t["severity"] for t in info["top"]} == {identical: "major", multiple: "major"}


def test_warnings_severity_map_overrides_a_default(tmp_path: Path, capsys: Capture) -> None:
    export = tmp_path / "w.html"
    export.write_text(warnings_html([("Highlighted walls overlap. One may be ignored.", [1])]), "utf-8")
    custom = tmp_path / "sev.json"
    custom.write_text('{"walls overlap. One may": "critical"}', encoding="utf-8")
    _, info = run(warn, capsys, export, "--severity-map", custom)
    assert info["top"][0]["severity"] == "critical"


# --- landxml_summary --------------------------------------------------------------------


def alignment_xml(tmp_path: Path, geometry: str, attributes: str = "") -> Path:
    text = LANDXML.format(
        crs='<CoordinateSystem epsgCode="25832"/>', profile='<Profile><ProfAlign name="FG"/></Profile>'
    )
    text = text.replace('length="120.5"', attributes).replace(
        '<Line length="50"/><Curve length="40"/><Spiral length="30.5"/>', geometry
    )
    path = tmp_path / "a.xml"
    path.write_text(text, encoding="utf-8")
    return path


def test_landxml_table_without_any_length(tmp_path: Path, capsys: Capture) -> None:
    path = alignment_xml(tmp_path, "<Line/>")
    assert landxml.main([str(path)]) == 1
    out = capsys.readouterr().out
    assert "alignment ROAD-1: - from" in out and "length-missing" in out


def test_landxml_partial_segment_lengths_are_not_summed(tmp_path: Path, capsys: Capture) -> None:
    path = alignment_xml(tmp_path, '<Line length="100"/><Curve/><Line length="50"/>')
    code, info = run(landxml, capsys, path)
    assert code == 1 and rules(info) == ["length-incomplete"]
    assert info["alignments"][0]["length"] is None and info["alignments"][0]["length_m"] is None
    assert "2 of 3" in info["findings"][0]["detail"]


def test_landxml_feature_in_geometry_needs_no_length(tmp_path: Path, capsys: Capture) -> None:
    path = alignment_xml(tmp_path, '<Line length="100"/><Feature code="x"/>')
    code, info = run(landxml, capsys, path)
    assert code == 0 and info["alignments"][0]["length"] == 100


@pytest.mark.parametrize("text", ["NaN", "INF", "12,5"])
def test_landxml_unreadable_length_is_a_finding(text: str, tmp_path: Path, capsys: Capture) -> None:
    path = alignment_xml(tmp_path, '<Line length="100"/>', f'length="{text}"')
    code, info = run(landxml, capsys, path)
    assert code == 1 and rules(info) == ["bad-length"]
    assert info["alignments"][0]["length"] == 100  # the segments still give it


def test_landxml_nan_elevation_is_bad_input(tmp_path: Path, capsys: Capture) -> None:
    path = alignment_xml(tmp_path, '<Line length="1"/>')
    path.write_text(path.read_text("utf-8").replace("0 10 11.0", "0 10 NaN"), encoding="utf-8")
    assert landxml.main([str(path)]) == 2
    assert "finite" in capsys.readouterr().err


# --- loin_matrix_check ------------------------------------------------------------------

LOIN = "Element,Stage,Purpose,Supplier,Receiver,LOD,{prop},IDS file\nDoor,Handover,FM,GC,Owner,{row}\n"


@pytest.mark.parametrize("header", ["Properties", "Properties (examples)", "Required properties", "Property"])
def test_loin_property_header_variants(header: str, tmp_path: Path, capsys: Capture) -> None:
    path = tmp_path / "m.csv"
    path.write_text(LOIN.format(prop=header, row="300,fire rating,-"), encoding="utf-8")
    code, info = run(loin, capsys, path)
    assert code == 1 and rules(info) == ["property-name", "no-ids"]


def test_loin_missing_optional_columns_are_reported(tmp_path: Path, capsys: Capture) -> None:
    path = tmp_path / "m.csv"
    path.write_text("Element,Stage,Purpose,Supplier,Receiver\nDoor,Handover,FM,GC,Owner\n", encoding="utf-8")
    assert loin.main([str(path)]) == 0
    captured = capsys.readouterr()
    assert "not checked (no column): Property, IDS, LOD" in captured.out
    assert "no Property column" in captured.err


def test_loin_lod_without_space_and_several_ids(tmp_path: Path, capsys: Capture) -> None:
    for name in ("a.ids", "b.ids", "c, d.ids"):
        (tmp_path / name).write_text("", encoding="utf-8")
    path = tmp_path / "m.csv"
    row = "LOD300,Pset_DoorCommon.FireRating,{}"
    for cell in ("a.ids; b.ids", '"a.ids, b.ids"', '"c, d.ids"'):
        path.write_text(LOIN.format(prop="Property", row=row.format(cell)), encoding="utf-8")
        code, info = run(loin, capsys, path, "--ids-dir", tmp_path)
        assert code == 0, info["findings"]
    path.write_text(LOIN.format(prop="Property", row=row.format("a.ids; x.ids")), encoding="utf-8")
    _, info = run(loin, capsys, path, "--ids-dir", tmp_path)
    assert rules(info) == ["ids-not-found"] and "): x.ids not in" in info["findings"][0]["detail"]
    path.write_text(LOIN.format(prop="Property", row="1300,Pset_DoorCommon.FireRating,a.ids"), "utf-8")
    assert rules(run(loin, capsys, path)[1]) == ["lod-value"]


def test_loin_unquoted_comma_is_a_finding(tmp_path: Path, capsys: Capture) -> None:
    path = tmp_path / "m.csv"
    row = "300,Pset_DoorCommon.FireRating,Pset_DoorCommon.Reference,a.ids"
    path.write_text(LOIN.format(prop="Property", row=row), encoding="utf-8")
    code, info = run(loin, capsys, path)
    assert code == 1 and rules(info) == ["column-count"]


# --- issue_set_check --------------------------------------------------------------------


def issue(tmp_path: Path, register: str, *files: str) -> list[object]:
    (tmp_path / "register.csv").write_text(register, encoding="utf-8")
    folder = tmp_path / "issue"
    folder.mkdir(exist_ok=True)
    for old in folder.iterdir():
        old.unlink()
    for name in files:
        (folder / name).write_bytes(b"%PDF")
    return [folder, "--register", tmp_path / "register.csv"]


TWICE = (
    "Sheet Number,Sheet Name,Current Revision,Sheet Collection\n"
    "A-101,Ground,P01,Permit\nA-101,Roof,P02,Tender\n"
)
COLLECTION = ["--collection-col", "Sheet Collection"]


def test_issue_set_repeated_number_missing_file(tmp_path: Path, capsys: Capture) -> None:
    args = issue(tmp_path, TWICE, "A-101_P02_Roof.pdf")
    code, info = run(issue_set, capsys, *args)
    assert code == 1 and rules(info) == ["duplicate-number", "missing"]
    assert info["findings"][1]["detail"].startswith("A-101 Ground:")
    code, info = run(issue_set, capsys, *args, *COLLECTION)
    assert code == 1 and rules(info) == ["missing"]


def test_issue_set_repeated_number_complete_set(tmp_path: Path, capsys: Capture) -> None:
    args = issue(tmp_path, TWICE, "A-101_P01_Ground.pdf", "A-101_P02_Roof.pdf")
    assert rules(run(issue_set, capsys, *args)[1]) == ["duplicate-number"]  # no false mismatches
    code, info = run(issue_set, capsys, *args, *COLLECTION)
    assert code == 0, info["findings"]
    same = TWICE.replace("Tender", "Permit")
    args = issue(tmp_path, same, "A-101_P01_Ground.pdf", "A-101_P02_Roof.pdf", "A-101_P03_Attic.pdf")
    code, info = run(issue_set, capsys, *args, *COLLECTION)
    assert rules(info) == ["duplicate-number", "duplicate"]
    assert info["findings"][1]["file"] == "A-101_P03_Attic.pdf"


def test_issue_set_collection_in_file_name(tmp_path: Path, capsys: Capture) -> None:
    register = TWICE.replace("Roof,P02", "Ground,P01")  # same number, name and revision
    files = ("Permit_A-101_P01_Ground.pdf", "Tender_A-101_P01_Ground.pdf")
    pattern = ["--pattern", "{collection}_{number}_{rev}_{name}"]
    args = [*issue(tmp_path, register, *files), *pattern]
    code, info = run(issue_set, capsys, *args, *COLLECTION)
    assert code == 0, info["findings"]
    args = [*issue(tmp_path, register, files[0], "Other_A-101_P01_Ground.pdf"), *pattern]
    assert rules(run(issue_set, capsys, *args, *COLLECTION)[1]) == ["extra", "missing"]
    assert issue_set.main([*map(str, args)]) == 2  # {collection} without --collection-col


def test_issue_set_missing_keys_are_unique(tmp_path: Path, capsys: Capture) -> None:
    args = [*map(str, issue(tmp_path, TWICE)), "--ext", "pdf,dwg", "--format", "issues"]
    assert issue_set.main(args) == 1
    keys = [i["data"]["key"] for i in json.loads(capsys.readouterr().out)["issues"]]
    assert len(keys) == 5 and len(set(keys)) == 5


def test_issue_set_missing_revision_column_is_a_finding(tmp_path: Path, capsys: Capture) -> None:
    args = issue(tmp_path, "Sheet Number,Sheet Name\nA-101,Ground\n", "A-101_P01_Ground.pdf")
    code, info = run(issue_set, capsys, *args)
    assert code == 1 and rules(info) == ["not-checked"]
    code, info = run(issue_set, capsys, *args, "--rev-col", "")  # left out on purpose
    assert code == 0, info["findings"]


@pytest.mark.parametrize("title", ["Sheet List\n", '"Sheet List";"";""\n\n'])
def test_issue_set_skips_the_schedule_title(title: str, tmp_path: Path, capsys: Capture) -> None:
    register = title + "Sheet Number;Sheet Name;Current Revision\n;;\nA-101;Ground;P01\n"
    code, info = run(issue_set, capsys, *issue(tmp_path, register, "A-101_P01_Ground.pdf"))
    assert code == 0, info["findings"]


def test_issue_set_bad_register_rows(tmp_path: Path, capsys: Capture) -> None:
    head = "Sheet Number,Sheet Name,Current Revision\nA-101,Ground,P01\n"
    code, info = run(issue_set, capsys, *issue(tmp_path, head + ",Roof,P01\n", "A-101_P01_Ground.pdf"))
    assert code == 1 and rules(info) == ["no-number"]
    args = issue(tmp_path, head + "A-102,Roof, upper,P01\n", "A-101_P01_Ground.pdf")
    assert issue_set.main([*map(str, args)]) == 2
    assert "line 3 has more values" in capsys.readouterr().err


# --- pointcloud_summary -----------------------------------------------------------------

WGS84 = 'GEOGCS["WGS 84",DATUM["WGS_1984",SPHEROID["WGS 84",6378137,298.257]],UNIT["degree",0.0174532925]]'
DEGREES = [(10.0, 50.0, 100.0, 2), (10.1, 50.1, 110.0, 2)]


@pytest.mark.parametrize(
    "wkt",
    [
        WGS84,
        f'COMPD_CS["WGS 84 + EGM96",{WGS84},VERT_CS["EGM96 height",UNIT["metre",1]]]',
        'GEOGCRS["WGS 84",CS[ellipsoidal,2],ANGLEUNIT["degree",0.0174532925]]',
    ],
)
def test_pointcloud_geographic_wkt(wkt: str, tmp_path: Path, capsys: Capture) -> None:
    near = {"scale": 1e-7, "offset": (10.0, 50.0, 100.0)}
    path = make_las(tmp_path / "g.las", points=DEGREES, epsg=None, wkt=wkt, version=(1, 4), fmt=6, **near)
    code, info = run(cloud, capsys, path, "--max-scale", "0.02")
    assert code == 1 and rules(info) == ["geographic-crs"]
    assert info["size_m"] is None and info["points_per_m2"] is None and "linear_unit" not in info["crs"]
    assert cloud.main([str(path)]) == 1
    assert "not computed" in capsys.readouterr().out


def test_pointcloud_geographic_geokeys(tmp_path: Path, capsys: Capture) -> None:
    path = make_las(tmp_path / "g.las", points=DEGREES, epsg=4326, unit=None)
    raw = path.read_bytes()
    key_3072 = b"\x00\x0c\x00\x00\x01\x00" + (4326).to_bytes(2, "little")
    assert raw.count(key_3072) == 1
    path.write_bytes(raw.replace(key_3072, b"\x00\x08" + key_3072[2:]))  # key 2048 instead
    code, info = run(cloud, capsys, path)
    assert code == 1 and rules(info) == ["geographic-crs", "coarse-scale"]  # 0.001 degree is 111 m
    assert info["crs"] == {"epsg": 4326, "geographic": True} and info["size_m"] is None


def projected(unit: str) -> str:
    return f'PROJCS["Site grid",{WGS84},PROJECTION["Transverse_Mercator"],{unit}]'


def test_pointcloud_wkt_unit_comes_from_the_factor(tmp_path: Path, capsys: Capture) -> None:
    points = [(0, 0, 0, 2), (10_000, 5_000, 1000, 2)]
    wkt = projected('UNIT["Millimetre",0.001]')
    path = make_las(tmp_path / "mm.las", points=points, epsg=None, wkt=wkt, scale=1.0)
    code, info = run(cloud, capsys, path)
    assert code == 1 and rules(info) == ["non-metre-units"]
    assert info["crs"]["linear_unit"] == "millimetre" and info["size_m"] == pytest.approx([10, 5, 1])
    unit = cloud.wkt_linear_unit
    assert unit(projected('UNIT["Foot_US",0.3048006096012192]')) == "US survey foot"
    assert unit(projected('UNIT["foot",0.3048]')) == "foot"
    assert unit(projected('UNIT["Meter",1.0]')) == "metre"
    assert unit(projected('UNIT["metre"]')) == "metre"
    assert unit(projected('UNIT["Millimetre"]')) is None
    assert cloud.unit_metres(unit(projected('UNIT["link",0.201168]'))) == pytest.approx(0.201168)


def test_pointcloud_crs_without_code_or_unit(tmp_path: Path, capsys: Capture) -> None:
    points = [(0, 0, 0, 2), (10, 5, 1, 2)]
    path = make_las(tmp_path / "u.las", points=points, epsg=32767, unit=None)
    code, info = run(cloud, capsys, path)
    assert code == 1 and rules(info) == ["unit-unknown"]
    path = make_las(tmp_path / "x.las", points=points, epsg=32767, unit=9005)  # a foot it does not know
    code, info = run(cloud, capsys, path)
    assert code == 1 and rules(info) == ["non-metre-units"] and info["size_m"] is None


def test_pointcloud_truncated_file(tmp_path: Path, capsys: Capture) -> None:
    path = make_las(tmp_path / "t.las", points=[(0, 0, 0, 2), (10, 5, 1, 2)])
    path.write_bytes(path.read_bytes()[:-20])
    code, info = run(cloud, capsys, path)
    assert code == 1 and rules(info) == ["truncated"]


# --- catalog_check, dxf_audit -----------------------------------------------------------


def test_catalog_nan_and_no_types(tmp_path: Path, capsys: Capture) -> None:
    (tmp_path / "Door.rfa").write_bytes(b"")
    txt = tmp_path / "Door.txt"
    header = ",Width##LENGTH##MILLIMETERS\n"
    txt.write_text(header + "A,nan\nB,inf\nC,1_000\nD,9e2\n", encoding="utf-8")
    code, info = run(catalog, capsys, txt)
    assert code == 1 and rules(info) == ["not-a-number"] * 3
    txt.write_text(header, encoding="utf-8")
    code, info = run(catalog, capsys, txt)
    assert code == 1 and rules(info) == ["no-types"]


def test_dxf_true_color_is_an_override(tmp_path: Path, capsys: Capture) -> None:
    doc = ezdxf.new("R2018")
    doc.units = ezdxf.units.MM
    doc.layers.add("A-WALL")
    line = doc.modelspace().add_line((0, 0), (1, 0), dxfattribs={"layer": "A-WALL"})
    line.dxf.true_color = 0xFF0000  # group code 420 without 62
    path = tmp_path / "c.dxf"
    doc.saveas(path)
    code, info = run(dxf, capsys, path)
    assert code == 1 and rules(info) == ["bylayer-overrides"]


# --- freecad asset, with a stand-in for FreeCAD -----------------------------------------

FREECAD = """
class _Doc:
    Name = "d"; Objects = []; RootObjects = [object()]
    def recompute(self): pass
def openDocument(path): return _Doc()
def closeDocument(name): pass
"""


@pytest.mark.parametrize(
    ("body", "code", "content"),
    [
        ("print('IfcOpenShell was not found')", 1, "old"),  # as in FreeCAD: a message, then return
        ("open(filename, 'w').close()", 1, "old"),
        ("raise RuntimeError('boom')", 1, "old"),
        ("open(filename, 'w').write('ISO-10303-21;')", 0, "ISO-10303-21;"),
    ],
)
def test_freecad_export_reports_failure(body: str, code: int, content: str, tmp_path: Path) -> None:
    stubs = tmp_path / "stubs"
    (stubs / "importers").mkdir(parents=True)
    (stubs / "FreeCAD.py").write_text(FREECAD, encoding="utf-8")
    (stubs / "importers" / "__init__.py").write_text("", encoding="utf-8")
    (stubs / "importers" / "exportIFC.py").write_text(
        f"def export(objects, filename, colors=None, preferences=None):\n    {body}\n", encoding="utf-8"
    )
    target = tmp_path / "out.ifc"
    target.write_text("old", encoding="utf-8")
    env = {**os.environ, "PYTHONPATH": str(stubs), "FC_IN": "in.FCStd", "FC_OUT": str(target)}
    command = [sys.executable, str(SKILLS / "freecad" / "assets" / "export_ifc.py")]
    done = subprocess.run(command, env=env, capture_output=True, text=True, check=False)
    assert done.returncode == code, done.stderr
    assert ("exported 1 root" in done.stdout) == (code == 0)
    assert target.read_text(encoding="utf-8") == content
    assert not list(tmp_path.glob("*.partial*"))
    env.pop("FC_OUT")
    assert subprocess.run(command, env=env, capture_output=True, check=False).returncode == 2
