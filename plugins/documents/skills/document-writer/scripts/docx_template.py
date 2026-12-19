# /// script
# requires-python = ">=3.10"
# dependencies = ["python-docx>=1.1"]
# ///
"""Inspect a company Word template (.docx/.dotx) and check a finished document against it.

``inspect`` reports page setup per section, heading and custom paragraph styles, headers
and footers, document properties and placeholders still to fill ([Project name], [CLIENT], {{...}},
content controls that are empty or still show their placeholder text), so a document can
be written in the template's own styles.
``check`` reviews a finished .docx: styles that are not in the template, headings faked
with bold body text, skipped heading levels, empty headings and leftover placeholders.
Paragraphs in tables and text boxes count, and a heading is any style named "Heading N"
or with an outline level (custom styles such as "Company H1"). Placeholders are also read in
footnotes and in every header and footer (first page and even pages, tables included).
[Bracketed] text not recognised as a placeholder is named on stderr.
``release-check`` lists what must not leave the company: tracked changes, comments, hidden
text (set directly or by a style), personal metadata (author, last modified by, company,
manager, reviewers, custom properties, template path), links to local files, pictures without
alt text, tables without a repeating header row, no document language, direct formatting
(font, colour or size set on a run of body text) and fields that will not refresh on open.
``convert`` writes a .docx copy of a .dotx (python-docx cannot open .dotx).

Limits: python-docx does not render, calculate fields or page numbers, or read .doc/.docm
macros. Only the main body is checked for headings and styles (paragraphs in tables and
text boxes included); headers, footers and notes are read for placeholders only.

Examples::

    uv run scripts/docx_template.py inspect "Company Report.dotx"
    uv run scripts/docx_template.py inspect template.docx --format json > template.json
    uv run scripts/docx_template.py check report.docx --template "Company Report.dotx"
    uv run scripts/docx_template.py release-check report.docx
    uv run scripts/docx_template.py convert "Company Report.dotx" base.docx

Exit codes: 0 success (no findings), 1 ``check``/``release-check`` findings, 2 usage or read error.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
import tempfile
import zipfile
from collections import Counter
from pathlib import Path
from xml.etree import ElementTree

TEMPLATE_TYPE = b"wordprocessingml.template.main+xml"
DOCUMENT_TYPE = b"wordprocessingml.document.main+xml"
W = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
EMU_PER_MM = 36000
PLACEHOLDER = re.compile(
    r"\[[^\W\d_][^\]\n]{1,60}\]|\{\{[^}\n]{1,60}\}\}|<<[^>\n]{1,60}>>|\bTB[CD]\b|\bXXX+\b|\b[Ll]orem ipsum\b"
)
# A [bracketed] text counts as a placeholder only when it is in capitals ([CLIENT NAME]) or
# names something to fill in ([Project name], [Date]); citations such as [ISO 9001] or
# [Note] are left alone.
FILL_WORDS = re.compile(
    r"\b(name|date|insert|enter|add|tbc|tbd|todo|client|company|project|title|number|no\.|ref|"
    r"address|amount|value|author|version|rev|description|details|text|here|x+)\b",
    re.IGNORECASE,
)
PAPER = {(210, 297): "A4", (297, 420): "A3", (216, 279): "Letter", (148, 210): "A5"}


def convert_dotx(source: Path, target: Path) -> Path:
    """Copy a .dotx to a .docx by switching the main content type."""
    if target.exists() and target.resolve() == source.resolve():
        raise ValueError(f"output must differ from the input: {target}")
    with zipfile.ZipFile(source) as zin, zipfile.ZipFile(target, "w", zipfile.ZIP_DEFLATED) as zout:
        for item in zin.infolist():
            data = zin.read(item.filename)
            if item.filename == "[Content_Types].xml":
                data = data.replace(TEMPLATE_TYPE, DOCUMENT_TYPE)
            zout.writestr(item, data)
    return target


def open_document(path: Path, tmp: str):
    from docx import Document

    readable = convert_dotx(path, Path(tmp) / "template.docx") if path.suffix.lower() == ".dotx" else path
    return Document(str(readable))


def paper_name(width_mm: float, height_mm: float) -> str:
    key = (round(min(width_mm, height_mm)), round(max(width_mm, height_mm)))
    for (w, h), name in PAPER.items():
        if abs(key[0] - w) <= 2 and abs(key[1] - h) <= 2:
            return name
    return f"{key[0]}x{key[1]} mm"


def heading_level(style_name: str) -> int | None:
    match = re.fullmatch(r"(?:Heading|heading) (\d)", style_name or "")
    return int(match.group(1)) if match else None


def outline_level(paragraph) -> int | None:
    """Heading level 1-9 from the style name, the paragraph's or its style chain's outline level."""
    level = heading_level(paragraph.style.name if paragraph.style is not None else "")
    if level:
        return level
    own = paragraph._p.find(f"{W}pPr/{W}outlineLvl")
    if own is not None:
        value = int(own.get(f"{W}val", "9"))
        return value + 1 if value < 9 else None
    style = paragraph.style
    while style is not None:
        found = style.element.find(f"{W}pPr/{W}outlineLvl")
        if found is not None:
            value = int(found.get(f"{W}val", "9"))
            return value + 1 if value < 9 else None
        style = style.base_style
    return None


def all_paragraphs(doc):
    """Every paragraph of the main body in document order, tables and text boxes included."""
    from docx.text.paragraph import Paragraph

    for p in doc.element.body.iter(f"{W}p"):
        yield Paragraph(p, doc._body)


def body_paragraphs(doc):
    """Every paragraph of the main body in document order."""
    yield from all_paragraphs(doc)


def is_placeholder(text: str, ignore: list[re.Pattern]) -> bool:
    if any(rx.search(text) for rx in ignore):
        return False
    if not text.startswith("["):
        return True
    inner = text[1:-1]
    if inner[0].islower():
        return False
    in_capitals = inner.isupper() and all(ch.isalpha() or ch in " _/-" for ch in inner)
    return in_capitals or bool(FILL_WORDS.search(inner))


def paragraph_text(p) -> str:
    """Text of one w:p, inserted runs and content controls included, nested text boxes not."""
    parts: list[str] = []

    def walk(el) -> None:
        for child in el:
            if child.tag == f"{W}t":
                parts.append(child.text or "")
            elif child.tag in (f"{W}tab", f"{W}br", f"{W}cr"):
                parts.append(" ")
            elif child.tag in (f"{W}p", f"{W}pPr", f"{W}rPr", f"{W}moveFrom"):
                continue  # a text box paragraph is read on its own
            elif child.tag == f"{W}sdt" and child.find(f"{W}sdtPr/{W}showingPlcHdr") is not None:
                continue  # reported as a content control
            else:
                walk(child)

    walk(p)
    return "".join(parts)


def stories(doc) -> list[tuple[str, object]]:
    """(label, XML root) of the body, the notes and each header and footer the document defines."""
    from docx.oxml import parse_xml

    roots = [("body", doc.element.body)]
    for part in doc.part.package.iter_parts():
        if str(part.partname) in ("/word/footnotes.xml", "/word/endnotes.xml"):
            roots.append((str(part.partname)[6:-4], parse_xml(part.blob)))
    for i, section in enumerate(doc.sections, start=1):
        for part in ("header", "footer"):
            for prefix in ("", "first_page_", "even_page_"):
                hf = getattr(section, prefix + part)
                if not hf.is_linked_to_previous:
                    roots.append((f"section {i} {(prefix + part).replace('_', ' ')}", hf._element))
    return roots


def placeholders(
    doc, ignore: list[re.Pattern] | None = None, unrecognised: list[str] | None = None
) -> list[dict]:
    """Placeholders left in the document; other [bracketed] text is added to ``unrecognised``."""
    ignore = ignore or []
    found = []
    roots = stories(doc)
    for where, root in roots:
        for p in root.iter(f"{W}p"):
            for match in PLACEHOLDER.findall(paragraph_text(p)):
                if is_placeholder(match, ignore):
                    found.append({"where": where, "text": match})
                elif unrecognised is not None and not match[1].islower() and match not in unrecognised:
                    if not any(rx.search(match) for rx in ignore):
                        unrecognised.append(match)
    for sdt in (sdt for _, root in roots for sdt in root.iter(f"{W}sdt")):
        props = sdt.find(f"{W}sdtPr")
        if props is not None and (
            props.find(f"{W}docPartObj") is not None or props.find(f"{W}docPartList") is not None
        ):
            continue  # building-block galleries: table of contents, page numbers, cover pages
        content = sdt.find(f"{W}sdtContent")
        text = "".join(t.text or "" for t in content.iter(f"{W}t")) if content is not None else ""
        showing_placeholder = props is not None and props.find(f"{W}showingPlcHdr") is not None
        if text.strip() and not showing_placeholder:
            continue  # filled in
        alias = sdt.find(f"{W}sdtPr/{W}alias")
        tag = sdt.find(f"{W}sdtPr/{W}tag")
        name = alias if alias is not None else tag
        label = name.get(f"{W}val") if name is not None else "content control"
        found.append({"where": "content control", "text": label})
    return found


def header_text(section, part: str) -> str:
    """Text of a section's header or footer, tables and first/even page variants included."""
    out = []
    for prefix, label in (("", ""), ("first_page_", "first page: "), ("even_page_", "even pages: ")):
        hf = getattr(section, prefix + part)
        if prefix and hf.is_linked_to_previous:
            continue
        texts = [paragraph_text(p).strip() for p in hf._element.iter(f"{W}p")]
        if any(texts):
            out.append(label + " | ".join(t for t in texts if t))
    return " || ".join(out)


def inspect(path: Path) -> dict:
    from docx.enum.style import WD_STYLE_TYPE

    with tempfile.TemporaryDirectory() as tmp:
        doc = open_document(path, tmp)
        sections = []
        for i, s in enumerate(doc.sections, start=1):
            w, h = s.page_width / EMU_PER_MM, s.page_height / EMU_PER_MM
            sections.append(
                {
                    "section": i,
                    "paper": paper_name(w, h),
                    "orientation": "landscape" if w > h else "portrait",
                    "margins_mm": [
                        round(m / EMU_PER_MM, 1)
                        for m in (s.top_margin, s.right_margin, s.bottom_margin, s.left_margin)
                    ],
                    "header": header_text(s, "header"),
                    "footer": header_text(s, "footer"),
                }
            )
        paragraph_styles = [s for s in doc.styles if s.type == WD_STYLE_TYPE.PARAGRAPH]
        used: dict[str, int] = {}
        for p in all_paragraphs(doc):
            used[p.style.name] = used.get(p.style.name, 0) + 1
        props = doc.core_properties
        return {
            "file": str(path),
            "sections": sections,
            "headings": sorted({s.name for s in paragraph_styles if heading_level(s.name)}),
            "custom_paragraph_styles": sorted(s.name for s in paragraph_styles if not s.builtin),
            "table_styles": sorted(
                s.name for s in doc.styles if s.type == WD_STYLE_TYPE.TABLE and not s.builtin
            ),
            "styles_used": dict(sorted(used.items(), key=lambda kv: -kv[1])),
            "properties": {"title": props.title, "subject": props.subject, "author": props.author},
            "placeholders": placeholders(doc),
            "tables": len(doc.tables),
        }


def check(
    path: Path,
    template: Path | None,
    ignore: list[re.Pattern] | None = None,
    unrecognised: list[str] | None = None,
) -> list[dict]:
    findings: list[dict] = []
    with tempfile.TemporaryDirectory() as tmp:
        allowed = None
        if template is not None:
            styles = open_document(template, tmp).styles
            # Word keeps unused built-in styles (Heading 4, Caption ...) only as latent
            # styles; they are part of the template too. Compare names case-insensitively:
            # latent names are lower case ("heading 4").
            allowed = {s.name.lower() for s in styles}
            allowed |= {ls.name.lower() for ls in styles.latent_styles if ls.name}
        doc = open_document(path, tmp)
        paragraphs = list(body_paragraphs(doc))
        levels = [outline_level(p) for p in paragraphs]
        pairs = list(zip(paragraphs, levels, strict=True))
        counts = Counter(p.style.name for p, lvl in pairs if not lvl and p.text.strip())
        body_styles = {"Normal", "Body Text"} | {name for name, _ in counts.most_common(1)}
        previous = 0
        for index, (p, level) in enumerate(pairs, start=1):
            text = p.text.strip()
            style = p.style.name
            if allowed is not None and style.lower() not in allowed:
                findings.append({"rule": "style-not-in-template", "paragraph": index, "detail": style})
            if level:
                if not text:
                    findings.append({"rule": "empty-heading", "paragraph": index, "detail": style})
                if level > previous + 1:  # the first heading is expected at level 1
                    before = f"Heading {previous}" if previous else "start"
                    findings.append(
                        {
                            "rule": "skipped-heading-level",
                            "paragraph": index,
                            "detail": f"{before} -> {style} (level {level}): {text[:60]}",
                        }
                    )
                previous = level
            elif (
                text
                and len(text) < 80
                and style in body_styles
                and p.runs
                and all(r.bold for r in p.runs if r.text.strip())
                and not text.endswith((".", ":"))
            ):
                findings.append(
                    {
                        "rule": "fake-heading",
                        "paragraph": index,
                        "detail": f"bold {style} text, use a Heading style: {text[:60]}",
                    }
                )
        for item in placeholders(doc, ignore, unrecognised):
            findings.append(
                {"rule": "placeholder-left", "paragraph": None, "detail": f"{item['where']}: {item['text']}"}
            )
        if not (doc.core_properties.title or "").strip():
            findings.append(
                {"rule": "no-title-property", "paragraph": None, "detail": "File > Info > Title is empty"}
            )
    return findings


WP = "{http://schemas.openxmlformats.org/drawingml/2006/wordprocessingDrawing}"
CP = "{http://schemas.openxmlformats.org/package/2006/metadata/core-properties}"
DC = "{http://purl.org/dc/elements/1.1/}"
EP = "{http://schemas.openxmlformats.org/officeDocument/2006/extended-properties}"
STORY_PARTS = re.compile(r"word/(document|header\d*|footer\d*|footnotes|endnotes)\.xml")
REVISIONS = (
    "ins del moveFrom moveTo pPrChange rPrChange tblPrChange trPrChange sectPrChange tblGridChange "
    "tcPrChange tblPrExChange numberingChange cellIns cellDel cellMerge"
).split()
LOCAL_PATH = re.compile(r"file:|[\\/]{2}|[A-Za-z]:[\\/]", re.IGNORECASE)
DIRECT = ("rFonts", "color", "sz", "highlight")


def is_on(el) -> bool:
    return el.get(f"{W}val", "true") not in ("0", "false", "off")


def hidden_runs(roots: list, styles) -> int:
    """Runs with content that are hidden directly, or by their character or paragraph style."""
    defs = {s.get(f"{W}styleId"): s for s in styles.iter(f"{W}style")} if styles is not None else {}
    default = next(
        (
            k
            for k, s in defs.items()
            if s.get(f"{W}type") == "paragraph" and s.get(f"{W}default") in ("1", "true")
        ),
        None,
    )

    def style_hides(style_id: str | None) -> bool:
        seen = set()
        while style_id in defs and style_id not in seen:
            seen.add(style_id)
            vanish = defs[style_id].find(f"{W}rPr/{W}vanish")
            if vanish is not None:
                return is_on(vanish)
            based = defs[style_id].find(f"{W}basedOn")
            style_id = based.get(f"{W}val") if based is not None else None
        return False

    def count(el, paragraph_hides: bool) -> int:
        total = 0
        for child in el:
            hides = paragraph_hides
            if child.tag == f"{W}p":
                style = child.find(f"{W}pPr/{W}pStyle")
                hides = style_hides(style.get(f"{W}val") if style is not None else default)
            elif child.tag == f"{W}r" and any(c.tag != f"{W}rPr" for c in child):
                vanish, style = child.find(f"{W}rPr/{W}vanish"), child.find(f"{W}rPr/{W}rStyle")
                if vanish is not None:
                    total += is_on(vanish)
                else:
                    total += hides or (style is not None and style_hides(style.get(f"{W}val")))
            total += count(child, hides)
        return total

    return sum(count(root, False) for root in roots)


def release_check(path: Path, allow_metadata: bool = False) -> list[dict]:
    """What must not leave the company, read straight from the package XML."""
    findings: list[dict] = []

    def add(rule: str, detail: str, paragraph: int | None = None) -> None:
        findings.append({"rule": rule, "paragraph": paragraph, "detail": detail})

    with zipfile.ZipFile(path) as zf:
        names = set(zf.namelist())

        def xml(name: str):
            return ElementTree.fromstring(zf.read(name)) if name in names else None

        stories = {n: xml(n) for n in sorted(names) if STORY_PARTS.fullmatch(n)}
        changed = [*stories.values(), xml("word/styles.xml"), xml("word/numbering.xml")]
        revisions = {
            tag: sum(1 for root in changed if root is not None for _ in root.iter(f"{W}{tag}"))
            for tag in REVISIONS
        }
        revisions["formatting"] = revisions.pop("rPrChange")
        if any(revisions.values()):
            counts = ", ".join(f"{k} {v}" for k, v in revisions.items() if v)
            add("tracked-changes", f"{counts}: accept or reject them (ask the author which)")
        comments = xml("word/comments.xml")
        n_comments = len(comments.findall(f"{W}comment")) if comments is not None else 0
        if n_comments:
            add("comments", f"{n_comments} comment(s): delete them before issue")
        hidden = hidden_runs(list(stories.values()), xml("word/styles.xml"))
        if hidden:
            add("hidden-text", f"{hidden} run(s) formatted as hidden text, directly or by a style")
        if not allow_metadata:
            core, app = xml("docProps/core.xml"), xml("docProps/app.xml")
            fields = []
            if core is not None:
                fields += [(f"{DC}creator", "Author"), (f"{CP}lastModifiedBy", "Last modified by")]
            for tag, label in fields:
                el = core.find(tag)
                if el is not None and (el.text or "").strip():
                    add("personal-metadata", f"{label}: {el.text.strip()}")
            if app is not None:
                for tag in ("Company", "Manager"):
                    el = app.find(f"{EP}{tag}")
                    if el is not None and (el.text or "").strip():
                        add("personal-metadata", f"{tag}: {el.text.strip()}")
            people = xml("word/people.xml")
            for person in people if people is not None else []:
                author = next((v for k, v in person.attrib.items() if k.endswith("}author")), "")
                if author.strip():
                    add("personal-metadata", f"reviewer name kept in the file: {author}")
            custom = xml("docProps/custom.xml")
            for prop in custom if custom is not None else []:
                value = "".join(prop.itertext()).strip()
                add("personal-metadata", f"custom property '{prop.get('name', '?')}': {value[:80]}")
        for name in sorted(n for n in names if re.fullmatch(r"word/_rels/.+\.rels", n)):
            for rel in xml(name):
                target, kind = rel.get("Target", ""), rel.get("Type", "").rsplit("/", 1)[-1]
                if rel.get("TargetMode") != "External" or not LOCAL_PATH.match(target):
                    continue
                if kind != "attachedTemplate":
                    add("local-path", f"{kind}: {target}")
                elif not allow_metadata:
                    add("personal-metadata", f"path of the attached template: {target}")
        for root in stories.values():
            for pr in root.iter(f"{WP}docPr"):
                decorative = any("decorative" in (child.tag + "".join(child.attrib)) for child in pr.iter())
                if not (pr.get("descr") or "").strip() and not decorative:
                    add("missing-alt-text", f"picture '{pr.get('name', '?')}' has no alt text")
        document = stories.get("word/document.xml")
        if document is not None:
            for i, tbl in enumerate(document.iter(f"{W}tbl"), start=1):
                first = tbl.find(f"{W}tr")
                if first is not None and first.find(f"{W}trPr/{W}tblHeader") is None:
                    add("table-without-header-row", f"table {i}: first row does not repeat as header row")
            styles = xml("word/styles.xml")
            if styles is None or styles.find(f".//{W}lang") is None:
                if document.find(f".//{W}lang") is None:
                    add("no-language", "no proofing language set (Review > Language)")
            body_styles = {None, "Normal", "BodyText"}
            for i, para in enumerate(document.iter(f"{W}p"), start=1):
                pstyle = para.find(f"{W}pPr/{W}pStyle")
                if (pstyle.get(f"{W}val") if pstyle is not None else None) not in body_styles:
                    continue
                runs = para.findall(f".//{W}r")
                direct = sorted({d for r in runs for d in DIRECT if r.find(f"{W}rPr/{W}{d}") is not None})
                if direct and "".join(t.text or "" for t in para.iter(f"{W}t")).strip():
                    add("direct-formatting", f"{', '.join(direct)} set on body text runs: use a style", i)
            has_fields = any(document.find(f".//{W}{tag}") is not None for tag in ("fldSimple", "instrText"))
            settings = xml("word/settings.xml")
            if has_fields and (settings is None or settings.find(f"{W}updateFields") is None):
                add(
                    "fields-not-refreshed",
                    "document has fields (contents, cross-references) and no updateFields setting: "
                    "update them in Word (Ctrl+A, F9) or set w:updateFields",
                )
    return findings


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = parser.add_subparsers(dest="command", required=True)
    p_inspect = sub.add_parser("inspect", help="describe a template or document")
    p_inspect.add_argument("file", type=Path)
    p_inspect.add_argument("--format", choices=["table", "json"], default="table")
    p_check = sub.add_parser("check", help="check a finished document")
    p_check.add_argument("file", type=Path)
    p_check.add_argument("--template", type=Path, help="template whose styles are allowed")
    p_check.add_argument("--format", choices=["table", "json"], default="table")
    p_check.add_argument(
        "--ignore-pattern",
        action="append",
        default=[],
        help="regex for bracketed text that is not a placeholder, e.g. '^\\[ISO' (repeatable)",
    )
    p_release = sub.add_parser("release-check", help="list what must not leave the company")
    p_release.add_argument("file", type=Path)
    p_release.add_argument("--format", choices=["table", "json"], default="table")
    p_release.add_argument(
        "--allow-metadata",
        action="store_true",
        help="do not report names, custom properties and template path",
    )
    p_convert = sub.add_parser("convert", help="write a .docx copy of a .dotx")
    p_convert.add_argument("file", type=Path)
    p_convert.add_argument("output", type=Path)
    args = parser.parse_args(argv)
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    try:
        ignore = [re.compile(rx) for rx in getattr(args, "ignore_pattern", [])]
    except re.error as exc:
        print(f"error: bad --ignore-pattern: {exc}", file=sys.stderr)
        return 2

    for path in [args.file] + ([args.template] if getattr(args, "template", None) else []):
        if not path.is_file():
            print(f"error: {path} not found", file=sys.stderr)
            return 2
        if path.suffix.lower() not in (".docx", ".dotx"):
            print(f"error: {path} is not a .docx or .dotx file", file=sys.stderr)
            return 2
    try:
        if args.command == "convert":
            convert_dotx(args.file, args.output)
            print(f"wrote {args.output}", file=sys.stderr)
            return 0
        if args.command == "inspect":
            info = inspect(args.file)
        elif args.command == "release-check":
            if args.file.suffix.lower() != ".docx":
                print("error: release-check needs a .docx", file=sys.stderr)
                return 2
            findings = release_check(args.file, args.allow_metadata)
        else:
            unrecognised: list[str] = []
            findings = check(args.file, args.template, ignore, unrecognised)
            if unrecognised:
                more = f" and {len(unrecognised) - 10} more" if len(unrecognised) > 10 else ""
                print(
                    f"note: bracketed text not taken for a placeholder, check it: "
                    f"{', '.join(unrecognised[:10])}{more}",
                    file=sys.stderr,
                )
    except Exception as exc:  # BadZipFile, python-docx package errors, malformed XML
        print(f"error: cannot read {args.file}: {exc}", file=sys.stderr)
        return 2

    if args.command == "inspect":
        if args.format == "json":
            print(json.dumps(info, indent=2, ensure_ascii=False))
            return 0
        print(f"Template: {info['file']}")
        for s in info["sections"]:
            print(
                f"  Section {s['section']}: {s['paper']} {s['orientation']}, "
                f"margins (T R B L) {s['margins_mm']} mm"
            )
            print(f"    header: {s['header'] or '-'}\n    footer: {s['footer'] or '-'}")
        print(f"Heading styles: {', '.join(info['headings']) or '-'}")
        print(f"Custom paragraph styles: {', '.join(info['custom_paragraph_styles']) or '-'}")
        print(f"Custom table styles: {', '.join(info['table_styles']) or '-'}")
        print("Styles in use: " + ", ".join(f"{k} ({v})" for k, v in info["styles_used"].items()))
        print(f"Properties: {info['properties']}")
        print(f"Placeholders to fill ({len(info['placeholders'])}):")
        for item in info["placeholders"]:
            print(f"  {item['where']}: {item['text']}")
        return 0

    if args.format == "json":
        print(json.dumps({"file": str(args.file), "findings": findings}, indent=2, ensure_ascii=False))
    else:
        for f in findings:
            where = f"para {f['paragraph']}" if f["paragraph"] else "document"
            print(f"  [{f['rule']}] {where}: {f['detail']}")
        print(f"{len(findings)} finding(s) in {args.file}")
    return 1 if findings else 0


if __name__ == "__main__":
    sys.exit(main())
