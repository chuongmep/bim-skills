# /// script
# requires-python = ">=3.10"
# dependencies = ["pillow>=10"]
# ///
"""Render a deck (.pptx) to slide images and one contact sheet, to look at every slide at once.

Runs LibreOffice (``soffice``) to make a PDF, poppler's ``pdftoppm`` to make one PNG per
slide, and joins them into ``contact-sheet.png`` (a numbered grid). LibreOffice leaves hidden
slides out: the grid shows the slide numbers of the deck, the PDF and image files count the
rendered slides only. When poppler's ``pdffonts`` is available it also lists the fonts in the
PDF that are not embedded, and those a .pptx does not name: LibreOffice embeds the font it
substituted (Carlito for Calibri), so an embedded font can still be the wrong one.

LibreOffice is not PowerPoint: line breaks, kerning and substituted fonts differ. Use the
images to find overlaps, overflow and missing logos, and confirm doubtful slides in
PowerPoint.

Examples::

    uv run scripts/deck_render.py deck.pptx --out render/
    uv run scripts/deck_render.py deck.pptx --out render/ --columns 4 --dpi 60

Exit codes: 0 rendered, 1 rendered with fonts not embedded or not in the deck, 2 usage, tool or read error.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import zipfile
from pathlib import Path
from xml.etree import ElementTree as ET

A = "{http://schemas.openxmlformats.org/drawingml/2006/main}"
P = "{http://schemas.openxmlformats.org/presentationml/2006/main}"
R = "{http://schemas.openxmlformats.org/officeDocument/2006/relationships}"
BULLET_FONTS = ("opensymbol",)  # LibreOffice draws bullets with it, whatever the deck names


def soffice_locations() -> list[Path]:
    """Where the installers put LibreOffice: on Windows and macOS it is usually not on PATH."""
    roots = [os.environ.get(v) for v in ("ProgramFiles", "ProgramW6432", "ProgramFiles(x86)")]
    found = [
        Path(root) / "LibreOffice" / "program" / exe
        for root in roots
        if root
        for exe in ("soffice.com", "soffice.exe")
    ]
    return [*found, Path("/Applications/LibreOffice.app/Contents/MacOS/soffice")]


def find_soffice() -> str | None:
    on_path = shutil.which("soffice") or shutil.which("libreoffice")
    return on_path or next((str(p) for p in soffice_locations() if p.is_file()), None)


def normal_font(name: str) -> str:
    return re.sub(r"[\W_]+", "", name).lower()


def read_deck(path: Path) -> tuple[list[bool], set[str]]:
    """Per slide of a .pptx in show order whether it is hidden, and the fonts the deck names."""
    with zipfile.ZipFile(path) as zf:
        targets = {
            rel.get("Id"): rel.get("Target", "")
            for rel in ET.fromstring(zf.read("ppt/_rels/presentation.xml.rels"))
        }
        hidden = []
        for slide in ET.fromstring(zf.read("ppt/presentation.xml")).iter(f"{P}sldId"):
            target = targets[slide.get(f"{R}id")]
            part = target.lstrip("/") if target.startswith("/") else f"ppt/{target}"
            hidden.append(ET.fromstring(zf.read(part)).get("show") in ("0", "false"))
        fonts = set()
        for name in zf.namelist():
            if re.fullmatch(r"ppt/(theme|slides|slideLayouts|slideMasters|charts|diagrams)/[^/]+\.xml", name):
                for el in ET.fromstring(zf.read(name)).iter():
                    # not a:font: the theme's list of fallback fonts for other scripts
                    if el.tag in (f"{A}latin", f"{A}ea", f"{A}cs", f"{A}sym", f"{A}buFont"):
                        face = el.get("typeface", "")
                        if normal_font(face) and not face.startswith("+"):  # +mj-lt: a theme font
                            fonts.add(normal_font(face))
    return hidden, fonts


def contact_sheet(
    images: list[Path], target: Path, columns: int = 4, width: int = 480, numbers: list[int] | None = None
) -> Path:
    """Grid of the slide images, each scaled to ``width`` pixels, numbered 1, 2, ... or as given."""
    from PIL import Image, ImageDraw

    tiles = []
    for path in images:
        with Image.open(path) as im:
            ratio = width / im.width
            tiles.append(im.convert("RGB").resize((width, max(1, round(im.height * ratio)))))
    if not tiles:
        raise ValueError("no slide images to join")
    height = max(t.height for t in tiles)
    gap, label = 8, 18
    rows = -(-len(tiles) // columns)
    sheet = Image.new("RGB", (columns * (width + gap) + gap, rows * (height + label + gap) + gap), "white")
    draw = ImageDraw.Draw(sheet)
    for i, tile in enumerate(tiles):
        x = gap + (i % columns) * (width + gap)
        y = gap + (i // columns) * (height + label + gap)
        draw.text((x, y), f"{numbers[i] if numbers else i + 1}", fill="black")
        sheet.paste(tile, (x, y + label))
        draw.rectangle([x - 1, y + label - 1, x + tile.width, y + label + tile.height], outline="grey")
    sheet.save(target)
    return target


def pdf_fonts(pdf: Path, pdffonts: str) -> list[tuple[str, bool]] | None:
    """(font name, embedded) for each font pdffonts lists; None when it fails."""
    run = subprocess.run([pdffonts, str(pdf)], capture_output=True, text=True, timeout=120)
    if getattr(run, "returncode", 0):
        return None
    fonts = []
    for line in run.stdout.splitlines()[2:]:
        parts = line.split()
        # columns: name type encoding emb sub uni object ID; the type may contain spaces
        if len(parts) >= 7:
            fonts.append((parts[0], parts[-5] != "no"))
    return fonts


def not_embedded(pdf: Path, pdffonts: str) -> list[str]:
    """Font names that pdffonts reports with emb = no."""
    return sorted({name for name, embedded in pdf_fonts(pdf, pdffonts) or [] if not embedded})


def not_in_deck(fonts: list[tuple[str, bool]], deck_fonts: set[str]) -> list[str]:
    """PDF fonts the deck does not name (subset prefix removed): probably substitutes."""
    names = {re.sub(r"^[A-Z]{6}\+", "", name) for name, _ in fonts}
    known = (*deck_fonts, *BULLET_FONTS)
    return sorted(n for n in names if deck_fonts and not normal_font(n).startswith(known))


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("deck", type=Path, help=".pptx (or .ppt/.odp) to render")
    parser.add_argument("--out", type=Path, required=True, help="folder for the PDF and images")
    parser.add_argument("--dpi", type=int, default=80, help="slide image resolution (default 80)")
    parser.add_argument("--columns", type=int, default=4, help="contact sheet columns (default 4)")
    parser.add_argument("--format", choices=["table", "json"], default="table")
    args = parser.parse_args(argv)
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    if not args.deck.is_file() or args.deck.suffix.lower() not in (".pptx", ".ppt", ".odp"):
        print(f"error: {args.deck} is not an existing .pptx/.ppt/.odp file", file=sys.stderr)
        return 2
    soffice = find_soffice()
    pdftoppm = shutil.which("pdftoppm")
    if not soffice or not pdftoppm:
        tools = (("soffice (LibreOffice)", soffice), ("pdftoppm (poppler)", pdftoppm))
        missing = ", ".join(name for name, found in tools if not found)
        print(f"error: {missing} not found on PATH", file=sys.stderr)
        return 2
    hidden: list[bool] | None = None
    deck_fonts: set[str] = set()
    if args.deck.suffix.lower() == ".pptx":
        try:
            hidden, deck_fonts = read_deck(args.deck)
        except (zipfile.BadZipFile, KeyError, ET.ParseError, OSError) as exc:
            print(f"error: cannot read {args.deck}: {exc}", file=sys.stderr)
            return 2
    else:
        print("note: hidden slides and font names are only checked for .pptx", file=sys.stderr)
    args.out.mkdir(parents=True, exist_ok=True)
    pdf = args.out / f"{args.deck.stem}.pdf"
    try:
        pdf.unlink(missing_ok=True)  # never show an earlier render when the conversion fails
        subprocess.run(
            [soffice, "--headless", "--convert-to", "pdf", "--outdir", str(args.out), str(args.deck)],
            capture_output=True, text=True, timeout=600, check=True,
        )  # fmt: skip
        if not pdf.is_file():
            raise RuntimeError("LibreOffice wrote no PDF (close any open LibreOffice window and retry)")
        for stale in args.out.glob("slide-*.png"):  # images from an earlier, longer deck
            stale.unlink()
        prefix = args.out / "slide"
        subprocess.run(
            [pdftoppm, "-png", "-r", str(args.dpi), str(pdf), str(prefix)],
            capture_output=True, text=True, timeout=600, check=True,
        )  # fmt: skip
        images = sorted(args.out.glob("slide-*.png"), key=lambda p: int(p.stem.rsplit("-", 1)[-1]))
        numbers = list(range(1, len(images) + 1))
        not_rendered: list[int] = []
        if hidden is not None and len(images) != len(hidden):
            shown = [n for n, is_hidden in enumerate(hidden, start=1) if not is_hidden]
            if len(images) == len(shown):
                numbers = shown
                not_rendered = [n for n, is_hidden in enumerate(hidden, start=1) if is_hidden]
                print(
                    f"warning: hidden slide(s) {', '.join(map(str, not_rendered))} not rendered; "
                    "image file numbers differ from slide numbers",
                    file=sys.stderr,
                )
            else:
                print(
                    f"warning: {len(images)} image(s) for {len(hidden)} slide(s): "
                    "compare the images with the deck, some slides were not rendered or split",
                    file=sys.stderr,
                )
        sheet = contact_sheet(images, args.out / "contact-sheet.png", args.columns, numbers=numbers)
    except (subprocess.SubprocessError, OSError, RuntimeError, ValueError) as exc:
        print(f"error: rendering failed: {exc}", file=sys.stderr)
        return 2
    pdffonts = shutil.which("pdffonts")
    fonts = pdf_fonts(pdf, pdffonts) if pdffonts else None
    if fonts is None:
        reason = "pdffonts failed" if pdffonts else "pdffonts not found"
        print(f"warning: {reason}; fonts were not checked", file=sys.stderr)
    missing_fonts = sorted({name for name, embedded in fonts or [] if not embedded})
    foreign_fonts = not_in_deck(fonts or [], deck_fonts)
    result = {
        "pdf": str(pdf),
        "slides": len(images),
        "slide_numbers": numbers,
        "not_rendered": not_rendered,
        "contact_sheet": str(sheet),
        "fonts_not_embedded": missing_fonts,
        "fonts_not_in_deck": foreign_fonts,
    }
    if args.format == "json":
        print(json.dumps(result, indent=2, ensure_ascii=False))
    else:
        print(f"{len(images)} slide(s): {sheet}")
        for font in missing_fonts:
            print(f"  [font-not-embedded] {font}: check it was not substituted")
        for font in foreign_fonts:
            print(f"  [font-not-in-deck] {font}: the deck does not name it, probably a substitute")
    return 1 if missing_fonts or foreign_fonts else 0


if __name__ == "__main__":
    sys.exit(main())
