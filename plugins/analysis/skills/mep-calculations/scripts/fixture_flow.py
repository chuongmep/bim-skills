# /// script
# requires-python = ">=3.10"
# ///
"""Design wastewater flow per drainage section from discharge units (EN 12056-2 method).

Input CSV, one row per fixture group on a section (``section`` and ``parent`` describe the
tree from the branches down to the drain; a section that only collects others needs one
row with an empty fixture)::

    section,parent,fixture,count,du,continuous_l_s
    B1,S1,WC 6 l,4,2.0,
    B1,S1,Washbasin,4,0.5,
    B2,S1,Shower,2,0.6,
    S1,,,,,0.3

* ``du``: discharge unit of ONE fixture in l/s, from the system type table of the standard
  the project uses (the script carries no table: the values depend on the system type).
* A row with a ``count`` or ``du`` needs a ``fixture`` name: without one it is an input error, not
  a row to skip.
* ``continuous_l_s`` (optional): continuous or pumped flow added to the section.

Each section sums the units of its own rows and of every section upstream of it. The
design flow is ``Q_ww = K * sqrt(sum DU)``, but never less than the largest single
fixture DU upstream (one appliance alone still has to flow), plus the continuous flows
upstream. ``--k`` is the frequency factor of the building use (the standard gives about
0.5 for dwellings and offices up to 1.2 for special uses; take the value the project's
criteria sheet states). Rainwater on combined systems is not included: add it as a
continuous flow or size it separately.

Examples::

    uv run scripts/fixture_flow.py fixtures.csv --k 0.5
    uv run scripts/fixture_flow.py fixtures.csv --k 0.7 --format json

Exit codes: 0 computed, 2 usage or input error (unknown parent, loop, bad number).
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


def read_text(path: Path) -> str:
    raw = path.read_bytes()
    if raw.startswith((b"\xff\xfe", b"\xfe\xff")):
        text = raw.decode("utf-16")
    else:
        try:
            text = raw.decode("utf-8-sig")
        except UnicodeDecodeError:
            try:
                text = raw.decode("cp1252")
            except UnicodeDecodeError:
                raise ValueError(f"{path.name}: cannot decode (use UTF-8)") from None
    return unicodedata.normalize("NFC", text)


def num(row: dict, key: str, line: int, default: float | None = None) -> float:
    value = (row.get(key) or "").strip()
    if not value:
        if default is None:
            raise ValueError(f"line {line}: {key} is required")
        return default
    try:
        x = float(value)
    except ValueError:
        raise ValueError(f"line {line}: {key} must be a number") from None
    if not math.isfinite(x):
        raise ValueError(f"line {line}: {key} must be a finite number")
    if x < 0:
        raise ValueError(f"line {line}: {key} must not be negative")
    return x


def load(path: Path) -> dict[str, dict]:
    rows = list(csv.DictReader(io.StringIO(read_text(path))))
    if not rows or not {"section", "parent"} <= set(rows[0]):
        raise ValueError("CSV needs the columns section,parent,fixture,count,du[,continuous_l_s]")
    sections: dict[str, dict] = {}
    for n, row in enumerate(rows, start=2):
        name = (row.get("section") or "").strip()
        if not name:
            raise ValueError(f"line {n}: section is empty")
        sec = sections.setdefault(
            name, {"parent": None, "du": 0.0, "max_du": 0.0, "continuous": 0.0, "fixtures": 0}
        )
        parent = (row.get("parent") or "").strip() or None
        if sec["parent"] is not None and parent is not None and parent != sec["parent"]:
            raise ValueError(f"line {n}: section {name} has two parents ({sec['parent']}, {parent})")
        sec["parent"] = sec["parent"] or parent
        if (row.get("fixture") or "").strip():
            count, du = num(row, "count", n, 1.0), num(row, "du", n)
            sec["du"] += count * du
            sec["fixtures"] += int(count)
            if count > 0:
                sec["max_du"] = max(sec["max_du"], du)
        elif any((row.get(key) or "").strip() for key in ("count", "du")):
            raise ValueError(f"line {n}: count or du given without a fixture name")
        sec["continuous"] += num(row, "continuous_l_s", n, 0.0)
    for name, sec in sections.items():
        if sec["parent"] is not None and sec["parent"] not in sections:
            raise ValueError(f"section {name}: parent {sec['parent']} is not a section of the file")
    return sections


def accumulate(sections: dict[str, dict], k: float) -> list[dict]:
    totals = {name: {"du": 0.0, "max_du": 0.0, "continuous": 0.0, "fixtures": 0} for name in sections}
    for name, sec in sections.items():
        seen, node = set(), name
        while node is not None:
            if node in seen:
                raise ValueError(f"loop in the section tree at {node}")
            seen.add(node)
            t = totals[node]
            t["du"] += sec["du"]
            t["max_du"] = max(t["max_du"], sec["max_du"])
            t["continuous"] += sec["continuous"]
            t["fixtures"] += sec["fixtures"]
            node = sections[node]["parent"]
    out = []
    for name in sorted(sections):
        t = totals[name]
        q_ww = k * math.sqrt(t["du"])
        governs = "largest DU" if t["max_du"] > q_ww else "K*sqrt(DU)"
        q = max(q_ww, t["max_du"]) + t["continuous"]
        out.append(
            {
                "section": name,
                "parent": sections[name]["parent"],
                "fixtures": t["fixtures"],
                "sum_du": round(t["du"], 3),
                "largest_du": round(t["max_du"], 3),
                "q_ww_l_s": round(q_ww, 3),
                "continuous_l_s": round(t["continuous"], 3),
                "design_flow_l_s": round(q, 3),
                "governs": governs if t["du"] else "continuous only",
            }
        )
    return out


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument(
        "csv", type=Path, help="fixtures CSV: section,parent,fixture,count,du[,continuous_l_s]"
    )
    parser.add_argument("--k", type=float, required=True, help="frequency factor K of the building use")
    parser.add_argument("--format", choices=["table", "json", "csv"], default="table")
    args = parser.parse_args(argv)
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    try:
        if not args.csv.is_file():
            raise ValueError(f"{args.csv} not found")
        if not 0 < args.k <= 2:
            raise ValueError("--k must be between 0 and 2 (the standard's values are 0.5 to 1.2)")
        results = accumulate(load(args.csv), args.k)
    except (OSError, ValueError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    if args.format == "json":
        print(json.dumps({"k": args.k, "sections": results}, indent=2))
    elif args.format == "csv":
        writer = csv.DictWriter(sys.stdout, fieldnames=list(results[0]), lineterminator="\n")
        writer.writeheader()
        writer.writerows(results)
    else:
        for r in results:
            print(
                f"{r['section']}: sum DU {r['sum_du']}, Q {r['design_flow_l_s']} l/s"
                f" ({r['governs']}; continuous {r['continuous_l_s']})"
            )
    return 0


if __name__ == "__main__":
    sys.exit(main())
