# /// script
# requires-python = ">=3.10"
# dependencies = ["python-pptx>=1.0"]
# ///
"""Inspect a company PowerPoint template (.pptx or .potx), and check a finished deck against it.

Inspect reports slide size, theme colours and fonts, every slide layout with its
placeholders (index, type, name) and existing slides, so content can be mapped to the
template's own layouts instead of restyling. ``--convert`` turns a .potx into a .pptx that
python-pptx and other tools can open.

``check DECK`` reviews a finished deck:
  layout-not-in-template      a slide uses a layout name the template does not have
  slide-size-mismatch         the deck's slide size differs from the template's
  theme-font-not-in-template  the deck's theme fonts differ from the template's
  empty-placeholder           a text placeholder left empty on a slide
  font-not-in-theme           a run set to a font that is not one of the theme fonts
  colour-not-in-theme         a run coloured with an RGB value that is not a theme colour
  sample-slide-left           a slide whose title matches a sample slide of the template
  placeholder-left            text still to fill in ([CLIENT NAME], {{...}}, TBD, lorem ipsum)
  no-title                    a slide without a title (navigation, accessibility)
  duplicate-title             two slides with the same title (navigation, accessibility)
  missing-alt-text            a picture, chart or other graphic without alt text
  text-overflow               text that probably does not fit its box, or a table that probably
                              grows past the bottom of the slide (estimate)
Text in table cells is checked like text in shapes.
With ``--external`` (before sending outside the company) also:
  hidden-slide                a slide hidden from the show
  notes-present               speaker notes that the reader of the file will see
  comments                    review comments on a slide
  personal-metadata           author, last modified by, company, manager, custom properties
                              (skip with --allow-metadata)

The overflow estimate uses the size the text inherits (run, paragraph, the layout and
master placeholders, the master text styles; 18 pt otherwise), 0.5 em per character and
1 em for East Asian wide characters, line spacing, and the autofit font scale stored in
the file. It cannot measure real glyphs or kerning: render the deck to be sure.

Examples::

    uv run scripts/template_inspect.py "Company Template.potx"
    uv run scripts/template_inspect.py template.pptx --format json > template.json
    uv run scripts/template_inspect.py template.potx --convert template-base.pptx
    uv run scripts/template_inspect.py check deck.pptx --template "Company Template.potx"
    uv run scripts/template_inspect.py check deck.pptx --template template.pptx --external

Exit codes: 0 success (``check``: no findings), 1 ``check`` findings, 2 usage or read error.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
import tempfile
import unicodedata
import zipfile
from pathlib import Path
from xml.etree import ElementTree as ET

A = "{http://schemas.openxmlformats.org/drawingml/2006/main}"
P = "{http://schemas.openxmlformats.org/presentationml/2006/main}"
TEMPLATE_TYPE = b"presentationml.template.main+xml"
PRESENTATION_TYPE = b"presentationml.presentation.main+xml"
EMU_PER_CM = 360000
PLACEHOLDER = re.compile(
    r"\[[^\W\d_][^\]\n]{1,60}\]|\{\{[^}\n]{1,60}\}\}|<<[^>\n]{1,60}>>|\bTB[CD]\b|\bXXX+\b|\b[Ll]orem ipsum\b"
)
# [ISO 9001] or [Note] is a citation; [CLIENT NAME] or [Insert date] is a placeholder.
FILL_WORDS = re.compile(
    r"\b(name|date|insert|enter|add|tbc|tbd|todo|client|company|project|title|number|no\.|ref|"
    r"address|amount|value|author|version|rev|description|details|text|here|x+)\b",
    re.IGNORECASE,
)
FILE_NAME = re.compile(r"[^\s/\\]+\.(?:png|jpe?g|gif|bmp|tiff?|svg|emf|wmf|webp)", re.IGNORECASE)


def convert_potx(source: Path, target: Path) -> Path:
    """Copy a .potx to a .pptx by switching the main content type (python-pptx rejects .potx)."""
    if target.exists() and target.resolve() == source.resolve():
        raise ValueError(f"output must differ from the input: {target}")
    with zipfile.ZipFile(source) as zin, zipfile.ZipFile(target, "w", zipfile.ZIP_DEFLATED) as zout:
        for item in zin.infolist():
            data = zin.read(item.filename)
            if item.filename == "[Content_Types].xml":
                data = data.replace(TEMPLATE_TYPE, PRESENTATION_TYPE)
            zout.writestr(item, data)
    return target


def master_theme_part(zf: zipfile.ZipFile) -> str | None:
    """The theme part of the first slide master (not simply the first theme file by name)."""
    names = set(zf.namelist())
    rels = "ppt/slideMasters/_rels/slideMaster1.xml.rels"
    if rels in names:
        for rel in ET.fromstring(zf.read(rels)):
            if rel.get("Type", "").endswith("/theme"):
                target = rel.get("Target", "")
                if target.startswith("../"):
                    part = "ppt/" + target[3:]
                else:
                    part = target.lstrip("/")
                if part in names:
                    return part
    themes = sorted(
        (n for n in names if re.fullmatch(r"ppt/theme/theme\d+\.xml", n)),
        key=lambda n: int(re.findall(r"\d+", n)[-1]),
    )
    return themes[0] if themes else None


def theme(path: Path) -> dict:
    """Colours and fonts of the first slide master's theme."""
    with zipfile.ZipFile(path) as zf:
        name = master_theme_part(zf)
        if name is None:
            return {}
        root = ET.fromstring(zf.read(name))
    colours: dict[str, str] = {}
    scheme = root.find(f".//{A}clrScheme")
    for slot in list(scheme) if scheme is not None else []:
        value = slot.find(f"{A}srgbClr")
        system = slot.find(f"{A}sysClr")
        if value is not None:
            colours[slot.tag.replace(A, "")] = "#" + value.get("val", "").upper()
        elif system is not None:
            colours[slot.tag.replace(A, "")] = "#" + system.get("lastClr", system.get("val", "")).upper()
    fonts = {}
    for kind, role in (("majorFont", "headings"), ("minorFont", "body")):
        for script, suffix in (("latin", ""), ("ea", " east-asian"), ("cs", " complex-script")):
            el = root.find(f".//{A}{kind}/{A}{script}")
            if el is not None and el.get("typeface"):
                fonts[role + suffix] = el.get("typeface")
    return {"name": root.get("name"), "colours": colours, "fonts": fonts}


def inspect(path: Path) -> dict:
    from pptx import Presentation

    with tempfile.TemporaryDirectory() as tmp:
        readable = path
        if path.suffix.lower() == ".potx":
            readable = convert_potx(path, Path(tmp) / "template.pptx")
        prs = Presentation(str(readable))
        width, height = prs.slide_width, prs.slide_height
        ratio = width / height
        layouts = []
        for master_index, master in enumerate(prs.slide_masters):
            for layout in master.slide_layouts:
                layouts.append(
                    {
                        "master": master_index,
                        "layout": layout.name,
                        "placeholders": [
                            {
                                "idx": ph.placeholder_format.idx,
                                "type": str(ph.placeholder_format.type).split(" ")[0],
                                "name": ph.name,
                            }
                            for ph in layout.placeholders
                        ],
                    }
                )
        slides = [
            {
                "number": i,
                "layout": slide.slide_layout.name,
                "title": slide.shapes.title.text
                if slide.shapes.title is not None and slide.shapes.title.has_text_frame
                else None,
            }
            for i, slide in enumerate(prs.slides, start=1)
        ]
        info = {
            "file": str(path),
            "slide_size_cm": [round(width / EMU_PER_CM, 2), round(height / EMU_PER_CM, 2)],
            "aspect": "16:9"
            if abs(ratio - 16 / 9) < 0.02
            else "4:3"
            if abs(ratio - 4 / 3) < 0.02
            else f"{ratio:.2f}:1",
            "theme": theme(readable),
            "masters": len(prs.slide_masters),
            "layouts": layouts,
            "slides": slides,
        }
    return info


def open_presentation(path: Path, tmp: str):
    from pptx import Presentation

    readable = convert_potx(path, Path(tmp) / f"{path.stem}.pptx") if path.suffix.lower() == ".potx" else path
    return Presentation(str(readable)), readable


def size_in(element) -> float | None:
    """First level-1 default run size (hundredths of a point) in a list style or text style."""
    if element is None:
        return None
    for path in (f".//{A}lstStyle/{A}lvl1pPr/{A}defRPr", f".//{A}lvl1pPr/{A}defRPr"):
        for el in element.findall(path):
            if el.get("sz"):
                return int(el.get("sz")) / 100
    return None


def inherited_size(shape, slide) -> float:
    """Font size the text of a shape gets when no run sets one."""
    size = size_in(shape._element)
    if size:
        return size
    if shape.is_placeholder:
        fmt = shape.placeholder_format
        layout = slide.slide_layout
        candidates = [ph for ph in layout.placeholders if ph.placeholder_format.idx == fmt.idx]
        master = layout.slide_master
        candidates += [ph for ph in master.placeholders if ph.placeholder_format.type == fmt.type]
        for ph in candidates:
            size = size_in(ph._element)
            if size:
                return size
        kind = str(fmt.type).split(" ")[0]
        style = "titleStyle" if kind in ("TITLE", "CENTER_TITLE") else "bodyStyle"
        size = size_in(master._element.find(f"{P}txStyles/{P}{style}"))
        if size:
            return size
    return 18.0


def char_em(ch: str) -> float:
    return 1.0 if unicodedata.east_asian_width(ch) in ("W", "F") else 0.5


def text_height(paragraphs, usable_w: float, default: float, scale: float = 1.0) -> float:
    """Estimated height in points of wrapped paragraphs."""
    needed = 0.0
    for paragraph in paragraphs:
        sizes = [r.font.size.pt for r in paragraph.runs if r.font.size is not None]
        if not sizes and paragraph.font.size is not None:
            sizes = [paragraph.font.size.pt]
        size = (max(sizes) if sizes else default) * scale
        text_w = sum(char_em(ch) for ch in paragraph.text) * size
        lines = max(1, -(-int(text_w) // max(1, int(usable_w))))
        spacing = paragraph.line_spacing
        line_h = spacing.pt if hasattr(spacing, "pt") else size * 1.2 * (spacing or 1.0)
        needed += lines * line_h
    return needed


def estimated_overflow(shape, slide=None) -> bool:
    """Estimate: inherited size, 0.5 em per character (1 em for wide CJK), line spacing, autofit scale."""
    width, height = shape.width, shape.height
    if not width or not height:
        return False
    frame = shape.text_frame
    usable_w = (width - (frame.margin_left or 0) - (frame.margin_right or 0)) / 12700  # pt
    usable_h = (height - (frame.margin_top or 0) - (frame.margin_bottom or 0)) / 12700
    if usable_w <= 0 or usable_h <= 0:
        return False
    default = inherited_size(shape, slide) if slide is not None else 18.0
    autofit = frame._txBody.find(f"{A}bodyPr/{A}normAutofit")
    scale = int(autofit.get("fontScale", "100000")) / 100000 if autofit is not None else 1.0
    return text_height(frame.paragraphs, usable_w, default, scale) > usable_h * 1.15


def table_overflow(shape, slide_height: int) -> bool:
    """Estimate: table rows grow with their text; does the table end below the slide?"""
    table = shape.table
    widths = [column.width for column in table.columns]
    total = 0.0
    for row in table.rows:
        needed = row.height / 12700
        for i, cell in enumerate(row.cells):
            if cell.is_spanned or (cell.is_merge_origin and cell.span_height > 1):
                continue
            span = cell.span_width if cell.is_merge_origin else 1
            usable_w = (sum(widths[i : i + span]) - cell.margin_left - cell.margin_right) / 12700
            if usable_w > 0 and cell.text_frame.text.strip():
                margins = (cell.margin_top + cell.margin_bottom) / 12700
                needed = max(needed, text_height(cell.text_frame.paragraphs, usable_w, 18.0) + margins)
        total += needed
    grown = total > sum(row.height for row in table.rows) / 12700 * 1.15
    return grown and (shape.top or 0) / 12700 + total > slide_height / 12700


def text_frames(shape):
    """The text frames of a shape: its own, or one per table cell."""
    if getattr(shape, "has_table", False):
        for row in shape.table.rows:
            for cell in row.cells:
                if not cell.is_spanned:
                    yield cell.text_frame
    elif shape.has_text_frame:
        yield shape.text_frame


def placeholders(text: str) -> list[str]:
    """Template text still to fill in."""
    found = []
    for match in PLACEHOLDER.findall(text):
        inner = match[1:-1]
        if match.startswith("["):
            in_capitals = inner.isupper() and all(ch.isalpha() or ch in " _/-" for ch in inner)
            if inner[0].islower() or not (in_capitals or FILL_WORDS.search(inner)):
                continue
        found.append(match)
    return found


def personal_metadata(prs, path: Path) -> list[str]:
    """Names and custom properties stored in the file."""
    core = prs.core_properties
    found = [("Author", core.author), ("Last modified by", core.last_modified_by)]
    with zipfile.ZipFile(path) as zf:
        names = set(zf.namelist())
        if "docProps/app.xml" in names:
            for el in ET.fromstring(zf.read("docProps/app.xml")):
                tag = el.tag.rsplit("}", 1)[-1]
                if tag in ("Company", "Manager"):
                    found.append((tag, el.text))
        if "docProps/custom.xml" in names:
            for prop in ET.fromstring(zf.read("docProps/custom.xml")):
                value = "".join(prop.itertext()).strip()[:80] or "(empty)"
                found.append((f"custom property '{prop.get('name', '?')}'", value))
    return [f"{label}: {value.strip()}" for label, value in found if (value or "").strip()]


def comment_count(slide) -> int:
    """Comments on a slide, in the classic and the threaded (modern) format."""
    total = 0
    for rel in slide.part.rels.values():
        if rel.reltype.endswith("/comments") and not rel.is_external:
            root = ET.fromstring(rel.target_part.blob)
            total += sum(1 for el in root.iter() if el.tag.rsplit("}", 1)[-1] == "cm")
    return total


def iter_shapes(shapes):
    """Yield leaf shapes, recursing into grouped shapes."""
    from pptx.enum.shapes import MSO_SHAPE_TYPE

    for shape in shapes:
        if getattr(shape, "shape_type", None) == MSO_SHAPE_TYPE.GROUP:
            yield from iter_shapes(shape.shapes)
        else:
            yield shape


def alt_text_missing(shape) -> bool:
    """Pictures and graphic frames (charts, SmartArt, tables) need alt text or a decorative mark."""
    tag = shape._element.tag
    if not tag.endswith(("}pic", "}graphicFrame")):
        return False
    c_nv_pr = shape._element.find(f".//{P}cNvPr")
    if c_nv_pr is None:
        return False
    if any("decorative" in child.tag for child in c_nv_pr.iter()):
        return False
    if tag.endswith("}graphicFrame") and getattr(shape, "has_table", False):
        return False  # tables are read by screen readers
    descr = (c_nv_pr.get("descr") or "").strip()
    # python-pptx and older PowerPoint versions store the file name, which is not alt text
    return not descr or bool(FILE_NAME.fullmatch(descr))


def check_deck(
    path: Path, template: Path | None, external: bool = False, allow_metadata: bool = False
) -> list[dict]:
    with tempfile.TemporaryDirectory() as tmp:
        prs, readable = open_presentation(path, tmp)
        deck_theme = theme(readable)
        deck_fonts = deck_theme.get("fonts", {})
        fonts = set(deck_fonts.values())
        colours = set(deck_theme.get("colours", {}).values())
        layouts = None
        sample_titles: set[str] = set()
        findings: list[dict] = []
        if template is not None:
            tpl, tpl_readable = open_presentation(template, tmp)
            layouts = {layout.name for master in tpl.slide_masters for layout in master.slide_layouts}
            # With a template only its theme fonts count: a deck whose theme was swapped
            # must not pass because its own theme lists the new fonts.
            tpl_theme = theme(tpl_readable)
            fonts = set(tpl_theme.get("fonts", {}).values())
            colours = set(tpl_theme.get("colours", {}).values()) or colours
            if (prs.slide_width, prs.slide_height) != (tpl.slide_width, tpl.slide_height):
                size = [round(v / EMU_PER_CM, 2) for v in (prs.slide_width, prs.slide_height)]
                tpl_size = [round(v / EMU_PER_CM, 2) for v in (tpl.slide_width, tpl.slide_height)]
                detail = f"{size} cm, template {tpl_size} cm"
                findings.append({"rule": "slide-size-mismatch", "slide": None, "detail": detail})
            for role, name in deck_fonts.items():
                if fonts and name not in fonts:
                    findings.append(
                        {"rule": "theme-font-not-in-template", "slide": None, "detail": f"{role}: {name}"}
                    )
            for slide in tpl.slides:
                title = slide.shapes.title
                if title is not None and title.has_text_frame and title.text_frame.text.strip():
                    sample_titles.add(title.text_frame.text.strip())

        def add(rule: str, number: int, detail: str) -> None:
            findings.append({"rule": rule, "slide": number, "detail": detail})

        if external and not allow_metadata:
            for detail in personal_metadata(prs, readable):
                findings.append({"rule": "personal-metadata", "slide": None, "detail": detail})
        titles: dict[str, int] = {}
        for number, slide in enumerate(prs.slides, start=1):
            layout = slide.slide_layout.name
            if external and slide._element.get("show") in ("0", "false"):
                add("hidden-slide", number, "hidden slide: delete it or confirm it may be sent")
            if external and slide.has_notes_slide:
                notes = slide.notes_slide.notes_text_frame  # None when the notes box was deleted
                if notes is not None and notes.text.strip():
                    add("notes-present", number, notes.text.strip()[:60])
            if external and (comments := comment_count(slide)):
                add("comments", number, f"{comments} comment(s): delete them before sending")
            heading = slide.shapes.title
            if heading is None:
                add("no-title", number, "no title placeholder: use a layout with a title, hidden if needed")
            if heading is not None and heading.has_text_frame and heading.text_frame.text.strip():
                text = heading.text_frame.text.strip()
                if text in titles:
                    add("duplicate-title", number, f"same title as slide {titles[text]}: {text[:60]}")
                titles.setdefault(text, number)
            if layouts is not None and layout not in layouts:
                add("layout-not-in-template", number, layout)
            title = slide.shapes.title
            if title is not None and title.has_text_frame and title.text_frame.text.strip() in sample_titles:
                add("sample-slide-left", number, title.text_frame.text.strip()[:60])
            for ph in slide.placeholders:
                if ph.has_text_frame and not ph.text_frame.text.strip():
                    add("empty-placeholder", number, f"{ph.name} (idx {ph.placeholder_format.idx})")
            for shape in iter_shapes(slide.shapes):
                if alt_text_missing(shape):
                    add("missing-alt-text", number, f"{shape.name}: add alt text or mark it decorative")
                frames = list(text_frames(shape))
                for text in (t for frame in frames for t in placeholders(frame.text)):
                    add("placeholder-left", number, f"{shape.name}: {text}")
                for paragraph in (p for frame in frames for p in frame.paragraphs):
                    for run in paragraph.runs:
                        name = run.font.name
                        if name and not name.startswith("+") and fonts and name not in fonts:
                            add("font-not-in-theme", number, f"{shape.name}: {name}")
                        rgb = run._r.find(f"{A}rPr/{A}solidFill/{A}srgbClr")
                        if rgb is not None and colours and "#" + rgb.get("val", "").upper() not in colours:
                            add("colour-not-in-theme", number, f"{shape.name}: #{rgb.get('val', '').upper()}")
                if getattr(shape, "has_table", False):
                    if table_overflow(shape, prs.slide_height):
                        add("text-overflow", number, f"{shape.name}: table grows past the slide")
                    continue
                if (
                    shape.has_text_frame
                    and shape.text_frame.text.strip()
                    and estimated_overflow(shape, slide)
                ):
                    add("text-overflow", number, f"{shape.name}: {shape.text_frame.text.strip()[:40]}")
    unique = []
    for f in findings:
        if f not in unique:
            unique.append(f)
    return unique


def main_check(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(prog="template_inspect.py check", description="Check a finished deck.")
    parser.add_argument("deck", type=Path, help=".pptx deck to check")
    parser.add_argument("--template", type=Path, help=".pptx or .potx template the deck must follow")
    parser.add_argument("--format", choices=["table", "json"], default="table")
    parser.add_argument(
        "--external",
        action="store_true",
        help="also report hidden slides, speaker notes, comments and personal metadata",
    )
    parser.add_argument(
        "--allow-metadata", action="store_true", help="with --external: skip personal metadata"
    )
    args = parser.parse_args(argv)
    for path in [args.deck] + ([args.template] if args.template else []):
        if not path.is_file() or path.suffix.lower() not in (".pptx", ".potx"):
            print(f"error: {path} is not an existing .pptx or .potx file", file=sys.stderr)
            return 2
    try:
        findings = check_deck(args.deck, args.template, args.external, args.allow_metadata)
    except Exception as exc:  # BadZipFile, python-pptx package errors, malformed XML
        print(f"error: cannot read {args.deck}: {exc}", file=sys.stderr)
        return 2
    if args.format == "json":
        print(json.dumps({"file": str(args.deck), "findings": findings}, indent=2, ensure_ascii=False))
    else:
        for f in findings:
            where = f"slide {f['slide']}" if f["slide"] is not None else "deck"
            print(f"  [{f['rule']}] {where}: {f['detail']}")
        print(f"{len(findings)} finding(s) in {args.deck}")
    return 1 if findings else 0


def print_table(info: dict) -> None:
    print(f"Template:  {info['file']}")
    print(f"Size:      {info['slide_size_cm'][0]} x {info['slide_size_cm'][1]} cm ({info['aspect']})")
    th = info["theme"]
    if th:
        print(f"Theme:     {th.get('name')}  fonts: {th.get('fonts')}")
        print("Colours:   " + ", ".join(f"{k}={v}" for k, v in th.get("colours", {}).items()))
    print(f"\nLayouts ({len(info['layouts'])} in {info['masters']} master(s)):")
    for layout in info["layouts"]:
        parts = ", ".join(f"{p['idx']}:{p['type']}" for p in layout["placeholders"]) or "-"
        print(f"  [{layout['master']}] {layout['layout']:<32} {parts}")
    if info["slides"]:
        print(f"\nExisting slides ({len(info['slides'])}): remove sample slides before delivery")
        for slide in info["slides"]:
            print(f"  {slide['number']:>3}. {slide['layout']:<28} {slide['title'] or ''}")


def main(argv: list[str] | None = None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    if argv and argv[0] == "check":
        return main_check(argv[1:])
    parser = argparse.ArgumentParser(
        description=__doc__.splitlines()[0],
        epilog="Check a finished deck: template_inspect.py check DECK [--template T] (see check --help).",
    )
    parser.add_argument("template", type=Path, help=".pptx or .potx template")
    parser.add_argument("--format", choices=["table", "json"], default="table")
    parser.add_argument(
        "--convert", type=Path, metavar="OUT.pptx", help="write a .pptx copy of a .potx and stop"
    )
    args = parser.parse_args(argv)

    if not args.template.is_file():
        print(f"error: {args.template} not found", file=sys.stderr)
        return 2
    if args.template.suffix.lower() not in (".pptx", ".potx"):
        print("error: expected a .pptx or .potx file", file=sys.stderr)
        return 2
    try:
        if args.convert:
            convert_potx(args.template, args.convert)
            print(f"wrote {args.convert}", file=sys.stderr)
            return 0
        info = inspect(args.template)
    except Exception as exc:  # BadZipFile, python-pptx PackageNotFoundError, malformed XML
        print(f"error: cannot read {args.template}: {exc}", file=sys.stderr)
        return 2
    if args.format == "json":
        print(json.dumps(info, indent=2, ensure_ascii=False))
    else:
        print_table(info)
    return 0


if __name__ == "__main__":
    sys.exit(main())
