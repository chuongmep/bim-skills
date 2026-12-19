"""Edge cases for diagrams, meeting-notes, test-documentation and translation-glossary."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from conftest import load_script
from docx import Document
from openpyxl import Workbook
from pptx import Presentation
from pptx.util import Inches

SKILLS = "plugins/documents/skills"
mermaid = load_script(f"{SKILLS}/diagrams/scripts/mermaid_check.py")
actions = load_script(f"{SKILLS}/meeting-notes/scripts/action_log.py")
trace = load_script(f"{SKILLS}/test-documentation/scripts/traceability_check.py")
glossary = load_script(f"{SKILLS}/translation-glossary/scripts/glossary_check.py")
bilingual = load_script(f"{SKILLS}/translation-glossary/scripts/bilingual_table.py")


def write(path: Path, text: str) -> str:
    path.write_text(text, encoding="utf-8")
    return str(path)


def found(capsys: pytest.CaptureFixture[str]) -> set[tuple[str, str]]:
    return {(f["rule"], f["id"]) for f in json.loads(capsys.readouterr().out)["findings"]}


# --- mermaid_check: every expectation below was checked with the Mermaid 12.2 and 13.0 parsers


def rules(source: str) -> set[str]:
    return {rule for rule, _ in mermaid.static_findings(source, 15)} - {"no-acc-title"}


@pytest.mark.parametrize(
    "line",
    [
        "A{Approved (yes)?} --> B",
        "A --> B(Review (draft))",
        "A([Review (x)])",
        "A[(Data (x))]",
        "A[[Run (x)]]",
        "A((C (x)))",
        "A{{H (x)}}",
        "A[/P (x)/]",
        "A>P (x)]",
        'A(say "hi")',
        'A[6" pipe]',
        "A{x [y]?}",
        "A[a | b]",
        'A[ "x" ]',
        "step-1[a (b)]",
        "A -->|a (b)| B",
        "subgraph T (x)\nA\nend",
        "subgraph T[x (y)]\nA\nend",
    ],
)
def test_mermaid_unquoted_labels_in_every_shape(line: str) -> None:
    assert rules(f"flowchart TD\n{line}") == {"unquoted-label"}


@pytest.mark.parametrize(
    "line",
    [
        'A["Back end (API)"] --> B["the end"]',
        'A{"Approved (yes)?"} --> B(["ok (x)"])',
        "A[Back end] --> B[end]",
        "A -- end --> B",
        "A -->|end| B",
        'A -->|"a (b)"| B',
        "A -- Yes (x) --> B",
        "A[x -- y] --> B",
        'A["x\n(y)"] --> B',
        'A@{ shape: rect, label: "x (y)" }',
        "A[/a b\\] --> B>x]",
        "A[x #quot;y#quot;]",
        'A --> B\nclick A "https://x.y/z(1)" "tip (x)"',
        "subgraph T[x]\nA\nend",
        'subgraph "T (x)"\nA\nend',
        "A --x B --> C((x))",
    ],
)
def test_mermaid_valid_flowcharts_are_clean(line: str) -> None:
    assert rules(f"flowchart TD\n{line}") == set()


@pytest.mark.parametrize(
    "line", ["A --> end", "end --> A", "A & end --> B", "A --> end-user", "end-user --> A"]
)
def test_mermaid_end_as_node_id(line: str) -> None:
    assert rules(f"flowchart TD\n{line}") == {"end-node-id"}


def test_mermaid_label_text_does_not_count_as_nodes() -> None:
    source = "flowchart TD\n" + "\n".join(f'n{i}["see w{i} (x)"]:::c{i} --> n{i + 1}' for i in range(14))
    assert rules(source) == set()


def test_mermaid_acc_title_only_where_the_grammar_has_it() -> None:
    for kind in ("mindmap", "sankey", "sankey-beta", "block-beta", "kanban"):
        assert mermaid.static_findings(f"{kind}\n  root", 15) == []
        bad = mermaid.static_findings(f"{kind}\n  accTitle: x\n  root", 15)
        assert [rule for rule, _ in bad] == ["acc-title-unsupported"]
    assert [r for r, _ in mermaid.static_findings("timeline\n  2024 : a", 15)] == ["no-acc-title"]


def test_mermaid_fence_with_attributes_is_read(tmp_path: Path) -> None:
    doc = write(tmp_path / "a.md", '```mermaid title="x"\nflowchart TD\n  A --> end\n```\n')
    assert mermaid.main([doc]) == 1


# --- action_log

HEAD = "id,action,owner,due,status\n"


def test_action_log_refuses_to_merge_two_actions_with_one_id(tmp_path: Path, capsys) -> None:
    a = write(tmp_path / "a.csv", HEAD + "A1,Send revised proposal,Ann Lee,2027-01-01,open\n")
    b = write(tmp_path / "b.csv", HEAD + "A1,Book room,Cid Ode,2027-05-01,open\n")
    before = Path(a).read_bytes()
    args = [a, b, "--today", "2027-03-10", "--format", "json"]
    assert actions.main(args) == 1
    assert found(capsys) == {("id-conflict", "A1"), ("overdue", "A1")}  # both actions are still checked
    assert actions.main([*args, "--output", a]) == 2
    assert Path(a).read_bytes() == before
    out = tmp_path / "out.csv"
    assert actions.main([*args, "--output", str(out), "--force"]) == 1
    assert "Book room" in out.read_text(encoding="utf-8-sig")


def test_action_log_duplicate_in_one_file_is_not_written(tmp_path: Path, capsys) -> None:
    a = write(tmp_path / "a.csv", HEAD + "A1,One,Ann Lee,2027-05-01,\nA1,Two,Cid Ode,2027-05-01,\n")
    out = tmp_path / "out.csv"
    assert actions.main([a, "--today", "2027-03-10", "--output", str(out)]) == 2
    assert not out.exists()


def test_action_log_update_with_same_text_still_merges(tmp_path: Path) -> None:
    a = write(tmp_path / "a.csv", HEAD + "A1,Book  room,Ann Lee,2027-05-01,open\n")
    b = write(tmp_path / "b.csv", HEAD + "A1,book room.,,,done\n")
    out = tmp_path / "out.csv"
    assert actions.main([a, b, "--today", "2027-03-10", "--output", str(out)]) == 0
    assert out.read_bytes().startswith(b"\xef\xbb\xbf")  # Excel reads the accents


def test_action_log_names_rows_it_cannot_place(tmp_path: Path, capsys) -> None:
    log = write(
        tmp_path / "a.csv",
        HEAD + ",Call Bob,Ann Lee,2027-05-01,\n,,Cid Ode,2027-05-01,\nA9,,,,done\n,,,,\n",
    )
    assert actions.main([log, "--today", "2027-03-10", "--format", "json"]) == 1
    out = json.loads(capsys.readouterr().out)
    assert out["actions"] == 3
    assert sorted(f["rule"] for f in out["findings"]) == [
        "missing-id",
        "missing-id",
        "no-action",
        "no-action",
    ]


def test_action_log_rejects_shifted_columns(tmp_path: Path, capsys) -> None:
    log = write(tmp_path / "a.csv", HEAD + "A1,Call Bob, then Ann,Ann Lee,2027-05-01,open\n")
    assert actions.main([log]) == 2
    assert "line 2" in capsys.readouterr().err


def test_action_log_unknown_status_is_still_checked(tmp_path: Path, capsys) -> None:
    log = write(tmp_path / "a.csv", HEAD + "A1,Call,,2027-01-01,parked\n")
    assert actions.main([log, "--today", "2027-03-10", "--format", "json"]) == 1
    assert found(capsys) == {("unknown-status", "A1"), ("no-owner", "A1"), ("overdue", "A1")}


# --- traceability_check


def test_traceability_rows_without_id_are_counted(tmp_path: Path, capsys) -> None:
    reqs = write(tmp_path / "r.csv", "requirement_id,requirement\nREQ-1,a\n,no id here\n,\n")
    cases = write(tmp_path / "c.csv", "id,requirement,result\nTC-1,REQ-1,pass\n,REQ-1,fail\n,,\n")
    assert trace.main([cases, "--requirements", reqs, "--summary", "--format", "json"]) == 1
    out = json.loads(capsys.readouterr().out)
    assert [f["rule"] for f in out["findings"]] == ["missing-id", "missing-id"]
    assert "line 3" in out["findings"][0]["id"]
    s = out["summary"]
    assert s["test_cases"] == 2 and s["requirements"] == 2
    assert s["failing"] == 1 and s["passed_pct"] == 0.0 and s["coverage_pct"] == 50.0


def test_traceability_summary_counts_every_status(tmp_path: Path, capsys) -> None:
    reqs = write(tmp_path / "r.csv", "id\nR1\nR2\nR3\n")
    cases = write(tmp_path / "c.csv", "id,requirement,result\nT1,R1,\nT2,R2,maybe\nT3,R3,pass\n")
    trace.main([cases, "--requirements", reqs, "--summary", "--format", "json"])
    s = json.loads(capsys.readouterr().out)["summary"]
    assert (s["not_run"], s["unknown_result"], s["passed"]) == (1, 1, 1)


def test_traceability_warns_without_result_column(tmp_path: Path, capsys) -> None:
    reqs = write(tmp_path / "r.csv", "id\nR1\n")
    cases = write(tmp_path / "c.csv", "id,requirement,outcome\nT1,R1,fail\n")
    assert trace.main([cases, "--requirements", reqs, "--summary"]) == 0
    assert "no result column" in capsys.readouterr().err


def test_traceability_rejects_shifted_columns(tmp_path: Path, capsys) -> None:
    reqs = write(tmp_path / "r.csv", "id\nR1\nR2\n")
    cases = write(tmp_path / "c.csv", "id,requirement,result\nT1,R1,R2,fail\n")
    assert trace.main([cases, "--requirements", reqs]) == 2
    assert "line 2" in capsys.readouterr().err


# --- bilingual_table


@pytest.mark.parametrize(
    ("source", "target"),
    [
        ("1.234,5 h", "1,234.5 h"),
        ("1 234 567,89 €", "€1,234,567.89"),
        ("1\u202f500 €", "€1,500"),
        ("1’500 Stück", "1,500 pieces"),
        ("12,34,567", "1.234.567"),
        ("1.234", "1,234"),  # ambiguous: both readings are accepted
        ("5 %", "5%"),
        ("−5 °C", "-5 °C"),
        ("am 16.12.2026", "on 16.12.2026"),
        ("2026-12-16", "2026-12-16"),
        ("Seiten 5–10", "pages 5-10"),
        ("Maße 2, 3 und 4", "sizes 2, 3 and 4"),
    ],
)
def test_numbers_that_match(source: str, target: str) -> None:
    assert bilingual.same_numbers(source, target)


@pytest.mark.parametrize(
    ("source", "target"),
    [
        ("1,5 m und 0,5 bar", "15 m and 05 bar"),
        ("1,5 m", "1.50 m"),
        ("1.234,5", "12,345"),
        ("-5 °C", "5 °C"),
        ("5 %", "5"),
        ("0,125", "125"),
        ("16.12.2026", "12.16.2026"),
        ("3 von 4", "3 of 5"),
        ("2 und 2", "2"),
    ],
)
def test_numbers_that_differ(source: str, target: str) -> None:
    assert not bilingual.same_numbers(source, target)


def docx(path: Path, *paragraphs: str) -> str:
    doc = Document()
    for text in paragraphs:
        doc.add_paragraph(text)
    doc.save(path)
    return str(path)


def test_bilingual_flags_decimal_loss_and_short_cjk(tmp_path: Path, capsys) -> None:
    src = docx(tmp_path / "s.docx", "Druck 1,5 bar", "概要", "A4")
    tgt = docx(tmp_path / "t.docx", "Pressure 15 bar", "概要", "A4")
    assert bilingual.main([src, tgt, "--format", "json"]) == 1
    rows = json.loads(capsys.readouterr().out)["rows"]
    assert [r["flags"] for r in rows] == ["numbers-differ", "untranslated", ""]


def test_bilingual_matches_terms_across_word_typography(tmp_path: Path, capsys) -> None:
    terms = write(tmp_path / "g.csv", "term,translation\nmaîtrise d'œuvre,design team\n")
    src = docx(tmp_path / "s.docx", "La maîtrise d’œuvre décide.", "La maîtrise\u00a0d’œuvre")
    tgt = docx(tmp_path / "t.docx", "The architect decides.", "The design\tteam")
    assert bilingual.main([src, tgt, "--glossary", terms, "--format", "json"]) == 1
    rows = json.loads(capsys.readouterr().out)["rows"]
    assert [r["flags"] for r in rows] == ["missing-term:design team", ""]


def test_bilingual_reads_inserted_text(tmp_path: Path, capsys) -> None:
    from docx.oxml import OxmlElement

    doc = Document()
    run = doc.add_paragraph("Total ").add_run("1,5")
    ins = OxmlElement("w:ins")
    run._r.addprevious(ins)
    ins.append(run._r)
    doc.save(tmp_path / "s.docx")
    tgt = docx(tmp_path / "t.docx", "Sum")
    assert bilingual.main([str(tmp_path / "s.docx"), tgt, "--format", "json"]) == 1
    assert json.loads(capsys.readouterr().out)["rows"][0]["flags"] == "numbers-differ"


# --- glossary_check


def test_glossary_sees_word_typography(tmp_path: Path, capsys) -> None:
    terms = write(
        tmp_path / "g.csv",
        "term,translation,avoid\nmaîtrise d'œuvre,design team,\n"
        "Jahresabschluss,financial statements,financial report\n",
    )
    src = docx(tmp_path / "s.docx", "La maîtrise d’œuvre décide.")
    for text in ("The financial report\tPage 1", "The financial\u00a0report", "The financial\nreport"):
        tgt = docx(tmp_path / "t.docx", text)
        args = [tgt, "--glossary", terms, "--source", src, "--format", "json"]
        assert glossary.main(args) == 1
        rules_found = [f["rule"] for f in json.loads(capsys.readouterr().out)["findings"]]
        assert rules_found == ["missing-translation", "avoided-term"], text


def test_glossary_does_not_join_paragraphs(tmp_path: Path) -> None:
    terms = write(tmp_path / "g.csv", "term,translation,avoid\nx,y,financial report\n")
    tgt = docx(tmp_path / "t.docx", "All things financial", "Report of the board")
    assert glossary.main([tgt, "--glossary", terms]) == 0


def test_glossary_reads_wrapped_text_and_cells(tmp_path: Path) -> None:
    terms = write(tmp_path / "g.csv", "term,translation,avoid\nx,y,financial report\n")
    assert glossary.main([write(tmp_path / "t.md", "The financial\nreport.\n"), "--glossary", terms]) == 1
    book = Workbook()
    book.active["A1"] = "financial\nreport"
    book.save(tmp_path / "t.xlsx")
    assert glossary.main([str(tmp_path / "t.xlsx"), "--glossary", terms]) == 1


def test_glossary_notes_page_without_text_box(tmp_path: Path, capsys) -> None:
    deck = Presentation()
    slide = deck.slides.add_slide(deck.slide_layouts[6])
    slide.shapes.add_textbox(0, 0, Inches(2), Inches(1)).text_frame.text = "The financial report"
    body = slide.notes_slide.notes_placeholder
    body._element.getparent().remove(body._element)
    deck.save(tmp_path / "t.pptx")
    terms = write(tmp_path / "g.csv", "term,translation,avoid\nx,y,financial report\n")
    assert glossary.main([str(tmp_path / "t.pptx"), "--glossary", terms]) == 1
    assert "avoided-term" in capsys.readouterr().out


def test_empty_documents_are_not_a_pass(tmp_path: Path, capsys) -> None:
    terms = write(tmp_path / "g.csv", "term,translation\nx,y\n")
    empty = docx(tmp_path / "t.docx")
    assert glossary.main([empty, "--glossary", terms]) == 2
    assert bilingual.main([empty, empty]) == 2
    assert capsys.readouterr().err.count("no text") == 2


def test_incomplete_glossary_rows_are_named(tmp_path: Path, capsys) -> None:
    tgt = docx(tmp_path / "t.docx", "Text")
    terms = write(tmp_path / "g.csv", "term,translation\nVertrag,\n,contract\nBau\nDach,roof\n")
    for tool, args in ((glossary, [tgt]), (bilingual, [tgt, tgt])):
        tool.main([*args, "--glossary", terms])
        assert "line(s) 2, 3, 4" in capsys.readouterr().err
    shifted = write(tmp_path / "g2.csv", "term,translation,avoid\na,b,c,d\n")
    assert glossary.main([tgt, "--glossary", shifted]) == 2
