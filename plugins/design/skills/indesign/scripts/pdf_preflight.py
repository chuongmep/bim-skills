# /// script
# requires-python = ">=3.10"
# dependencies = ["pypdf>=4.0"]
# ///
"""Check an exported board or competition PDF before upload: page size, file size,
fonts, and (for anonymous entries) names left in metadata or page text.

Checks, each a finding (exit 1) when it fails:

* ``page-size``: every page's TrimBox (MediaBox when there is none) must match
  ``--size WxH`` in mm within ``--size-tolerance`` mm, in either orientation.
* ``file-size``: the file must be at most ``--max-mb`` megabytes (10^6 bytes; check what
  the brief means by MB).
* ``font-not-embedded``: a font without an embedded font program (Type 3 fonts and the
  14 standard fonts are listed separately as notes).
* ``metadata-not-empty`` (with ``--anonymous``): Title, Author, Subject or Keywords in
  the document information, or a title, description, rights, creator, credit or similar
  field in the XMP metadata (Creator, the application name, is reported but not a finding).
* ``forbidden-text`` (with ``--forbid WORD``, repeatable): the word in the document
  information, anywhere in the XMP packet, in extractable page text or in annotations
  (links, comments, form fields). Case, spaces, line breaks and punctuation are ignored, so
  ``Studio Name`` is found across two lines and in ``studioname.com``. Names inside images or
  outlined text cannot be found; pages without extractable text are named in a note.
* ``xmp-unreadable`` (with ``--anonymous`` or ``--forbid``): an XMP packet that is not valid
  XML; only its raw bytes were searched.
* ``filename-not-anonymous`` (with ``--anonymous`` and ``--forbid``): a forbidden word in
  the file name, ignoring case, spaces and punctuation (``StudioName_entry.pdf`` matches
  ``Studio Name``); without ``--anonymous`` the same match is reported as
  ``forbidden-text``.

It does not check image resolution, colour spaces or output intents, and it cannot read
XMP metadata embedded in placed images inside the PDF: check those in Acrobat
(*Output Preview*, *Preflight*).

    uv run scripts/pdf_preflight.py board.pdf --size 841x594 --max-mb 20
    uv run scripts/pdf_preflight.py entry.pdf --size 594x841 --anonymous --forbid "Studio Name" --format json

Exit codes: 0 no findings, 1 findings, 2 usage or input error.
"""

from __future__ import annotations

import argparse
import json
import math
import re
import sys
import unicodedata
import xml.etree.ElementTree as ET
from pathlib import Path

PT_TO_MM = 25.4 / 72
STANDARD_14 = {
    "Courier", "Courier-Bold", "Courier-Oblique", "Courier-BoldOblique", "Helvetica", "Helvetica-Bold",
    "Helvetica-Oblique", "Helvetica-BoldOblique", "Times-Roman", "Times-Bold", "Times-Italic",
    "Times-BoldItalic", "Symbol", "ZapfDingbats",
}  # fmt: skip
INFO_KEYS = ("/Title", "/Author", "/Creator", "/Subject", "/Keywords")
RDF = "{http://www.w3.org/1999/02/22-rdf-syntax-ns#}"
# XMP fields that say who made the work or what it is (namespace, field names).
XMP_IDENTITY = (
    (
        "http://purl.org/dc/elements/1.1/",
        "title description rights creator contributor publisher subject source",
    ),
    ("http://ns.adobe.com/photoshop/1.0/", "Credit AuthorsPosition CaptionWriter Headline Source"),
    ("http://ns.adobe.com/xap/1.0/rights/", "Owner UsageTerms WebStatement"),
    ("http://ns.adobe.com/pdf/1.3/", "Keywords"),
)


def compact(text: str) -> str:
    """Case-fold and drop spaces and punctuation, for matching names."""
    return re.sub(r"[\W_]+", "", unicodedata.normalize("NFKC", text).casefold())


def contains(word: str, text: str) -> bool:
    """Whether the name is in the text, whatever is between its words.

    From six letters on, spaces inside the words are ignored too: text with wide tracking
    is often extracted as "S t u d i o". Shorter names would then match across words.
    """
    parts = [re.escape(p) for p in re.split(r"[\W_]+", unicodedata.normalize("NFKC", word).casefold()) if p]
    folded = unicodedata.normalize("NFKC", text).casefold()
    if re.search(r"[\W_]*".join(parts), re.sub(r"-\s*\n\s*", "", folded)):
        return True
    return len(compact(word)) >= 6 and compact(word) in compact(text)


def _xmp(reader) -> tuple[str, dict[str, str], bool]:
    """(all text of the XMP packet, identity fields that are filled in, parsed)."""
    stream = reader.root_object.get("/Metadata")
    if stream is None:
        return "", {}, True
    raw = stream.get_object().get_data().strip(b"\x00")
    try:
        root = ET.fromstring(raw)
    except (ET.ParseError, ValueError, LookupError):
        encoding = "utf-16" if raw.startswith((b"\xff\xfe", b"\xfe\xff")) else "utf-8"
        return raw.decode(encoding, errors="replace"), {}, False
    texts = [t.strip() for t in root.itertext() if t.strip()]
    identity: dict[str, str] = {}
    fields = {
        f"{{{ns}}}{name}": f"XMP {ns.rstrip('/').rsplit('/', 1)[-1]}:{name}"
        for ns, names in XMP_IDENTITY
        for name in names.split()
    }
    for element in root.iter():
        texts += [v for k, v in element.attrib.items() if not k.startswith(RDF) and v.strip()]
        found = [(element.tag, " ".join("".join(element.itertext()).split())), *element.attrib.items()]
        for key, value in found:
            if key in fields and value.strip():
                identity[fields[key]] = value.strip()
    return "\n".join(texts), identity, True


def _annotation_text(reader) -> str:
    """Text of links, comments and form fields on every page."""
    out: list[str] = []
    for page in reader.pages:
        annots = page.get("/Annots")
        for annot in annots.get_object() if annots is not None else []:
            annot = annot.get_object()
            action = annot.get("/A")
            action = action.get_object() if action is not None else {}
            values = [annot.get(k) for k in ("/Contents", "/T", "/TU", "/V", "/Subj", "/RC")]
            out += [str(v) for v in [*values, action.get("/URI"), action.get("/F")] if v is not None]
    return "\n".join(out)


def _size(value: str) -> tuple[float, float]:
    match = re.fullmatch(r"\s*([\d.]+)\s*[xX×]\s*([\d.]+)\s*", value)
    if not match:
        raise argparse.ArgumentTypeError("use WIDTHxHEIGHT in mm, for example 841x594")
    return float(match.group(1)), float(match.group(2))


def _fonts(reader) -> tuple[set[str], set[str]]:
    """(not embedded, notes) over every page's font resources, Type0 descendants included."""
    missing, notes = set(), set()
    seen: set[int] = set()

    def visit(font) -> None:
        font = font.get_object()
        if id(font) in seen:
            return
        seen.add(id(font))
        name = str(font.get("/BaseFont", "(unnamed)")).lstrip("/")
        subtype = font.get("/Subtype")
        if subtype == "/Type0":
            for desc in font.get("/DescendantFonts", []):
                visit(desc)
            return
        if subtype == "/Type3":
            notes.add(f"{name} (Type 3, drawn with PDF operators)")
            return
        descriptor = font.get("/FontDescriptor")
        descriptor = descriptor.get_object() if descriptor is not None else None
        embedded = descriptor is not None and any(
            k in descriptor for k in ("/FontFile", "/FontFile2", "/FontFile3")
        )
        if embedded:
            return
        base = name.split("+", 1)[-1]
        if base in STANDARD_14:
            notes.add(f"{name} (standard 14 font, not embedded)")
        else:
            missing.add(name)

    def walk(resources) -> None:
        if resources is None:
            return
        resources = resources.get_object()
        for font in (resources.get("/Font") or {}).values():
            visit(font)
        for xobject in (resources.get("/XObject") or {}).values():
            xobject = xobject.get_object()
            if xobject.get("/Subtype") == "/Form" and id(xobject) not in seen:
                seen.add(id(xobject))
                walk(xobject.get("/Resources"))

    for page in reader.pages:
        walk(page.get("/Resources"))
    return missing, notes


def check(
    path: Path, size, tolerance: float, max_mb: float | None, anonymous: bool, forbid: list[str]
) -> dict:
    from pypdf import PdfReader

    reader = PdfReader(str(path))
    findings: list[dict] = []
    pages = []
    for number, page in enumerate(reader.pages, 1):
        box = page.trimbox if "/TrimBox" in page else page.mediabox
        w, h = float(box.width) * PT_TO_MM, float(box.height) * PT_TO_MM
        if page.get("/Rotate", 0) % 180:
            w, h = h, w
        pages.append({"page": number, "width_mm": round(w, 1), "height_mm": round(h, 1)})
        if size is not None:
            ok = any(abs(w - a) <= tolerance and abs(h - b) <= tolerance for a, b in (size, size[::-1]))
            if not ok:
                findings.append(
                    {
                        "rule": "page-size",
                        "detail": f"page {number} is {w:.1f} x {h:.1f} mm, not {size[0]} x {size[1]}",
                    }
                )
    megabytes = path.stat().st_size / 1e6
    if max_mb is not None and megabytes > max_mb:
        findings.append({"rule": "file-size", "detail": f"{megabytes:.2f} MB is above {max_mb} MB"})
    missing, font_notes = _fonts(reader)
    for name in sorted(missing):
        findings.append({"rule": "font-not-embedded", "detail": name})

    info = reader.metadata or {}
    metadata = {k: str(info.get(k)) for k in INFO_KEYS if info.get(k)}
    xmp_text, xmp_identity, xmp_parsed = _xmp(reader)
    metadata.update(xmp_identity)
    if not xmp_parsed and (anonymous or forbid):
        findings.append(
            {
                "rule": "xmp-unreadable",
                "detail": "the XMP packet is not valid XML; export again or clear the metadata in Acrobat",
            }
        )
    if anonymous:
        for key, value in metadata.items():
            if key == "/Creator":  # the application (InDesign), not a person
                continue
            findings.append({"rule": "metadata-not-empty", "detail": f"{key.lstrip('/')}: {value}"})
    no_text: list[int] = []
    if forbid:
        page_texts = [page.extract_text() or "" for page in reader.pages]
        no_text = [n for n, text in enumerate(page_texts, 1) if not text.strip()]
        places = {
            "the document information": "\n".join(str(v) for v in info.values()),
            "the XMP metadata": xmp_text,
            "the page text": "\n".join(page_texts),
            "an annotation": _annotation_text(reader),
        }
        for word in forbid:
            where = [place for place, text in places.items() if contains(word, text)]
            if where:
                findings.append({"rule": "forbidden-text", "detail": f"'{word}' found in {', '.join(where)}"})
            compact_word = compact(word)
            if contains(word, path.name) or (len(compact_word) >= 3 and compact_word in compact(path.name)):
                findings.append(
                    {
                        "rule": "filename-not-anonymous" if anonymous else "forbidden-text",
                        "detail": f"'{word}' found in file name {path.name!r}",
                    }
                )
    return {
        "file": str(path),
        "pages": pages,
        "megabytes": round(megabytes, 3),
        "metadata": metadata,
        "font_notes": sorted(font_notes),
        "pages_without_text": no_text,
        "findings": findings,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description=__doc__.split("\n\n", 1)[0],
        epilog=__doc__.split("\n\n", 1)[1],
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument("pdf", type=Path, help="exported PDF")
    parser.add_argument("--size", type=_size, metavar="WxH", help="required trim size in mm, e.g. 841x594")
    parser.add_argument("--size-tolerance", type=float, default=1.0, metavar="MM", help="default 1 mm")
    parser.add_argument("--max-mb", type=float, help="upload limit in MB (10^6 bytes)")
    parser.add_argument("--anonymous", action="store_true", help="document metadata must be empty")
    parser.add_argument(
        "--forbid", action="append", default=[], metavar="WORD", help="text that must not appear"
    )
    parser.add_argument("--format", choices=["table", "json"], default="table")
    args = parser.parse_args(argv)
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    if not args.pdf.is_file():
        print(f"error: {args.pdf} is not an existing file", file=sys.stderr)
        return 2
    numbers = [args.size_tolerance, *(args.size or ()), *([args.max_mb] if args.max_mb is not None else [])]
    if any(not math.isfinite(v) or v < 0 for v in numbers):
        print("error: --size, --size-tolerance and --max-mb must be numbers of 0 or more", file=sys.stderr)
        return 2
    if any(not compact(word) for word in args.forbid):
        print("error: --forbid needs at least one letter or digit", file=sys.stderr)
        return 2
    from pypdf.errors import PdfReadError

    try:
        result = check(args.pdf, args.size, args.size_tolerance, args.max_mb, args.anonymous, args.forbid)
    except (PdfReadError, OSError, ValueError) as exc:
        print(f"error: cannot read {args.pdf}: {exc}", file=sys.stderr)
        return 2
    if args.size is None and args.max_mb is None and not args.anonymous and not args.forbid:
        print(
            "note: no --size, --max-mb, --anonymous or --forbid given; only fonts were checked",
            file=sys.stderr,
        )
    if result["pages_without_text"]:
        shown = ", ".join(map(str, result["pages_without_text"]))
        print(
            f"note: no extractable text on page(s) {shown}; names in images or outlined text are not "
            "checked, look at them by eye",
            file=sys.stderr,
        )
    if args.format == "json":
        print(json.dumps(result, indent=2, ensure_ascii=False))
    else:
        sizes = {(p["width_mm"], p["height_mm"]) for p in result["pages"]}
        shown = ", ".join(f"{w} x {h} mm" for w, h in sorted(sizes))
        print(f"File: {result['file']}  {len(result['pages'])} page(s), {result['megabytes']} MB, {shown}")
        for key, value in result["metadata"].items():
            print(f"  metadata {key.lstrip('/')}: {value}")
        for note in result["font_notes"]:
            print(f"  note: {note}")
        print(f"Findings ({len(result['findings'])})")
        for f in result["findings"]:
            print(f"  [{f['rule']}] {f['detail']}")
    return 1 if result["findings"] else 0


if __name__ == "__main__":
    sys.exit(main())
