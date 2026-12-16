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
