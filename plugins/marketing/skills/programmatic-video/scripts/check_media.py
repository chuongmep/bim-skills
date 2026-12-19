# /// script
# requires-python = ">=3.10"
# dependencies = []
# ///
"""Check exported video or audio files against a delivery preset with ffprobe and ffmpeg.

For each file: video codec (H.264), pixel format (yuv420p), even width and height,
resolution of the preset, constant frame rate (r_frame_rate equals avg_frame_rate),
duration range, audio codec (AAC), file size, and loudness measured with the ffmpeg
``ebur128`` filter (integrated LUFS, loudness range, true peak). Audio-only files skip the
picture checks, so the script also checks voice-overs.

Presets (resolution): web 1920x1080, web4k 3840x2160, vertical 1080x1920, square 1080x1080,
portrait 1080x1350, any (no resolution check). Loudness default: -15 LUFS +/- 1 LU
(so -16 to -14) and true peak <= -1 dBTP; these are working targets, not platform rules.

Needs ffprobe and ffmpeg on PATH. Exit codes: 0 every file passes, 1 one or more issues,
2 usage or input error (no ffmpeg, unreadable file).

Examples:
    uv run scripts/check_media.py out/ --preset vertical --max-duration 180
    uv run scripts/check_media.py master.mp4 --preset web --format json > issues.json
    uv run scripts/check_media.py voice.wav --preset any --target -16 --tolerance 1
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import shutil
import subprocess
import sys
from datetime import datetime, timezone
from fractions import Fraction
from pathlib import Path

PRESETS = {
    "web": (1920, 1080),
    "web4k": (3840, 2160),
    "vertical": (1080, 1920),
    "square": (1080, 1080),
    "portrait": (1080, 1350),
    "any": None,
}
MEDIA_SUFFIXES = {".mp4", ".mov", ".m4v", ".mkv", ".webm", ".wav", ".mp3", ".m4a", ".aac", ".flac"}
SUMMARY = re.compile(
    r"Summary:.*?I:\s*(?P<i>-?[\d.]+|-inf)\s*LUFS.*?LRA:\s*(?P<lra>-?[\d.]+)\s*LU"
    r"(?:.*?Peak:\s*(?P<peak>-?[\d.]+|-inf)\s*dBFS)?",
    re.DOTALL,
)


def key(*parts: str) -> str:
    return hashlib.sha1("|".join(parts).encode("utf-8")).hexdigest()[:12]


def rate(text: str | None) -> Fraction | None:
    try:
        value = Fraction(text or "")
    except (ValueError, ZeroDivisionError):
        return None
    return value if value > 0 else None


def number(text: object) -> float | None:
    try:
        return float(str(text))
    except ValueError:
        return None


def parse_loudness(stderr: str) -> dict[str, float] | None:
    """Integrated loudness, loudness range and true peak from ffmpeg ebur128 output."""
    match = SUMMARY.search(stderr)
    if not match:
        return None
    result = {"integrated_lufs": float(match["i"]), "lra_lu": float(match["lra"])}
    if match["peak"] is not None:
        result["true_peak_dbtp"] = float(match["peak"])
    return result


def probe(path: Path) -> dict:
    command = ["ffprobe", "-v", "error", "-show_streams", "-show_format", "-of", "json", str(path)]
    result = subprocess.run(command, capture_output=True, text=True, encoding="utf-8", errors="replace")
    if result.returncode != 0:
        raise ValueError(result.stderr.strip() or f"ffprobe exit {result.returncode}")
    return json.loads(result.stdout)


def measure(path: Path) -> dict[str, float] | None:
    command = [
        "ffmpeg", "-hide_banner", "-nostats", "-i", str(path), "-map", "0:a:0", "-vn",
        "-af", "ebur128=peak=true", "-f", "null", "-",
    ]  # fmt: skip
    result = subprocess.run(command, capture_output=True, text=True, encoding="utf-8", errors="replace")
    return parse_loudness(result.stderr) if result.returncode == 0 else None


def check(
    name: str,
    info: dict,
    loudness: dict[str, float] | None,
    preset: str,
    target: float,
    tolerance: float,
    max_peak: float,
    min_duration: float | None,
    max_duration: float | None,
    max_size_mb: float | None,
) -> list[dict]:
    """Return findings as (check, severity, message) dicts for one file."""
    found: list[dict] = []

    def add(check_name: str, severity: str, message: str, **data: object) -> None:
        found.append({"check": check_name, "severity": severity, "message": message, "data": data})

    streams = info.get("streams", [])
    fmt = info.get("format", {})
    video = next((s for s in streams if s.get("codec_type") == "video" and not _is_cover(s)), None)
    audio = next((s for s in streams if s.get("codec_type") == "audio"), None)
    if video:
        codec = video.get("codec_name")
        if codec != "h264":
            add("video-codec", "major", f"video codec {codec}, expected h264", codec=codec)
        pix = video.get("pix_fmt")
        if pix != "yuv420p":
            add(
                "pixel-format",
                "major",
                f"pixel format {pix}, expected yuv420p (plays everywhere)",
                pix_fmt=pix,
            )
        width, height = int(video.get("width", 0)), int(video.get("height", 0))
        if width % 2 or height % 2:
            add("odd-dimensions", "major", f"{width}x{height}: H.264 4:2:0 needs even width and height")
        wanted = PRESETS[preset]
        if wanted and (width, height) != wanted:
            add(
                "resolution",
                "major",
                f"{width}x{height}, preset {preset} expects {wanted[0]}x{wanted[1]}",
                width=width,
                height=height,
            )
        real, avg = rate(video.get("r_frame_rate")), rate(video.get("avg_frame_rate"))
        if real and avg and abs(float(real - avg)) / float(real) > 0.01:
            add(
                "variable-frame-rate",
                "major",
                f"frame rate looks variable (r_frame_rate {float(real):.3f}, average {float(avg):.3f}); "
                "convert to constant before editing or uploading",
            )
        elif not real or not avg:
            add("frame-rate-unknown", "minor", "ffprobe gives no frame rate: constant rate not checked")
    elif preset != "any":
        add("no-video", "major", f"no video stream, preset {preset} expects video")
    if audio is None:
        add("no-audio", "minor", "no audio stream")
    else:
        codec = audio.get("codec_name")
        if video and codec != "aac":
            add(
                "audio-codec",
                "minor",
                f"audio codec {codec}, expected aac in an MP4 delivery",
                codec=codec,
            )
        if loudness is None:
            add("loudness-unmeasured", "minor", "could not measure loudness (ffmpeg ebur128 failed)")
        else:
            integrated = loudness["integrated_lufs"]
            if abs(integrated - target) > tolerance:
                add(
                    "loudness",
                    "major",
                    f"integrated loudness {integrated:.1f} LUFS, target {target:g} +/- {tolerance:g} LU",
                    **loudness,
                )
            peak = loudness.get("true_peak_dbtp")
            if peak is not None and peak > max_peak:
                add("true-peak", "major", f"true peak {peak:.1f} dBTP, max {max_peak:g} dBTP", **loudness)
    duration = number(fmt.get("duration"))
    if duration is None and (min_duration is not None or max_duration is not None):
        add("duration-unknown", "minor", "ffprobe gives no duration: duration limits not checked")
    if duration is not None and min_duration is not None and duration < min_duration:
        add(
            "duration",
            "major",
            f"duration {duration:.1f} s, minimum {min_duration:g} s",
            seconds=duration,
        )
    if duration is not None and max_duration is not None and duration > max_duration:
        add(
            "duration",
            "major",
            f"duration {duration:.1f} s, maximum {max_duration:g} s",
            seconds=duration,
        )
    size = number(fmt.get("size"))
    size_mb = (size or 0) / 1_000_000
    if max_size_mb is not None and size is None:
        add("file-size-unknown", "minor", "ffprobe gives no file size: size limit not checked")
    if max_size_mb is not None and size_mb > max_size_mb:
        add("file-size", "minor", f"{size_mb:.1f} MB, maximum {max_size_mb:g} MB", megabytes=size_mb)
    for item in found:
        item["file"] = name
    return found


def _is_cover(stream: dict) -> bool:
    return bool(stream.get("disposition", {}).get("attached_pic"))


def collect(paths: list[Path]) -> list[Path]:
    files: list[Path] = []
    for path in paths:
        if path.is_dir():
            files += sorted(p for p in path.iterdir() if p.suffix.lower() in MEDIA_SUFFIXES)
        else:
            files.append(path)
    return files


def to_issues(findings: list[dict]) -> dict:
    issues = []
    for number, item in enumerate(findings, start=1):
        issues.append(
            {
                "id": f"MED-{number:04d}",
                "title": f"{item['file']}: {item['check']}",
                "description": item["message"],
                "category": "other",
                "severity": item["severity"],
                "status": "open",
                "elements": [],
                "labels": ["media"],
                "assigned_to": None,
                "data": {"key": key(item["check"], item["file"]), "file": item["file"], **item["data"]},
            }
        )
    return {
        "schema": "bim-skills/issues@1",
        "source": "marketing/programmatic-video/check_media",
        "generated": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "models": sorted({item["file"] for item in findings}),
        "issues": issues,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument("paths", type=Path, nargs="+", help="media files or folders")
    parser.add_argument("--preset", choices=sorted(PRESETS), default="any", help="delivery preset")
    parser.add_argument("--target", type=float, default=-15.0, help="integrated loudness target, LUFS")
    parser.add_argument("--tolerance", type=float, default=1.0, help="allowed deviation, LU (default 1)")
    parser.add_argument("--max-peak", type=float, default=-1.0, help="maximum true peak, dBTP (default -1)")
    parser.add_argument("--min-duration", type=float, help="minimum duration, seconds")
    parser.add_argument("--max-duration", type=float, help="maximum duration, seconds")
    parser.add_argument("--max-size-mb", type=float, help="maximum file size, MB")
    parser.add_argument("--no-loudness", action="store_true", help="skip the (slower) loudness measurement")
    parser.add_argument("--format", choices=["table", "json"], default="table", help="output format")
    args = parser.parse_args(argv)
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")

    missing = [tool for tool in ("ffprobe", "ffmpeg") if shutil.which(tool) is None]
    if missing:
        print(f"error: {' and '.join(missing)} not found on PATH (install ffmpeg)", file=sys.stderr)
        return 2
    files = collect(args.paths)
    if not files:
        print("error: no media files found", file=sys.stderr)
        return 2
    findings: list[dict] = []
    for path in files:
        if not path.is_file():
            print(f"error: {path} does not exist", file=sys.stderr)
            return 2
        try:
            info = probe(path)
        except (ValueError, json.JSONDecodeError) as exc:
            print(f"error: cannot read {path}: {exc}", file=sys.stderr)
            return 2
        has_audio = any(s.get("codec_type") == "audio" for s in info.get("streams", []))
        loudness = None if args.no_loudness or not has_audio else measure(path)
        result = check(
            path.name,
            info,
            loudness,
            args.preset,
            args.target,
            args.tolerance,
            args.max_peak,
            args.min_duration,
            args.max_duration,
            args.max_size_mb,
        )
        if args.no_loudness:
            result = [f for f in result if f["check"] != "loudness-unmeasured"]
        findings += result
        if args.format == "table":
            summary = f"I {loudness['integrated_lufs']:.1f} LUFS" if loudness else "loudness not measured"
            status = "ok" if not result else f"{len(result)} issue(s)"
            print(f"{path.name}: {status} ({summary})")
            for item in result:
                print(f"  [{item['severity']}] {item['check']}: {item['message']}")
    if args.format == "json":
        print(json.dumps(to_issues(findings), indent=2, ensure_ascii=False))
    return 1 if findings else 0


if __name__ == "__main__":
    sys.exit(main())
