"""Tests for the documents plugin office scripts (spreadsheet and glossary checks)."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from conftest import load_script
from docx import Document
from openpyxl import Workbook

xlsx = load_script("plugins/documents/skills/spreadsheet-builder/scripts/xlsx_check.py")
glossary = load_script("plugins/documents/skills/translation-glossary/scripts/glossary_check.py")


def make_workbook(path: Path, *, broken: bool) -> Path:
    wb = Workbook()
    ws = wb.active
    ws.title = "Calc"
    ws.append(["Qty", "Rate", "Amount"])
    for r in range(2, 8):
        ws.append([r, 10, f"=A{r}*B{r}"])
    ws["C8"] = "=SUM(C2:C7)"  # total below the block: different pattern, not a finding
    if broken:
        ws["C5"] = 42  # overwritten formula
        ws["C6"] = "=A6*B5"  # wrong row
        ws["D2"] = "#DIV/0!"
        ws["E2"] = "='[Other.xlsx]Sheet1'!A1"
    wb.save(path)
    return path


def test_xlsx_findings(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    path = make_workbook(tmp_path / "broken.xlsx", broken=True)
    assert xlsx.main([str(path), "--format", "json"]) == 1
    found = {(f["rule"], f["cell"]) for f in json.loads(capsys.readouterr().out)["findings"]}
    assert ("constant-in-formulas", "C5") in found
    assert ("inconsistent-formula", "C6") in found
    assert ("error-value", "D2") in found
    assert ("external-link", "E2") in found
    assert not any(cell == "C8" for _, cell in found)


def test_xlsx_clean(tmp_path: Path) -> None:
    path = make_workbook(tmp_path / "ok.xlsx", broken=False)
    assert xlsx.main([str(path), "--structure-only"]) == 0


def test_xlsx_sheet_and_defined_names_are_not_cells(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    wb = Workbook()
    ws = wb.active
    ws.title = "Calc"
    for name in ("FY2024", "Q1 2024", "Q2"):
        wb.create_sheet(name)
    for r in range(2, 8):
        ws[f"A{r}"] = r
        ws[f"B{r}"] = f"=FY2024!B{r}*A{r}"
        ws[f"C{r}"] = f"=A{r}*RATE2024"
        ws[f"D{r}"] = f"='Q1 2024'!C{r}+Q2!C{r}"
    ws["B5"] = "=FY2024!B4*A5"  # wrong row
    ws["C6"] = "=A5*RATE2024"  # wrong row
    ws["D4"] = "='Q1 2024'!C4+FY2024!C4"  # wrong sheet
    path = tmp_path / "sheets.xlsx"
    wb.save(path)
    assert xlsx.main([str(path), "--format", "json", "--structure-only"]) == 1
    found = {(f["rule"], f["cell"]) for f in json.loads(capsys.readouterr().out)["findings"]}
    assert found == {
        ("inconsistent-formula", "B5"),
        ("inconsistent-formula", "C6"),
        ("inconsistent-formula", "D4"),
    }


def test_xlsx_hardcoded_constant(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    wb = Workbook()
    ws = wb.active
    ws["A1"] = 5
    ws["B1"] = "=A1*1.1"  # assumption inside a formula
    ws["B2"] = "=ROUND(A1,2)"  # function argument: fine
    ws["B3"] = '=IF(A1>0,"Rate 5",A1-1)'  # 0, 1 and text: fine
    ws["B4"] = "=SUM(A1:A3)/12"
    path = tmp_path / "constants.xlsx"
    wb.save(path)
    assert xlsx.main([str(path), "--format", "json", "--structure-only"]) == 1
    found = {(f["rule"], f["cell"]) for f in json.loads(capsys.readouterr().out)["findings"]}
    assert found == {("hardcoded-constant", "B1"), ("hardcoded-constant", "B4")}


def test_xlsx_bad_input(tmp_path: Path) -> None:
    assert xlsx.main([str(tmp_path / "missing.xlsx")]) == 2
    bad = tmp_path / "bad.xlsx"
    bad.write_text("x", encoding="utf-8")
    assert xlsx.main([str(bad)]) == 2


def test_xlsx_unknown_sheet_is_input_error(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    path = make_workbook(tmp_path / "ok.xlsx", broken=False)
    assert xlsx.main([str(path), "--sheet", "Nope"]) == 2
    assert "no sheet named Nope (sheets: Calc)" in capsys.readouterr().err
    assert xlsx.main([str(path), "--sheet", "Calc", "--structure-only"]) == 0


def test_xlsx_array_formula_and_copied_constants(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    from openpyxl.worksheet.formula import ArrayFormula

    wb = Workbook()
    ws = wb.active
    for r in range(2, 8):
        ws[f"A{r}"] = r
        ws[f"B{r}"] = f"=A{r}*2"  # one assumption copied down six rows
    ws["D2"] = ArrayFormula("D2:D3", "=A2:A3*1.1")
    path = tmp_path / "array.xlsx"
    wb.save(path)
    assert xlsx.main([str(path), "--format", "json"]) == 1
    findings = [
        f for f in json.loads(capsys.readouterr().out)["findings"] if f["rule"] == "hardcoded-constant"
    ]
    cells = {f["cell"]: f["detail"] for f in findings}
    assert set(cells) == {"B2:B7", "D2"}
    assert "6 cells" in cells["B2:B7"] and "1.1" in cells["D2"]


def write_glossary(path: Path) -> Path:
    path.write_text(
        "term,translation,avoid\n"
        "Jahresabschluss,financial statements,financial report\n"
        "Personalabteilung,HR department,personnel room\n"
        "Vertrag,contract,\n",
        encoding="utf-8",
    )
    return path


def test_glossary_findings(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    terms = write_glossary(tmp_path / "glossary.csv")
    source = tmp_path / "source.md"
    source.write_text(
        "Die Personalabteilung sendet den Jahresabschluss. Der Vertrag ist unterschrieben.", encoding="utf-8"
    )
    doc = Document()
    doc.add_paragraph("The personnel room sends the financial statements.")
    target = tmp_path / "target.docx"
    doc.save(target)
    args = [str(target), "--glossary", str(terms), "--source", str(source), "--format", "json"]
    assert glossary.main(args) == 1
    found = {(f["rule"], f["term"]) for f in json.loads(capsys.readouterr().out)["findings"]}
    assert ("avoided-term", "personnel room") in found
    assert ("missing-translation", "contract") in found
    assert not any(term == "financial statements" for _, term in found)


def test_glossary_avoided_term_inside_approved_translation(tmp_path: Path) -> None:
    terms = tmp_path / "glossary.csv"
    terms.write_text(
        "term,translation,avoid\nBauwerksinformationsmodell,building information model,model\n",
        encoding="utf-8",
    )
    target = tmp_path / "target.txt"
    target.write_text("The building information models are shared.", encoding="utf-8")
    assert glossary.main([str(target), "--glossary", str(terms)]) == 0
    target.write_text("The building information model and the model are shared.", encoding="utf-8")
    findings = glossary.check(target.read_text(encoding="utf-8"), glossary.load_glossary(terms), None)
    assert [(f["rule"], f["detail"][:2]) for f in findings] == [("avoided-term", "1x")]


def test_glossary_clean_and_bad_input(tmp_path: Path) -> None:
    terms = write_glossary(tmp_path / "glossary.csv")
    target = tmp_path / "target.txt"
    target.write_text("The HR department signed the contract.", encoding="utf-8")
    assert glossary.main([str(target), "--glossary", str(terms)]) == 0
    assert glossary.main([str(tmp_path / "none.docx"), "--glossary", str(terms)]) == 2
    bad = tmp_path / "bad.csv"
    bad.write_text("wrong,headers\n", encoding="utf-8")
    assert glossary.main([str(target), "--glossary", str(bad)]) == 2


def test_glossary_reads_hidden_text(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    """Grouped shapes, first-page headers and workbook text cells are checked too."""
    from pptx import Presentation
    from pptx.util import Cm

    terms = write_glossary(tmp_path / "glossary.csv")
    prs = Presentation()
    slide = prs.slides.add_slide(prs.slide_layouts[6])
    group = slide.shapes.add_group_shape()
    group.shapes.add_textbox(Cm(1), Cm(1), Cm(5), Cm(1)).text_frame.text = "Ask the personnel room"
    deck = tmp_path / "deck.pptx"
    prs.save(deck)
    assert glossary.main([str(deck), "--glossary", str(terms)]) == 1

    doc = Document()
    doc.add_paragraph("Body text.")
    section = doc.sections[0]
    section.different_first_page_header_footer = True
    section.first_page_header.paragraphs[0].text = "Financial report"
    report = tmp_path / "report.docx"
    doc.save(report)
    assert glossary.main([str(report), "--glossary", str(terms)]) == 1

    wb = Workbook()
    ws = wb.active
    ws["A1"] = "Financial report"
    ws["A2"] = '="personnel room"'  # formula text is not read
    book = tmp_path / "book.xlsx"
    wb.save(book)
    capsys.readouterr()
    assert glossary.main([str(book), "--glossary", str(terms), "--format", "json"]) == 1
    found = [f["term"] for f in json.loads(capsys.readouterr().out)["findings"]]
    assert found == ["financial report"]


def test_glossary_matches_decomposed_accents(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    """A source typed in NFD (e + combining accent) still matches the NFC glossary term."""
    import unicodedata

    terms = tmp_path / "glossary.csv"
    terms.write_text(
        "term,translation,avoid\nmaîtrise d'œuvre,design team,\nBauprüfung,building inspection,\n", "utf-8"
    )
    source = tmp_path / "source.txt"
    source.write_text(unicodedata.normalize("NFD", "La maîtrise d'œuvre et la Bauprüfung."), encoding="utf-8")
    assert "\u0302" in source.read_text(encoding="utf-8")  # really decomposed
    target = tmp_path / "target.txt"
    target.write_text("The design team is appointed.", encoding="utf-8")
    args = [str(target), "--glossary", str(terms), "--source", str(source), "--format", "json"]
    assert glossary.main(args) == 1
    found = [f["term"] for f in json.loads(capsys.readouterr().out)["findings"]]
    assert found == ["building inspection"]


def test_glossary_plural_suffix_only_on_target_terms(tmp_path: Path) -> None:
    entries = [{"term": "Bau", "translation": "building", "avoid": ["house"]}]
    # "Baus" in the source is not the term "Bau": no plural ending on source terms
    assert glossary.check("A tower.", entries, "Des Baus.") == []
    assert glossary.check("A tower.", entries, "Der Bau.")[0]["rule"] == "missing-translation"
    assert glossary.check("Two buildings.", entries, "Der Bau.") == []
    assert glossary.check("Two buildings.", entries, "Der Bau.", plurals=()) != []
    assert glossary.check("Two houses.", entries, None)[0]["rule"] == "avoided-term"


# --- review v0.9.1: red-level regressions -------------------------------------------


def test_xlsx_uncalculated_workbook_is_not_a_pass(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    """openpyxl writes formulas without cached values: error checks cannot run, so no exit 0."""
    wb = Workbook()
    ws = wb.active
    for r in range(2, 8):
        ws[f"A{r}"] = r
        ws[f"B{r}"] = f"=A{r}/0"
    path = tmp_path / "nocache.xlsx"
    wb.save(path)
    assert xlsx.main([str(path), "--format", "json"]) == 1
    out = capsys.readouterr()
    rules = [f["rule"] for f in json.loads(out.out)["findings"]]
    assert rules == ["not-calculated"]
    assert "recalculate" in out.err.lower()
    # the user can accept a structure-only check explicitly
    assert xlsx.main([str(path), "--structure-only"]) == 0
    assert "not checked" in capsys.readouterr().err


def test_glossary_cjk_terms_match_without_spaces(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    """Chinese, Japanese and Thai have no spaces between words: no word-boundary rule there."""
    entries = [{"term": "Vertrag", "translation": "合同", "avoid": ["契约"]}]
    findings = glossary.check("这份合同很好。契约无效。", entries, "Der Vertrag ist gut.")
    assert [(f["rule"], f["term"]) for f in findings] == [("avoided-term", "契约")]
    ja = [{"term": "contract", "translation": "契約書", "avoid": []}]
    assert glossary.check("この契約書は有効です。", ja, "The contract is valid.") == []
    th = [{"term": "contract", "translation": "สัญญา", "avoid": []}]
    assert glossary.check("สัญญานี้มีผลบังคับใช้", th, "This contract applies.") == []


def test_glossary_reads_excel_csv_and_legacy_text(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    terms = tmp_path / "glossary.csv"
    terms.write_bytes("term;translation;avoid\nGröße;size;magnitude\n".encode("cp1252"))
    target = tmp_path / "target.txt"
    target.write_bytes("The magnitude of the order.".encode("utf-16"))
    assert glossary.main([str(target), "--glossary", str(terms), "--format", "json"]) == 1
    assert json.loads(capsys.readouterr().out)["findings"][0]["term"] == "magnitude"


def test_glossary_counts_and_compounds(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    entries = [{"term": "Vertrag", "translation": "contract", "avoid": []}]
    source = "Der Mietvertrag und der Vertrag. Der Vertrag gilt."
    target = "The lease and the contract. It applies."
    # default: whole words, one target hit is enough
    assert glossary.check(target, entries, source) == []
    # --compare-counts: source 2, target 1
    found = glossary.check(target, entries, source, compare_counts=True)
    assert [(f["rule"], f["detail"]) for f in found] == [
        ("count-mismatch", "'Vertrag' 2x in the source, 'contract' 1x in the target")
    ]
    # --compounds: Mietvertrag also counts in the source (3x)
    found = glossary.check(target, entries, source, compare_counts=True, compounds=True)
    assert "3x in the source" in found[0]["detail"]


def test_xlsx_row_patterns_and_allowed_constants(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    """A monthly model copies formulas across a row: check the row pattern too."""
    wb = Workbook()
    ws = wb.active
    for c in "BCDEFGH":
        ws[f"{c}1"] = 10
        ws[f"{c}2"] = f"={c}1*12"
    ws["E2"] = 5  # typed over a formula
    ws["G2"] = "=F1*12"  # wrong column
    path = tmp_path / "horiz.xlsx"
    wb.save(path)
    assert xlsx.main([str(path), "--format", "json", "--structure-only"]) == 1
    findings = json.loads(capsys.readouterr().out)["findings"]
    found = {(f["rule"], f["cell"]) for f in findings}
    assert ("constant-in-formulas", "E2") in found
    assert ("inconsistent-formula", "G2") in found
    constants = [f for f in findings if f["rule"] == "hardcoded-constant"]
    # the copied formula is one finding (not one per column); the wrong G2 is its own
    assert [f["cell"] for f in constants] == ["B2:H2", "G2"]
    assert "5 cells" in constants[0]["detail"]
    assert xlsx.main([str(path), "--format", "json", "--structure-only", "--allow-constants", "12"]) == 1
    rules = {f["rule"] for f in json.loads(capsys.readouterr().out)["findings"]}
    assert "hardcoded-constant" not in rules


def test_xlsx_modern_errors_names_and_hidden_sheets(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    from openpyxl.workbook.defined_name import DefinedName

    wb = Workbook()
    ws = wb.active
    ws["A1"] = "#SPILL!"
    ws["A1"].data_type = "e"  # a real error value, as Excel stores it
    ws["A2"] = "#CALC!"
    ws["A2"].data_type = "e"
    wb.defined_names["Rate"] = DefinedName("Rate", attr_text="#REF!")
    wb.create_sheet("Secret").sheet_state = "veryHidden"
    path = tmp_path / "modern.xlsx"
    wb.save(path)
    assert xlsx.main([str(path), "--format", "json"]) == 1
    found = {(f["rule"], f["cell"]) for f in json.loads(capsys.readouterr().out)["findings"]}
    assert ("error-value", "A1") in found and ("error-value", "A2") in found
    assert ("broken-name", "Rate") in found
    assert ("very-hidden-sheet", "*") in found


xlsx_map = load_script("plugins/documents/skills/spreadsheet-builder/scripts/xlsx_map.py")


def test_xlsx_map_lists_sheets_tables_names(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    from openpyxl.workbook.defined_name import DefinedName
    from openpyxl.worksheet.datavalidation import DataValidation
    from openpyxl.worksheet.table import Table

    wb = Workbook()
    ws = wb.active
    ws.title = "Inputs"
    ws.append(["Item", "Qty"])
    ws.append(["A", 2])
    ws.add_table(Table(displayName="Items", ref="A1:B2"))
    dv = DataValidation(type="whole")
    dv.add("B2")
    ws.add_data_validation(dv)
    ws.freeze_panes = "A2"
    calc = wb.create_sheet("Calc")
    calc["A1"] = "=Inputs!B2*2"
    calc.protection.sheet = True
    wb.create_sheet("Lists").sheet_state = "hidden"
    wb.defined_names["Qty"] = DefinedName("Qty", attr_text="Inputs!$B$2")
    path = tmp_path / "map.xlsx"
    wb.save(path)
    assert xlsx_map.main([str(path), "--format", "json"]) == 0
    info = json.loads(capsys.readouterr().out)
    sheets = {s["sheet"]: s for s in info["sheets"]}
    assert sheets["Inputs"]["tables"] == ["Items (A1:B2)"] and sheets["Inputs"]["freeze_panes"] == "A2"
    assert len(sheets["Inputs"]["validations"]) == 1
    assert sheets["Calc"]["formulas"] == 1 and sheets["Calc"]["protected"]
    assert sheets["Lists"]["state"] == "hidden"
    assert info["names"] == [{"name": "Qty", "refers_to": "Inputs!$B$2"}]
    assert xlsx_map.main([str(path)]) == 0
    assert "| Inputs | visible |" in capsys.readouterr().out
    assert xlsx_map.main([str(tmp_path / "missing.xlsx")]) == 2


bilingual = load_script("plugins/documents/skills/translation-glossary/scripts/bilingual_table.py")


def test_bilingual_table_flags(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    src, tgt = Document(), Document()
    for text in ("Der Vertrag gilt ab 1.234,5 Stunden.", "ACME GmbH", "Bitte prüfen."):
        src.add_paragraph(text)
    for text in ("The agreement applies from 1,234.5 hours.", "ACME GmbH", "Bitte prüfen."):
        tgt.add_paragraph(text)
    tgt.add_paragraph("Extra line.")
    source, target = tmp_path / "de.docx", tmp_path / "en.docx"
    src.save(source)
    tgt.save(target)
    terms = write_glossary(tmp_path / "glossary.csv")
    args = [str(source), str(target), "--glossary", str(terms), "--format", "json"]
    assert bilingual.main(args) == 1
    out = capsys.readouterr()
    rows = json.loads(out.out)["rows"]
    assert rows[0]["flags"] == "missing-term:contract"  # numbers equal after normalising
    assert rows[1]["flags"] == "untranslated"  # a company name: the reviewer decides
    assert rows[2]["flags"] == "untranslated"
    assert rows[3]["source"] == "" and rows[3]["target"] == "Extra line."
    assert "count-mismatch" in out.err
    csv_out = tmp_path / "review.csv"
    assert bilingual.main([str(source), str(source), "--output", str(csv_out)]) == 1  # all untranslated
    assert csv_out.read_text(encoding="utf-8-sig").startswith("n,where,source,target,flags")
    assert bilingual.main([str(source), str(tmp_path / "en.pptx")]) == 2


def test_xlsx_text_that_looks_like_an_error_is_not_an_error_value(tmp_path: Path) -> None:
    wb = Workbook()
    ws = wb.active
    ws["A1"] = "Status"
    for row, text in ((2, "#N/A"), (3, "#DIV/0!"), (4, "#REF!")):
        ws[f"A{row}"] = text
        ws[f"A{row}"].data_type = "s"  # stored as text, not as an Excel error value
    path = tmp_path / "text-errors.xlsx"
    wb.save(path)
    assert xlsx.main([str(path)]) == 0
