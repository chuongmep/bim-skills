"""Tests for the documents plugin (Word template inspection and document checks)."""

from __future__ import annotations

import json
import zipfile
from pathlib import Path

import pytest
from conftest import load_script
from docx import Document

tool = load_script("plugins/documents/skills/document-writer/scripts/docx_template.py")


@pytest.fixture()
def template_docx(tmp_path: Path) -> Path:
    doc = Document()
    doc.sections[0].header.paragraphs[0].text = "ACME Engineering - [Project name]"
    doc.add_heading("Introduction", 1)
    doc.add_paragraph("Prepared for {{Client}}.")
    path = tmp_path / "company.docx"
    doc.save(path)
    return path


def as_dotx(source: Path, target: Path) -> Path:
    with zipfile.ZipFile(source) as zin, zipfile.ZipFile(target, "w") as zout:
        for item in zin.infolist():
            data = zin.read(item.filename)
            if item.filename == "[Content_Types].xml":
                data = data.replace(tool.DOCUMENT_TYPE, tool.TEMPLATE_TYPE)
            zout.writestr(item, data)
    return target


def test_inspect_reports_layout_styles_and_placeholders(
    template_docx: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert tool.main(["inspect", str(template_docx), "--format", "json"]) == 0
    info = json.loads(capsys.readouterr().out)
    assert info["sections"][0]["orientation"] == "portrait"
    assert "Heading 1" in info["headings"]
    texts = {p["text"] for p in info["placeholders"]}
    assert {"[Project name]", "{{Client}}"} <= texts


def test_dotx_is_inspected_and_converted(template_docx: Path, tmp_path: Path) -> None:
    dotx = as_dotx(template_docx, tmp_path / "company.dotx")
    with pytest.raises(ValueError):
        Document(str(dotx))  # python-docx alone cannot open it
    assert tool.main(["inspect", str(dotx)]) == 0
    out = tmp_path / "base.docx"
    assert tool.main(["convert", str(dotx), str(out)]) == 0
    assert Document(str(out)).paragraphs


def test_convert_onto_itself_keeps_the_source(template_docx: Path, tmp_path: Path) -> None:
    dotx = as_dotx(template_docx, tmp_path / "company.dotx")
    before = dotx.read_bytes()
    assert tool.main(["convert", str(dotx), str(dotx)]) == 2
    assert dotx.read_bytes() == before


def test_check_finds_writing_problems(template_docx: Path, tmp_path: Path, capsys) -> None:
    doc = Document()
    doc.core_properties.title = "BIM Execution Plan"
    doc.add_heading("Scope", 1)
    doc.add_heading("Details", 3)  # skips level 2
    fake = doc.add_paragraph()
    fake.add_run("Responsibilities").bold = True
    doc.add_paragraph("Model delivered by [Date].")
    report = tmp_path / "report.docx"
    doc.save(report)
    assert tool.main(["check", str(report), "--template", str(template_docx), "--format", "json"]) == 1
    rules = {f["rule"] for f in json.loads(capsys.readouterr().out)["findings"]}
    assert {"skipped-heading-level", "fake-heading", "placeholder-left"} <= rules
    assert "no-title-property" not in rules


def test_clean_document_passes(tmp_path: Path) -> None:
    doc = Document()
    doc.core_properties.title = "Clean"
    doc.add_heading("Scope", 1)
    doc.add_heading("Details", 2)
    doc.add_paragraph("All information is complete.")
    clean = tmp_path / "clean.docx"
    doc.save(clean)
    assert tool.main(["check", str(clean)]) == 0


def add_content_control(doc, *, text: str, props: str) -> None:
    from docx.oxml import parse_xml

    ns = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
    run = f"<w:p><w:r><w:t>{text}</w:t></w:r></w:p>" if text else "<w:p/>"
    sdt = f'<w:sdt xmlns:w="{ns}"><w:sdtPr>{props}</w:sdtPr><w:sdtContent>{run}</w:sdtContent></w:sdt>'
    doc.element.body.insert(0, parse_xml(sdt))


def test_only_unfilled_content_controls_are_placeholders(tmp_path: Path, capsys) -> None:
    doc = Document()
    doc.core_properties.title = "Report"
    doc.add_heading("Scope", 1)
    toc = '<w:docPartObj><w:docPartGallery w:val="Table of Contents"/></w:docPartObj>'
    add_content_control(doc, text="Contents", props=toc)
    add_content_control(doc, text="ACME Tower", props='<w:alias w:val="Project"/>')
    path = tmp_path / "filled.docx"
    doc.save(path)
    assert tool.main(["check", str(path)]) == 0, capsys.readouterr().out

    add_content_control(doc, text="Click here", props='<w:alias w:val="Client"/><w:showingPlcHdr/>')
    add_content_control(doc, text="", props='<w:tag w:val="Date"/>')
    doc.save(path)
    capsys.readouterr()
    assert tool.main(["check", str(path), "--format", "json"]) == 1
    details = [f["detail"] for f in json.loads(capsys.readouterr().out)["findings"]]
    assert sorted(details) == ["content control: Client", "content control: Date"]


def test_rejects_wrong_input(tmp_path: Path) -> None:
    assert tool.main(["inspect", str(tmp_path / "missing.docx")]) == 2
    other = tmp_path / "notes.txt"
    other.write_text("x", encoding="utf-8")
    assert tool.main(["inspect", str(other)]) == 2
    broken = tmp_path / "broken.docx"
    broken.write_text("not a zip", encoding="utf-8")
    assert tool.main(["check", str(broken)]) == 2
