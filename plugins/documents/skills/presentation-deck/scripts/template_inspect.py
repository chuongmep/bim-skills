# /// script
# requires-python = ">=3.10"
# dependencies = ["python-pptx>=1.0"]
# ///
"""Inspect a company PowerPoint template (.pptx or .potx) before building a deck from it.

Reports slide size, theme colours and fonts, every slide layout with its placeholders
(index, type, name) and existing slides, so content can be mapped to the template's own
layouts instead of restyling. ``--convert`` turns a .potx into a .pptx that python-pptx
and other tools can open.

Examples::

    uv run scripts/template_inspect.py "Company Template.potx"
    uv run scripts/template_inspect.py template.pptx --format json > template.json
    uv run scripts/template_inspect.py template.potx --convert template-base.pptx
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
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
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
