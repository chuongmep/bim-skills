# /// script
# requires-python = ">=3.10"
# dependencies = ["python-docx>=1.1", "python-pptx>=1.0", "openpyxl>=3.1"]
# ///
"""Build a two-column review table (source | target) from an original and its translation.

Segments are paired by position, which works when the translation was edited in place
(same paragraphs, shapes and cells in the same order):

  .docx  non-empty paragraphs of the body and tables, in document order (no headers,
         footers or footnotes)
  .pptx  non-empty paragraphs of each slide's shapes (grouped shapes and tables included)
  .xlsx  text cells, by sheet position and cell address (formulas are skipped)

Each row carries flags for the reviewer:
  untranslated      target equals source (fine for names and codes, check the rest); texts
                    without three letters in a row are skipped, except Chinese, Japanese,
                    Korean, Thai, Lao, Khmer and Myanmar
  numbers-differ    the numbers in the two segments differ in value, sign or percent sign.
                    1.234,5 equals 1,234.5; 1.234 alone can be 1234 or 1.234, so both are
                    accepted. A date in another order, or a number written as a word in one
                    language only, is flagged too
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
SEPARATORS = ".,'"
# 1 234 567 (spaces as thousands separators; may also be three separate numbers)
SPACED = re.compile(r"(?<![\d.,'])\d{1,3}(?: \d{3})+(?!\d)")
NUMBER = re.compile(
    r"(?P<before>%\s?)?(?P<minus>(?<![\w)\]])[-\u2212\u2013])?(?P<n>\d+(?:[.,']\d+)*)(?P<after>\s?%)?"
)
# Scripts without spaces between words: two characters can be a whole heading.
NO_SPACE = re.compile(
    "[\u0e00-\u0eff\u1000-\u109f\u1780-\u17ff\u3040-\u30ff\u3400-\u4dbf"
    "\u4e00-\u9fff\uac00-\ud7af\uf900-\ufaff\uff66-\uff9f\U00020000-\U0003134f]"
)
TYPOGRAPHY = str.maketrans(
    {"\u2018": "'", "\u2019": "'", "\u02bc": "'", "\u201c": '"', "\u201d": '"', "\u2010": "-",
     "\u2011": "-", "\u00ad": None, "\u200b": None, "\u2060": None, "\ufeff": None}
)  # fmt: skip


def plain(text: str) -> str:
    """Text as typed on a plain keyboard, so Word's typography does not hide a match: NFC,
    straight quotes and hyphens, every space or tab as one space, no soft hyphens."""
    text = unicodedata.normalize("NFC", text).translate(TYPOGRAPHY)
    return re.sub(r"[^\S\n]+", " ", text)


def paragraph_text(p, w: str) -> str:
    """Text of one paragraph with tabs and breaks, tracked insertions included."""
    out = []
    breaks = {f"{w}tab": "\t", f"{w}ptab": "\t", f"{w}br": "\n", f"{w}cr": "\n", f"{w}noBreakHyphen": "-"}

    def walk(element) -> None:
        for child in element:
            if child.tag == f"{w}t":
                out.append(child.text or "")
            elif child.tag in breaks:
                out.append(breaks[child.tag])
            elif child.tag not in (f"{w}p", f"{w}pPr", f"{w}moveFrom"):  # w:p: a text box, read on its own
                walk(child)

    walk(p)
    return "".join(out)


def segments(path: Path) -> list[tuple[str, str]]:
    """(location, text) pairs in reading order."""
    suffix = path.suffix.lower()
    out: list[tuple[str, str]] = []
    if suffix == ".docx":
        from docx import Document

        doc = Document(str(path))
        w = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
        for i, p in enumerate(doc.element.body.iter(f"{w}p"), start=1):
            text = paragraph_text(p, w).strip()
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
                        text = para.text.replace("\v", "\n").strip()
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


def readings(number: str) -> set[str]:
    """The values a written number can have, as digits with ``.`` for the decimals."""
    used = {c for c in number if c in SEPARATORS}
    if not used:
        return {number}
    last = max(used, key=number.rfind)
    whole, _, decimals = number.rpartition(last)
    grouped = re.compile(r"\d{1,3}(?:([.,'])\d{2,3})*(?(1)\1|[.,'])\d{3}")  # 1,234,567 or 12,34,567
    digits = re.sub(r"\D", "", number)
    if len(used) > 1:
        rest = grouped.fullmatch(whole)
        if number.count(last) == 1 and last != "'" and rest:
            return {re.sub(r"\D", "", whole) + "." + decimals}
    elif number.count(last) > 1:
        if grouped.fullmatch(number):
            return {digits}
    elif len(decimals) == 3 and len(whole) <= 3 and not whole.startswith("0"):
        return {digits} if last == "'" else {digits, f"{whole}.{decimals}"}
    return {re.sub(r"[.,']", ".", number)}  # a decimal, a date or a version number


def numbers(text: str) -> list[set[str]]:
    """Possible values of each number, with its minus and percent sign."""
    out = []
    for m in NUMBER.finditer(text):
        sign = "-" if m["minus"] else ""
        percent = "%" if m["before"] or m["after"] else ""
        out.append({f"{sign}{value}{percent}" for value in readings(m["n"])})
    return out


def same_numbers(source: str, target: str) -> bool:
    """True when the numbers can be paired one to one, in any order."""

    def variants(text: str) -> list[list[set[str]]]:
        text = plain(text)
        joined = SPACED.sub(lambda m: m.group().replace(" ", "'"), text)
        return [numbers(t) for t in dict.fromkeys((text, joined))]

    def paired(left: list[set[str]], right: list[set[str]]) -> bool:
        left, right = sorted(left, key=len), sorted(right, key=len)
        for values in left:
            match = next((r for r in right if r & values), None)
            if match is None:
                return False
            right.remove(match)
        return not right

    return any(paired(a, b) for a in variants(source) for b in variants(target))


def glossary_rows(path: Path, text: str) -> list[dict]:
    """Rows with a term and a translation; names the rows it leaves out."""
    first = text.splitlines()[0] if text.strip() else ""
    try:
        delimiter = csv.Sniffer().sniff(first, delimiters=",;\t").delimiter
    except csv.Error:
        delimiter = ","
    reader = csv.DictReader(io.StringIO(text, newline=""), delimiter=delimiter)
    fields = [(f or "").strip().lower() for f in reader.fieldnames or []]
    if not {"term", "translation"} <= set(fields):
        raise ValueError("glossary needs the columns term,translation[,avoid]")
    reader.fieldnames = fields
    rows, incomplete = [], []
    for row in reader:
        if any(row.get(None) or []):
            raise ValueError(f"{path}: line {reader.line_num} has more cells than the header; "
                             "quote cells that contain the separator")  # fmt: skip
        row = {k: plain(v or "").strip() for k, v in row.items() if k}
        if row["term"] and row["translation"]:
            rows.append(row)
        elif any(row.values()):
            incomplete.append(str(reader.line_num))
    if incomplete:
        print(f"warning: {path}: no term or no translation in line(s) {', '.join(incomplete)}; "
              "not checked", file=sys.stderr)  # fmt: skip
    return rows


def load_glossary(path: Path) -> list[tuple[str, str]]:
    data = path.read_bytes()
    if data.startswith((b"\xff\xfe", b"\xfe\xff")):
        text = data.decode("utf-16")
    else:
        try:
            text = data.decode("utf-8-sig")
        except UnicodeDecodeError:
            text = data.decode("cp1252")
    return [(r["term"], r["translation"]) for r in glossary_rows(path, text)]


def table(source: Path, target: Path, glossary: list[tuple[str, str]]) -> tuple[list[dict], bool]:
    src, tgt = segments(source), segments(target)
    if not src or not tgt:
        raise ValueError(f"{target if src else source} has no text to compare (pictures only?)")
    rows = []
    for i in range(max(len(src), len(tgt))):
        s_loc, s_text = src[i] if i < len(src) else ("", "")
        t_loc, t_text = tgt[i] if i < len(tgt) else ("", "")
        flags = []
        s_plain, t_plain = plain(s_text), plain(t_text)
        letters = re.search(r"[^\W\d_]{3,}", s_plain) or NO_SPACE.search(s_plain)
        if letters and s_plain == t_plain:
            flags.append("untranslated")
        if s_text and t_text and not same_numbers(s_text, t_text):
            flags.append("numbers-differ")
        for term, translation in glossary:
            source_side, target_side = (t.replace("\n", " ").casefold() for t in (s_plain, t_plain))
            if term.casefold() in source_side and translation.casefold() not in target_side:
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
