# /// script
# requires-python = ">=3.10"
# dependencies = ["numpy>=1.24", "pillow>=10"]
# ///
"""Measure how well an AI image keeps the design lines of its lineart control image.

Finds edges in the AI image (Sobel gradient on grey, threshold by percentile) and
compares them with the line pixels of the control image (lineart, Make2D or hidden-line
export from the same camera):

* ``line_recall``: share of design-line pixels with an AI edge within ``--tolerance-px``.
  Low recall means openings, floor lines or roof edges were moved or lost.
* ``extra_edges``: share of AI edge pixels with no design line within the tolerance.
  High values mean invented detail (extra mullions, texture, entourage), which is often
  fine for planting and sky but not on the building.

The control image may be dark lines on white or light lines on black (detected from the
mean). The AI image is resized to the control image size; aspect ratios that differ by
more than 1 % are an input error (crop or re-export from the same view first).

    uv run scripts/control_overlay.py ai.png lineart.png
    uv run scripts/control_overlay.py ai.png lineart.png --overlay check.png --format json
    uv run scripts/control_overlay.py ai.png lineart.png --tolerance-px 4 --min-recall 0.7

The defaults are starting points: calibrate --min-recall on images the team accepted.
The metric is 2D only and cannot tell a moved window from a moved shadow.

Exit codes: 0 recall at or above --min-recall, 1 below it, 2 usage or input error.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path


def _grey(img):
    import numpy as np

    return np.asarray(img.convert("L"), dtype=np.float32) / 255.0


def control_lines(control) -> object:
    """Boolean mask of the line pixels of a lineart image."""
    grey = _grey(control)
    if grey.mean() > 0.5:  # dark lines on a light background
        return grey < 0.5
    return grey > 0.5


def edges(grey, percentile: float) -> object:
    import numpy as np

    padded = np.pad(grey, 1, mode="edge")
    gx = (
        padded[:-2, 2:]
        + 2 * padded[1:-1, 2:]
        + padded[2:, 2:]
        - padded[:-2, :-2]
        - 2 * padded[1:-1, :-2]
        - padded[2:, :-2]
    )
    gy = (
        padded[2:, :-2]
        + 2 * padded[2:, 1:-1]
        + padded[2:, 2:]
        - padded[:-2, :-2]
        - 2 * padded[:-2, 1:-1]
        - padded[:-2, 2:]
    )
    magnitude = np.hypot(gx, gy)
    if not magnitude.any():
        return magnitude > 0
    threshold = np.percentile(magnitude, percentile)
    return magnitude > max(threshold, 1e-6)


def dilate(mask, radius: int):
    import numpy as np

    if radius <= 0:
        return mask.copy()
    padded = np.pad(mask, radius, mode="constant")
    out = np.zeros_like(mask)
    h, w = mask.shape
    for dy in range(-radius, radius + 1):
        for dx in range(-radius, radius + 1):
            if dx * dx + dy * dy <= radius * radius:
                out |= padded[radius + dy : radius + dy + h, radius + dx : radius + dx + w]
    return out


def compare(ai, control, tolerance_px: int, edge_percentile: float) -> tuple[dict, object, object]:
    from PIL import Image

    cw, ch = control.size
    aw, ah = ai.size
    if abs((aw / ah) / (cw / ch) - 1) > 0.01:
        raise ValueError(f"aspect ratios differ: AI {aw}x{ah}, control {cw}x{ch}")
    if (aw, ah) != (cw, ch):
        ai = ai.resize((cw, ch), Image.LANCZOS)
    lines = control_lines(control)
    ai_edges = edges(_grey(ai), edge_percentile)
    near_ai = dilate(ai_edges, tolerance_px)
    near_lines = dilate(lines, tolerance_px)
    n_lines, n_edges = int(lines.sum()), int(ai_edges.sum())
    recall = float((lines & near_ai).sum() / n_lines) if n_lines else 0.0
    extra = float((ai_edges & ~near_lines).sum() / n_edges) if n_edges else 0.0
    info = {
        "size": [cw, ch],
        "resized_ai": (aw, ah) != (cw, ch),
        "line_pixels": n_lines,
        "ai_edge_pixels": n_edges,
        "tolerance_px": tolerance_px,
        "line_recall": round(recall, 4),
        "extra_edges": round(extra, 4),
    }
    return info, ai, lines


def write_overlay(ai, lines, missed, path: Path) -> None:
    import numpy as np
    from PIL import Image

    base = np.asarray(ai.convert("RGB"), dtype=np.float32)
    out = base * 0.5 + 127.5 * 0.5  # fade the AI image to 50 %
    out[lines] = [40, 110, 230]  # design lines kept: blue
    out[missed] = [230, 30, 30]  # design lines with no AI edge near: red
    Image.fromarray(out.clip(0, 255).astype("uint8")).save(path)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description=__doc__.split("\n\n", 1)[0],
        epilog=__doc__.split("\n\n", 1)[1],
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument("ai_image", type=Path, help="AI-generated image (PNG, JPEG, ...)")
    parser.add_argument("control", type=Path, help="lineart control image from the same camera")
    parser.add_argument("--tolerance-px", type=int, default=3, help="search radius in pixels (default 3)")
    parser.add_argument(
        "--edge-percentile",
        type=float,
        default=90.0,
        help="AI pixels above this gradient percentile count as edges (default 90)",
    )
    parser.add_argument(
        "--min-recall", type=float, default=0.6, help="exit 1 below this line recall (default 0.6)"
    )
    parser.add_argument("--overlay", type=Path, metavar="PNG", help="write the overlay image here")
    parser.add_argument("--format", choices=["table", "json"], default="table")
    args = parser.parse_args(argv)
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    for path in (args.ai_image, args.control):
        if not path.is_file():
            print(f"error: {path} is not an existing file", file=sys.stderr)
            return 2
    if args.tolerance_px < 0 or not 0 < args.edge_percentile < 100 or not 0 <= args.min_recall <= 1:
        print(
            "error: need --tolerance-px >= 0, 0 < --edge-percentile < 100, 0 <= --min-recall <= 1",
            file=sys.stderr,
        )
        return 2
    from PIL import Image, UnidentifiedImageError

    try:
        ai = Image.open(args.ai_image)
        ai.load()
        control = Image.open(args.control)
        control.load()
    except (OSError, UnidentifiedImageError) as exc:
        print(f"error: cannot read image: {exc}", file=sys.stderr)
        return 2
    try:
        info, ai_resized, lines = compare(ai, control, args.tolerance_px, args.edge_percentile)
    except ValueError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    if info["line_pixels"] == 0:
        print("warning: the control image has no line pixels; nothing to compare", file=sys.stderr)
        return 1
    info["min_recall"] = args.min_recall
    info["passed"] = info["line_recall"] >= args.min_recall
    if args.overlay:
        near_ai = dilate(edges(_grey(ai_resized), args.edge_percentile), args.tolerance_px)
        write_overlay(ai_resized, lines, lines & ~near_ai, args.overlay)
        info["overlay"] = str(args.overlay)
    if args.format == "json":
        print(json.dumps(info, indent=2))
    else:
        print(f"Size {info['size'][0]}x{info['size'][1]}, tolerance {args.tolerance_px} px")
        print(f"Line recall {info['line_recall']:.1%} (minimum {args.min_recall:.0%})")
        print(f"Extra edges {info['extra_edges']:.1%} of AI edges have no design line near them")
        print("PASS" if info["passed"] else "FAIL: design lines lost or moved; check the overlay")
    return 0 if info["passed"] else 1


if __name__ == "__main__":
    sys.exit(main())
