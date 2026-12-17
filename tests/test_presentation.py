"""Tests for the visualization plugin (presentation-deck template inspection)."""

from __future__ import annotations

import json
import zipfile
from pathlib import Path

import pytest
from conftest import load_script
from pptx import Presentation
from pptx.util import Cm

inspect = load_script("plugins/documents/skills/presentation-deck/scripts/template_inspect.py")


@pytest.fixture()
def template_pptx(tmp_path: Path) -> Path:
    prs = Presentation()
    prs.slide_width, prs.slide_height = Cm(33.867), Cm(19.05)  # 16:9
    slide = prs.slides.add_slide(prs.slide_layouts[0])
    slide.shapes.title.text = "Sample title"
    path = tmp_path / "company.pptx"
    prs.save(path)
    return path


def test_inspect_reports_layouts_theme_and_slides(
    template_pptx: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert inspect.main([str(template_pptx), "--format", "json"]) == 0
    info = json.loads(capsys.readouterr().out)
    assert info["aspect"] == "16:9"
    names = [layout["layout"] for layout in info["layouts"]]
    assert "Title Slide" in names and "Title and Content" in names
    title_slide = info["layouts"][names.index("Title Slide")]
    assert {p["idx"] for p in title_slide["placeholders"]} >= {0, 1}
    assert info["theme"]["fonts"]["headings"]
    assert info["slides"] == [{"number": 1, "layout": "Title Slide", "title": "Sample title"}]


def test_potx_is_converted_and_inspected(template_pptx: Path, tmp_path: Path) -> None:
    potx = tmp_path / "company.potx"
    # Build a .potx the way PowerPoint stores it: same package, template content type.
    with zipfile.ZipFile(template_pptx) as zin, zipfile.ZipFile(potx, "w") as zout:
        for item in zin.infolist():
            content = zin.read(item.filename)
            if item.filename == "[Content_Types].xml":
                content = content.replace(inspect.PRESENTATION_TYPE, inspect.TEMPLATE_TYPE)
            zout.writestr(item, content)
    with pytest.raises(ValueError):
        Presentation(str(potx))  # python-pptx alone cannot open it
    assert inspect.main([str(potx), "--format", "table"]) == 0
    out = tmp_path / "base.pptx"
    assert inspect.main([str(potx), "--convert", str(out)]) == 0
    assert len(Presentation(str(out)).slide_layouts) > 0

    # Converting onto the source must not truncate it.
    before = potx.read_bytes()
    assert inspect.main([str(potx), "--convert", str(potx)]) == 2
    assert potx.read_bytes() == before


def test_rejects_wrong_input(tmp_path: Path) -> None:
    assert inspect.main([str(tmp_path / "missing.pptx")]) == 2
    other = tmp_path / "notes.txt"
    other.write_text("x", encoding="utf-8")
    assert inspect.main([str(other)]) == 2
    broken = tmp_path / "broken.pptx"
    broken.write_text("not a zip", encoding="utf-8")
    assert inspect.main([str(broken)]) == 2


def test_check_finds_deck_problems(template_pptx: Path, tmp_path: Path, capsys) -> None:
    prs = Presentation(str(template_pptx))
    slide = prs.slides.add_slide(prs.slide_layouts[1])  # Title and Content
    slide.shapes.title.text = "Costs fell 12%"  # body placeholder left empty
    box = slide.shapes.add_textbox(Cm(1), Cm(1), Cm(3), Cm(1))
    box.text_frame.text = "A long sentence that cannot fit in a small box " * 4
    box.text_frame.paragraphs[0].runs[0].font.name = "Comic Sans MS"
    deck = tmp_path / "deck.pptx"
    prs.save(deck)
    assert inspect.main(["check", str(deck), "--template", str(template_pptx), "--format", "json"]) == 1
    found = {(f["rule"], f["slide"]) for f in json.loads(capsys.readouterr().out)["findings"]}
    assert ("sample-slide-left", 1) in found
    assert ("empty-placeholder", 2) in found
    assert ("font-not-in-theme", 2) in found
    assert ("text-overflow", 2) in found
    assert not any(rule == "layout-not-in-template" for rule, _ in found)


def test_check_clean_deck_and_layout_mismatch(template_pptx: Path, tmp_path: Path, capsys) -> None:
    prs = Presentation()
    slide = prs.slides.add_slide(prs.slide_layouts[5])  # Title Only
    slide.shapes.title.text = "Revenue grew in every region"
    clean = tmp_path / "clean.pptx"
    prs.save(clean)
    assert inspect.main(["check", str(clean), "--template", str(template_pptx)]) == 0
    slide.slide_layout.name = "Custom Layout"
    odd = tmp_path / "odd.pptx"
    prs.save(odd)
    capsys.readouterr()
    assert inspect.main(["check", str(odd), "--template", str(template_pptx), "--format", "json"]) == 1
    rules = [f["rule"] for f in json.loads(capsys.readouterr().out)["findings"]]
    assert rules == ["layout-not-in-template"]
    assert inspect.main(["check", str(tmp_path / "missing.pptx")]) == 2


def test_check_swapped_theme_fonts_fail_against_template(template_pptx: Path, tmp_path: Path, capsys) -> None:
    deck = tmp_path / "swapped.pptx"
    with zipfile.ZipFile(template_pptx) as zin, zipfile.ZipFile(deck, "w") as zout:
        for item in zin.infolist():
            data = zin.read(item.filename)
            if item.filename.startswith("ppt/theme/"):
                data = data.replace(b'typeface="Calibri"', b'typeface="Comic Sans MS"')
            zout.writestr(item, data)
    prs = Presentation(str(deck))
    box = prs.slides[0].shapes.add_textbox(Cm(1), Cm(5), Cm(20), Cm(3))
    box.text_frame.text = "Short"
    box.text_frame.paragraphs[0].runs[0].font.name = "Comic Sans MS"
    prs.save(deck)
    assert inspect.main(["check", str(deck), "--template", str(template_pptx), "--format", "json"]) == 1
    found = {(f["rule"], f["detail"]) for f in json.loads(capsys.readouterr().out)["findings"]}
    assert ("theme-font-not-in-template", "body: Comic Sans MS") in found
    assert any(rule == "font-not-in-theme" for rule, _ in found)
