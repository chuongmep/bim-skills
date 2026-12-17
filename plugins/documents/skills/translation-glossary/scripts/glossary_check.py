# /// script
# requires-python = ">=3.10"
# dependencies = ["openpyxl>=3.1", "python-pptx>=1.0"]
# ///
"""Check a translated document against a terminology glossary.

The glossary is a CSV with columns ``term`` (source language), ``translation`` (the
approved target term) and optional ``avoid`` (rejected translations, separated by ``;``).

Findings:
  avoided-term          a rejected translation appears in the target document (not counting
                        where it is part of an approved translation)
  missing-translation   a glossary term is used in the source (``--source``) but its
                        approved translation never appears in the target

Reads .docx (body, tables, every header and footer, text boxes, footnotes, endnotes,
comments), .pptx (text frames, tables and grouped shapes, speaker notes), .xlsx (text
cells and sheet names; formulas are skipped), .txt and .md. Matching ignores case and
respects word boundaries, except at the edge of a term written in a script without spaces
(Chinese, Japanese, Korean, Thai, Lao, Khmer, Myanmar), where it is a substring match.
Glossary, source and target are normalised to Unicode NFC first,
so text typed with decomposed accents (NFD, as some input methods and macOS file names
produce) still matches. Target-side terms (translations and avoided terms) also match
with the plural endings of --plural-suffixes (default ``s,es`` for an English target;
give ``""`` to switch them off); source terms match as written.

Examples::

    uv run scripts/glossary_check.py report-en.docx --glossary glossary.csv
    uv run scripts/glossary_check.py deck-en.pptx --glossary glossary.csv --source deck-de.pptx
    uv run scripts/glossary_check.py bericht-de.docx --glossary glossary.csv --plural-suffixes "e,en,n"

Exit codes: 0 no findings, 1 findings, 2 usage or read error.
"""

from __future__ import annotations

import argparse
import csv
import json
import re
import sys
import unicodedata
import zipfile
from pathlib import Path
from xml.etree import ElementTree

from pptx.enum.shapes import MSO_SHAPE_TYPE

SUFFIXES = (".docx", ".pptx", ".xlsx", ".txt", ".md")
W = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
DOCX_PARTS = re.compile(r"word/(document|header\d*|footer\d*|footnotes|endnotes|comments)\.xml")


def docx_text(path: Path) -> str:
    """Every ``w:t`` in the body, all headers and footers (first-page and even pages
    included), text boxes, footnotes, endnotes and comments. Deleted text is skipped."""
    out: list[str] = []

    def walk(element) -> None:
        if element.tag == f"{W}t" and element.text:
            out.append(element.text)
        for child in element:
            walk(child)
        if element.tag == f"{W}p":
            out.append("\n")

    with zipfile.ZipFile(path) as zf:
        for name in sorted(n for n in zf.namelist() if DOCX_PARTS.fullmatch(n)):
            walk(ElementTree.fromstring(zf.read(name)))
    return "".join(out)


def pptx_shapes_text(shapes) -> list[str]:
    parts: list[str] = []
    for shape in shapes:
        if getattr(shape, "shape_type", None) == MSO_SHAPE_TYPE.GROUP:
            parts += pptx_shapes_text(shape.shapes)
            continue
        if shape.has_text_frame:
            parts.append(shape.text_frame.text)
        if getattr(shape, "has_table", False) and shape.has_table:
            parts += [cell.text for row in shape.table.rows for cell in row.cells]
    return parts


def read_text(path: Path) -> str:
    suffix = path.suffix.lower()
    if suffix in (".txt", ".md"):
        return path.read_text(encoding="utf-8-sig")
    if suffix == ".docx":
        return docx_text(path)
    if suffix == ".xlsx":
        from openpyxl import load_workbook

        wb = load_workbook(path, read_only=True)  # formulas stay formulas and are skipped
        parts = [ws.title for ws in wb.worksheets]
        for ws in wb.worksheets:
            for row in ws.iter_rows():
                parts += [c.value for c in row if c.data_type == "s" and isinstance(c.value, str)]
        wb.close()
        return "\n".join(parts)
    from pptx import Presentation

    parts = []
    for slide in Presentation(str(path)).slides:
        parts += pptx_shapes_text(slide.shapes)
        if slide.has_notes_slide:
            parts.append(slide.notes_slide.notes_text_frame.text)
    return "\n".join(parts)


def nfc(text: str) -> str:
    """Composed Unicode form, so 'é' typed as e + combining accent matches 'é'."""
    return unicodedata.normalize("NFC", text)


PLURALS: tuple[str, ...] = ("s", "es")


# Scripts written without spaces between words (Chinese, Japanese, Thai, Lao, Khmer,
# Myanmar) and Korean, where particles attach to the noun: a word boundary never occurs
# there, so a term edge in these scripts is matched as a plain substring.
NO_SPACE = re.compile(
    "[\u0e00-\u0eff\u1000-\u109f\u1780-\u17ff\u3040-\u30ff\u3400-\u4dbf"
    "\u4e00-\u9fff\uac00-\ud7af\uf900-\ufaff\uff66-\uff9f\U00020000-\U0003134f]"
)


def pattern(term: str, plurals: tuple[str, ...] = ()) -> re.Pattern:
    # \w is Unicode-aware, so accented letters count as word characters.
    term = nfc(term.strip())
    ending = "(?:" + "|".join(map(re.escape, plurals)) + ")?" if plurals else ""
    start = "" if term and NO_SPACE.match(term[0]) else r"(?<!\w)"
    if term and NO_SPACE.match(term[-1]):
        ending, end = "", ""  # no plural endings and no boundary after CJK or Thai text
    else:
        end = r"(?!\w)"
    return re.compile(rf"{start}{re.escape(term)}{ending}{end}", re.IGNORECASE)


def load_glossary(path: Path) -> list[dict]:
    with open(path, encoding="utf-8-sig", newline="") as fh:
        reader = csv.DictReader(fh)
        if not reader.fieldnames or not {"term", "translation"} <= set(reader.fieldnames):
            raise ValueError("glossary needs the columns term,translation[,avoid]")
        return [
            {
                "term": nfc(row["term"].strip()),
                "translation": nfc(row["translation"].strip()),
                "avoid": [nfc(a.strip()) for a in (row.get("avoid") or "").split(";") if a.strip()],
            }
            for row in reader
            if row["term"].strip()
        ]


def without_approved(
    target: str, bad: str, translations: list[str], plurals: tuple[str, ...] = PLURALS
) -> str:
    """Blank out approved translations that contain ``bad``, e.g. 'account' in 'bank account'."""
    rx = pattern(bad, plurals)
    for approved in sorted(translations, key=len, reverse=True):
        if approved.casefold() != bad.casefold() and rx.search(approved):
            target = pattern(approved, plurals).sub(" ", target)
    return target


def check(
    target: str, entries: list[dict], source: str | None, plurals: tuple[str, ...] = PLURALS
) -> list[dict]:
    findings = []
    target = nfc(target)
    source = nfc(source) if source is not None else None
    translations = [e["translation"] for e in entries if e["translation"]]
    for e in entries:
        for bad in e["avoid"]:
            hits = len(pattern(bad, plurals).findall(without_approved(target, bad, translations, plurals)))
            if hits:
                findings.append(
                    {
                        "rule": "avoided-term",
                        "term": bad,
                        "detail": f"{hits}x; use '{e['translation']}' for '{e['term']}'",
                    }
                )
        if (
            source is not None
            and pattern(e["term"]).search(source)
            and not pattern(e["translation"], plurals).search(target)
        ):
            findings.append(
                {
                    "rule": "missing-translation",
                    "term": e["translation"],
                    "detail": f"'{e['term']}' is in the source but '{e['translation']}' is not in the target",
                }
            )
    return findings


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("target", type=Path, help="translated document")
    parser.add_argument("--glossary", type=Path, required=True, help="CSV: term,translation[,avoid]")
    parser.add_argument("--source", type=Path, help="original document, to find missing translations")
    parser.add_argument(
        "--plural-suffixes",
        default="s,es",
        help='endings allowed after target terms, comma-separated (default "s,es"; "" for none)',
    )
    parser.add_argument("--format", choices=["table", "json"], default="table")
    args = parser.parse_args(argv)
    plurals = tuple(s.strip() for s in args.plural_suffixes.split(",") if s.strip())
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    for path in [args.target] + ([args.source] if args.source else []):
        if not path.is_file() or path.suffix.lower() not in SUFFIXES:
            print(f"error: {path} is not an existing {'/'.join(SUFFIXES)} file", file=sys.stderr)
            return 2
    try:
        entries = load_glossary(args.glossary)
        target = read_text(args.target)
        source = read_text(args.source) if args.source else None
    except Exception as exc:  # missing file, bad CSV, unreadable document
        print(f"error: {exc}", file=sys.stderr)
        return 2
    findings = check(target, entries, source, plurals)
    if args.format == "json":
        print(json.dumps({"file": str(args.target), "findings": findings}, indent=2, ensure_ascii=False))
    else:
        for f in findings:
            print(f"  [{f['rule']}] {f['term']}: {f['detail']}")
        print(f"{len(findings)} finding(s) in {args.target} ({len(entries)} glossary terms)")
    return 1 if findings else 0


if __name__ == "__main__":
    sys.exit(main())
