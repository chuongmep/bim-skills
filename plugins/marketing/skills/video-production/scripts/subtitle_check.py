# /// script
# requires-python = ">=3.10"
# dependencies = []
# ///
"""Check SRT or WebVTT subtitles against readable-caption rules.

Checks every cue: number of lines (default <= 2), characters per line (default <= 42),
display time (default 5/6 s to 7 s), reading speed in characters per second (default
<= 17, a conservative value for marketing video; Netflix's English guide allows 20 for
adult and 17 for children's programmes), overlap with the next cue, gaps between 0 and
2 frames (flicker; back-to-back cues with no gap are not flagged, although Netflix asks for
at least 2 frames everywhere), empty cues, timing lines that cannot be read, text outside any
cue, and optional glossary terms written the wrong way. The line and speed defaults are for
Latin script; Chinese, Japanese or Korean text checked with them gives a warning on stderr.
Character counts ignore
formatting tags (<i>, {\\an8}) and count user-perceived characters after Unicode NFC.

Glossary CSV: columns ``term`` (the right spelling) and optional ``variants`` (wrong
spellings separated by ``|``). A term written in another letter case is also flagged.

Input: UTF-8 (with or without BOM), UTF-16 with BOM or cp1252. Exit codes: 0 no issues,
1 issues found, 2 usage or input error.

Examples:
    uv run scripts/subtitle_check.py talk.srt
    uv run scripts/subtitle_check.py talk.vtt --max-cps 13 --fps 25 --glossary terms.csv
    uv run scripts/subtitle_check.py talk.srt --format json > issues.json
"""

from __future__ import annotations

import argparse
import codecs
import csv
import hashlib
import io
import json
import re
import sys
import unicodedata
from datetime import datetime, timezone
from pathlib import Path

TIME = re.compile(
    r"\s*(?:(\d+):)?([0-5]?\d):([0-5]\d)[,.](\d{1,3})\s*-->"
    r"\s*(?:(\d+):)?([0-5]?\d):([0-5]\d)[,.](\d{1,3})(?!\d)"
)
TIME_LIKE = re.compile(r"\s*\d[\d:.,]*\s*-->")
VTT_BLOCK = re.compile(r"(WEBVTT|NOTE|STYLE|REGION)(\s|$)")
CJK = re.compile(r"[\u3040-\u30ff\u3400-\u9fff\uac00-\ud7af]")
TAG = re.compile(r"<[^>]*>|\{\\[^}]*\}")


def decode(data: bytes) -> str:
    if data.startswith((codecs.BOM_UTF16_LE, codecs.BOM_UTF16_BE)):
        text = data.decode("utf-16")
    else:
        try:
            text = data.decode("utf-8-sig")
        except UnicodeDecodeError:
            text = data.decode("cp1252")
    return unicodedata.normalize("NFC", text.replace("\r\n", "\n").replace("\r", "\n"))


def visible_length(text: str) -> int:
    """User-perceived characters (combining marks, ZWJ sequences and modifiers count once)."""
    count, joined = 0, False
    for char in text:
        code = ord(char)
        if code == 0x200D:
            joined = True
            continue
        if unicodedata.combining(char) or 0xFE00 <= code <= 0xFE0F or 0x1F3FB <= code <= 0x1F3FF:
            continue
        if joined:
            joined = False
            continue
        count += 1
    return count


def seconds(h: str | None, m: str, s: str, ms: str) -> float:
    return int(h or 0) * 3600 + int(m) * 60 + int(s) + int(ms.ljust(3, "0")) / 1000


def parse(text: str) -> list[dict]:
    """Cues as {index, start, end, lines, problems}; works for SRT and WebVTT.

    A cue whose timing line cannot be read has start and end None. ``problems`` lists
    (check, message) pairs for text that a player would drop or show in the wrong place.
    """
    cues: list[dict] = []
    for block in re.split(r"\n\s*\n", text.strip()):
        lines = block.split("\n")
        timing = next((i for i, line in enumerate(lines) if TIME.match(line)), None)
        problems: list[tuple[str, str]] = []
        start = end = None
        if timing is not None:
            g = TIME.match(lines[timing]).groups()
            start, end = seconds(*g[:4]), seconds(*g[4:])
        elif VTT_BLOCK.match(block):
            continue
        else:
            timing = next((i for i, line in enumerate(lines) if "-->" in line), None)
            if timing is None:
                if cues:
                    message = f"text after a blank line belongs to no cue: {lines[0][:40]!r}"
                    cues[-1]["problems"].append(("stray-text", message))
                continue
            problems.append(("bad-timing", f"cannot read the timing line {lines[timing].strip()[:60]!r}"))
        rest = lines[timing + 1 :]
        for line in rest:
            if TIME_LIKE.match(line):
                message = f"timing line inside the text (blank line missing): {line.strip()[:60]!r}"
                problems.append(("bad-timing", message))
        cues.append(
            {
                "index": len(cues) + 1,
                "start": start,
                "end": end,
                "lines": [TAG.sub("", line).strip() for line in rest if line.strip()],
                "problems": problems,
            }
        )
    return cues


def read_glossary(path: Path) -> list[tuple[str, list[str]]]:
    reader = csv.DictReader(io.StringIO(decode(path.read_bytes()), newline=""))
    if "term" not in (reader.fieldnames or []):
        raise ValueError(f"{path} needs a 'term' column")
    terms = []
    for row in reader:
        term = (row.get("term") or "").strip()
        if term:
            variants = [v.strip() for v in (row.get("variants") or "").split("|") if v.strip()]
            terms.append((term, variants))
    if not terms:
        raise ValueError(f"{path} has no terms")
    return terms


def stamp(value: float | None) -> str:
    if value is None:
        return "--:--:--.---"
    h, rest = divmod(value, 3600)
    m, s = divmod(rest, 60)
    return f"{int(h):02d}:{int(m):02d}:{s:06.3f}"


def check(cues: list[dict], args: argparse.Namespace, glossary: list[tuple[str, list[str]]]) -> list[dict]:
    found: list[dict] = []

    def add(cue: dict, name: str, severity: str, message: str) -> None:
        found.append(
            {
                "cue": cue["index"],
                "start": cue["start"],
                "check": name,
                "severity": severity,
                "message": message,
            }
        )

    frame = 1 / args.fps
    for n, cue in enumerate(cues):
        text = " ".join(cue["lines"])
        for name, message in cue["problems"]:
            add(cue, name, "major" if name == "bad-timing" else "minor", message)
        if not cue["lines"]:
            add(cue, "empty", "minor", "cue has no text")
        if len(cue["lines"]) > args.max_lines:
            add(cue, "lines", "major", f"{len(cue['lines'])} lines (max {args.max_lines})")
        for line in cue["lines"]:
            if visible_length(line) > args.max_cpl:
                add(
                    cue,
                    "cpl",
                    "major",
                    f"{visible_length(line)} characters in a line (max {args.max_cpl})",
                )
                break
        for term, variants in glossary:
            for wrong in [*variants, term]:
                pattern = re.compile(rf"(?<!\w){re.escape(wrong)}(?!\w)", re.IGNORECASE)
                hits = [m.group(0) for m in pattern.finditer(text) if m.group(0) != term]
                if hits:
                    add(cue, "glossary", "minor", f"{hits[0]!r} should be {term!r}")
                    break
        if cue["start"] is None:
            continue
        duration = cue["end"] - cue["start"]
        if duration <= 0:
            add(cue, "timing", "major", "end time is not after start time")
            continue
        if duration < args.min_duration:
            add(cue, "short", "minor", f"on screen {duration:.2f} s (min {args.min_duration:g} s)")
        if duration > args.max_duration:
            add(cue, "long", "minor", f"on screen {duration:.2f} s (max {args.max_duration:g} s)")
        cps = visible_length(text) / duration
        if cps > args.max_cps:
            add(cue, "cps", "major", f"reading speed {cps:.1f} characters/s (max {args.max_cps:g})")
        if n + 1 < len(cues) and cues[n + 1]["start"] is not None:
            gap = cues[n + 1]["start"] - cue["end"]
            if gap < -0.0005:
                add(cue, "overlap", "major", f"overlaps the next cue by {-gap:.3f} s")
            elif 0.0005 < gap < 2 * frame:
                add(
                    cue,
                    "gap",
                    "minor",
                    f"gap of {gap:.3f} s to the next cue (< 2 frames at {args.fps:g} fps)",
                )
    return found


def to_issues(findings: list[dict], source: str) -> dict:
    issues = []
    for number, item in enumerate(findings, start=1):
        place = f"cue {item['cue']}" if item["start"] is None else f"{item['start']:.3f}"
        issues.append(
            {
                "id": f"SUB-{number:04d}",
                "title": f"Cue {item['cue']} at {stamp(item['start'])}: {item['check']}",
                "description": item["message"],
                "category": "other",
                "severity": item["severity"],
                "status": "open",
                "elements": [],
                "labels": ["subtitles"],
                "assigned_to": None,
                "data": {
                    "key": hashlib.sha1(f"{item['check']}|{source}|{place}".encode()).hexdigest()[:12],
                    "file": source,
                    "cue": item["cue"],
                },
            }
        )
    return {
        "schema": "bim-skills/issues@1",
        "source": "marketing/video-production/subtitle_check",
        "generated": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "models": [source],
        "issues": issues,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument("subtitles", type=Path, help=".srt or .vtt file")
    parser.add_argument("--max-lines", type=int, default=2, help="lines per cue (default 2)")
    parser.add_argument("--max-cpl", type=int, default=42, help="characters per line (default 42)")
    parser.add_argument("--max-cps", type=float, default=17, help="characters per second (default 17)")
    parser.add_argument(
        "--min-duration", type=float, default=0.833, help="seconds on screen (default 0.833 = 5/6 s)"
    )
    parser.add_argument("--max-duration", type=float, default=7.0, help="seconds on screen (default 7)")
    parser.add_argument("--fps", type=float, default=25, help="frame rate for the gap check (default 25)")
    parser.add_argument("--glossary", type=Path, help="CSV with term and optional variants columns")
    parser.add_argument("--format", choices=["table", "json"], default="table", help="output format")
    args = parser.parse_args(argv)
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    if args.fps <= 0:
        print("error: --fps must be positive", file=sys.stderr)
        return 2
    try:
        cues = parse(decode(args.subtitles.read_bytes()))
        glossary = read_glossary(args.glossary) if args.glossary else []
    except (OSError, UnicodeDecodeError, csv.Error, ValueError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    latin = args.max_cpl == 42 or args.max_cps == 17
    if latin and sum(bool(CJK.search(" ".join(cue["lines"]))) for cue in cues) * 2 > len(cues):
        print(
            "warning: the default limits are for Latin script; set --max-cpl and --max-cps for this "
            "language (Netflix Simplified Chinese: 16 and 9)",
            file=sys.stderr,
        )
    if not cues:
        print(f"error: no subtitle cues found in {args.subtitles}", file=sys.stderr)
        return 2
    findings = check(cues, args, glossary)
    if args.format == "json":
        print(json.dumps(to_issues(findings, args.subtitles.name), indent=2, ensure_ascii=False))
    else:
        for item in findings:
            print(
                f"cue {item['cue']:>4} {stamp(item['start'])} [{item['severity']}] "
                f"{item['check']}: {item['message']}"
            )
        print(f"{len(cues)} cues, {len(findings)} issue(s)")
    return 1 if findings else 0


if __name__ == "__main__":
    sys.exit(main())
