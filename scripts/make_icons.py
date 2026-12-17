# /// script
# requires-python = ">=3.10"
# dependencies = ["pillow>=10"]
# ///
"""Draw the plugin directory icons: plugins/<plugin>/.claude-plugin/icon.png (512 x 512 PNG).

The Claude plugin directory wants a square PNG of 512-2048 px, under 2 MB, named by `icon`
in plugin.json. Re-run after adding a plugin:

    uv run scripts/make_icons.py [--font PATH]
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parents[1]
SIZE = 512
RED, INK, WHITE = (184, 40, 30), (21, 21, 21), (255, 255, 255)
FONTS = [
    "C:/Windows/Fonts/segoeuib.ttf",
    "/System/Library/Fonts/Supplemental/Arial Bold.ttf",
    "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
]


def font(path: str | None, size: int) -> ImageFont.FreeTypeFont:
    for candidate in [path, *FONTS] if path else FONTS:
        if candidate and Path(candidate).is_file():
            return ImageFont.truetype(candidate, size)
    raise FileNotFoundError("no bold TrueType font found; pass --font")


def draw(name: str, font_path: str | None) -> Image.Image:
    image = Image.new("RGB", (SIZE, SIZE), INK)
    pen = ImageDraw.Draw(image)
    pen.rounded_rectangle((40, 40, SIZE - 40, SIZE - 40), radius=72, fill=RED)
    letters = "".join(part[0] for part in name.split("-"))[:2].upper() if "-" in name else name[:2].title()
    big = font(font_path, 210)
    pen.text((SIZE / 2, SIZE / 2 - 30), letters, font=big, fill=WHITE, anchor="mm")
    small = font(font_path, 46)
    pen.text((SIZE / 2, SIZE - 120), name, font=small, fill=WHITE, anchor="mm")
    return image


def main(argv: list[str] | None = None) -> int:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    fmt = argparse.RawDescriptionHelpFormatter
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=fmt)
    parser.add_argument("--font", help="bold TrueType font file")
    args = parser.parse_args(argv)
    try:
        for manifest in sorted(ROOT.glob("plugins/*/.claude-plugin/plugin.json")):
            name = json.loads(manifest.read_text(encoding="utf-8"))["name"]
            target = manifest.parent / "icon.png"
            draw(name, args.font).save(target, optimize=True)
            print(target.relative_to(ROOT).as_posix())
    except (OSError, KeyError, json.JSONDecodeError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
