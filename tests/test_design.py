"""Tests for the design plugin scripts other than area_check.py (in test_rhino.py)."""

from __future__ import annotations

import base64
import csv
import json
from pathlib import Path

import pytest
from conftest import load_script

gh_deps = load_script("plugins/design/skills/grasshopper/scripts/gh_deps.py")
panel_types = load_script("plugins/design/skills/computational-design/scripts/panel_types.py")
pareto = load_script("plugins/design/skills/computational-design/scripts/pareto.py")


# ---------------------------------------------------------------- grasshopper/gh_deps


def _item(name: str, value: str) -> str:
    return f'<item name="{name}" type_name="gh_string" type_code="10">{value}</item>'


def _object(kind: str, container_items: str) -> str:
    return (
        f'<chunk name="Object"><items>{_item("Name", kind)}</items>'
        f'<chunks><chunk name="Container"><items>{container_items}</items></chunk></chunks></chunk>'
    )


def build_ghx(path: Path, note: str, *, encoded_script: bool = False) -> Path:
    script = "# r: numpy==1.26.4\n# r: pandas\nimport numpy\n"
    script_value = base64.b64encode(script.encode()).decode() if encoded_script else script
    libraries = (
        '<chunk name="GHALibraries"><chunks>'
        f'<chunk name="Library" index="0"><items>{_item("Name", "Wallacei")}{_item("Author", "W")}'
        f"{_item('Version', '2.7.0')}{_item('Id', 'abc')}</items></chunk>"
        "</chunks></chunk>"
    )
    objects = (
        _object("Python 3 Script", _item("Text", script_value))
        + _object("Hops", _item("RemoteDefinitionLocation", "http://10.0.0.5:5000/solar"))
        + _object("Panel", _item("UserText", note))
    )
    xml = (
        '<?xml version="1.0" encoding="utf-8"?><Archive name="Root"><chunks>'
        f'<chunk name="Definition"><chunks>{libraries}'
        f'<chunk name="DefinitionObjects"><chunks>{objects}</chunks></chunk>'
        "</chunks></chunk></chunks></Archive>"
    )
    path.write_text(xml, encoding="utf-8")
    return path


def test_gh_deps_flags_undocumented_dependencies(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    path = build_ghx(tmp_path / "facade.ghx", "Purpose: facade study. Plug-ins: none")
    assert gh_deps.main([str(path), "--format", "json"]) == 1
    info = json.loads(capsys.readouterr().out)
    assert [lib["name"] for lib in info["libraries"]] == ["Wallacei"]
    assert {p["name"] for p in info["script_packages"]} == {"numpy", "pandas"}
    assert info["urls"] == ["http://10.0.0.5:5000/solar"]
    assert {f["rule"] for f in info["findings"]} == {
        "undocumented-plugin",
        "undocumented-script-package",
        "undocumented-url",
    }


def test_gh_deps_documented_definition_passes(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    note = "Needs Wallacei 2.7, numpy 1.26.4, pandas; Hops server 10.0.0.5:5000"
    path = build_ghx(tmp_path / "ok.ghx", note, encoded_script=True)
    assert gh_deps.main([str(path)]) == 0
    assert "Findings (0)" in capsys.readouterr().out


def test_gh_deps_ignore_and_bad_input(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    path = build_ghx(tmp_path / "f.ghx", "numpy pandas 10.0.0.5:5000")
    assert gh_deps.main([str(path), "--ignore", "wallacei"]) == 0
    assert gh_deps.main([str(tmp_path / "missing.ghx")]) == 2
    binary = tmp_path / "f.gh"
    binary.write_bytes(b"\x00\x01")
    assert gh_deps.main([str(binary)]) == 2
    broken = tmp_path / "broken.ghx"
    broken.write_text("<Archive><chunks>", encoding="utf-8")
    assert gh_deps.main([str(broken)]) == 2
    other = tmp_path / "other.ghx"
    other.write_text("<root/>", encoding="utf-8")
    assert gh_deps.main([str(other)]) == 2
    assert "error:" in capsys.readouterr().err


# ---------------------------------------------------------------- computational-design/panel_types


def write_panels(path: Path, panels: list[tuple[str, list[tuple[float, float, float]]]]) -> Path:
    with path.open("w", newline="", encoding="utf-8") as f:
        writer = csv.writer(f)
        writer.writerow(["id", *panel_types.COLUMNS])
        for pid, corners in panels:
            writer.writerow([pid, *[v for c in corners for v in c]])
    return path


def rect(x0: float, w: float, h: float, warp: float = 0.0) -> list[tuple[float, float, float]]:
    return [(x0, 0, 0), (x0 + w, 0, 0), (x0 + w, h, warp), (x0, h, 0)]


def test_panel_types_groups_within_tolerance(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    # metres: two 1.5 x 3.0 panels 1 mm apart, one 1.2 x 3.0, one warped 1.5 x 3.0
    panels = [
        ("A", rect(0, 1.5, 3.0)),
        ("B", rect(2, 1.501, 3.0)),
        ("C", rect(4, 1.2, 3.0)),
        ("D", rect(6, 1.5, 3.0, warp=0.008)),
    ]
    path = write_panels(tmp_path / "panels.csv", panels)
    assert panel_types.main([str(path), "--units", "m", "--tolerance", "2", "--format", "json"]) == 0
    info = json.loads(capsys.readouterr().out)
    assert info["panels"] == 4 and info["types"] == 2
    by_id = {r["id"]: r for r in info["panel_table"]}
    assert by_id["A"]["type"] == by_id["B"]["type"] == by_id["D"]["type"] != by_id["C"]["type"]
    assert by_id["A"]["warp_mm"] == 0
    assert 3 < by_id["D"]["warp_mm"] < 8  # one corner lifted 8 mm
    assert panel_types.main([str(path), "--units", "m", "--max-warp", "1"]) == 1
    assert "warp-exceeds-limit" in capsys.readouterr().err


def test_panel_types_handed_separates_mirror_images(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    trapezoid = [(0, 0, 0), (1000, 0, 0), (800, 2000, 0), (0, 2000, 0)]
    # mirror image, listed with the same winding seen from the outside face (so in reverse)
    mirrored = [(-x, y, z) for x, y, z in reversed(trapezoid)]
    path = write_panels(tmp_path / "t.csv", [("L", trapezoid), ("R", mirrored)])
    assert panel_types.main([str(path), "--format", "json"]) == 0
    assert json.loads(capsys.readouterr().out)["types"] == 1
    assert panel_types.main([str(path), "--handed", "--format", "json"]) == 0
    assert json.loads(capsys.readouterr().out)["types"] == 2


def test_panel_types_bad_input(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    bad = tmp_path / "bad.csv"
    bad.write_text("id,x1,y1\nA,0,0\n", encoding="utf-8")
    assert panel_types.main([str(bad)]) == 2
    assert panel_types.main([str(tmp_path / "none.csv")]) == 2
    js = tmp_path / "p.json"
    js.write_text(json.dumps([{"id": "T", "corners": [[0, 0, 0], [1, 0, 0], [0, 1, 0]]}]), encoding="utf-8")
    assert panel_types.main([str(js)]) == 2
    utf16 = write_panels(tmp_path / "u.csv", [("A", rect(0, 1000, 2000))])
    utf16.write_bytes(utf16.read_text(encoding="utf-8").encode("utf-16"))
    assert panel_types.main([str(utf16)]) == 0


# ---------------------------------------------------------------- computational-design/pareto


def write_runs(path: Path, rows: list[dict]) -> Path:
    with path.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    return path


RUNS = [
    {"run_id": "R1", "m_daylit": 100, "m_cost": 50, "feasible": "true"},
    {"run_id": "R2", "m_daylit": 120, "m_cost": 60, "feasible": "true"},
    {"run_id": "R3", "m_daylit": 90, "m_cost": 70, "feasible": "true"},  # dominated by R1
    {"run_id": "R4", "m_daylit": 200, "m_cost": 10, "feasible": "false"},  # best but infeasible
]


def test_pareto_front_and_infeasible_runs(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    path = write_runs(tmp_path / "runs.csv", RUNS)
    plot = tmp_path / "front.png"
    args = [str(path), "--max", "m_daylit", "--min", "m_cost", "--plot", str(plot), "--format", "json"]
    assert pareto.main(args) == 0
    info = json.loads(capsys.readouterr().out)
    assert {r["run_id"] for r in info["front"]} == {"R1", "R2"}
    assert info["infeasible"] == ["R4"]
    assert plot.stat().st_size > 1000
    assert pareto.main([str(path), "--max", "m_daylit", "--min", "m_cost", "--format", "csv"]) == 0
    fronts = {r["run_id"]: r["front"] for r in csv.DictReader(capsys.readouterr().out.splitlines())}
    assert fronts == {"R1": "1", "R2": "1", "R3": "2", "R4": ""}


def test_pareto_usage_errors(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    path = write_runs(tmp_path / "runs.csv", RUNS)
    assert pareto.main([str(path), "--max", "m_daylit"]) == 2
    assert pareto.main([str(path), "--max", "m_daylit", "--min", "nope"]) == 2
    bad = write_runs(tmp_path / "bad.csv", [{**RUNS[0], "m_cost": "n/a"}, RUNS[1]])
    assert pareto.main([str(bad), "--max", "m_daylit", "--min", "m_cost"]) == 1
    assert "non-numeric" in capsys.readouterr().err


# ---------------------------------------------------------------- ai-render/control_overlay

overlay = load_script("plugins/design/skills/ai-render/scripts/control_overlay.py")


def _drawing(path: Path, shift: int = 0, filled: bool = False, size=(320, 200)) -> Path:
    from PIL import Image, ImageDraw

    img = Image.new("RGB", size, "white")
    draw = ImageDraw.Draw(img)
    for x in (40, 120, 200):  # three windows on a facade
        box = (x + shift, 50, x + shift + 50, 140)
        if filled:
            draw.rectangle(box, fill=(70, 90, 120))
        else:
            draw.rectangle(box, outline="black", width=2)
    img.save(path)
    return path


def test_control_overlay_passes_faithful_and_fails_moved(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    control = _drawing(tmp_path / "lineart.png")
    faithful = _drawing(tmp_path / "ai_ok.png", filled=True)
    moved = _drawing(tmp_path / "ai_moved.png", shift=25, filled=True)
    out = tmp_path / "check.png"
    args = [str(faithful), str(control), "--overlay", str(out), "--format", "json"]
    assert overlay.main(args) == 0
    info = json.loads(capsys.readouterr().out)
    assert info["line_recall"] > 0.9 and out.stat().st_size > 0
    assert overlay.main([str(moved), str(control), "--format", "json"]) == 1
    assert json.loads(capsys.readouterr().out)["line_recall"] < 0.6


def test_control_overlay_resizes_and_rejects_bad_input(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    control = _drawing(tmp_path / "lineart.png")
    big = _drawing(tmp_path / "ai_big.png", filled=True, size=(640, 400))
    assert overlay.main([str(big), str(control), "--format", "json"]) in (0, 1)
    assert json.loads(capsys.readouterr().out)["resized_ai"] is True
    square = _drawing(tmp_path / "ai_square.png", filled=True, size=(300, 300))
    assert overlay.main([str(square), str(control)]) == 2
    text = tmp_path / "not_image.png"
    text.write_text("nope", encoding="utf-8")
    assert overlay.main([str(text), str(control)]) == 2
    assert overlay.main([str(tmp_path / "none.png"), str(control)]) == 2
    assert overlay.main([str(control), str(control), "--min-recall", "2"]) == 2


# ---------------------------------------------------------------- building-codes/egress_calc

egress = load_script("plugins/design/skills/building-codes/scripts/egress_calc.py")

FACTORS = (
    "use,area_per_person_m2,width_per_person_mm,min_width_mm,quantity,clause\n"
    "Office,10,5,900,NetFloorArea,TEST cl. 1\n"
    "Assembly,1.5,5,1200,,TEST cl. 2\n"
)


def build_use_model(path: Path, spaces: list[dict]) -> Path:
    import ifcopenshell
    import ifcopenshell.guid

    model = ifcopenshell.file(schema="IFC4")
    new = ifcopenshell.guid.new
    mm = model.createIfcSIUnit(None, "LENGTHUNIT", "MILLI", "METRE")
    m2 = model.createIfcSIUnit(None, "AREAUNIT", None, "SQUARE_METRE")
    project = model.createIfcProject(new(), Name="P", UnitsInContext=model.createIfcUnitAssignment([mm, m2]))
    storeys: dict[str, object] = {}
    by_name: dict[str, object] = {}
    for spec in spaces:
        name = spec.get("storey") or "L1"
        if not spec.get("parent") and name not in storeys:
            storeys[name] = model.createIfcBuildingStorey(new(), Name=name, Elevation=spec.get("elev", 0.0))
            model.createIfcRelAggregates(new(), RelatingObject=project, RelatedObjects=[storeys[name]])
        space = model.createIfcSpace(new(), Name=spec["name"], ObjectType=spec["use"])
        if spec.get("predefined"):
            space.PredefinedType = spec["predefined"]
        by_name[spec["name"]] = space
        if spec.get("parent"):
            model.createIfcRelAggregates(
                new(), RelatingObject=by_name[spec["parent"]], RelatedObjects=[space]
            )
        else:
            model.createIfcRelAggregates(new(), RelatingObject=storeys[name], RelatedObjects=[space])
        if spec.get("net") is not None:
            qto = model.createIfcElementQuantity(
                new(),
                Name="Qto_SpaceBaseQuantities",
                Quantities=[model.createIfcQuantityArea("NetFloorArea", None, None, spec["net"])],
            )
            model.createIfcRelDefinesByProperties(
                new(), RelatedObjects=[space], RelatingPropertyDefinition=qto
            )
    model.write(str(path))
    return path


def test_egress_loads_and_widths(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    factors = tmp_path / "factors.csv"
    factors.write_text(FACTORS, encoding="utf-8")
    model = build_use_model(
        tmp_path / "m.ifc",
        [
            {"name": "101", "storey": "L1", "use": "Office", "net": 95.0},  # 9.5 -> 10 persons
            {"name": "102", "storey": "L1", "use": "Assembly", "net": 300.0},  # 200 persons
            {"name": "B01", "storey": "B1", "use": "office", "net": 20.0, "elev": -3000.0},
        ],
    )
    assert egress.main([str(model), "--factors", str(factors), "--format", "json"]) == 0
    info = json.loads(capsys.readouterr().out)
    by_space = {r["space"]: r for r in info["spaces"]}
    assert by_space["101"]["occupant_load"] == 10
    assert by_space["101"]["required_width_mm"] == 900  # minimum width governs (10 x 5 = 50)
    assert by_space["102"]["required_width_mm"] == 1200  # 200 x 5 = 1000 < 1200 minimum
    assert by_space["B01"]["clause"] == "TEST cl. 1"  # use matched case-insensitively
    assert [s["storey"] for s in info["storeys"]] == ["B1", "L1"]
    assert info["storeys"][1]["occupant_load"] == 210


def test_egress_missing_factor_is_an_issue(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    factors = tmp_path / "factors.csv"
    factors.write_text(FACTORS, encoding="utf-8")
    model = build_use_model(
        tmp_path / "m.ifc",
        [
            {"name": "201", "storey": "L2", "use": "Kitchen", "net": 30.0},
            {"name": "202", "storey": "L2", "use": "Office"},
        ],
    )
    assert egress.main([str(model), "--factors", str(factors), "--format", "issues"]) == 1
    doc = json.loads(capsys.readouterr().out)
    assert doc["schema"] == "bim-skills/issues@1"
    assert {i["data"]["rule"] for i in doc["issues"]} == {"missing-factor", "missing-area"}
    assert all(len(i["data"]["key"]) == 12 for i in doc["issues"])


def test_egress_rejects_bad_factors(tmp_path: Path) -> None:
    model = build_use_model(tmp_path / "m.ifc", [{"name": "1", "storey": "L1", "use": "Office", "net": 1.0}])
    bad = tmp_path / "bad.csv"
    bad.write_text("use,width_per_person_mm\nOffice,5\n", encoding="utf-8")
    assert egress.main([str(model), "--factors", str(bad)]) == 2
    assert egress.main([str(model), "--factors", str(tmp_path / "none.csv")]) == 2
    assert egress.main([str(model), "--factors", str(bad), "--use-from", "pset:nodot"]) == 2


def test_egress_excludes_nested_and_gfa_spaces(tmp_path: Path, capsys) -> None:
    factors = tmp_path / "factors.csv"
    factors.write_text(FACTORS, encoding="utf-8")
    model = build_use_model(
        tmp_path / "mixed.ifc",
        [
            {"name": "101", "storey": "L1", "use": "Office", "net": 100.0},
            {"name": "GFA-L1", "storey": "L1", "use": "Office", "predefined": "GFA", "net": 120.0},
            {"name": "101a", "use": "Office", "net": 20.0, "parent": "101"},
        ],
    )
    assert egress.main([str(model), "--factors", str(factors), "--format", "json"]) == 1
    info = json.loads(capsys.readouterr().out)
    assert info["nested"] == ["101a"]
    assert {r["space"] for r in info["spaces"]} == {"101"}
    (storey,) = info["storeys"]
    assert len(storey.pop("storey_guid")) == 22
    assert storey == {"storey": "L1", "occupant_load": 10, "capacity_width_mm": 50.0}
    assert {f["rule"] for f in info["findings"]} == {"mixed-space-types"}

    assert (
        egress.main([str(model), "--factors", str(factors), "--predefined-type", "GFA", "--format", "json"])
        == 0
    )
    gfa = json.loads(capsys.readouterr().out)
    assert {r["space"] for r in gfa["spaces"]} == {"GFA-L1"}
    assert gfa["storeys"][0]["occupant_load"] == 12
    assert gfa["findings"] == []

    assert egress.main([str(model), "--factors", str(factors), "--format", "issues"]) == 1
    doc = json.loads(capsys.readouterr().out)
    assert {i["data"]["rule"] for i in doc["issues"]} == {"mixed-space-types"}


# ---------------------------------------------------------------- area-calculation/area_check

area = load_script("plugins/design/skills/area-calculation/scripts/area_check.py")


def test_area_compare_rejects_a_different_basis(tmp_path: Path, capsys) -> None:
    model = build_use_model(
        tmp_path / "m.ifc",
        [
            {"name": "101", "storey": "L1", "use": "Office", "net": 100.0},
            {"name": "102", "storey": "L1", "use": "Office", "net": 20.0},
        ],
    )
    previous = tmp_path / "previous.json"
    assert area.main([str(model), "--format", "json"]) == 0
    info = json.loads(capsys.readouterr().out)
    assert info["group_by"] == "storey"
    previous.write_text(json.dumps(info), encoding="utf-8")

    assert area.main([str(model), "--compare", str(previous), "--format", "json"]) == 0
    capsys.readouterr()

    assert area.main([str(model), "--group-by", "type", "--compare", str(previous)]) == 2
    assert "group_by" in capsys.readouterr().err
    assert area.main([str(model), "--quantity", "GrossFloorArea", "--compare", str(previous)]) == 2
    assert "quantity" in capsys.readouterr().err
    assert area.main([str(model), "--predefined-type", "all", "--compare", str(previous)]) == 2
    assert "predefined_type" in capsys.readouterr().err

    old = dict(info)
    old.pop("group_by")
    previous.write_text(json.dumps(old), encoding="utf-8")
    assert area.main([str(model), "--compare", str(previous)]) == 2
    assert "no group_by" in capsys.readouterr().err


# ---------------------------------------------------------------- indesign/pdf_preflight

preflight = load_script("plugins/design/skills/indesign/scripts/pdf_preflight.py")


def build_pdf(
    path: Path, width_mm: float, height_mm: float, author: str | None = None, font: bool = False
) -> Path:
    from pypdf import PdfWriter
    from pypdf.generic import DictionaryObject, NameObject

    writer = PdfWriter()
    page = writer.add_blank_page(width=width_mm / 25.4 * 72, height=height_mm / 25.4 * 72)
    if font:
        arial = DictionaryObject(
            {
                NameObject("/Type"): NameObject("/Font"),
                NameObject("/Subtype"): NameObject("/TrueType"),
                NameObject("/BaseFont"): NameObject("/Arial"),
            }
        )
        fonts = DictionaryObject({NameObject("/F1"): writer._add_object(arial)})
        page[NameObject("/Resources")] = DictionaryObject({NameObject("/Font"): fonts})
    if author:
        writer.add_metadata({"/Author": author, "/Creator": "Adobe InDesign"})
    with path.open("wb") as f:
        writer.write(f)
    return path


def test_pdf_preflight_clean_board_passes(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    pdf = build_pdf(tmp_path / "board.pdf", 841, 594)
    assert (
        preflight.main([str(pdf), "--size", "594x841", "--max-mb", "1", "--anonymous", "--format", "json"])
        == 0
    )
    info = json.loads(capsys.readouterr().out)
    assert info["pages"][0]["width_mm"] == pytest.approx(841, abs=0.2)


def test_pdf_preflight_findings(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    pdf = build_pdf(tmp_path / "entry.pdf", 420, 297, author="Jane Example Studio", font=True)
    args = [str(pdf), "--size", "841x594", "--max-mb", "0.0001", "--anonymous", "--forbid", "example studio"]
    assert preflight.main([*args, "--format", "json"]) == 1
    rules = [f["rule"] for f in json.loads(capsys.readouterr().out)["findings"]]
    assert set(rules) == {
        "page-size",
        "file-size",
        "font-not-embedded",
        "metadata-not-empty",
        "forbidden-text",
    }
    assert rules.count("metadata-not-empty") == 1  # Author only; Creator is the application


def test_pdf_preflight_bad_input(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    bad = tmp_path / "bad.pdf"
    bad.write_bytes(b"not a pdf")
    assert preflight.main([str(bad)]) == 2
    assert preflight.main([str(tmp_path / "none.pdf")]) == 2
    with pytest.raises(SystemExit):
        preflight.main([str(bad), "--size", "A1"])


def test_pdf_preflight_checks_the_file_name_for_anonymity(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    pdf = build_pdf(tmp_path / "ExampleStudio_entry.pdf", 420, 297)
    args = [str(pdf), "--anonymous", "--forbid", "Example Studio", "--format", "json"]
    assert preflight.main(args) == 1
    findings = json.loads(capsys.readouterr().out)["findings"]
    assert [(f["rule"], f["detail"]) for f in findings] == [
        ("filename-not-anonymous", "'Example Studio' found in file name 'ExampleStudio_entry.pdf'")
    ]
    clean = build_pdf(tmp_path / "entry.pdf", 420, 297)
    assert preflight.main([str(clean), "--anonymous", "--forbid", "Example Studio", "--format", "json"]) == 0
