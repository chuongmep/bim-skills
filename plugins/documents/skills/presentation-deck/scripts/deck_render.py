# /// script
# requires-python = ">=3.10"
# dependencies = ["pillow>=10"]
# ///
"""Render a deck (.pptx) to slide images and one contact sheet, to look at every slide at once.

Runs LibreOffice (``soffice``) to make a PDF, poppler's ``pdftoppm`` to make one PNG per
slide, and joins them into ``contact-sheet.png`` (a numbered grid). When poppler's
``pdffonts`` is available it also lists the fonts in the PDF that are not embedded
(often the ones LibreOffice substituted for template fonts it did not have).

LibreOffice is not PowerPoint: line breaks, kerning and substituted fonts differ. Use the
images to find overlaps, overflow and missing logos, and confirm doubtful slides in
PowerPoint.

Examples::

    uv run scripts/deck_render.py deck.pptx --out render/
    uv run scripts/deck_render.py deck.pptx --out render/ --columns 4 --dpi 60

Exit codes: 0 rendered, 1 rendered with fonts not embedded, 2 usage, tool or read error.
"""

from __future__ import annotations

import argparse
import json
import shutil
import subprocess
import sys
from pathlib import Path


def contact_sheet(images: list[Path], target: Path, columns: int = 4, width: int = 480) -> Path:
    """Numbered grid of the slide images, each scaled to ``width`` pixels."""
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
        draw.text((x, y), f"{i + 1}", fill="black")
        sheet.paste(tile, (x, y + label))
        draw.rectangle([x - 1, y + label - 1, x + tile.width, y + label + tile.height], outline="grey")
    sheet.save(target)
    return target


def not_embedded(pdf: Path, pdffonts: str) -> list[str]:
    """Font names that pdffonts reports with emb = no."""
    run = subprocess.run([pdffonts, str(pdf)], capture_output=True, text=True, timeout=120)
    fonts = []
    for line in run.stdout.splitlines()[2:]:
        parts = line.split()
        # columns: name type encoding emb sub uni object ID; the type may contain spaces
        if len(parts) >= 7 and parts[-5] == "no":
            fonts.append(parts[0])
    return sorted(set(fonts))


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
    soffice = shutil.which("soffice") or shutil.which("libreoffice")
    pdftoppm = shutil.which("pdftoppm")
    if not soffice or not pdftoppm:
        tools = (("soffice (LibreOffice)", soffice), ("pdftoppm (poppler)", pdftoppm))
        missing = ", ".join(name for name, found in tools if not found)
        print(f"error: {missing} not found on PATH", file=sys.stderr)
        return 2
    args.out.mkdir(parents=True, exist_ok=True)
    try:
        subprocess.run(
            [soffice, "--headless", "--convert-to", "pdf", "--outdir", str(args.out), str(args.deck)],
            capture_output=True, text=True, timeout=600, check=True,
        )  # fmt: skip
        pdf = args.out / f"{args.deck.stem}.pdf"
        if not pdf.is_file():
            raise RuntimeError("LibreOffice wrote no PDF")
        for stale in args.out.glob("slide-*.png"):  # images from an earlier, longer deck
            stale.unlink()
        prefix = args.out / "slide"
        subprocess.run(
            [pdftoppm, "-png", "-r", str(args.dpi), str(pdf), str(prefix)],
            capture_output=True, text=True, timeout=600, check=True,
        )  # fmt: skip
        images = sorted(args.out.glob("slide-*.png"), key=lambda p: int(p.stem.rsplit("-", 1)[-1]))
        sheet = contact_sheet(images, args.out / "contact-sheet.png", args.columns)
    except (subprocess.SubprocessError, OSError, RuntimeError, ValueError) as exc:
        print(f"error: rendering failed: {exc}", file=sys.stderr)
        return 2
    pdffonts = shutil.which("pdffonts")
    missing_fonts = not_embedded(pdf, pdffonts) if pdffonts else []
    if not pdffonts:
        print("warning: pdffonts not found; fonts were not checked", file=sys.stderr)
    result = {
        "pdf": str(pdf),
        "slides": len(images),
        "contact_sheet": str(sheet),
        "fonts_not_embedded": missing_fonts,
    }
    if args.format == "json":
        print(json.dumps(result, indent=2, ensure_ascii=False))
    else:
        print(f"{len(images)} slide(s): {sheet}")
        for font in missing_fonts:
            print(f"  [font-not-embedded] {font}: check it was not substituted")
    return 1 if missing_fonts else 0


if __name__ == "__main__":
    sys.exit(main())
