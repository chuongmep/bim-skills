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
    doc.core_properties.title = "Project Plan"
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


def test_latent_builtin_styles_belong_to_the_template(tmp_path: Path, capsys) -> None:
    template = Document()
    styles = template.styles
    styles.element.remove(styles["Heading 4"].element)  # only latent now, as Word keeps it
    assert any(ls.name.lower() == "heading 4" for ls in styles.latent_styles)
    template_path = tmp_path / "tpl.docx"
    template.save(template_path)

    doc = Document()
    doc.core_properties.title = "Report"
    for level in (1, 2, 3, 4):
        doc.add_heading(f"Level {level}", level)
    report = tmp_path / "report.docx"
    doc.save(report)
    tool.main(["check", str(report), "--template", str(template_path), "--format", "json"])
    rules = [f["rule"] for f in json.loads(capsys.readouterr().out)["findings"]]
    assert "style-not-in-template" not in rules


def test_first_heading_below_level_one_is_flagged(tmp_path: Path, capsys) -> None:
    doc = Document()
    doc.core_properties.title = "Report"
    doc.add_heading("Details", 2)
    path = tmp_path / "starts-at-2.docx"
    doc.save(path)
    assert tool.main(["check", str(path), "--format", "json"]) == 1
    (finding,) = json.loads(capsys.readouterr().out)["findings"]
    assert finding["rule"] == "skipped-heading-level" and finding["detail"].startswith("start -> Heading 2")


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


def test_citations_in_brackets_are_not_placeholders(tmp_path: Path, capsys) -> None:
    doc = Document()
    doc.core_properties.title = "Quality plan"
    doc.add_paragraph("Certified to [ISO 9001]. [Note] See the annex.")
    doc.add_paragraph("Prepared for [CLIENT NAME] on [Insert date].")
    path = tmp_path / "cited.docx"
    doc.save(path)
    assert tool.main(["check", str(path), "--format", "json"]) == 1
    details = sorted(f["detail"] for f in json.loads(capsys.readouterr().out)["findings"])
    assert details == ["body: [CLIENT NAME]", "body: [Insert date]"]
    args = ["check", str(path), "--ignore-pattern", "CLIENT", "--ignore-pattern", "date"]
    assert tool.main(args) == 0
    assert tool.main(["check", str(path), "--ignore-pattern", "("]) == 2


# --- test-documentation: traceability ------------------------------------------------

trace = load_script("plugins/documents/skills/test-documentation/scripts/traceability_check.py")
TEMPLATES = Path(__file__).resolve().parents[1] / "plugins/documents/skills/test-documentation/assets"


def test_traceability_templates_are_consistent() -> None:
    args = [str(TEMPLATES / "test-cases.csv"), "--requirements", str(TEMPLATES / "traceability.csv")]
    assert trace.main(args) == 0


def test_traceability_gaps(tmp_path: Path, capsys) -> None:
    reqs = tmp_path / "reqs.csv"
    reqs.write_text("requirement_id,requirement\nREQ-1,a\nREQ-2,b\nREQ-3,c\nREQ-3,dup\n", encoding="utf-8")
    cases = tmp_path / "cases.csv"
    cases.write_text(
        "id,title,requirement,result\n"
        "TC-1,ok,REQ-1,pass\n"
        "TC-2,two,REQ-1;REQ-9,fail\n"
        "TC-3,none,,\n"
        "TC-4,c,REQ-3,\n",
        encoding="utf-8",
    )
    matrix = tmp_path / "matrix.csv"
    args = [str(cases), "--requirements", str(reqs), "--matrix", str(matrix), "--format", "json"]
    assert trace.main(args) == 1
    found = {(f["rule"], f["id"]) for f in json.loads(capsys.readouterr().out)["findings"]}
    assert found == {
        ("requirement-not-tested", "REQ-2"),
        ("unknown-requirement", "TC-2"),
        ("test-without-requirement", "TC-3"),
        ("duplicate-id", "REQ-3"),
    }
    rows = matrix.read_text(encoding="utf-8").splitlines()
    assert rows[1] == "REQ-1,a,TC-1;TC-2,pass;fail,failing"
    assert rows[2] == "REQ-2,b,,,not covered"


def test_traceability_bad_input(tmp_path: Path) -> None:
    reqs = tmp_path / "reqs.csv"
    reqs.write_text("name\nx\n", encoding="utf-8")
    cases = tmp_path / "cases.csv"
    cases.write_text("id,requirement\nTC-1,REQ-1\n", encoding="utf-8")
    assert trace.main([str(cases), "--requirements", str(reqs)]) == 2
    assert trace.main([str(tmp_path / "none.csv"), "--requirements", str(reqs)]) == 2


def test_traceability_blocked_and_unknown_results(tmp_path: Path, capsys) -> None:
    reqs = tmp_path / "reqs.csv"
    reqs.write_text("requirement_id,source\nREQ-1,spec 1\nREQ-2,spec 2\nREQ-3,spec 3\n", encoding="utf-8")
    cases = tmp_path / "cases.csv"
    cases.write_text(
        "id,requirement,result\nTC-1,REQ-1,blocked\nTC-2,REQ-1,pass\n"
        "TC-3,REQ-2,Passed with remarks\nTC-4,REQ-3,Pass\n",
        encoding="utf-8",
    )
    matrix = tmp_path / "matrix.csv"
    args = [str(cases), "--requirements", str(reqs), "--matrix", str(matrix), "--format", "json", "--summary"]
    assert trace.main(args) == 1
    out = json.loads(capsys.readouterr().out)
    assert [(f["rule"], f["id"]) for f in out["findings"]] == [("unknown-result", "TC-3")]
    rows = matrix.read_text(encoding="utf-8-sig").splitlines()
    assert rows[0] == "requirement_id,source,test_cases,results,status"
    assert rows[1].endswith(",blocked")  # blocked is not failing
    assert rows[2].endswith(",unknown result")
    assert rows[3].endswith(",passed")
    summary = out["summary"]
    assert summary["results"] == {"blocked": 1, "pass": 2, "unknown": 1}
    assert summary["requirements"] == 3 and summary["covered"] == 3 and summary["passed"] == 1
    assert summary["coverage_pct"] == 100.0


def test_traceability_reads_excel_csv(tmp_path: Path, capsys) -> None:
    """Excel in many European locales saves cp1252 text with ';' as the separator."""
    reqs = tmp_path / "reqs.csv"
    reqs.write_bytes("requirement_id;beschreibung\nREQ-1;Größe prüfen\n".encode("cp1252"))
    cases = tmp_path / "cases.csv"
    cases.write_bytes("id;requirement;result\nTC-1;REQ-1;pass\n".encode("utf-16"))
    assert trace.main([str(cases), "--requirements", str(reqs)]) == 0


# --- review v0.9.1: check gaps and release-check -------------------------------------


def test_check_reads_tables_outline_levels_and_custom_body_style(tmp_path: Path, capsys) -> None:
    from docx.enum.style import WD_STYLE_TYPE
    from docx.oxml import parse_xml

    doc = Document()
    doc.core_properties.title = "Report"
    ns = 'xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"'
    company_h1 = doc.styles.add_style("Company H1", WD_STYLE_TYPE.PARAGRAPH)
    company_h1.element.get_or_add_pPr().append(parse_xml(f'<w:outlineLvl {ns} w:val="0"/>'))
    company_h3 = doc.styles.add_style("Company H3", WD_STYLE_TYPE.PARAGRAPH)
    company_h3.element.get_or_add_pPr().append(parse_xml(f'<w:outlineLvl {ns} w:val="2"/>'))
    body = doc.styles.add_style("Company Body", WD_STYLE_TYPE.PARAGRAPH)
    doc.add_paragraph("Scope", style=company_h1)
    for _ in range(3):
        doc.add_paragraph("Ordinary sentence of the report.", style=body)
    fake = doc.add_paragraph(style=body)
    fake.add_run("Responsibilities").bold = True
    table = doc.add_table(rows=1, cols=1)
    table.cell(0, 0).paragraphs[0].style = company_h3  # skips level 2, inside a table
    path = tmp_path / "custom.docx"
    doc.save(path)
    assert tool.main(["check", str(path), "--format", "json"]) == 1
    found = {f["rule"] for f in json.loads(capsys.readouterr().out)["findings"]}
    assert {"skipped-heading-level", "fake-heading"} <= found


def test_release_check_finds_what_must_not_leave(tmp_path: Path, capsys) -> None:
    doc = Document()
    doc.core_properties.title = "Report"
    doc.core_properties.author = "Jane Writer"
    doc.add_heading("Scope", 1)
    para = doc.add_paragraph()
    run = para.add_run("Internal remark")
    run.font.hidden = True
    styled = doc.add_paragraph()
    loud = styled.add_run("Loud text")
    loud.font.name = "Comic Sans MS"
    doc.add_table(rows=2, cols=2)
    path = tmp_path / "release.docx"
    doc.save(path)
    # add a tracked insertion and a picture without alt text by editing the XML
    with zipfile.ZipFile(path) as zf:
        parts = {n: zf.read(n) for n in zf.namelist()}
    xml = parts["word/document.xml"].decode("utf-8")
    ins = '<w:p><w:ins w:id="1" w:author="Reviewer"><w:r><w:t>added</w:t></w:r></w:ins></w:p>'
    xml = xml.replace("<w:sectPr", ins + "<w:sectPr", 1)
    parts["word/document.xml"] = xml.encode("utf-8")
    with zipfile.ZipFile(path, "w") as zf:
        for name, data in parts.items():
            zf.writestr(name, data)
    assert tool.main(["release-check", str(path), "--format", "json"]) == 1
    found = {f["rule"] for f in json.loads(capsys.readouterr().out)["findings"]}
    assert {"tracked-changes", "hidden-text", "personal-metadata", "direct-formatting"} <= found
    assert "table-without-header-row" in found


def test_release_check_clean(tmp_path: Path) -> None:
    doc = Document()
    doc.core_properties.title = "Report"
    doc.core_properties.author = ""
    doc.core_properties.last_modified_by = ""
    doc.add_heading("Scope", 1)
    doc.add_paragraph("Text.")
    path = tmp_path / "clean.docx"
    doc.save(path)
    assert tool.main(["release-check", str(path), "--allow-metadata"]) == 0


# --- diagrams: mermaid_check -------------------------------------------------------

mermaid = load_script("plugins/documents/skills/diagrams/scripts/mermaid_check.py")

GOOD = """flowchart TD
    accTitle: Approval
    accDescr: Requests are reviewed.
    start([Request]) --> check{Complete?}
    check -- Yes --> review["Review (draft)"]
    subgraph Team
    review --> done([End])
    end
"""
BAD = """flowchart LR
    a[Review (draft)] --> end
""" + "\n".join(f"    n{i} --> n{i + 1}" for i in range(16))


def test_mermaid_check_static_rules(tmp_path: Path, capsys) -> None:
    doc = tmp_path / "report.md"
    doc.write_text(
        f"# Report\n\n```mermaid\n{GOOD}```\n\nText.\n\n```mermaid\n{BAD}\n```\n\n"
        "```mermaid\narchitecture\n    accTitle: Systems\n    service api(server)[API]\n```\n",
        encoding="utf-8",
    )
    assert mermaid.main([str(doc), "--format", "json"]) == 1
    out = json.loads(capsys.readouterr().out)
    assert out["diagrams"] == 3
    found = {(f["rule"], f["line"]) for f in out["findings"]}
    assert found == {
        ("end-node-id", 17),
        ("unquoted-label", 17),
        ("too-many-nodes", 17),
        ("no-acc-title", 17),
        ("needs-mermaid-13", 38),
    }


def test_mermaid_check_render_without_mmdc_and_bad_input(tmp_path: Path, capsys, monkeypatch) -> None:
    monkeypatch.setattr(mermaid.shutil, "which", lambda name: None)
    good = tmp_path / "flow.mmd"
    good.write_text(GOOD, encoding="utf-8")
    assert mermaid.main([str(good), "--render"]) == 0
    assert "mmdc not found" in capsys.readouterr().err
    empty = tmp_path / "plain.md"
    empty.write_text("# No diagrams\n", encoding="utf-8")
    assert mermaid.main([str(empty)]) == 0
    assert "no Mermaid diagrams" in capsys.readouterr().err
    assert mermaid.main([str(tmp_path / "missing.md")]) == 2


# --- meeting-notes: action_log -------------------------------------------------------

actions = load_script("plugins/documents/skills/meeting-notes/scripts/action_log.py")


def test_action_log_checks_and_merges(tmp_path: Path, capsys) -> None:
    log = tmp_path / "actions.csv"
    log.write_text(
        "id,action,owner,due,status,notes\n"
        "M07-A1,Send proposal,Anna Lee,2027-03-01,open,\n"
        "M07-A2,Check budget,the design team,2027-04-01,open,\n"
        "M07-A3,Book room,,next week,,\n"
        "M07-A4,Old item,Ben Ode,2027-01-01,done,\n"
        "M07-A5,Review,Ben Ode,2027-05-01,parked,\n",
        encoding="utf-8",
    )
    args = [str(log), "--today", "2027-03-10", "--format", "json"]
    assert actions.main(args) == 1
    found = {(f["rule"], f["id"]) for f in json.loads(capsys.readouterr().out)["findings"]}
    assert found == {
        ("overdue", "M07-A1"),
        ("team-owner", "M07-A2"),
        ("no-owner", "M07-A3"),
        ("no-due-date", "M07-A3"),
        ("unknown-status", "M07-A5"),
    }
    update = tmp_path / "m08.csv"  # Excel in a European locale: ';' and cp1252
    update.write_bytes(
        "id;action;owner;due;status\nM07-A1;;;;done\nM08-A1;Prüfen;Zoë Ng;2027-04-02;open\n".encode("cp1252")
    )
    merged = tmp_path / "merged.csv"
    args = [str(log), str(update), "--today", "2027-03-10", "--output", str(merged), "--format", "json"]
    assert actions.main(args) == 1
    found = {(f["rule"], f["id"]) for f in json.loads(capsys.readouterr().out)["findings"]}
    assert ("overdue", "M07-A1") not in found
    rows = merged.read_text(encoding="utf-8-sig").splitlines()
    assert rows[0] == "id,action,owner,due,status,notes"
    assert rows[1] == "M07-A1,Send proposal,Anna Lee,2027-03-01,done,"
    assert rows[-1] == "M08-A1,Prüfen,Zoë Ng,2027-04-02,open,"


def test_action_log_bad_input(tmp_path: Path, capsys) -> None:
    bad = tmp_path / "bad.csv"
    bad.write_text("id,task\nA1,x\n", encoding="utf-8")
    assert actions.main([str(bad)]) == 2
    assert "missing column(s)" in capsys.readouterr().err
    assert actions.main([str(tmp_path / "none.csv")]) == 2
    assert actions.main([str(bad), "--today", "10/03/2027"]) == 2


def inject_textbox(path: Path, entries: list[tuple[str, str | None]]) -> None:
    """Add a VML text box with the given (text, style_id) paragraphs to the body."""
    paragraphs = []
    for text, style in entries:
        ppr = f'<w:pPr><w:pStyle w:val="{style}"/></w:pPr>' if style else ""
        paragraphs.append(f"<w:p>{ppr}<w:r><w:t>{text}</w:t></w:r></w:p>")
    injected = (
        '<w:p><w:r><w:pict><v:shape xmlns:v="urn:schemas-microsoft-com:vml"><v:textbox>'
        "<w:txbxContent>" + "".join(paragraphs) + "</w:txbxContent></v:textbox></v:shape>"
        "</w:pict></w:r></w:p>"
    )
    with zipfile.ZipFile(path) as zin:
        files = {name: zin.read(name) for name in zin.namelist()}
    document = files["word/document.xml"].decode("utf-8").replace("</w:body>", injected + "</w:body>")
    files["word/document.xml"] = document.encode("utf-8")
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as zout:
        for name, content in files.items():
            zout.writestr(name, content)


def test_check_reads_text_boxes_for_placeholders_and_headings(tmp_path: Path, capsys) -> None:
    doc = Document()
    doc.core_properties.title = "Report"
    doc.add_heading("Scope", 1)
    path = tmp_path / "textbox.docx"
    doc.save(path)
    inject_textbox(path, [("[Client name]", None), ("Textbox heading", "Heading3")])
    assert tool.main(["check", str(path), "--format", "json"]) == 1
    findings = json.loads(capsys.readouterr().out)["findings"]
    assert any(f["rule"] == "placeholder-left" and "[Client name]" in f["detail"] for f in findings)
    assert any(f["rule"] == "skipped-heading-level" and "Heading 3" in f["detail"] for f in findings)


def test_release_check_sees_a_formatting_only_tracked_change(tmp_path: Path, capsys) -> None:
    doc = Document()
    doc.core_properties.title = "Report"
    doc.add_paragraph("Text.")
    path = tmp_path / "format-change.docx"
    doc.save(path)
    with zipfile.ZipFile(path) as zin:
        parts = {name: zin.read(name) for name in zin.namelist()}
    xml = parts["word/document.xml"].decode("utf-8")
    change = '<w:pPr><w:pPrChange w:id="7" w:author="Reviewer"><w:pPr/></w:pPrChange></w:pPr>'
    parts["word/document.xml"] = xml.replace("<w:p>", f"<w:p>{change}", 1).encode("utf-8")
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as zout:
        for name, data in parts.items():
            zout.writestr(name, data)
    assert tool.main(["release-check", str(path), "--allow-metadata", "--format", "json"]) == 1
    rules = {f["rule"] for f in json.loads(capsys.readouterr().out)["findings"]}
    assert "tracked-changes" in rules
