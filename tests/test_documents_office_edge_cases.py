"""Edge cases of the Word, Excel and PowerPoint checks in the documents plugin."""

from __future__ import annotations

import json
import re
import zipfile
from datetime import date
from pathlib import Path
from types import SimpleNamespace

import pytest
from conftest import load_script
from docx import Document
from docx.enum.style import WD_STYLE_TYPE
from docx.oxml import parse_xml
from openpyxl import Workbook
from pptx import Presentation
from pptx.dml.color import RGBColor
from pptx.util import Cm, Pt

SKILLS = "plugins/documents/skills"
word = load_script(f"{SKILLS}/document-writer/scripts/docx_template.py")
xlsx = load_script(f"{SKILLS}/spreadsheet-builder/scripts/xlsx_check.py")
deck_check = load_script(f"{SKILLS}/presentation-deck/scripts/template_inspect.py")
render = load_script(f"{SKILLS}/presentation-deck/scripts/deck_render.py")

NS_W = 'xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"'
RELS = "http://schemas.openxmlformats.org/package/2006/relationships"
OFFICE_RELS = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
CUSTOM = (
    '<Properties xmlns="http://schemas.openxmlformats.org/officeDocument/2006/custom-properties" '
    'xmlns:vt="http://schemas.openxmlformats.org/officeDocument/2006/docPropsVTypes">'
    '<property fmtid="{D5CDD505-2E9C-101B-9397-08002B2CF9AE}" pid="2" name="Margin">'
    "<vt:lpwstr>35 percent</vt:lpwstr></property></Properties>"
)


def rewrite(path: Path, edit) -> Path:
    """Apply ``edit(parts)`` to the package parts (a name -> bytes dict) and write it back."""
    with zipfile.ZipFile(path) as zf:
        parts = {n: zf.read(n) for n in zf.namelist()}
    edit(parts)
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as zf:
        for name, data in parts.items():
            zf.writestr(name, data)
    return path


def findings(tool, args: list[str], capsys) -> tuple[int, list[dict]]:
    capsys.readouterr()
    code = tool.main([*args, "--format", "json"])
    return code, json.loads(capsys.readouterr().out)["findings"]


# --- spreadsheet-builder -----------------------------------------------------------


def calculated(path: Path, results: list, *, full_calc: bool, formula: str = "A{r}/B{r}") -> Path:
    """A workbook with cached results, as XlsxWriter (full_calc) or Excel writes it."""
    wb = Workbook()
    ws = wb.active
    for r, _ in enumerate(results, start=1):
        ws.append([r, 0, "=" + formula.format(r=r)])
    wb.save(path)

    def edit(parts: dict) -> None:
        name = "xl/worksheets/sheet1.xml"
        values = iter(results)
        xml = parts[name].decode("utf-8")
        parts[name] = re.sub(r"</f><v ?/?>(</v>)?", lambda m: f"</f><v>{next(values)}</v>", xml).encode()
        if not full_calc:
            book = parts["xl/workbook.xml"].decode("utf-8")
            assert 'fullCalcOnLoad="1"' in book
            parts["xl/workbook.xml"] = book.replace(' fullCalcOnLoad="1"', "").encode()

    return rewrite(path, edit)


def test_xlsx_placeholder_zeros_of_xlsxwriter_are_not_results(tmp_path: Path, capsys) -> None:
    path = calculated(tmp_path / "xlsxwriter.xlsx", [0] * 5, full_calc=True)
    code, found = findings(xlsx, [str(path)], capsys)
    assert code == 1 and [f["rule"] for f in found] == ["not-calculated"]
    assert xlsx.main([str(path), "--structure-only"]) == 0
    assert "were not checked" in capsys.readouterr().err


def test_xlsx_real_zeros_from_excel_are_results(tmp_path: Path, capsys) -> None:
    path = calculated(tmp_path / "excel.xlsx", [0] * 5, full_calc=False)
    assert findings(xlsx, [str(path)], capsys) == (0, [])


def test_xlsx_partly_supplied_results_warn(tmp_path: Path, capsys) -> None:
    path = calculated(tmp_path / "mixed.xlsx", [3, 0, 2, 0], full_calc=True)
    assert xlsx.main([str(path)]) == 0
    assert "2 of 4 formula(s) hold 0" in capsys.readouterr().err


def column_book(path: Path, cells: dict) -> Path:
    wb = Workbook()
    ws = wb.active
    for r in range(2, 12):
        ws[f"A{r}"] = date(2027, 1, r)
        ws[f"C{r}"] = f"=A{r}+30"
    for where, value in cells.items():
        ws[where] = value
    wb.save(path)
    return path


def test_xlsx_typed_dates_and_text_overwrite_formulas(tmp_path: Path, capsys) -> None:
    path = column_book(tmp_path / "typed.xlsx", {"C4": date(2027, 3, 1), "C7": "see note", "C8": "n/a"})
    code, found = findings(xlsx, [str(path), "--structure-only"], capsys)
    assert code == 1
    assert {(f["rule"], f["cell"]) for f in found} >= {
        ("constant-in-formulas", "C4"),
        ("constant-in-formulas", "C7"),
        ("constant-in-formulas", "C8"),
    }


def test_xlsx_labels_of_stacked_tables_and_unit_columns_are_not_overwrites(tmp_path: Path, capsys) -> None:
    # a second table in the same columns: total, blank row, header, formulas
    cells = {"C1": "Due", "C5": "=SUM(C2:C4)", "C6": None, "C7": "Due"}
    path = column_book(tmp_path / "stacked.xlsx", cells)
    _, found = findings(xlsx, [str(path), "--structure-only"], capsys)
    assert not [f for f in found if f["rule"] == "constant-in-formulas"]

    wb = Workbook()
    wb.active.append(["=A5*B9", "kg", "=C5*D9", "kg", "=E5*F9", "kg", "=G5*H9"])
    units = tmp_path / "units.xlsx"
    wb.save(units)
    assert findings(xlsx, [str(units), "--structure-only"], capsys) == (0, [])


@pytest.mark.parametrize(
    ("formula", "external"),
    [
        ("=SUM(Budget[2024])", False),
        ("=SUM(Budget[[2024]:[2025]])", False),
        ("=Budget[2024]-Sheet!A1", False),
        ("=[1]Sheet1!A1", True),
        ("='[1]Sheet 1'!A1", True),
        ("=SUM(A1,[2]Data!B2)", True),
        ("=[1]!Rate", True),
    ],
)
def test_xlsx_year_columns_are_not_external_links(
    tmp_path: Path, capsys, formula: str, external: bool
) -> None:
    wb = Workbook()
    wb.active["A1"] = formula
    path = tmp_path / "link.xlsx"
    wb.save(path)
    _, found = findings(xlsx, [str(path), "--structure-only"], capsys)
    assert any(f["rule"] == "external-link" for f in found) is external


# --- document-writer ---------------------------------------------------------------


def clean_doc() -> Document:
    doc = Document()
    doc.core_properties.title = "Report"
    doc.core_properties.author = ""
    doc.core_properties.last_modified_by = ""
    doc.add_heading("Scope", 1)
    return doc


def test_docx_placeholders_in_header_tables_and_first_and_even_pages(tmp_path: Path, capsys) -> None:
    doc = clean_doc()
    section = doc.sections[0]
    section.different_first_page_header_footer = True
    section.first_page_header.paragraphs[0].text = "[CLIENT NAME]"
    section.even_page_footer.paragraphs[0].text = "Revision [Insert revision]"
    table = section.header.add_table(rows=1, cols=1, width=Cm(10))
    table.cell(0, 0).text = "[Document number]"
    doc.add_section()  # linked to the previous section: the same headers, reported once
    path = tmp_path / "headers.docx"
    doc.save(path)
    code, found = findings(word, ["check", str(path)], capsys)
    assert code == 1
    assert sorted(f["detail"] for f in found) == [
        "section 1 even page footer: [Insert revision]",
        "section 1 first page header: [CLIENT NAME]",
        "section 1 header: [Document number]",
    ]
    assert word.main(["inspect", str(path)]) == 0
    assert "header: [Document number]" in capsys.readouterr().out


def test_docx_placeholders_bare_tbd_and_split_text(tmp_path: Path, capsys) -> None:
    doc = clean_doc()
    doc.add_paragraph("Price: TBD")
    doc.add_paragraph("Lorem ipsum dolor sit amet.")
    inserted = f'<w:p {NS_W}><w:ins w:id="1" w:author="A"><w:r><w:t>[Client name]</w:t></w:r></w:ins></w:p>'
    doc.element.body.insert(0, parse_xml(inserted))
    path = tmp_path / "tbd.docx"
    doc.save(path)
    code, found = findings(word, ["check", str(path)], capsys)
    assert code == 1
    assert [f["detail"] for f in found] == ["body: [Client name]", "body: TBD", "body: Lorem ipsum"]


def test_docx_unrecognised_bracket_labels_are_named(tmp_path: Path, capsys) -> None:
    doc = clean_doc()
    doc.add_paragraph("Für [Projektname], siehe [ISO 9001] und [smith 2020].")
    path = tmp_path / "labels.docx"
    doc.save(path)
    assert word.main(["check", str(path)]) == 0
    err = capsys.readouterr().err
    assert "[Projektname]" in err and "[ISO 9001]" in err and "smith" not in err


def test_release_check_text_hidden_by_a_style(tmp_path: Path, capsys) -> None:
    doc = clean_doc()
    base = doc.styles.add_style("Internal", WD_STYLE_TYPE.CHARACTER)
    base.font.hidden = True
    derived = doc.styles.add_style("Internal Note", WD_STYLE_TYPE.CHARACTER)
    derived.base_style = base
    para = doc.styles.add_style("Internal Para", WD_STYLE_TYPE.PARAGRAPH)
    para.font.hidden = True
    path = tmp_path / "hidden.docx"
    doc.save(path)  # unused hidden styles are no finding
    assert findings(word, ["release-check", str(path)], capsys) == (0, [])

    doc.add_paragraph("Offer. ").add_run("Margin 35 percent internal", style="Internal Note")
    doc.add_paragraph("Walk-away price", style="Internal Para")
    shown = doc.add_paragraph().add_run("Shown", style="Internal")
    shown.font.hidden = False  # the run switches the style's hidden text off
    doc.save(path)
    code, found = findings(word, ["release-check", str(path)], capsys)
    assert code == 1 and [f["rule"] for f in found] == ["hidden-text"]
    assert found[0]["detail"].startswith("2 run(s)")


def test_release_check_direct_hidden_text_is_still_found(tmp_path: Path, capsys) -> None:
    doc = clean_doc()
    doc.add_paragraph().add_run("Internal").font.hidden = True
    doc.add_paragraph().add_run("Visible").font.hidden = False
    path = tmp_path / "direct.docx"
    doc.save(path)
    _, found = findings(word, ["release-check", str(path)], capsys)
    assert [f["detail"][:8] for f in found if f["rule"] == "hidden-text"] == ["1 run(s)"]


@pytest.mark.parametrize("tag", ["tcPrChange", "cellIns", "cellDel", "cellMerge"])
def test_release_check_table_cell_revisions(tmp_path: Path, capsys, tag: str) -> None:
    doc = clean_doc()
    table = doc.add_table(rows=1, cols=1)
    table.rows[0]._tr.get_or_add_trPr().append(parse_xml(f"<w:tblHeader {NS_W}/>"))
    cell = table.cell(0, 0)._tc.get_or_add_tcPr()
    cell.append(parse_xml(f'<w:{tag} {NS_W} w:id="1" w:author="Reviewer"/>'))
    path = tmp_path / "cells.docx"
    doc.save(path)
    _, found = findings(word, ["release-check", str(path)], capsys)
    assert [(f["rule"], f["detail"].split(":")[0]) for f in found] == [("tracked-changes", f"{tag} 1")]


def test_release_check_custom_properties_and_local_paths(tmp_path: Path, capsys) -> None:
    doc = clean_doc()
    path = tmp_path / "paths.docx"
    doc.save(path)

    def edit(parts: dict) -> None:
        parts["docProps/custom.xml"] = CUSTOM.encode()
        parts["word/_rels/settings.xml.rels"] = (
            f'<Relationships xmlns="{RELS}"><Relationship Id="rId1" '
            f'Type="{OFFICE_RELS}/attachedTemplate" TargetMode="External" '
            'Target="file:///C:/Users/jane.doe/secret/T.dotx"/></Relationships>'
        ).encode()
        rels = parts["word/_rels/document.xml.rels"].decode()
        link = (
            f'<Relationship Id="rId99" Type="{OFFICE_RELS}/hyperlink" TargetMode="External" '
            'Target="\\\\server\\share\\prices.xlsx"/><Relationship Id="rId98" '
            f'Type="{OFFICE_RELS}/hyperlink" TargetMode="External" Target="https://example.org/"/>'
        )
        parts["word/_rels/document.xml.rels"] = rels.replace(
            "</Relationships>", link + "</Relationships>"
        ).encode()

    rewrite(path, edit)
    code, found = findings(word, ["release-check", str(path)], capsys)
    assert code == 1
    text = "\n".join(f"{f['rule']} {f['detail']}" for f in found)
    assert "custom property 'Margin': 35 percent" in text and "jane.doe" in text
    assert "local-path hyperlink: \\\\server\\share\\prices.xlsx" in text
    assert "example.org" not in text
    _, found = findings(word, ["release-check", str(path), "--allow-metadata"], capsys)
    assert [f["rule"] for f in found] == ["local-path"]


# --- presentation-deck -------------------------------------------------------------


def titled(prs, title: str = "Costs fell"):
    slide = prs.slides.add_slide(prs.slide_layouts[5])
    slide.shapes.title.text = title
    return slide


def clean_deck():
    prs = Presentation()
    prs.core_properties.author = ""
    prs.core_properties.last_modified_by = ""
    return prs


def test_deck_table_text_is_checked(tmp_path: Path, capsys) -> None:
    prs = clean_deck()
    slide = titled(prs)
    table = slide.shapes.add_table(2, 2, Cm(1), Cm(5), Cm(20), Cm(2)).table
    table.cell(0, 0).text = "[CLIENT NAME] Lorem ipsum"
    run = table.cell(0, 0).text_frame.paragraphs[0].runs[0]
    run.font.name = "Comic Sans MS"
    run.font.color.rgb = RGBColor(0xFF, 0x00, 0xFF)
    path = tmp_path / "table.pptx"
    prs.save(path)
    code, found = findings(deck_check, ["check", str(path)], capsys)
    assert code == 1
    rules = sorted(f["rule"] for f in found)
    assert rules == ["colour-not-in-theme", "font-not-in-theme", "placeholder-left", "placeholder-left"]

    run.font.name, run.font.color.rgb = "Calibri", RGBColor(0, 0, 0)
    run.text = "Cost"
    prs.save(path)
    assert findings(deck_check, ["check", str(path)], capsys) == (0, [])
    table.cell(1, 1).text = "A long explanation that does not belong in a table cell. " * 40
    prs.save(path)
    _, found = findings(deck_check, ["check", str(path)], capsys)
    assert [f["rule"] for f in found] == ["text-overflow"]


def test_deck_slide_without_title(tmp_path: Path, capsys) -> None:
    prs = clean_deck()
    titled(prs)
    prs.slides.add_slide(prs.slide_layouts[6])  # Blank
    path = tmp_path / "untitled.pptx"
    prs.save(path)
    code, found = findings(deck_check, ["check", str(path)], capsys)
    assert code == 1 and [(f["rule"], f["slide"]) for f in found] == [("no-title", 2)]


def test_deck_notes_page_without_text_box(tmp_path: Path, capsys) -> None:
    prs = clean_deck()
    slide = titled(prs)
    body = slide.notes_slide.notes_placeholder
    body._element.getparent().remove(body._element)
    path = tmp_path / "notes.pptx"
    prs.save(path)
    assert findings(deck_check, ["check", str(path), "--external"], capsys) == (0, [])


def test_deck_external_lists_comments_and_metadata(tmp_path: Path, capsys) -> None:
    prs = clean_deck()
    prs.core_properties.author = "Jane Doe"
    titled(prs)
    path = tmp_path / "external.pptx"
    prs.save(path)

    def edit(parts: dict) -> None:
        parts["docProps/custom.xml"] = CUSTOM.encode()
        parts["ppt/comments/comment1.xml"] = (
            b'<p:cmLst xmlns:p="http://schemas.openxmlformats.org/presentationml/2006/main">'
            b'<p:cm authorId="0" idx="1"><p:text>too expensive</p:text></p:cm></p:cmLst>'
        )
        types = parts["[Content_Types].xml"].decode()
        override = (
            '<Override PartName="/ppt/comments/comment1.xml" ContentType="application/'
            'vnd.openxmlformats-officedocument.presentationml.comments+xml"/></Types>'
        )
        parts["[Content_Types].xml"] = types.replace("</Types>", override).encode()
        name = "ppt/slides/_rels/slide1.xml.rels"
        rel = (
            f'<Relationship Id="rId77" Type="{OFFICE_RELS}/comments" '
            'Target="../comments/comment1.xml"/></Relationships>'
        )
        parts[name] = parts[name].decode().replace("</Relationships>", rel).encode()

    rewrite(path, edit)
    assert findings(deck_check, ["check", str(path)], capsys) == (0, [])
    code, found = findings(deck_check, ["check", str(path), "--external"], capsys)
    assert code == 1
    assert [(f["rule"], f["slide"]) for f in found] == [
        ("personal-metadata", None),
        ("personal-metadata", None),
        ("comments", 1),
    ]
    assert "Jane Doe" in found[0]["detail"] and "Margin" in found[1]["detail"]
    _, found = findings(deck_check, ["check", str(path), "--external", "--allow-metadata"], capsys)
    assert [f["rule"] for f in found] == ["comments"]


def fake_tools(
    monkeypatch, *, pages: int, writes_pdf: bool = True, fonts: str = "", fonts_code: int = 0
) -> None:
    from PIL import Image

    def run(command, **kwargs):
        if command[0] == "soffice" and writes_pdf:
            out = Path(command[command.index("--outdir") + 1])
            (out / f"{Path(command[-1]).stem}.pdf").write_bytes(b"%PDF-1.4\n")
        elif command[0] == "pdftoppm":
            for n in range(1, pages + 1):
                Image.new("RGB", (40, 30), "white").save(f"{command[-1]}-{n}.png")
        elif command[0] == "pdffonts":
            return SimpleNamespace(stdout=fonts, stderr="", returncode=fonts_code)
        return SimpleNamespace(stdout="", stderr="", returncode=0)

    tools = {"soffice", "pdftoppm"} | ({"pdffonts"} if fonts or fonts_code else set())
    monkeypatch.setattr(render.shutil, "which", lambda name: name if name in tools else None)
    monkeypatch.setattr(render.subprocess, "run", run)


def test_render_never_reuses_an_old_pdf(tmp_path: Path, monkeypatch, capsys) -> None:
    prs = Presentation()
    titled(prs)
    deck = tmp_path / "deck.pptx"
    prs.save(deck)
    out = tmp_path / "out"
    out.mkdir()
    (out / "deck.pdf").write_bytes(b"%PDF-1.4 old\n")
    fake_tools(monkeypatch, pages=1, writes_pdf=False)
    assert render.main([str(deck), "--out", str(out)]) == 2
    assert "wrote no PDF" in capsys.readouterr().err


def test_render_hidden_slides_keep_deck_numbers(tmp_path: Path, monkeypatch, capsys) -> None:
    prs = Presentation()
    for i in range(3):
        titled(prs, f"Slide {i}")
    prs.slides[1]._element.set("show", "0")
    deck = tmp_path / "deck.pptx"
    prs.save(deck)
    fake_tools(monkeypatch, pages=2)
    assert render.main([str(deck), "--out", str(tmp_path / "out"), "--format", "json"]) == 0
    captured = capsys.readouterr()
    info = json.loads(captured.out)
    assert info["slide_numbers"] == [1, 3] and info["not_rendered"] == [2]
    assert "hidden slide(s) 2" in captured.err

    fake_tools(monkeypatch, pages=1)
    assert render.main([str(deck), "--out", str(tmp_path / "out")]) == 0
    assert "1 image(s) for 3 slide(s)" in capsys.readouterr().err


FONT_HEAD = (
    "name                                 type              encoding         emb sub uni object ID\n"
    "------------------------------------ ----------------- ---------------- --- --- --- ---------\n"
)


def font_row(name: str, emb: str = "yes") -> str:
    return f"{name:<36} TrueType          WinAnsi          {emb} yes yes     12  0\n"


def test_render_reports_embedded_substitute_fonts(tmp_path: Path, monkeypatch, capsys) -> None:
    prs = Presentation()  # theme fonts: Calibri
    slide = titled(prs)
    box = slide.shapes.add_textbox(Cm(1), Cm(5), Cm(5), Cm(2)).text_frame
    box.text = "x"
    box.paragraphs[0].runs[0].font.name = "Times New Roman"
    box.paragraphs[0].runs[0].font.size = Pt(12)
    deck = tmp_path / "deck.pptx"
    prs.save(deck)
    args = [str(deck), "--out", str(tmp_path / "out"), "--format", "json"]
    good = font_row("AAAAAA+Calibri-Bold") + font_row("AAAAAB+TimesNewRomanPSMT")
    fake_tools(monkeypatch, pages=1, fonts=FONT_HEAD + good + font_row("AAAAAC+OpenSymbol"))
    assert render.main(args) == 0
    capsys.readouterr()
    fake_tools(monkeypatch, pages=1, fonts=FONT_HEAD + good + font_row("AAAAAC+Carlito"))
    assert render.main(args) == 1
    assert json.loads(capsys.readouterr().out)["fonts_not_in_deck"] == ["Carlito"]
    fake_tools(monkeypatch, pages=1, fonts_code=1)
    assert render.main(args) == 0
    assert "fonts were not checked" in capsys.readouterr().err


def test_render_finds_libreoffice_outside_path(tmp_path: Path, monkeypatch) -> None:
    program = tmp_path / "soffice.exe"
    program.write_bytes(b"")
    monkeypatch.setattr(render.shutil, "which", lambda name: None)
    monkeypatch.setattr(render, "soffice_locations", lambda: [tmp_path / "none", program])
    assert render.find_soffice() == str(program)
