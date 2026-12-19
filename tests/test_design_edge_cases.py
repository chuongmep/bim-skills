"""Messy-data cases for the design plugin scripts: wrong input must not give a clean result."""

from __future__ import annotations

import csv
import json
from pathlib import Path

import pytest
from conftest import load_script

SKILLS = "plugins/design/skills"
overlay = load_script(f"{SKILLS}/ai-render/scripts/control_overlay.py")
egress = load_script(f"{SKILLS}/building-codes/scripts/egress_calc.py")
area = load_script(f"{SKILLS}/area-calculation/scripts/area_check.py")
pareto = load_script(f"{SKILLS}/computational-design/scripts/pareto.py")
panel_types = load_script(f"{SKILLS}/computational-design/scripts/panel_types.py")
preflight = load_script(f"{SKILLS}/indesign/scripts/pdf_preflight.py")


# ---------------------------------------------------------------- ai-render/control_overlay

SIZE = (600, 400)
FACADE = (100, 75, 500, 350)


def _windows(nx: int, ny: int, box: tuple) -> list[tuple]:
    x0, y0, x1, y1 = box
    w, h = (x1 - x0) / nx, (y1 - y0) / ny
    return [
        (x0 + w * (i + 0.25), y0 + h * (j + 0.25), x0 + w * (i + 0.75), y0 + h * (j + 0.75))
        for i in range(nx)
        for j in range(ny)
    ]


def facade(nx: int, ny: int, *, box=FACADE, lineart=False, noise=0.0, brick=False, trees=0):
    """A facade with nx x ny windows, as a line drawing or as a shaded image with texture."""
    import numpy as np
    from PIL import Image, ImageDraw

    rng = np.random.default_rng(7)
    img = Image.new("L", SIZE, 255 if lineart else 220)
    draw = ImageDraw.Draw(img)
    if lineart:
        for rect in [box, *_windows(nx, ny, box)]:
            draw.rectangle(rect, outline=0, width=2)
        return img
    draw.rectangle(box, fill=170)
    if brick:
        for y in range(box[1], box[3], 10):
            draw.line((box[0], y, box[2], y), fill=125)
            for x in range(box[0] + (y // 10 % 2) * 12, box[2], 24):
                draw.line((x, y, x, y + 10), fill=125)
    for rect in _windows(nx, ny, box):
        draw.rectangle(rect, fill=80)
    pixels = np.asarray(img, dtype=float)
    yy, xx = np.ogrid[: SIZE[1], : SIZE[0]]
    for _ in range(trees):
        cx, cy = rng.integers(0, SIZE[0]), rng.integers(300, SIZE[1])
        leaves = np.kron(rng.integers(20, 160, (SIZE[1] // 4, SIZE[0] // 4)), np.ones((4, 4)))
        pixels = np.where((xx - cx) ** 2 + (yy - cy) ** 2 < 900, leaves, pixels)
    pixels = pixels + rng.normal(0, noise, pixels.shape) if noise else pixels
    return Image.fromarray(pixels.clip(0, 255).astype("uint8"))


def random_image(cell: int):
    import numpy as np
    from PIL import Image

    values = np.random.default_rng(3).integers(0, 255, (SIZE[1] // cell, SIZE[0] // cell))
    return Image.fromarray(np.kron(values, np.ones((cell, cell))).astype("uint8"))


OTHER_PLACE = (75, 100, 450, 325)
FAITHFUL = {
    "clean": lambda: facade(5, 4),
    "noise": lambda: facade(5, 4, noise=30),
    "brick": lambda: facade(5, 4, brick=True),
    "brick, trees and noise": lambda: facade(5, 4, brick=True, trees=6, noise=10),
}
WRONG = {
    "pixel noise": lambda: random_image(1),
    "coarse noise": lambda: random_image(4),
    "other building": lambda: facade(3, 2, box=OTHER_PLACE),
    "other building, noise": lambda: facade(3, 2, box=OTHER_PLACE, noise=30),
    "other building, brick": lambda: facade(3, 2, box=OTHER_PLACE, brick=True),
    "same outline, other windows": lambda: facade(3, 2),
    "same outline, other windows, noise": lambda: facade(3, 2, noise=40),
    "same outline, other windows, brick": lambda: facade(3, 2, brick=True),
    "one floor missing": lambda: facade(5, 3),
}


@pytest.mark.parametrize(
    ("image", "code"),
    [(f, 0) for f in FAITHFUL.values()] + [(f, 1) for f in WRONG.values()],
    ids=[f"faithful: {k}" for k in FAITHFUL] + [f"wrong: {k}" for k in WRONG],
)
def test_overlay_separates_the_design_from_texture_and_other_designs(
    image, code: int, tmp_path: Path, capsys
) -> None:
    control, ai = tmp_path / "lineart.png", tmp_path / "ai.png"
    facade(5, 4, lineart=True).save(control)
    image().save(ai)
    assert overlay.main([str(ai), str(control), "--format", "json"]) == code
    info = json.loads(capsys.readouterr().out)
    if code == 0:
        assert info["corrected_recall"] > 0.8
    else:
        assert info["corrected_recall"] < 0.65
    assert info["passed"] is (code == 0)


def test_overlay_random_noise_scores_about_zero(tmp_path: Path, capsys) -> None:
    control, ai = tmp_path / "lineart.png", tmp_path / "ai.png"
    facade(5, 4, lineart=True).save(control)
    random_image(1).save(ai)
    assert overlay.main([str(ai), str(control), "--tolerance-px", "8", "--format", "json"]) == 1
    assert json.loads(capsys.readouterr().out)["corrected_recall"] < 0.2


def test_overlay_light_lines_on_black_score_the_same(tmp_path: Path, capsys) -> None:
    from PIL import ImageOps

    control = facade(5, 4, lineart=True)
    ai = tmp_path / "ai.png"
    facade(5, 4, brick=True).save(ai)
    scores = []
    for name, image in {"dark.png": control, "light.png": ImageOps.invert(control)}.items():
        image.save(tmp_path / name)
        assert overlay.main([str(ai), str(tmp_path / name), "--format", "json"]) == 0
        scores.append(json.loads(capsys.readouterr().out)["corrected_recall"])
    assert scores[0] == pytest.approx(scores[1], abs=0.01)


# ---------------------------------------------------------------- storeys with the same name


def two_towers(path: Path, schema: str = "IFC4", names=("Tower A", "Tower B"), zero: bool = False) -> Path:
    """Two buildings that both have a "Level 1": 100 m2 in the first, 250 m2 in the second."""
    import ifcopenshell
    import ifcopenshell.guid

    model = ifcopenshell.file(schema=schema)
    new = ifcopenshell.guid.new
    owner = {}
    if schema == "IFC2X3":  # OwnerHistory is mandatory there
        person = model.createIfcPersonAndOrganization(
            model.createIfcPerson(), model.createIfcOrganization(Name="O")
        )
        app = model.createIfcApplication(person.TheOrganization, "1", "T", "T")
        owner = {
            "OwnerHistory": model.createIfcOwnerHistory(person, app, ChangeAction="ADDED", CreationDate=1)
        }
    m2 = model.createIfcSIUnit(None, "AREAUNIT", None, "SQUARE_METRE")
    project = model.createIfcProject(
        new(), **owner, Name="P", UnitsInContext=model.createIfcUnitAssignment([m2])
    )
    qto_name = "Qto_SpaceBaseQuantities" if schema == "IFC4" else "BaseQuantities"
    for tower, net in zip(names, (100.0, 0.0 if zero else 250.0), strict=True):
        building = model.createIfcBuilding(new(), **owner, Name=tower)
        storey = model.createIfcBuildingStorey(new(), **owner, Name="Level 1", Elevation=0.0)
        space = model.createIfcSpace(new(), **owner, Name=f"{tower}-101")
        space.ObjectType = "Office"
        qto = model.createIfcElementQuantity(
            new(),
            **owner,
            Name=qto_name,
            Quantities=[model.createIfcQuantityArea("NetFloorArea", None, None, net)],
        )
        for parent, child in ((project, building), (building, storey), (storey, space)):
            model.createIfcRelAggregates(new(), **owner, RelatingObject=parent, RelatedObjects=[child])
        model.createIfcRelDefinesByProperties(
            new(), **owner, RelatedObjects=[space], RelatingPropertyDefinition=qto
        )
    model.write(str(path))
    return path


@pytest.fixture
def factors(tmp_path: Path) -> Path:
    path = tmp_path / "factors.csv"
    path.write_text(
        "use,area_per_person_m2,width_per_person_mm,clause\nOffice,10,5,TEST cl. 1\n", encoding="utf-8"
    )
    return path


@pytest.mark.parametrize("schema", ["IFC4", "IFC2X3"])
def test_egress_keeps_storeys_of_two_buildings_apart(
    schema: str, tmp_path: Path, factors: Path, capsys
) -> None:
    model = two_towers(tmp_path / "t.ifc", schema)
    assert egress.main([str(model), "--factors", str(factors), "--format", "json"]) == 0
    info = json.loads(capsys.readouterr().out)
    assert {s["storey"]: s["occupant_load"] for s in info["storeys"]} == {
        "Tower A / Level 1": 10,
        "Tower B / Level 1": 25,
    }
    guids = {s["storey_guid"] for s in info["storeys"]}
    assert len(guids) == 2 and guids == {s["storey_guid"] for s in info["spaces"]}
    assert egress.main([str(model), "--factors", str(factors), "--format", "csv"]) == 0
    rows = list(csv.DictReader(capsys.readouterr().out.splitlines()))
    assert {r["storey_guid"] for r in rows} == guids


@pytest.mark.parametrize("schema", ["IFC4", "IFC2X3"])
def test_area_keeps_storeys_of_two_buildings_apart(schema: str, tmp_path: Path, capsys) -> None:
    model = two_towers(tmp_path / "t.ifc", schema)
    assert area.main([str(model), "--format", "json"]) == 0
    info = json.loads(capsys.readouterr().out)
    assert {g["storey"]: g["area_m2"] for g in info["groups"]} == {
        "Tower A / Level 1": 100.0,
        "Tower B / Level 1": 250.0,
    }


def test_storeys_stay_apart_when_the_buildings_share_a_name(tmp_path: Path, factors: Path, capsys) -> None:
    model = two_towers(tmp_path / "t.ifc", names=("Tower", "Tower"))
    assert area.main([str(model), "--format", "json"]) == 0
    groups = json.loads(capsys.readouterr().out)["groups"]
    assert len({g["storey"] for g in groups}) == 2
    assert egress.main([str(model), "--factors", str(factors), "--format", "json"]) == 0
    assert sorted(s["occupant_load"] for s in json.loads(capsys.readouterr().out)["storeys"]) == [10, 25]


def test_zero_area_is_a_finding(tmp_path: Path, factors: Path, capsys) -> None:
    model = two_towers(tmp_path / "t.ifc", zero=True)
    assert area.main([str(model)]) == 1
    assert "non-positive-area" in capsys.readouterr().err
    assert egress.main([str(model), "--factors", str(factors)]) == 1
    assert "missing-area" in capsys.readouterr().err


# ---------------------------------------------------------------- area_check --compare


def test_area_compare_rejects_another_type_source(tmp_path: Path, capsys) -> None:
    model = str(two_towers(tmp_path / "t.ifc"))
    previous = tmp_path / "previous.json"
    by_type = [model, "--group-by", "type"]
    assert area.main([*by_type, "--type-from", "name", "--format", "json"]) == 0
    previous.write_text(capsys.readouterr().out, encoding="utf-8")
    assert area.main([*by_type, "--compare", str(previous)]) == 2
    assert "type_from" in capsys.readouterr().err
    assert area.main([*by_type, "--type-from", "name", "--compare", str(previous)]) == 0
    # grouped by storey, the type source does not matter
    assert area.main([model, "--type-from", "name", "--format", "json"]) == 0
    capsys.readouterr()


def test_area_compare_with_json_of_an_older_version(tmp_path: Path, capsys) -> None:
    model = str(two_towers(tmp_path / "t.ifc"))
    old = {"quantity": "NetFloorArea", "predefined_type": "auto", "group_by": "storey"}
    previous = tmp_path / "previous.json"
    previous.write_text(json.dumps({**old, "groups": [{"storey": "Level 1", "area_m2": 350.0}]}))
    assert area.main([model, "--compare", str(previous)]) == 2
    assert "same name" in capsys.readouterr().err
    previous.write_text(json.dumps({**old, "groups": [{"storey": "Level 1", "area_m2": None}]}))
    assert area.main([model, "--compare", str(previous)]) == 2
    measured = {**old, "sources": {"geometry": 3}, "groups": []}
    previous.write_text(json.dumps(measured))
    assert area.main([model, "--compare", str(previous)]) == 2
    assert "--from-geometry" in capsys.readouterr().err


@pytest.mark.parametrize("option", ["--tolerance", "--expect-total", "--compare-abs"])
def test_area_rejects_nan_limits(option: str, tmp_path: Path) -> None:
    assert area.main([str(two_towers(tmp_path / "t.ifc")), option, "nan"]) == 2


# ---------------------------------------------------------------- egress_calc factors

HEADER = "use,area_per_person_m2,fixed_occupants,width_per_person_mm,min_width_mm\n"


@pytest.mark.parametrize(
    ("rows", "message"),
    [
        ("Office,10,,5,\noffice,20,,5,\n", "twice"),
        ("Office,10,,-5,\n", "width_per_person_mm"),
        ("Office,nan,,5,\n", "area_per_person_m2"),
        ("Office,inf,,5,\n", "area_per_person_m2"),
        ("Office,,-3,5,\n", "fixed_occupants"),
        ("Office,10,,5,-900\n", "min_width_mm"),
        ("Office,10 m2,,5,\n", "line 2 (Office)"),
        (",10,,5,\n", "no use"),
    ],
)
def test_egress_rejects_bad_factor_rows(rows: str, message: str, tmp_path: Path, capsys) -> None:
    model = two_towers(tmp_path / "t.ifc")
    path = tmp_path / "bad.csv"
    path.write_text(HEADER + rows, encoding="utf-8")
    assert egress.main([str(model), "--factors", str(path)]) == 2
    assert message in capsys.readouterr().err


def test_egress_accepts_zero_width_and_empty_lines(tmp_path: Path) -> None:
    path = tmp_path / "ok.csv"
    path.write_text(HEADER + "Office,10,,0,900\n,,,,\n", encoding="utf-8")
    assert egress.main([str(two_towers(tmp_path / "t.ifc")), "--factors", str(path)]) == 0


@pytest.mark.parametrize("value", ["25 persons", "nan", "-4"])
def test_egress_unreadable_fixed_occupants_is_a_finding(
    value: str, tmp_path: Path, factors: Path, capsys
) -> None:
    import ifcopenshell

    path = two_towers(tmp_path / "t.ifc")
    model = ifcopenshell.open(str(path))
    spaces = {s.Name: s for s in model.by_type("IfcSpace")}
    spaces["Tower A-101"].LongName = value
    spaces["Tower B-101"].LongName = " 12 "
    model.write(str(path))
    args = [str(path), "--factors", str(factors), "--fixed-from", "longname", "--format", "json"]
    assert egress.main(args) == 1
    info = json.loads(capsys.readouterr().out)
    assert [f["rule"] for f in info["findings"]] == ["bad-fixed-occupants"]
    assert [s["occupant_load"] for s in info["spaces"]] == [12]


# ---------------------------------------------------------------- computational-design


@pytest.mark.parametrize("value", ["nan", "inf", "-inf", ""])
def test_pareto_leaves_failed_runs_out(value: str, tmp_path: Path, capsys) -> None:
    runs = tmp_path / "runs.csv"
    runs.write_text(f"run_id,m_a,m_b,feasible\nR1,1,2,true\nR2,{value},1,true\n", encoding="utf-8")
    assert pareto.main([str(runs), "--min", "m_a", "--min", "m_b", "--format", "json"]) == 1
    out = capsys.readouterr()
    info = json.loads(out.out)
    assert info["unusable"] == ["R2"] and "R2" in out.err
    assert [r["run_id"] for r in info["front"]] == ["R1"]


def test_pareto_unknown_feasible_value_is_not_feasible(tmp_path: Path, capsys) -> None:
    runs = tmp_path / "runs.csv"
    runs.write_text(
        "run_id,m_a,m_b,feasible\nR1,1,2,TRUE\nR2,0,0,error\nR3,0,0,0.0\nR4,2,1,\n", encoding="utf-8"
    )
    assert pareto.main([str(runs), "--min", "m_a", "--min", "m_b", "--format", "json"]) == 1
    info = json.loads(capsys.readouterr().out)
    assert info["unusable"] == ["R2"] and info["infeasible"] == ["R3"]
    assert {r["run_id"] for r in info["front"]} == {"R1", "R4"}


@pytest.mark.parametrize("value", ["nan", "inf", "", "1,5 m"])
def test_panel_types_names_the_panel_with_a_bad_coordinate(value: str, tmp_path: Path, capsys) -> None:
    path = tmp_path / "panels.csv"
    good = ["0", "0", "0", "1", "0", "0", "1", "2", "0", "0", "2", "0"]
    with path.open("w", newline="", encoding="utf-8") as f:
        csv.writer(f).writerows([["id", *panel_types.COLUMNS], ["A", *good], ["B7", *good[:-1], value]])
    assert panel_types.main([str(path), "--units", "m"]) == 2
    assert "panel B7" in capsys.readouterr().err


def test_panel_types_json_corner_without_z_and_nan_limits(tmp_path: Path, capsys) -> None:
    path = tmp_path / "p.json"
    path.write_text(json.dumps([{"id": "Q", "corners": [[0, 0], [1, 0], [1, 1], [0, 1]]}]))
    assert panel_types.main([str(path)]) == 2
    assert "panel Q" in capsys.readouterr().err
    path.write_text(json.dumps([{"id": "Q", "corners": [[0, 0, 0], [1, 0, 0], [1, 1, 0], [0, 1, 0]]}]))
    assert panel_types.main([str(path)]) == 0
    assert panel_types.main([str(path), "--max-warp", "nan"]) == 2


# ---------------------------------------------------------------- indesign/pdf_preflight

XMP = """<?xpacket begin="" id="W5M0MpCehiHzreSzNTczkc9d"?>
<x:xmpmeta xmlns:x="adobe:ns:meta/"><rdf:RDF xmlns:rdf="http://www.w3.org/1999/02/22-rdf-syntax-ns#">
<rdf:Description rdf:about="" xmlns:dc="http://purl.org/dc/elements/1.1/"
 xmlns:photoshop="http://ns.adobe.com/photoshop/1.0/" xmlns:xmp="http://ns.adobe.com/xap/1.0/"
 xmp:CreatorTool="Adobe InDesign" {attributes}>{elements}</rdf:Description>
</rdf:RDF></x:xmpmeta><?xpacket end="w"?>"""


def pdf_with(path: Path, *, xmp: str | None = None, lines: tuple = (), uri: str = "") -> Path:
    from pypdf import PdfWriter
    from pypdf.annotations import Link
    from pypdf.generic import DecodedStreamObject, DictionaryObject, NameObject

    writer = PdfWriter()
    page = writer.add_blank_page(width=600, height=400)
    if lines:
        font = DictionaryObject(
            {
                NameObject("/Type"): NameObject("/Font"),
                NameObject("/Subtype"): NameObject("/Type1"),
                NameObject("/BaseFont"): NameObject("/Helvetica"),
            }
        )
        fonts = DictionaryObject({NameObject("/F1"): writer._add_object(font)})
        page[NameObject("/Resources")] = DictionaryObject({NameObject("/Font"): fonts})
        content = DecodedStreamObject()
        shown = " ".join(f"({line}) Tj 0 -20 Td" for line in lines)
        content.set_data(f"BT /F1 12 Tf 50 300 Td {shown} ET".encode())
        page[NameObject("/Contents")] = writer._add_object(content)
    if uri:
        writer.add_annotation(0, Link(rect=(0, 0, 50, 50), url=uri))
    if xmp is not None:
        stream = DecodedStreamObject()
        stream.set_data(xmp.encode())
        stream[NameObject("/Type")] = NameObject("/Metadata")
        stream[NameObject("/Subtype")] = NameObject("/XML")
        writer._root_object[NameObject("/Metadata")] = writer._add_object(stream)
    with path.open("wb") as f:
        writer.write(f)
    return path


def rules(pdf: Path, capsys, *options: str) -> list[str]:
    code = preflight.main([str(pdf), *options, "--format", "json"])
    found = [f["rule"] for f in json.loads(capsys.readouterr().out)["findings"]]
    assert code == (1 if found else 0)
    return found


@pytest.mark.parametrize(
    ("attributes", "elements"),
    [
        (
            "",
            '<dc:title><rdf:Alt><rdf:li xml:lang="x-default">Studio Name board</rdf:li></rdf:Alt></dc:title>',
        ),
        ("", "<dc:rights><rdf:Alt><rdf:li>(c) Studio Name</rdf:li></rdf:Alt></dc:rights>"),
        ("", "<dc:description><rdf:Alt><rdf:li>By Studio Name</rdf:li></rdf:Alt></dc:description>"),
        ('photoshop:Credit="Studio Name"', ""),
        ("", "<photoshop:Credit>Studio Name</photoshop:Credit>"),
    ],
)
def test_preflight_finds_names_anywhere_in_xmp(
    attributes: str, elements: str, tmp_path: Path, capsys
) -> None:
    pdf = pdf_with(tmp_path / "e.pdf", xmp=XMP.format(attributes=attributes, elements=elements))
    assert rules(pdf, capsys, "--forbid", "Studio Name") == ["forbidden-text"]
    assert rules(pdf, capsys, "--anonymous") == ["metadata-not-empty"]


def test_preflight_clean_xmp_passes(tmp_path: Path, capsys) -> None:
    empty = "<dc:title><rdf:Alt><rdf:li></rdf:li></rdf:Alt></dc:title>"
    pdf = pdf_with(tmp_path / "e.pdf", xmp=XMP.format(attributes="", elements=empty), lines=("Plan",))
    assert rules(pdf, capsys, "--anonymous", "--forbid", "Studio Name") == []


def test_preflight_broken_xmp_is_not_clean(tmp_path: Path, capsys) -> None:
    pdf = pdf_with(tmp_path / "e.pdf", xmp="<x:xmpmeta><broken>Studio Name")
    assert rules(pdf, capsys, "--anonymous") == ["xmp-unreadable"]
    assert rules(pdf, capsys, "--forbid", "Studio Name") == ["xmp-unreadable", "forbidden-text"]
    assert rules(pdf, capsys) == []


@pytest.mark.parametrize(
    "content",
    [
        {"lines": ("Studio", "Name")},
        {"lines": ("Stu-", "dio Name")},
        {"lines": ("S t u d i o  N a m e",)},
        {"lines": ("www.studioname.com",)},
        {"uri": "https://www.studioname.com/about"},
    ],
    ids=["two lines", "hyphenated", "tracked", "web address", "link"],
)
def test_preflight_finds_split_names_and_links(content: dict, tmp_path: Path, capsys) -> None:
    assert rules(pdf_with(tmp_path / "e.pdf", **content), capsys, "--forbid", "Studio Name") == [
        "forbidden-text"
    ]


def test_preflight_short_names_do_not_match_across_words(tmp_path: Path, capsys) -> None:
    pdf = pdf_with(tmp_path / "e.pdf", lines=("Solar chart",))
    assert rules(pdf, capsys, "--forbid", "Arch") == []
    assert preflight.main([str(pdf), "--forbid", " - "]) == 2
    assert preflight.main([str(pdf), "--max-mb", "nan"]) == 2


def test_preflight_names_pages_it_could_not_search(tmp_path: Path, capsys) -> None:
    pdf = pdf_with(tmp_path / "e.pdf")
    assert preflight.main([str(pdf), "--forbid", "Studio Name"]) == 0
    assert "page(s) 1" in capsys.readouterr().err


# ---------------------------------------------------------------- evals


def test_every_design_skill_has_evals() -> None:
    root = Path(__file__).resolve().parents[1] / SKILLS
    for skill in sorted(p.parent for p in root.glob("*/SKILL.md")):
        data = json.loads((skill / "evals" / "evals.json").read_text(encoding="utf-8"))
        assert data["skill_name"] == skill.name
        assert len(data["evals"]) >= 2
        assert all(len(case["assertions"]) >= 3 for case in data["evals"])
