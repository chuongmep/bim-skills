# /// script
# requires-python = ">=3.10"
# dependencies = ["numpy>=1.24", "pillow>=10"]
# ///
"""Measure how well an AI image keeps the design lines of its lineart control image.

Finds edges in the AI image (light blur, Sobel gradient on grey, threshold by percentile)
and compares them with the line pixels of the control image (lineart, Make2D or hidden-line
export from the same camera):

* ``line_recall``: share of design-line pixels with an AI edge within ``--tolerance-px``.
  Low recall means openings, floor lines or roof edges were moved or lost. Texture
  (foliage, brick, noise) puts edges everywhere and covers lines by accident.
* ``chance_recall``: that accidental share, measured as the part of each line's surroundings
  that also has an AI edge within the tolerance.
* ``corrected_recall``: ``(line_recall - chance) / (1 - chance)``; 1 = every line kept, about
  0 = no better than chance. **Pass or fail uses this value.** When chance is above 0.95
  the edges cover nearly everything, nothing can be proven, and the check fails.
* ``extra_edges``: share of AI edge pixels with no design line within the tolerance.
  High values mean invented detail (extra mullions, texture, entourage), which is often
  fine for planting and sky but not on the building.

The control image may be dark lines on white or light lines on black (detected from the
mean). The AI image is resized to the control image size; aspect ratios that differ by
more than 1 % are an input error (crop or re-export from the same view first).

    uv run scripts/control_overlay.py ai.png lineart.png
    uv run scripts/control_overlay.py ai.png lineart.png --overlay check.png --format json
    uv run scripts/control_overlay.py ai.png lineart.png --tolerance-px 4 --min-recall 0.8

The defaults are starting points: calibrate --min-recall on images the team accepted, and
on one image of another design, which must fail. In the synthetic tests faithful images, with
or without texture, score above 0.9, one with a floor missing about 0.6, another building
under 0.5 and noise about 0.
The metric is 2D only and cannot tell a moved window from a moved shadow.

Exit codes: 0 corrected recall at or above --min-recall, 1 below it or unproven, 2 usage or
input error.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

BLUR_PX = 1.5  # Gaussian radius before the edge filter: removes pixel noise, keeps design edges
DIRECTIONS = 6  # edge directions told apart (every 30 degrees)
MAX_CHANCE = 0.95  # above this the AI edges cover nearly everything and prove nothing


def _grey(img):
    import numpy as np

    return np.asarray(img.convert("L"), dtype=np.float32) / 255.0


def _blurred_grey(img):
    from PIL import ImageFilter

    return _grey(img.convert("L").filter(ImageFilter.GaussianBlur(BLUR_PX)))


def control_lines(control) -> object:
    """Boolean mask of the line pixels of a lineart image."""
    grey = _grey(control)
    if grey.mean() > 0.5:  # dark lines on a light background
        return grey < 0.5
    return grey > 0.5


def gradient(grey) -> tuple:
    """Sobel gradient (gx, gy)."""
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
    return gx, gy


def edges(gx, gy, percentile: float) -> object:
    import numpy as np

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


def box_sum(values, radius: int):
    """Sum over the square of +/- radius around each pixel."""
    import numpy as np

    size = 2 * radius + 1
    total = (
        np.pad(values.astype(np.float64), ((radius + 1, radius), (radius + 1, radius))).cumsum(0).cumsum(1)
    )
    return total[size:, size:] - total[:-size, size:] - total[size:, :-size] + total[:-size, :-size]


def match_lines(control, lines, gx, gy, ai_edges, tolerance_px: int) -> tuple:
    """(kept, chance): line pixels with a parallel AI edge in reach, and the chance of that.

    An edge counts only when it runs in the direction of the line, so that texture, which has
    edges in all directions, matches less often. The chance of a line pixel is the share of its
    surroundings that such edges cover, leaving out the strip an edge on a design line itself
    can reach. It is local because texture usually covers the building and not the sky.
    """
    import numpy as np

    lx, ly = gradient(_blurred_grey(control))
    # Averaged over a few pixels, because the gradient is zero on the centre of a line.
    line_angle = 0.5 * np.arctan2(2 * box_sum(lx * ly, 2), box_sum(lx * lx - ly * ly, 2))
    ai_angle = np.arctan2(gy, gx)
    step = np.pi / DIRECTIONS
    line_direction = np.rint(line_angle / step).astype(int) % DIRECTIONS
    beside = box_sum(lines, 2 * tolerance_px + 3) == 0
    radius = 8 * tolerance_px + 16
    area = box_sum(beside, radius)
    kept = np.zeros_like(lines)
    chance = np.zeros(lines.shape, dtype=np.float64)
    for direction in range(DIRECTIONS):
        here = lines & (line_direction == direction)
        if not here.any():
            continue
        parallel = np.abs(np.cos(ai_angle - direction * step)) >= np.cos(step)
        reach = dilate(ai_edges & parallel, tolerance_px)
        kept |= here & reach
        covered = box_sum(reach & beside, radius)[here]
        # Lines drawn too densely to leave anything beside them: use the whole image.
        chance[here] = np.where(area[here] > 0, covered / np.maximum(area[here], 1), float(reach.mean()))
    return kept, chance


def compare(ai, control, tolerance_px: int, edge_percentile: float) -> tuple[dict, object, object, object]:
    from PIL import Image

    cw, ch = control.size
    aw, ah = ai.size
    if abs((aw / ah) / (cw / ch) - 1) > 0.01:
        raise ValueError(f"aspect ratios differ: AI {aw}x{ah}, control {cw}x{ch}")
    if (aw, ah) != (cw, ch):
        ai = ai.resize((cw, ch), Image.LANCZOS)
    lines = control_lines(control)
    gx, gy = gradient(_blurred_grey(ai))
    ai_edges = edges(gx, gy, edge_percentile)
    kept, line_chance = match_lines(control, lines, gx, gy, ai_edges, tolerance_px)
    near_lines = dilate(lines, tolerance_px)
    n_lines, n_edges = int(lines.sum()), int(ai_edges.sum())
    recall = float(kept.sum() / n_lines) if n_lines else 0.0
    extra = float((ai_edges & ~near_lines).sum() / n_edges) if n_edges else 0.0
    chance = float(line_chance[lines].mean()) if n_lines else 0.0
    corrected = (recall - chance) / (1 - chance) if chance < 1 else 0.0
    info = {
        "size": [cw, ch],
        "resized_ai": (aw, ah) != (cw, ch),
        "line_pixels": n_lines,
        "ai_edge_pixels": n_edges,
        "tolerance_px": tolerance_px,
        "line_recall": round(recall, 4),
        "chance_recall": round(chance, 4),
        "corrected_recall": round(corrected, 4),
        "extra_edges": round(extra, 4),
    }
    return info, ai, lines, lines & ~kept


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
        "--min-recall",
        type=float,
        default=0.7,
        help="exit 1 below this chance-corrected recall (default 0.7)",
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
        info, ai_resized, lines, missed = compare(ai, control, args.tolerance_px, args.edge_percentile)
    except ValueError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    if info["line_pixels"] == 0:
        print("warning: the control image has no line pixels; nothing to compare", file=sys.stderr)
        return 1
    info["min_recall"] = args.min_recall
    unproven = info["chance_recall"] > MAX_CHANCE
    info["passed"] = info["corrected_recall"] >= args.min_recall and not unproven
    if args.overlay:
        write_overlay(ai_resized, lines, missed, args.overlay)
        info["overlay"] = str(args.overlay)
    if args.format == "json":
        print(json.dumps(info, indent=2))
    else:
        print(f"Size {info['size'][0]}x{info['size'][1]}, tolerance {args.tolerance_px} px")
        print(
            f"Corrected recall {info['corrected_recall']:.1%} (minimum {args.min_recall:.0%}); "
            f"line recall {info['line_recall']:.1%}, by chance {info['chance_recall']:.1%}"
        )
        print(f"Extra edges {info['extra_edges']:.1%} of AI edges have no design line near them")
        if info["passed"]:
            print("PASS")
        elif unproven:
            print("FAIL: AI edges cover nearly the whole image; lower --tolerance-px or check by eye")
        else:
            print("FAIL: design lines lost or moved; check the overlay")
    return 0 if info["passed"] else 1


if __name__ == "__main__":
    sys.exit(main())
