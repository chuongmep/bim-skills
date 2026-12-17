# /// script
# requires-python = ">=3.10"
# dependencies = ["python-docx>=1.1", "python-pptx>=1.0", "openpyxl>=3.1"]
# ///
"""Build a two-column review table (source | target) from an original and its translation.

Segments are paired by position, which works when the translation was edited in place
(same paragraphs, shapes and cells in the same order):

  .docx  non-empty paragraphs of the body and tables, in document order
  .pptx  non-empty paragraphs of each slide's shapes (grouped shapes and tables included)
  .xlsx  text cells, by sheet position and cell address (formulas are skipped)

Each row carries flags for the reviewer:
  untranslated      target equals source (fine for names and codes, check the rest)
  numbers-differ    the numbers in the two segments differ (digits, decimal separators
                    and thousands separators are normalised first; a date written in
                    another order is flagged too)
  missing-term      a glossary term is in the source segment but its translation is not
                    in the target segment (with --glossary)
  count-mismatch    the files have a different number of segments: pairs after the first
                    difference may be shifted; compare the end of the table by eye

Output is CSV (UTF-8 with BOM, so Excel opens it) or JSON.

Examples::

    uv run scripts/bilingual_table.py source-de.docx target-en.docx --output review.csv
    uv run scripts/bilingual_table.py deck-de.pptx deck-en.pptx --glossary glossary.csv --output review.csv

Exit codes: 0 table written, no flags; 1 table written with flags; 2 usage or read error.
"""

from __future__ import annotations

import argparse
import csv
import io
import json
import re
import sys
import unicodedata
from pathlib import Path

SUFFIXES = (".docx", ".pptx", ".xlsx")
NUMBER = re.compile(r"\d[\d.,  ' ]*\d|\d")


def segments(path: Path) -> list[tuple[str, str]]:
    """(location, text) pairs in reading order."""
    suffix = path.suffix.lower()
    out: list[tuple[str, str]] = []
    if suffix == ".docx":
        from docx import Document
        from docx.text.paragraph import Paragraph

        doc = Document(str(path))
        w = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
        for i, p in enumerate(doc.element.body.iter(f"{w}p"), start=1):
            text = Paragraph(p, doc._body).text.strip()
            if text:
                out.append((f"paragraph {i}", text))
    elif suffix == ".pptx":
        from pptx import Presentation
        from pptx.enum.shapes import MSO_SHAPE_TYPE

        def walk(shapes, where):
            for shape in shapes:
                if shape.shape_type == MSO_SHAPE_TYPE.GROUP:
                    walk(shape.shapes, where)
                    continue
                frames = [shape.text_frame] if shape.has_text_frame else []
                if getattr(shape, "has_table", False) and shape.has_table:
                    frames += [c.text_frame for row in shape.table.rows for c in row.cells]
                for frame in frames:
                    for para in frame.paragraphs:
                        text = "".join(r.text for r in para.runs).strip()
                        if text:
                            out.append((f"{where} {shape.name}", text))

        for n, slide in enumerate(Presentation(str(path)).slides, start=1):
            walk(slide.shapes, f"slide {n}")
    else:
        from openpyxl import load_workbook

        wb = load_workbook(path, read_only=True)
        for index, ws in enumerate(wb.worksheets, start=1):
            for row in ws.iter_rows():
                for cell in row:
                    if cell.data_type == "s" and isinstance(cell.value, str) and cell.value.strip():
                        out.append((f"sheet {index}!{cell.coordinate}", cell.value.strip()))
        wb.close()
    return [(loc, unicodedata.normalize("NFC", text)) for loc, text in out]


def numbers(text: str) -> list[str]:
    """Numbers with separators removed, so 1,234.5 and 1.234,5 compare equal."""
    return sorted(re.sub(r"\D", "", m.group()) for m in NUMBER.finditer(text))


def load_glossary(path: Path) -> list[tuple[str, str]]:
    data = path.read_bytes()
    if data.startswith((b"\xff\xfe", b"\xfe\xff")):
        text = data.decode("utf-16")
    else:
        try:
            text = data.decode("utf-8-sig")
        except UnicodeDecodeError:
            text = data.decode("cp1252")
    first = text.splitlines()[0] if text.strip() else ""
    try:
        delimiter = csv.Sniffer().sniff(first, delimiters=",;\t").delimiter
    except csv.Error:
        delimiter = ","
    reader = csv.DictReader(io.StringIO(unicodedata.normalize("NFC", text), newline=""), delimiter=delimiter)
    if not reader.fieldnames or not {"term", "translation"} <= set(reader.fieldnames):
        raise ValueError("glossary needs the columns term,translation")
    return [(r["term"].strip(), r["translation"].strip()) for r in reader if r["term"].strip()]


def table(source: Path, target: Path, glossary: list[tuple[str, str]]) -> tuple[list[dict], bool]:
    src, tgt = segments(source), segments(target)
    rows = []
    for i in range(max(len(src), len(tgt))):
        s_loc, s_text = src[i] if i < len(src) else ("", "")
        t_loc, t_text = tgt[i] if i < len(tgt) else ("", "")
        flags = []
        if s_text and s_text == t_text and re.search(r"[^\W\d_]{3,}", s_text):
            flags.append("untranslated")
        if s_text and t_text and numbers(s_text) != numbers(t_text):
            flags.append("numbers-differ")
        for term, translation in glossary:
            if term.casefold() in s_text.casefold() and translation.casefold() not in t_text.casefold():
                flags.append(f"missing-term:{translation}")
        where = s_loc or t_loc
        flag_text = ";".join(flags)
        rows.append({"n": i + 1, "where": where, "source": s_text, "target": t_text, "flags": flag_text})
    return rows, len(src) != len(tgt)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("source", type=Path, help="original .docx/.pptx/.xlsx")
    parser.add_argument("target", type=Path, help="translation of the same type")
    parser.add_argument("--glossary", type=Path, help="CSV term,translation; flags terms per segment")
    parser.add_argument("--output", type=Path, help="write the table here (default: stdout)")
    parser.add_argument("--format", choices=["csv", "json"], default="csv")
    args = parser.parse_args(argv)
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    for path in (args.source, args.target):
        if not path.is_file() or path.suffix.lower() not in SUFFIXES:
            print(f"error: {path} is not an existing {'/'.join(SUFFIXES)} file", file=sys.stderr)
            return 2
    if args.source.suffix.lower() != args.target.suffix.lower():
        print("error: source and target must be the same file type", file=sys.stderr)
        return 2
    try:
        glossary = load_glossary(args.glossary) if args.glossary else []
        rows, shifted = table(args.source, args.target, glossary)
    except Exception as exc:  # unreadable document or glossary
        print(f"error: {exc}", file=sys.stderr)
        return 2
    if shifted:
        print("warning: count-mismatch: the files have a different number of segments; "
              "pairs may be shifted after the first difference", file=sys.stderr)  # fmt: skip
    if args.format == "json":
        text = json.dumps({"rows": rows, "count_mismatch": shifted}, indent=2, ensure_ascii=False)
    else:
        buffer = io.StringIO()
        writer = csv.DictWriter(buffer, fieldnames=["n", "where", "source", "target", "flags"])
        writer.writeheader()
        writer.writerows(rows)
        text = buffer.getvalue()
    if args.output:
        args.output.write_text(text, encoding="utf-8-sig" if args.format == "csv" else "utf-8", newline="")
        print(f"wrote {args.output} ({len(rows)} segments)", file=sys.stderr)
    else:
        sys.stdout.write(text)
    flagged = sum(1 for r in rows if r["flags"])
    print(f"{flagged} of {len(rows)} segment(s) flagged", file=sys.stderr)
    return 1 if flagged or shifted else 0


if __name__ == "__main__":
    sys.exit(main())
