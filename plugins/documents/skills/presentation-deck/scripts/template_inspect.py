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
  layout-not-in-template   a slide uses a layout name the template does not have
  empty-placeholder        a text placeholder left empty on a slide
  font-not-in-theme        a run set to a font that is not one of the theme fonts
  sample-slide-left        a slide whose title matches a sample slide of the template
  text-overflow            text that probably does not fit its box (rough estimate)

Examples::

    uv run scripts/template_inspect.py "Company Template.potx"
    uv run scripts/template_inspect.py template.pptx --format json > template.json
    uv run scripts/template_inspect.py template.potx --convert template-base.pptx
    uv run scripts/template_inspect.py check deck.pptx --template "Company Template.potx"

Exit codes: 0 success (``check``: no findings), 1 ``check`` findings, 2 usage or read error.
"""

from __future__ import annotations

import argparse
import json
import sys
import tempfile
import zipfile
from pathlib import Path
from xml.etree import ElementTree as ET

A = "{http://schemas.openxmlformats.org/drawingml/2006/main}"
TEMPLATE_TYPE = b"presentationml.template.main+xml"
PRESENTATION_TYPE = b"presentationml.presentation.main+xml"
EMU_PER_CM = 360000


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


def theme(path: Path) -> dict:
    """Colours and fonts of the first theme (the slide master's theme in normal templates)."""
    with zipfile.ZipFile(path) as zf:
        names = sorted(n for n in zf.namelist() if n.startswith("ppt/theme/theme") and n.endswith(".xml"))
        if not names:
            return {}
        root = ET.fromstring(zf.read(names[0]))
    colours: dict[str, str] = {}
    scheme = root.find(f".//{A}clrScheme")
    for slot in list(scheme) if scheme is not None else []:
        value = slot.find(f"{A}srgbClr")
        system = slot.find(f"{A}sysClr")
        if value is not None:
            colours[slot.tag.replace(A, "")] = "#" + value.get("val", "")
        elif system is not None:
            colours[slot.tag.replace(A, "")] = "#" + system.get("lastClr", system.get("val", ""))
    fonts = {}
    for kind in ("majorFont", "minorFont"):
        latin = root.find(f".//{A}{kind}/{A}latin")
        if latin is not None:
            fonts["headings" if kind == "majorFont" else "body"] = latin.get("typeface")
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


def estimated_overflow(shape) -> bool:
    """Rough check: average glyph width 0.5 em and line height 1.2 em."""
    width, height = shape.width, shape.height
    if not width or not height:
        return False
    frame = shape.text_frame
    usable_w = (width - (frame.margin_left or 0) - (frame.margin_right or 0)) / 12700  # pt
    usable_h = (height - (frame.margin_top or 0) - (frame.margin_bottom or 0)) / 12700
    if usable_w <= 0 or usable_h <= 0:
        return False
    needed = 0.0
    for paragraph in frame.paragraphs:
        sizes = [r.font.size.pt for r in paragraph.runs if r.font.size is not None]
        size = max(sizes) if sizes else 18.0
        chars = len(paragraph.text)
        lines = max(1, -(-int(chars * size * 0.5) // max(1, int(usable_w))))
        needed += lines * size * 1.2
    return needed > usable_h * 1.15


def check_deck(path: Path, template: Path | None) -> list[dict]:
    with tempfile.TemporaryDirectory() as tmp:
        prs, readable = open_presentation(path, tmp)
        deck_fonts = theme(readable).get("fonts", {})
        fonts = set(deck_fonts.values())
        layouts = None
        sample_titles: set[str] = set()
        findings: list[dict] = []
        if template is not None:
            tpl, tpl_readable = open_presentation(template, tmp)
            layouts = {layout.name for master in tpl.slide_masters for layout in master.slide_layouts}
            # With a template only its theme fonts count: a deck whose theme was swapped
            # must not pass because its own theme lists the new fonts.
            fonts = set(theme(tpl_readable).get("fonts", {}).values())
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

        for number, slide in enumerate(prs.slides, start=1):
            layout = slide.slide_layout.name
            if layouts is not None and layout not in layouts:
                add("layout-not-in-template", number, layout)
            title = slide.shapes.title
            if title is not None and title.has_text_frame and title.text_frame.text.strip() in sample_titles:
                add("sample-slide-left", number, title.text_frame.text.strip()[:60])
            for ph in slide.placeholders:
                if ph.has_text_frame and not ph.text_frame.text.strip():
                    add("empty-placeholder", number, f"{ph.name} (idx {ph.placeholder_format.idx})")
            for shape in slide.shapes:
                if not shape.has_text_frame:
                    continue
                for paragraph in shape.text_frame.paragraphs:
                    for run in paragraph.runs:
                        name = run.font.name
                        if name and not name.startswith("+") and fonts and name not in fonts:
                            add("font-not-in-theme", number, f"{shape.name}: {name}")
                if shape.text_frame.text.strip() and estimated_overflow(shape):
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
    args = parser.parse_args(argv)
    for path in [args.deck] + ([args.template] if args.template else []):
        if not path.is_file() or path.suffix.lower() not in (".pptx", ".potx"):
            print(f"error: {path} is not an existing .pptx or .potx file", file=sys.stderr)
            return 2
    try:
        findings = check_deck(args.deck, args.template)
    except Exception as exc:  # BadZipFile, python-pptx package errors, malformed XML
        print(f"error: cannot read {args.deck}: {exc}", file=sys.stderr)
        return 2
    if args.format == "json":
        print(json.dumps({"file": str(args.deck), "findings": findings}, indent=2, ensure_ascii=False))
    else:
        for f in findings:
            where = f"slide {f['slide']}" if f["slide"] is not None else "theme"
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
        print(json.dumps(info, indent=2))
    else:
        print_table(info)
    return 0


if __name__ == "__main__":
    sys.exit(main())
