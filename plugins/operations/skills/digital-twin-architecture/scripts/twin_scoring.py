# /// script
# requires-python = ">=3.10"
# dependencies = []
# ///
"""Rank digital twin platforms from a filled-in weighted scoring matrix, with a sensitivity check.

Input: a CSV shaped like ``assets/platform-scoring.csv``: ``criterion``, ``weight_percent``,
``must`` (yes/no) and one ``<platform>_score`` column per platform (scores 1-5).

* Weights must add up to 100 and every score must be 1-5 (else exit 2: fix the matrix).
* A platform that scores below ``--must-threshold`` (default 3) on a ``must`` criterion is
  ruled out, whatever its total.
* Weighted score = sum(weight x score) / 100, on the 1-5 scale.
* Sensitivity: each criterion's weight is moved by +/- ``--swing`` percentage points
  (default 5; the other weights rescaled to keep 100) and the leader recomputed. A leader
  that changes under such a small swing means the matrix does not decide: the PoC must.

Examples::

    uv run scripts/twin_scoring.py scoring.csv
    uv run scripts/twin_scoring.py scoring.csv --must-threshold 4 --swing 10 --format json

Exit codes: 0 one leader, stable under the swing; 1 every platform ruled out, a tie, or a
leader that changes under the swing; 2 usage or input error.
"""

from __future__ import annotations

import argparse
import csv
import io
import json
import math
import sys
import unicodedata
from pathlib import Path


class InputError(Exception):
    """Invalid matrix (exit code 2)."""


def read_text_any(path: Path) -> str:
    data = path.read_bytes()
    encodings = ["utf-16"] if data.startswith((b"\xff\xfe", b"\xfe\xff")) else ["utf-8-sig", "cp1252"]
    for encoding in encodings:
        try:
            return unicodedata.normalize("NFC", data.decode(encoding))
        except UnicodeError:
            continue
    raise InputError(f"cannot decode {path}: save it as UTF-8")


def load(path: Path) -> tuple[list[dict], list[str]]:
    reader = csv.DictReader(io.StringIO(read_text_any(path), newline=""))
    columns = reader.fieldnames or []
    platforms = [c[: -len("_score")] for c in columns if c.endswith("_score")]
    missing = {"criterion", "weight_percent", "must"} - set(columns)
    if missing or not platforms:
        raise InputError(f"needs columns criterion, weight_percent, must and <platform>_score ({path})")
    criteria = []
    for row in reader:
        if not (row.get("criterion") or "").strip():
            continue
        name = row["criterion"].strip()
        try:
            weight = float(row["weight_percent"])
            if not math.isfinite(weight):
                raise ValueError
        except (TypeError, ValueError):
            raise InputError(f"{name}: weight {row['weight_percent']!r} is not a number") from None
        scores = {}
        for p in platforms:
            raw = (row.get(f"{p}_score") or "").strip()
            try:
                scores[p] = float(raw)
            except ValueError:
                raise InputError(f"{name}: {p} score {raw!r} is missing or not a number") from None
            if not 1 <= scores[p] <= 5:
                raise InputError(f"{name}: {p} score {scores[p]} is outside 1-5")
        label = (row.get("must") or "").strip().lower()
        if label not in ("yes", "y", "true", "1", "no", "n", "false", "0", ""):
            raise InputError(f"{name}: must is {row['must']!r}, expected yes or no")
        must = label in ("yes", "y", "true", "1")
        criteria.append({"criterion": name, "weight": weight, "must": must, "scores": scores})
    if not criteria:
        raise InputError(f"{path} has no criteria")
    total = sum(c["weight"] for c in criteria)
    if abs(total - 100) > 0.01:
        raise InputError(f"weights add up to {total:g}, not 100")
    if any(c["weight"] < 0 for c in criteria):
        raise InputError("weights must not be negative")
    return criteria, platforms


def totals(criteria: list[dict], platforms: list[str], weights: list[float]) -> dict[str, float]:
    return {
        p: sum(w * c["scores"][p] for c, w in zip(criteria, weights, strict=True)) / 100 for p in platforms
    }


def leader(scores: dict[str, float], eligible: list[str]) -> str | None:
    ranked = sorted(eligible, key=lambda p: -scores[p])
    if not ranked:
        return None
    if len(ranked) > 1 and abs(scores[ranked[0]] - scores[ranked[1]]) < 1e-9:
        return None  # tie
    return ranked[0]


def evaluate(criteria: list[dict], platforms: list[str], threshold: float, swing: float) -> dict:
    ruled_out = {
        p: [c["criterion"] for c in criteria if c["must"] and c["scores"][p] < threshold] for p in platforms
    }
    eligible = [p for p in platforms if not ruled_out[p]]
    base = [c["weight"] for c in criteria]
    scores = totals(criteria, platforms, base)
    first = leader(scores, eligible)
    flips = []
    for i, c in enumerate(criteria):
        for delta in (-swing, swing):
            new = min(100.0, max(0.0, base[i] + delta))
            rest = 100 - base[i]
            weights = [new if j == i else (w * (100 - new) / rest if rest else 0) for j, w in enumerate(base)]
            other = leader(totals(criteria, platforms, weights), eligible)
            if other != first:
                flips.append({"criterion": c["criterion"], "weight": round(new, 1), "leader": other})
    return {
        "scores": {p: round(scores[p], 3) for p in sorted(platforms, key=lambda p: -scores[p])},
        "ruled_out": {p: v for p, v in ruled_out.items() if v},
        "leader": first,
        "stable": not flips,
        "flips": flips,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("matrix", type=Path, help="filled-in scoring CSV")
    parser.add_argument(
        "--must-threshold", type=float, default=3.0, help="minimum score on a must (default 3)"
    )
    parser.add_argument("--swing", type=float, default=5.0, help="weight swing in points (default 5)")
    parser.add_argument("--format", choices=["table", "json"], default="table")
    args = parser.parse_args(argv)
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    if not 1 <= args.must_threshold <= 5 or not 0 < args.swing < 100:
        print("error: --must-threshold must be 1-5 and --swing between 0 and 100", file=sys.stderr)
        return 2
    try:
        criteria, platforms = load(args.matrix)
    except (OSError, csv.Error, InputError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    result = evaluate(criteria, platforms, args.must_threshold, args.swing)
    if args.format == "json":
        print(json.dumps(result, indent=2, ensure_ascii=False))
    else:
        for p, s in result["scores"].items():
            out = result["ruled_out"].get(p)
            note = f"  ruled out: {', '.join(out)} below {args.must_threshold:g}" if out else ""
            print(f"{p:<20} {s:5.2f}{note}")
        print(f"leader: {result['leader'] or 'none (all ruled out or a tie)'}")
        if result["flips"]:
            print(f"not stable under +/-{args.swing:g} points:")
            for f in result["flips"]:
                print(f"  {f['criterion']} at {f['weight']:g} %: leader {f['leader'] or 'tie'}")
    return 0 if result["leader"] and result["stable"] else 1


if __name__ == "__main__":
    sys.exit(main())
