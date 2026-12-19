# /// script
# requires-python = ">=3.10"
# dependencies = ["matplotlib>=3.8"]
# ///
"""Find the Pareto front of a design-study run log (CSV) and mark infeasible runs.

The run log has one row per evaluated option, for example the columns of
``assets/run_log_template.csv``: ``run_id, seed, p_..., m_..., feasible, geometry_ref``.
Name each objective with ``--min COLUMN`` or ``--max COLUMN`` (at least two). A run is on
the front when no other feasible run is at least as good on every objective and better
on one. Rows whose ``--feasible-column`` is false/0/no are never on the front and are
reported as infeasible, not dropped. Rows with an empty, non-numeric, ``nan`` or infinite
objective (a solver run that failed), or with a feasible value that is neither true nor
false, are reported as unusable and left out.

    uv run scripts/pareto.py runs.csv --max m_daylit_area_m2 --min m_facade_area_m2
    uv run scripts/pareto.py runs.csv --max m_daylit --min m_cost --format csv > ranked.csv
    uv run scripts/pareto.py runs.csv --max m_daylit --min m_cost --plot front.png

Output adds ``front`` (1 = non-dominated, 2 = next layer, ...; empty when infeasible) to
every row. ``--plot`` draws the first two objectives (matplotlib, PNG).

Exit codes: 0 front found, 1 no feasible run or unusable rows, 2 usage or input error.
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

FALSE = {"false", "f", "0", "0.0", "no", "n", "infeasible"}
TRUE = {"true", "t", "1", "1.0", "yes", "y", "ok", "feasible", ""}  # an empty cell counts as feasible


def _read_text(path: Path) -> str:
    raw = path.read_bytes()
    if raw.startswith((b"\xff\xfe", b"\xfe\xff")):
        text = raw.decode("utf-16")
    else:
        try:
            text = raw.decode("utf-8-sig")
        except UnicodeDecodeError:
            text = raw.decode("cp1252")
    return unicodedata.normalize("NFC", text)


def dominates(a: list[float], b: list[float]) -> bool:
    """a dominates b; values are already oriented so that smaller is better."""
    return all(x <= y for x, y in zip(a, b, strict=True)) and any(x < y for x, y in zip(a, b, strict=True))


def fronts(points: dict[int, list[float]]) -> dict[int, int]:
    remaining = dict(points)
    layer, result = 1, {}
    while remaining:
        current = [
            i
            for i, p in remaining.items()
            if not any(dominates(q, p) for j, q in remaining.items() if j != i)
        ]
        for i in current:
            result[i] = layer
            del remaining[i]
        layer += 1
    return result


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description=__doc__.split("\n\n", 1)[0],
        epilog=__doc__.split("\n\n", 1)[1],
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument("runs", type=Path, help="run log CSV")
    parser.add_argument("--min", action="append", default=[], metavar="COLUMN", help="objective to minimise")
    parser.add_argument("--max", action="append", default=[], metavar="COLUMN", help="objective to maximise")
    parser.add_argument(
        "--feasible-column", default="feasible", help="column with true/false (default feasible)"
    )
    parser.add_argument("--id-column", default="run_id")
    parser.add_argument("--plot", type=Path, metavar="PNG", help="scatter of the first two objectives")
    parser.add_argument("--format", choices=["table", "json", "csv"], default="table")
    args = parser.parse_args(argv)
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    objectives = [(c, 1.0) for c in args.min] + [(c, -1.0) for c in args.max]
    if len(objectives) < 2:
        print("error: name at least two objectives with --min and/or --max", file=sys.stderr)
        return 2
    if not args.runs.is_file():
        print(f"error: {args.runs} is not an existing file", file=sys.stderr)
        return 2
    try:
        reader = csv.DictReader(io.StringIO(_read_text(args.runs)))
        rows = list(reader)
        fields = reader.fieldnames or []
    except (UnicodeDecodeError, csv.Error) as exc:
        print(f"error: cannot read {args.runs}: {exc}", file=sys.stderr)
        return 2
    missing = [c for c, _ in objectives if c not in fields]
    if missing:
        print(f"error: columns not in the run log: {', '.join(missing)}", file=sys.stderr)
        return 2
    has_feasible = args.feasible_column in fields
    if not has_feasible:
        print(f"warning: no '{args.feasible_column}' column; every run treated as feasible", file=sys.stderr)

    points: dict[int, list[float]] = {}
    infeasible, unusable = [], []
    for i, row in enumerate(rows):
        rid = row.get(args.id_column) or str(i + 1)
        state = (row.get(args.feasible_column) or "").strip().lower() if has_feasible else ""
        if state in FALSE:
            infeasible.append(rid)
            continue
        try:
            point = [float(row[c]) * sign for c, sign in objectives]
        except (TypeError, ValueError):
            point = [math.nan]
        if state in TRUE and all(math.isfinite(v) for v in point):
            points[i] = point
        else:
            unusable.append(rid)
    layers = fronts(points)
    for i, row in enumerate(rows):
        row["front"] = layers.get(i, "")
    front = [rows[i] for i, layer in layers.items() if layer == 1]
    info = {
        "runs": len(rows),
        "feasible": len(points),
        "infeasible": infeasible,
        "unusable": unusable,
        "objectives": [{"column": c, "goal": "min" if s > 0 else "max"} for c, s in objectives],
        "front": [{k: r.get(k) for k in [args.id_column, *(c for c, _ in objectives)]} for r in front],
    }
    if unusable:
        print(
            f"warning: {len(unusable)} row(s) with empty, non-numeric or infinite objectives, or an "
            f"unknown '{args.feasible_column}' value, left out: {', '.join(unusable[:10])}"
            f"{' ...' if len(unusable) > 10 else ''}",
            file=sys.stderr,
        )
    if args.plot:
        import matplotlib

        matplotlib.use("Agg")
        import matplotlib.pyplot as plt

        (cx, _), (cy, _) = objectives[0], objectives[1]
        fig, ax = plt.subplots(figsize=(6, 4.5))
        others = [rows[i] for i, layer in layers.items() if layer != 1]
        ax.scatter(
            [float(r[cx]) for r in others],
            [float(r[cy]) for r in others],
            s=12,
            c="#999999",
            label="dominated",
        )
        ax.scatter(
            [float(r[cx]) for r in front],
            [float(r[cy]) for r in front],
            s=24,
            c="#1f5fbf",
            label="Pareto front",
        )
        ax.set_xlabel(f"{cx} ({'min' if objectives[0][1] > 0 else 'max'})")
        ax.set_ylabel(f"{cy} ({'min' if objectives[1][1] > 0 else 'max'})")
        ax.legend(frameon=False)
        fig.tight_layout()
        fig.savefig(args.plot, dpi=150)
        plt.close(fig)
    if args.format == "json":
        print(json.dumps(info, indent=2, ensure_ascii=False))
    elif args.format == "csv":
        writer = csv.DictWriter(sys.stdout, fieldnames=[*fields, "front"], lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)
    else:
        print(
            f"Runs {info['runs']}, feasible {info['feasible']}, infeasible {len(infeasible)}, "
            f"unusable {len(unusable)}"
        )
        print(f"Pareto front ({len(front)}):")
        for r in info["front"]:
            print("  " + ", ".join(f"{k}={v}" for k, v in r.items()))
    return 0 if front and not unusable else 1


if __name__ == "__main__":
    sys.exit(main())
