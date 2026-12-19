# /// script
# requires-python = ">=3.10"
# dependencies = ["openpyxl>=3.1", "python-pptx>=1.0"]
# ///
"""Check a translated document against a terminology glossary.

The glossary is a CSV with columns ``term`` (source language), ``translation`` (the
approved target term) and optional ``avoid`` (rejected translations, separated by ``;`` or
``|``; use ``|`` when the CSV itself is separated by ``;``).

Findings:
  avoided-term          a rejected translation appears in the target document (not counting
                        where it is part of an approved translation)
  missing-translation   a glossary term is used in the source (``--source``) but its
                        approved translation never appears in the target
  count-mismatch        with --compare-counts: the approved translation appears fewer
                        times in the target than the term in the source (a hint, not proof:
                        pronouns and merged sentences change counts)

``--compounds`` also matches source terms inside longer words (Vertrag in Mietvertrag), for
languages that write compounds as one word. Inflection that changes the stem (Vertrag,
Verträge) is not matched: add the forms to the glossary as separate rows.

Glossary CSV and .txt/.md files are read as UTF-8 (with or without BOM), UTF-16 with BOM
or cp1252, and the glossary separator (``,`` ``;`` or tab) is detected, so a glossary saved
by Excel in any locale works.

Reads .docx (body, tables, every header and footer, text boxes, footnotes, endnotes,
comments), .pptx (text frames, tables and grouped shapes, speaker notes), .xlsx (text
cells and sheet names; formulas are skipped), .txt and .md. Matching ignores case and
respects word boundaries, except at the edge of a term written in a script without spaces
(Chinese, Japanese, Korean, Thai, Lao, Khmer, Myanmar), where it is a substring match.
Glossary, source and target are normalised first (Unicode NFC, straight
quotes and hyphens, tabs, line breaks and non-breaking spaces as a space), so decomposed
accents and Word's automatic typography still match. Glossary rows without a term or a
translation are named on stderr; a document without any text is an error.
Target-side terms (translations and avoided terms) also match with the plural endings of
--plural-suffixes (default ``s,es`` for an English target; give ``""`` to switch them
off); source terms match as written.

Examples::

    uv run scripts/glossary_check.py report-en.docx --glossary glossary.csv
    uv run scripts/glossary_check.py deck-en.pptx --glossary glossary.csv --source deck-de.pptx
    uv run scripts/glossary_check.py bericht-de.docx --glossary glossary.csv --plural-suffixes "e,en,n"

Exit codes: 0 no findings, 1 findings, 2 usage or read error.
"""

from __future__ import annotations

import argparse
import csv
import io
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


SPACES = {f"{W}{name}": " " for name in ("tab", "ptab", "br", "cr")} | {f"{W}noBreakHyphen": "-"}
SKIP = {f"{W}pPr", f"{W}moveFrom"}  # tab stops; the old place of moved text
TYPOGRAPHY = str.maketrans(
    {"\u2018": "'", "\u2019": "'", "\u02bc": "'", "\u201c": '"', "\u201d": '"', "\u2010": "-",
     "\u2011": "-", "\u00ad": None, "\u200b": None, "\u2060": None, "\ufeff": None}
)  # fmt: skip


def docx_text(path: Path) -> str:
    """Every ``w:t`` in the body, all headers and footers (first-page and even pages
    included), text boxes, footnotes, endnotes and comments. Deleted text is skipped."""
    out: list[str] = []

    def walk(element) -> None:
        if element.tag in SKIP:
            return
        if element.tag == f"{W}t" and element.text:
            out.append(element.text)
        out.append(SPACES.get(element.tag, "\n" if element.tag == f"{W}p" else ""))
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


def decode(data: bytes, path: Path) -> str:
    """UTF-16 (BOM), UTF-8 (with or without BOM), then cp1252."""
    if data.startswith((b"\xff\xfe", b"\xfe\xff")):
        return data.decode("utf-16")
    for encoding in ("utf-8-sig", "cp1252"):
        try:
            return data.decode(encoding)
        except UnicodeDecodeError:
            continue
    raise ValueError(f"{path}: cannot decode the file (save it as UTF-8)")


def read_text(path: Path) -> str:
    suffix = path.suffix.lower()
    if suffix in (".txt", ".md"):
        # a wrapped line continues the sentence; a blank line ends it
        return re.sub(r"(?<!\n)\r?\n(?!\r?\n)", " ", decode(path.read_bytes(), path))
    if suffix == ".docx":
        return docx_text(path)
    if suffix == ".xlsx":
        from openpyxl import load_workbook

        wb = load_workbook(path, read_only=True)  # formulas stay formulas and are skipped
        parts = [ws.title for ws in wb.worksheets]
        for ws in wb.worksheets:
            for row in ws.iter_rows():
                cells = [c.value for c in row if c.data_type == "s" and isinstance(c.value, str)]
                parts += [" ".join(value.split()) for value in cells]
        wb.close()
        return "\n".join(parts)
    from pptx import Presentation

    parts = []
    for slide in Presentation(str(path)).slides:
        parts += pptx_shapes_text(slide.shapes)
        notes = slide.notes_slide.notes_text_frame if slide.has_notes_slide else None
        if notes is not None:  # None when the text box of the notes page was deleted
            parts.append(notes.text)
    return "\n".join(parts)


def plain(text: str) -> str:
    """Text as typed on a plain keyboard, so Word's typography does not hide a match: NFC,
    straight quotes and hyphens, every space or tab as one space, no soft hyphens."""
    text = unicodedata.normalize("NFC", text).translate(TYPOGRAPHY)
    return re.sub(r"[^\S\n]+", " ", text)


PLURALS: tuple[str, ...] = ("s", "es")


# Scripts written without spaces between words (Chinese, Japanese, Thai, Lao, Khmer,
# Myanmar) and Korean, where particles attach to the noun: a word boundary never occurs
# there, so a term edge in these scripts is matched as a plain substring.
NO_SPACE = re.compile(
    "[\u0e00-\u0eff\u1000-\u109f\u1780-\u17ff\u3040-\u30ff\u3400-\u4dbf"
    "\u4e00-\u9fff\uac00-\ud7af\uf900-\ufaff\uff66-\uff9f\U00020000-\U0003134f]"
)


def pattern(term: str, plurals: tuple[str, ...] = (), substring: bool = False) -> re.Pattern:
    # \w is Unicode-aware, so accented letters count as word characters.
    term = plain(term.strip())
    ending = "(?:" + "|".join(map(re.escape, plurals)) + ")?" if plurals else ""
    if substring:
        return re.compile(re.escape(term), re.IGNORECASE)
    start = "" if term and NO_SPACE.match(term[0]) else r"(?<!\w)"
    if term and NO_SPACE.match(term[-1]):
        ending, end = "", ""  # no plural endings and no boundary after CJK or Thai text
    else:
        end = r"(?!\w)"
    return re.compile(rf"{start}{re.escape(term)}{ending}{end}", re.IGNORECASE)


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


def load_glossary(path: Path) -> list[dict]:
    return [
        {
            "term": row["term"],
            "translation": row["translation"],
            "avoid": [a.strip() for a in re.split(r"[;|]", row.get("avoid") or "") if a.strip()],
        }
        for row in glossary_rows(path, decode(path.read_bytes(), path))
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
    target: str,
    entries: list[dict],
    source: str | None,
    plurals: tuple[str, ...] = PLURALS,
    *,
    compare_counts: bool = False,
    compounds: bool = False,
) -> list[dict]:
    findings = []
    target = plain(target)
    source = plain(source) if source is not None else None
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
        if source is None or not e["translation"]:
            continue
        n_source = len(pattern(e["term"], substring=compounds).findall(source))
        n_target = len(pattern(e["translation"], plurals).findall(target)) if n_source else 0
        if n_source and not n_target:
            findings.append(
                {
                    "rule": "missing-translation",
                    "term": e["translation"],
                    "detail": f"'{e['term']}' is in the source ({n_source}x) "
                    f"but '{e['translation']}' is not in the target",
                }
            )
        elif compare_counts and n_target < n_source:
            findings.append(
                {
                    "rule": "count-mismatch",
                    "term": e["translation"],
                    "detail": f"'{e['term']}' {n_source}x in the source, "
                    f"'{e['translation']}' {n_target}x in the target",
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
    parser.add_argument(
        "--compare-counts",
        action="store_true",
        help="also report terms translated fewer times than they occur in the source",
    )
    parser.add_argument(
        "--compounds", action="store_true", help="match source terms inside longer words (Mietvertrag)"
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
        for path, text in ((args.target, target), (args.source, source)):
            if text is not None and not text.strip():
                raise ValueError(f"{path} has no text to check (scanned pages or pictures only?)")
    except Exception as exc:  # missing file, bad CSV, unreadable document
        print(f"error: {exc}", file=sys.stderr)
        return 2
    if args.compare_counts and source is None:
        print("error: --compare-counts needs --source", file=sys.stderr)
        return 2
    if not entries:
        print(f"warning: {args.glossary} has no terms; nothing was checked", file=sys.stderr)
    findings = check(
        target, entries, source, plurals, compare_counts=args.compare_counts, compounds=args.compounds
    )
    if args.format == "json":
        print(json.dumps({"file": str(args.target), "findings": findings}, indent=2, ensure_ascii=False))
    else:
        for f in findings:
            print(f"  [{f['rule']}] {f['term']}: {f['detail']}")
        print(f"{len(findings)} finding(s) in {args.target} ({len(entries)} glossary terms)")
    return 1 if findings else 0


if __name__ == "__main__":
    sys.exit(main())
