# /// script
# requires-python = ">=3.10"
# dependencies = []
# ///
"""Merge task information delivery plans (TIDPs) into a master information delivery plan (MIDP).

Each TIDP is a CSV with at least ``container_name``, ``title``, ``task_team`` and
``planned_date`` (YYYY-MM-DD). See ``templates/tidp-template.csv`` for the full column set.

Checks performed:

* required columns present and filled
* container names match the naming pattern (``--name-pattern``)
* dates are valid ISO dates
* the same container name appears only once across all TIDPs
* deliverables are late: planned date passed and no actual date (``--as-of``, default today),
  or delivered after the planned date
* ``production_start`` (optional) is not after ``planned_date``
* predecessors reference containers that exist in the MIDP, are planned no later than
  their successors, and do not form a dependency cycle
* when the TIDPs use the ``stage`` column, every deliverable names its stage / milestone
* with ``--milestones milestones.csv`` (columns ``stage``, ``date`` and optional
  ``information_types``, ``;``-separated): milestones with no deliverables, deliverables
  planned after their milestone date, required information types missing at a milestone,
  and deliverables whose stage is not a known milestone

A CSV that already has a ``source_tidp`` column (an MIDP written by this script) is
skipped with a warning, so ``--output`` inside the TIDP folder does not double-count.

Examples::

    uv run scripts/build_midp.py tidp-arc.csv tidp-str.csv --output midp.csv
    uv run scripts/build_midp.py tidps/ --format md --as-of 2027-04-01
    uv run scripts/build_midp.py tidps/ --format json > midp-issues.json
    uv run scripts/build_midp.py tidps/ --milestones milestones.csv --format md

Exit codes: 0 no issues, 1 issues found, 2 usage or input error.
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import io
import json
import re
import sys
from datetime import date, datetime, timezone
from pathlib import Path
from typing import Any

REQUIRED = ["container_name", "title", "task_team", "planned_date"]
OPTIONAL = [
    "responsible",
    "stage",
    "information_type",
    "loin_ref",
    "suitability",
    "production_start",
    "actual_date",
    "predecessor",
    "notes",
]
# Seven hyphen-separated fields in the shape of the UK National Annex to ISO 19650-2.
DEFAULT_NAME_PATTERN = (
    r"^[A-Z0-9]{2,6}-[A-Z0-9]{3,6}-[A-Z0-9]{2}-[A-Z0-9]{2}-[A-Z0-9]{2}-[A-Z]{1,2}-[0-9]{4,6}$"
)


class InputError(ValueError):
    """Raised for unreadable or structurally wrong input."""


def collect_files(paths: list[Path]) -> list[Path]:
    files: list[Path] = []
    for path in paths:
        if path.is_dir():
            files.extend(sorted(path.glob("*.csv")))
        elif path.is_file():
            files.append(path)
        else:
            raise InputError(f"not found: {path}")
    if not files:
        raise InputError("no TIDP CSV files found")
    return files


def read_tidp(path: Path) -> list[dict[str, str]]:
    with path.open(encoding="utf-8-sig", newline="") as handle:
        reader = csv.DictReader(handle)
        header = [h.strip() for h in (reader.fieldnames or [])]
        if "source_tidp" in header:
            print(f"warning: skipping {path.name}: it is an MIDP written by this script", file=sys.stderr)
            return []
        missing = [c for c in REQUIRED if c not in header]
        if missing:
            raise InputError(f"{path.name}: missing required columns: {', '.join(missing)}")
        rows = []
        for line_no, row in enumerate(reader, start=2):
            if None in row:  # DictReader keeps surplus fields under the key None
                raise InputError(
                    f"{path.name} line {line_no}: {len(row[None])} more field(s) than the header "
                    "(an unquoted comma?)"
                )
            clean = {(k or "").strip(): (v or "").strip() for k, v in row.items()}
            if not any(clean.values()):
                continue
            clean["source_tidp"] = path.name
            clean["source_line"] = str(line_no)
            rows.append(clean)
        return rows


def read_milestones(path: Path) -> list[dict[str, Any]]:
    """Milestones CSV: stage, date (YYYY-MM-DD), optional information_types (``;``-separated)."""
    with path.open(encoding="utf-8-sig", newline="") as handle:
        reader = csv.DictReader(handle)
        header = [h.strip() for h in (reader.fieldnames or [])]
        missing = [c for c in ("stage", "date") if c not in header]
        if missing:
            raise InputError(f"{path.name}: missing required columns: {', '.join(missing)}")
        milestones = []
        for line_no, row in enumerate(reader, start=2):
            clean = {(k or "").strip(): (v or "").strip() for k, v in row.items() if k}
            if not any(clean.values()):
                continue
            when = parse_date(clean.get("date", ""))
            if not clean.get("stage") or when is None:
                raise InputError(f"{path.name} line {line_no}: needs a stage and a YYYY-MM-DD date")
            types = [t.strip() for t in clean.get("information_types", "").split(";") if t.strip()]
            milestones.append({"stage": clean["stage"], "date": when, "types": types})
    if not milestones:
        raise InputError(f"{path.name}: no milestones")
    return milestones


def check_milestones(
    rows: list[dict[str, str]], milestones: list[dict[str, Any]], issues: list[dict[str, Any]]
) -> None:
    """Append milestone issues: empty milestones, late deliverables, missing information types."""
    known = {m["stage"] for m in milestones}

    def add(row: dict[str, str] | None, severity: str, kind: str, title: str, description: str) -> None:
        name = row.get("container_name", "") if row else ""
        issues.append(
            {
                "id": f"MIDP-{len(issues) + 1:04d}",
                "title": title,
                "description": description,
                "category": "data",
                "severity": severity,
                "status": "open",
                "elements": [],
                "labels": [row["task_team"]] if row and row.get("task_team") else [],
                "assigned_to": (row.get("responsible") or None) if row else None,
                "data": {
                    "key": issue_key(kind, name or title),
                    "container_name": name,
                    "source": f"{row['source_tidp']}:{row['source_line']}" if row else "milestones",
                },
            }
        )

    for milestone in milestones:
        stage, due = milestone["stage"], milestone["date"]
        planned_rows = [r for r in rows if r.get("stage") == stage]
        if not planned_rows:
            add(
                None,
                "major",
                "empty-milestone",
                f"Empty milestone: {stage}",
                f"no deliverable planned for {due}",
            )
            continue
        for row in planned_rows:
            planned = parse_date(row.get("planned_date", ""))
            if planned and planned > due:
                add(
                    row,
                    "major",
                    "after-milestone",
                    f"Planned after milestone {stage}: {row.get('container_name', '')}",
                    f"{row['source_tidp']} line {row['source_line']}: planned {planned}, milestone {due}",
                )
        present = {r.get("information_type", "") for r in planned_rows}
        for info_type in milestone["types"]:
            if info_type not in present:
                add(
                    None,
                    "major",
                    "missing-type",
                    f"Milestone {stage} lacks {info_type}",
                    f"no deliverable with information_type '{info_type}' at {due}",
                )
    for row in rows:
        if row.get("stage") and row["stage"] not in known:
            add(
                row,
                "minor",
                "unknown-stage",
                f"Unknown milestone {row['stage']}: {row.get('container_name', '')}",
                f"{row['source_tidp']} line {row['source_line']}: stage not in the milestones file",
            )


def issue_key(kind: str, subject: str) -> str:
    """Stable identity of a finding across runs (conventions section 4)."""
    return hashlib.sha1(f"{kind}|{subject}".encode()).hexdigest()[:12]


def parse_date(value: str) -> date | None:
    try:
        return date.fromisoformat(value)
    except ValueError:
        return None


def check(rows: list[dict[str, str]], name_pattern: str, as_of: date) -> list[dict[str, Any]]:
    """Return issues in the bim-skills issues format (without the envelope)."""
    issues: list[dict[str, Any]] = []
    pattern = re.compile(name_pattern)

    def add(row: dict[str, str], category: str, severity: str, title: str, description: str) -> None:
        issues.append(
            {
                "id": f"MIDP-{len(issues) + 1:04d}",
                "title": title,
                "description": description,
                "category": category,
                "severity": severity,
                "status": "open",
                "elements": [],
                "labels": [row.get("task_team", "")] if row.get("task_team") else [],
                "assigned_to": row.get("responsible") or None,
                "data": {
                    # The check (title) plus TIDP file and container name; the line number
                    # is used only for rows without a name, because lines move.
                    "key": issue_key(
                        title,
                        f"{row['source_tidp']}|{row.get('container_name') or 'line ' + row['source_line']}",
                    ),
                    "container_name": row.get("container_name", ""),
                    "source": f"{row['source_tidp']}:{row['source_line']}",
                },
            }
        )

    seen: dict[str, dict[str, str]] = {}
    for row in rows:
        name = row.get("container_name", "")
        where = f"{row['source_tidp']} line {row['source_line']}"
        for column in REQUIRED:
            if not row.get(column):
                add(
                    row, "data", "major", f"Missing {column}", f"{where}: required column '{column}' is empty"
                )
        if name and not pattern.match(name):
            add(
                row,
                "naming",
                "major",
                f"Invalid container name {name}",
                f"{where}: does not match {name_pattern}",
            )
        if name:
            if name in seen:
                first = seen[name]
                add(
                    row,
                    "data",
                    "major",
                    f"Duplicate container {name}",
                    f"{where}: already planned in {first['source_tidp']} line {first['source_line']}",
                )
            else:
                seen[name] = row

        planned_raw, actual_raw = row.get("planned_date", ""), row.get("actual_date", "")
        planned = parse_date(planned_raw) if planned_raw else None
        actual = parse_date(actual_raw) if actual_raw else None
        if planned_raw and planned is None:
            add(row, "data", "major", f"Invalid planned_date '{planned_raw}'", f"{where}: use YYYY-MM-DD")
        if actual_raw and actual is None:
            add(row, "data", "major", f"Invalid actual_date '{actual_raw}'", f"{where}: use YYYY-MM-DD")
        start_raw = row.get("production_start", "")
        start = parse_date(start_raw) if start_raw else None
        if start_raw and start is None:
            add(row, "data", "major", f"Invalid production_start '{start_raw}'", f"{where}: use YYYY-MM-DD")
        if start and planned and start > planned:
            add(
                row,
                "data",
                "major",
                f"Production starts after delivery: {name}",
                f"{where}: production_start {start} is after planned_date {planned}",
            )
        if planned and not actual_raw and planned < as_of:
            days = (as_of - planned).days
            add(row, "other", "major", f"Late: {name}", f"{where}: planned {planned}, {days} day(s) overdue")
        if planned and actual and actual > planned:
            days = (actual - planned).days
            add(
                row,
                "other",
                "minor",
                f"Delivered late: {name}",
                f"{where}: delivered {actual}, {days} day(s) late",
            )

    uses_stage = any(row.get("stage") for row in rows)
    graph: dict[str, list[str]] = {}
    for row in rows:
        where = f"{row['source_tidp']} line {row['source_line']}"
        name = row.get("container_name", "")
        if uses_stage and not row.get("stage"):
            add(row, "data", "minor", f"No milestone: {name}", f"{where}: 'stage' is empty")
        planned = parse_date(row.get("planned_date", ""))
        for predecessor in predecessors(row):
            if predecessor not in seen:
                add(
                    row,
                    "data",
                    "minor",
                    f"Unknown predecessor {predecessor}",
                    f"{where}: predecessor not found in any TIDP",
                )
                continue
            graph.setdefault(name, []).append(predecessor)
            before = parse_date(seen[predecessor].get("planned_date", ""))
            if planned and before and before > planned:
                add(
                    row,
                    "data",
                    "major",
                    f"Predecessor planned after successor: {name}",
                    f"{where}: {predecessor} is planned {before}, after this container ({planned})",
                )
    for cycle in find_cycles(graph):
        add(
            seen[cycle[0]],
            "data",
            "major",
            f"Dependency cycle: {cycle[0]}",
            "predecessors form a loop: " + " -> ".join([*cycle, cycle[0]]),
        )
    return issues


def predecessors(row: dict[str, str]) -> list[str]:
    return [p for p in (p.strip() for p in row.get("predecessor", "").split(";")) if p]


def find_cycles(graph: dict[str, list[str]]) -> list[list[str]]:
    """Each dependency cycle once (iterative DFS, colour marking)."""
    state: dict[str, int] = {}  # 1 = on the current path, 2 = done
    cycles: list[list[str]] = []
    for root in sorted(graph):
        if state.get(root):
            continue
        path: list[str] = []
        stack: list[tuple[str, int]] = [(root, 0)]
        while stack:
            node, index = stack.pop()
            if index == 0:
                state[node] = 1
                path.append(node)
            children = graph.get(node, [])
            if index < len(children):
                stack.append((node, index + 1))
                child = children[index]
                if state.get(child) == 1:
                    cycles.append(path[path.index(child) :])
                elif not state.get(child):
                    stack.append((child, 0))
            else:
                state[node] = 2
                path.pop()
    return cycles


def to_csv(rows: list[dict[str, str]], issues: list[dict[str, Any]]) -> str:
    by_source: dict[str, list[str]] = {}
    for issue in issues:
        by_source.setdefault(issue["data"]["source"], []).append(issue["title"])
    extra = sorted(
        {k for row in rows for k in row} - set(REQUIRED) - set(OPTIONAL) - {"source_tidp", "source_line"}
    )
    columns = REQUIRED + OPTIONAL + extra + ["source_tidp", "issues"]
    buffer = io.StringIO()
    writer = csv.DictWriter(buffer, fieldnames=columns, extrasaction="ignore", lineterminator="\n")
    writer.writeheader()
    for row in sorted(rows, key=lambda r: (r.get("planned_date", ""), r.get("container_name", ""))):
        out = dict(row)
        out["issues"] = " | ".join(by_source.get(f"{row['source_tidp']}:{row['source_line']}", []))
        writer.writerow(out)
    return buffer.getvalue()


def md(text: str) -> str:
    """Make text safe inside a Markdown table cell."""
    return text.replace("|", "\\|").replace("\n", " ")


def to_markdown(rows: list[dict[str, str]], issues: list[dict[str, Any]], as_of: date) -> str:
    teams: dict[str, int] = {}
    for row in rows:
        teams[row.get("task_team") or "(none)"] = teams.get(row.get("task_team") or "(none)", 0) + 1
    tidp_count = len({r["source_tidp"] for r in rows})
    lines = [
        "# Master information delivery plan (MIDP)",
        "",
        f"As of {as_of.isoformat()}: {len(rows)} deliverables from {tidp_count} TIDP(s), "
        f"{len(issues)} issue(s).",
        "",
        "| Task team | Deliverables |",
        "|---|---|",
    ]
    lines += [f"| {md(team)} | {count} |" for team, count in sorted(teams.items())]
    lines += [
        "",
        "## Deliverables",
        "",
        "| Planned | Container | Title | Task team | Suitability | Actual |",
        "|---|---|---|---|---|---|",
    ]
    for row in sorted(rows, key=lambda r: (r.get("planned_date", ""), r.get("container_name", ""))):
        cells = ("planned_date", "container_name", "title", "task_team", "suitability", "actual_date")
        lines.append("| " + " | ".join(md(row.get(c, "")) for c in cells) + " |")
    if issues:
        lines += ["", "## Issues", "", "| ID | Severity | Issue | Detail |", "|---|---|---|---|"]
        lines += [
            f"| {i['id']} | {i['severity']} | {md(i['title'])} | {md(i['description'])} |" for i in issues
        ]
    return "\n".join(lines) + "\n"


def to_json(issues: list[dict[str, Any]], files: list[Path]) -> str:
    envelope = {
        "schema": "bim-skills/issues@1",
        "source": "management/midp-tidp",
        "generated": datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z"),
        "models": [f.name for f in files],
        "issues": issues,
    }
    return json.dumps(envelope, indent=2)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument("inputs", nargs="+", type=Path, help="TIDP CSV files or folders of CSV files")
    parser.add_argument("--format", choices=["csv", "md", "json"], default="csv")
    parser.add_argument("--output", type=Path, help="write here instead of stdout")
    parser.add_argument("--as-of", help="reference date for lateness, YYYY-MM-DD (default: today)")
    parser.add_argument("--name-pattern", default=DEFAULT_NAME_PATTERN, help="regex for container names")
    parser.add_argument("--milestones", type=Path, help="CSV with stage, date and optional information_types")
    args = parser.parse_args(argv)
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")

    try:
        as_of = date.fromisoformat(args.as_of) if args.as_of else date.today()
        re.compile(args.name_pattern)
        files = collect_files(args.inputs)
        rows = [row for f in files for row in read_tidp(f)]
        if not rows:
            raise InputError("the TIDP files contain no deliverables")
        milestones = read_milestones(args.milestones) if args.milestones else []
    except (InputError, OSError, ValueError, re.error) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2

    issues = check(rows, args.name_pattern, as_of)
    if milestones:
        check_milestones(rows, milestones, issues)
    if args.format == "csv":
        text = to_csv(rows, issues)
    elif args.format == "md":
        text = to_markdown(rows, issues, as_of)
    else:
        text = to_json(issues, files)

    if args.output:
        try:
            args.output.write_text(text, encoding="utf-8")
        except OSError as exc:
            print(f"error: cannot write {args.output}: {exc}", file=sys.stderr)
            return 2
        print(f"Wrote {args.output}", file=sys.stderr)
    else:
        sys.stdout.write(text)
    print(f"{len(rows)} deliverables, {len(issues)} issue(s)", file=sys.stderr)
    return 1 if issues else 0


if __name__ == "__main__":
    sys.exit(main())
