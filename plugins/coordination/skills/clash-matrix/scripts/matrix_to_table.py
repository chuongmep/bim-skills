# /// script
# requires-python = ">=3.10"
# dependencies = []
# ///
"""Print a clash-config JSON (clash-matrix.json) as a Markdown table for the BEP.

The config stays the source of truth: generate the BEP table from it instead of keeping
two copies in sync by hand. One row per test: number and name, type (H = hard with its
tolerance, C = clearance with its gap, S = duplicates self-check), set A, set B, model
globs and IFC schemas, severity and whether it is enabled.

Examples::

    uv run scripts/matrix_to_table.py assets/clash-matrix.json
    uv run scripts/matrix_to_table.py assets/clash-matrix.json --enabled-only > bep-clash-tests.md

Exit codes: 0 table printed, 2 usage or input error.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any


def cell_value(test: dict[str, Any], defaults: dict[str, Any]) -> str:
    merged = {**defaults, **test}
    mode = merged.get("mode", "intersection")
    if mode == "duplicates":
        return f"S {float(merged.get('dup_tolerance', 0.001)) * 1000:g}"
    if mode == "clearance":
        return f"C {float(merged.get('clearance', 0.05)) * 1000:g}"
    return f"H {float(merged.get('tolerance', 0.01)) * 1000:g}"


def side(raw: Any) -> tuple[str, str]:
    if raw is None:
        return "(A against itself)", ""
    if isinstance(raw, str):
        return raw, ""
    limits = []
    for key in ("models", "schemas"):
        value = raw.get(key) or []
        limits += [value] if isinstance(value, str) else [str(v) for v in value]
    return str(raw.get("query") or "IfcElement"), ", ".join(limits)


def to_markdown(config: dict[str, Any], enabled_only: bool) -> str:
    defaults = config.get("defaults", {})
    rows = []
    for test in sorted(config["tests"], key=lambda t: str(t.get("name", ""))):
        enabled = test.get("enabled", True) is not False
        if enabled_only and not enabled:
            continue
        a, a_models = side(test.get("a"))
        b, b_models = side(test.get("b"))
        models = " / ".join(x for x in (a_models, b_models) if x) or "all"
        cells = [
            str(test.get("name", "")),
            cell_value(test, defaults),
            a,
            b,
            models,
            str(test.get("severity", "")),
            "yes" if enabled else "no",
        ]
        rows.append("| " + " | ".join(c.replace("|", "\\|") for c in cells) + " |")
    head = [
        "Values in mm. H = hard (tolerance), C = clearance (gap), S = duplicates self-check.",
        "",
        "| Test | Type | Set A | Set B | Models | Severity | Enabled |",
        "|---|---|---|---|---|---|---|",
    ]
    return "\n".join(head + rows)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument("config", type=Path, help="clash-config JSON (bim-skills/clash-config@1)")
    parser.add_argument("--enabled-only", action="store_true", help="leave out tests with enabled false")
    args = parser.parse_args(argv)
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    try:
        config = json.loads(args.config.read_bytes())
    except (OSError, ValueError) as exc:
        print(f"error: cannot read {args.config}: {exc}", file=sys.stderr)
        return 2
    if not isinstance(config, dict) or not isinstance(config.get("tests"), list) or not config["tests"]:
        print(f"error: {args.config}: expected an object with a non-empty 'tests' list", file=sys.stderr)
        return 2
    try:
        text = to_markdown(config, args.enabled_only)
    except (AttributeError, TypeError, ValueError) as exc:
        print(f"error: {args.config}: malformed test ({exc})", file=sys.stderr)
        return 2
    print(text)
    return 0


if __name__ == "__main__":
    sys.exit(main())
