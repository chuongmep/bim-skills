# /// script
# requires-python = ">=3.10"
# dependencies = []
# ///
"""Merge bim-skills issues JSON files into one scored QA/QC report (Markdown and/or HTML).

Inputs are any files in the ``bim-skills/issues@1`` format: model health, IDS
validation, naming, completeness, clash results, ...

    uv run scripts/build_report.py health.json ids.json naming.json \
        --title "Tower A - Stage 4 QA" --project "PRJ01" --md qa-report.md --html qa-report.html

Score (``--score-mode``), from weights per severity (critical 10, major 5, minor 2, info 0;
change with --weights critical=10,major=5,minor=1):

  pattern  (default) 100 minus one weight per *pattern* of open issues: same check, same
           category, same severity, same IFC class. 300 untyped walls are one pattern, so
           the score does not fall to 0 on every large model.
  density  100 minus the summed per-issue weights per 100 elements (needs --elements N,
           the number of elements checked): compares submissions of different size.
  issue    100 minus the weight of every open issue (the score of bim-skills <= 0.9.1);
           reaches 0 on any large model.

All modes floor at 0. When two checks report the same problem (same category, same
elements: IDS and completeness both flag a missing FireRating, model health and clash
duplicates both flag a column), it is counted once, for the check that weighs it most.
Grades: A >= 90, B >= 75, C >= 60, D >= 40, else F. The score is a trend indicator:
compare it between submissions of the same model with the same checks, weights and mode.

Inputs written by this script (``source: coordination/qaqc-report``, the ``--merged``
file) are skipped with a warning, so a rerun on ``out/*.json`` does not count twice.

Checks that an input lists under ``skipped_checks``, and clash tests whose ``coverage`` shows
untested elements, are printed next to the score as not checked. An unknown severity is an
input error; an unknown status counts as open, with a warning.

Exit codes: 0 report written, 1 open issues at or above ``--fail-on``, 2 usage or input error.
"""

from __future__ import annotations

import argparse
import hashlib
import html
import json
import sys
from collections import Counter, defaultdict
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

SEVERITIES = ["critical", "major", "minor", "info"]
DEFAULT_WEIGHTS = {"critical": 10.0, "major": 5.0, "minor": 2.0, "info": 0.0}
OPEN_STATUSES = {"open", "in-progress"}
STATUSES = OPEN_STATUSES | {"resolved", "closed"}
GRADES = [(90, "A"), (75, "B"), (60, "C"), (40, "D"), (0, "F")]
SELF_SOURCE = "coordination/qaqc-report"
SCORE_MODES = ("pattern", "density", "issue")
SCORE_NOTE = {
    "pattern": "Score = 100 minus one weight per pattern of open issues (check, category, severity, class).",
    "density": "Score = 100 minus weighted open issues per 100 elements checked.",
    "issue": "Score = 100 minus the weight of every open issue.",
}


def parse_weights(text: str | None) -> dict[str, float]:
    weights = dict(DEFAULT_WEIGHTS)
    if text:
        for part in text.split(","):
            key, _, value = part.partition("=")
            if key.strip() not in weights:
                raise ValueError(f"unknown severity in --weights: {key}")
            weights[key.strip()] = float(value)
    return weights


def not_checked(data: dict[str, Any], source: str) -> list[dict[str, str]]:
    """What an input says it did not check: skipped checks and untested clash elements."""
    found = [
        {
            "source": str(s.get("source") or source),
            "check": str(s.get("check") or "-"),
            "title": str(s.get("title") or ""),
            "reason": str(s.get("reason") or ""),
        }
        for s in data.get("skipped_checks") or []
    ]
    for c in data.get("coverage") or []:
        selected, tested = c.get("selected") or 0, c.get("tested") or 0
        if tested < selected or not tested:
            reason = f"tested {tested} of {selected} elements"
            found.append(
                {"source": source, "check": str(c.get("test")), "title": "clash test", "reason": reason}
            )
    return found


def load_issue_files(
    paths: list[Path],
) -> tuple[list[dict[str, Any]], list[str], list[str], list[dict[str, str]]]:
    issues: list[dict[str, Any]] = []
    sources: list[str] = []
    models: list[str] = []
    skipped: list[dict[str, str]] = []
    read: set[Path] = set()
    for path in paths:
        if path.resolve() in read:
            print(f"warning: {path} is given twice; read once", file=sys.stderr)
            continue
        read.add(path.resolve())
        data = json.loads(path.read_text(encoding="utf-8-sig"))
        if not isinstance(data, dict) or data.get("schema") != "bim-skills/issues@1":
            raise ValueError(f"{path} is not a bim-skills/issues@1 file")
        source = data.get("source", path.stem)
        if source == SELF_SOURCE:
            print(f"warning: skipped {path}: it is a qaqc-report output (--merged)", file=sys.stderr)
            continue
        sources.append(source)
        skipped.extend(not_checked(data, source))
        models.extend(m for m in data.get("models", []) if m not in models)
        for issue in data.get("issues", []):
            issue = dict(issue)
            issue["severity"] = str(issue.get("severity") or "minor").lower()
            if issue["severity"] not in SEVERITIES:
                raise ValueError(f"{path}: {issue.get('id')}: unknown severity {issue['severity']!r}")
            issue["status"] = str(issue.get("status") or "open").lower()
            if issue["status"] not in STATUSES:
                print(
                    f"warning: {path}: {issue.get('id')}: unknown status {issue['status']!r} counted as open",
                    file=sys.stderr,
                )
                issue["status"] = "open"
            issue.setdefault("category", "other")
            issue["_source"] = source
            issues.append(issue)
    if not sources:
        raise ValueError("no check results in the input; nothing to score")
    return issues, sources, models, skipped


def fingerprint(issue: dict[str, Any]) -> tuple | None:
    """Same category on the same elements = the same problem, whichever check found it."""
    guids = frozenset(e.get("guid") for e in issue.get("elements") or [] if e.get("guid"))
    return (issue.get("category"), guids) if guids else None


def scored_issues(
    issues: list[dict[str, Any]], weights: dict[str, float]
) -> tuple[list[dict[str, Any]], int]:
    """(open issues that count, overlapping findings dropped).

    Issues of one check are all kept. When several checks report the same fingerprint,
    only the issues of the check with the highest penalty for it are kept.
    """
    kept: list[dict[str, Any]] = []
    per_fp: dict[tuple, dict[str, list[dict[str, Any]]]] = defaultdict(lambda: defaultdict(list))
    for i in issues:
        if i["status"] not in OPEN_STATUSES:
            continue
        fp = fingerprint(i)
        if fp is None:
            kept.append(i)
        else:
            per_fp[fp][i.get("_source", "")].append(i)
    overlaps = 0
    for by_source in per_fp.values():
        best = max(by_source, key=lambda s: sum(weights.get(i["severity"], 0) for i in by_source[s]))
        kept.extend(by_source[best])
        overlaps += sum(len(items) for s, items in by_source.items() if s != best)
    return kept, overlaps


def pattern_of(issue: dict[str, Any]) -> tuple[str, str, str, str, str]:
    """(source, check, category, severity, IFC class): one design or export fix, many elements."""
    data = issue.get("data") or {}
    check = next(
        (str(data[k]) for k in ("check", "test", "specification", "kind") if data.get(k)),
        str((issue.get("labels") or [""])[0]),
    )
    classes = sorted({str(e.get("ifc_class") or "-") for e in issue.get("elements") or []}) or ["-"]
    return (
        issue.get("_source", ""),
        check,
        issue.get("category", ""),
        issue["severity"],
        " x ".join(classes),
    )


def patterns(issues: list[dict[str, Any]], weights: dict[str, float]) -> list[tuple[tuple, int]]:
    """Patterns of the scored issues with their counts, heaviest first."""
    counts = Counter(pattern_of(i) for i in scored_issues(issues, weights)[0])
    order = {s: n for n, s in enumerate(SEVERITIES)}
    return sorted(counts.items(), key=lambda kv: (order.get(kv[0][3], 9), -kv[1], kv[0]))


def penalties(
    issues: list[dict[str, Any]],
    weights: dict[str, float],
    mode: str = "issue",
    elements: int | None = None,
) -> tuple[float, int]:
    """(penalty, overlapping findings counted once) for one score mode."""
    kept, overlaps = scored_issues(issues, weights)
    if mode == "pattern":
        return sum(weights.get(p[3], 0) for p, _ in patterns(issues, weights)), overlaps
    total = sum(weights.get(i["severity"], 0) for i in kept)
    if mode == "density":
        if not elements:
            raise ValueError("--score-mode density needs --elements N (elements checked)")
        total = total * 100.0 / elements
    return total, overlaps


def score(
    issues: list[dict[str, Any]],
    weights: dict[str, float],
    mode: str = "issue",
    elements: int | None = None,
) -> tuple[float, str]:
    penalty, _ = penalties(issues, weights, mode, elements)
    value = max(0.0, round(100 - penalty, 1))
    grade = next(g for threshold, g in GRADES if value >= threshold)
    return value, grade


def summarise(
    issues: list[dict[str, Any]],
    weights: dict[str, float],
    mode: str = "pattern",
    elements: int | None = None,
) -> dict[str, Any]:
    open_issues = [i for i in issues if i["status"] in OPEN_STATUSES]
    value, grade = score(issues, weights, mode, elements)
    _, overlaps = penalties(issues, weights, mode, elements)
    categories = sorted({i["category"] for i in issues})
    matrix = {c: Counter(i["severity"] for i in open_issues if i["category"] == c) for c in categories}
    return {
        "total": len(issues),
        "open": len(open_issues),
        "by_severity": Counter(i["severity"] for i in open_issues),
        "by_source": Counter(i["_source"] for i in open_issues),
        "matrix": matrix,
        "categories": categories,
        "score": value,
        "grade": grade,
        "overlaps": overlaps,
        "mode": mode,
        "patterns": patterns(issues, weights),
    }


def issue_key(issue: dict[str, Any]) -> str:
    """Stable across runs: the check's own data.key, else a hash of what the issue is about."""
    key = (issue.get("data") or {}).get("key")
    if key:
        return str(key)
    guids = sorted(e.get("guid") or "" for e in issue.get("elements") or [])
    text = "|".join([issue.get("_source", ""), issue.get("category", ""), issue.get("title") or "", *guids])
    return hashlib.sha1(text.encode()).hexdigest()[:12]


def element_text(issue: dict[str, Any], limit: int = 3) -> str:
    els = issue.get("elements") or []
    parts = [f"{e.get('ifc_class', '')} {e.get('name') or ''} ({e.get('guid') or '-'})".strip() for e in els]
    text = "; ".join(parts[:limit])
    if len(parts) > limit:
        text += f"; +{len(parts) - limit} more"
    return text


def sorted_issues(issues: list[dict[str, Any]]) -> list[dict[str, Any]]:
    order = {s: n for n, s in enumerate(SEVERITIES)}
    return sorted(issues, key=lambda i: (order.get(i["severity"], 9), i["category"], i.get("id", "")))


def skipped_lines(skipped: list[dict[str, str]]) -> list[str]:
    if not skipped:
        return []
    return [
        "**Not checked** (the score does not cover these):",
        "",
        *(f"- {s['check']} {s['title']} ({s['source']}): {s['reason']}" for s in skipped),
        "",
    ]


def render_markdown(meta: dict[str, Any], summary: dict[str, Any], issues: list[dict[str, Any]]) -> str:
    def cell(text: Any) -> str:
        return str(text if text is not None else "").replace("|", "\\|").replace("\n", " ")

    lines = [
        f"# {meta['title']}",
        "",
        f"- **Project:** {meta['project'] or '-'}",
        f"- **Models:** {', '.join(meta['models']) or '-'}",
        f"- **Checks:** {', '.join(meta['sources'])}",
        f"- **Generated:** {meta['generated']}",
        "",
        f"## Score: {summary['score']} / 100 (grade {summary['grade']})",
        "",
        f"{summary['open']} open issues of {summary['total']} total."
        + (
            f" {summary['overlaps']} finding(s) reported by more than one check are scored once."
            if summary["overlaps"]
            else ""
        ),
        "",
        *skipped_lines(meta["skipped"]),
        "| Category | " + " | ".join(SEVERITIES) + " |",
        "|---|" + "---:|" * len(SEVERITIES),
    ]
    for cat in summary["categories"]:
        row = summary["matrix"][cat]
        lines.append(f"| {cat} | " + " | ".join(str(row.get(s, 0)) for s in SEVERITIES) + " |")
    lines.append(
        "| **Total** | " + " | ".join(f"**{summary['by_severity'].get(s, 0)}**" for s in SEVERITIES) + " |"
    )
    if summary["patterns"]:
        lines += [
            "",
            "## Patterns",
            "",
            "Open issues grouped by check, category, severity and IFC class: one export setting or",
            "design rule usually fixes a whole row.",
            "",
            "| Issues | Severity | Category | Check | IFC class | Source |",
            "|---:|---|---|---|---|---|",
        ]
        for (source, check, category, severity, classes), count in summary["patterns"][:30]:
            row = [str(count), severity, cell(category), cell(check), cell(classes), cell(source)]
            lines.append("| " + " | ".join(row) + " |")
        if len(summary["patterns"]) > 30:
            lines.append(f"\n{len(summary['patterns']) - 30} more pattern(s) in the issue table.")
    lines += [
        "",
        "## Issues",
        "",
        "| ID | Severity | Category | Title | Elements | Source |",
        "|---|---|---|---|---|---|",
    ]
    for i in sorted_issues(issues):
        lines.append(
            f"| {cell(i.get('id'))} | {cell(i['severity'])} | {cell(i['category'])} | {cell(i.get('title'))} "
            f"| {cell(element_text(i))} | {cell(i['_source'])} |"
        )
    lines += ["", f"_{SCORE_NOTE[summary['mode']]} Compare like-for-like submissions only._", ""]
    return "\n".join(lines)


CSS = """
body{font-family:system-ui,-apple-system,Segoe UI,Roboto,sans-serif;margin:2rem auto;max-width:1200px;
color:#1f2933;padding:0 1rem}
h1{margin-bottom:.2rem}.meta{color:#52606d;margin:0 0 1.5rem}
.cards{display:flex;gap:1rem;flex-wrap:wrap;margin:1rem 0}
.card{border:1px solid #d9e2ec;border-radius:8px;padding:.8rem 1.2rem;min-width:120px}
.card b{display:block;font-size:1.8rem}
.grade-A b{color:#2f8132}.grade-B b{color:#5b8c00}.grade-C b{color:#b7791f}
.grade-D b,.grade-F b{color:#c53030}
table{border-collapse:collapse;width:100%;margin:1rem 0;font-size:.9rem}
th,td{border-bottom:1px solid #e4e7eb;padding:.4rem .5rem;text-align:left;vertical-align:top}
th{background:#f5f7fa}td.n{text-align:right}
.sev{border-radius:4px;padding:.1rem .4rem;font-size:.8rem;color:#fff}
.critical{background:#c53030}.major{background:#dd6b20}.minor{background:#d69e2e}.info{background:#718096}
input{padding:.4rem;width:320px;margin:.5rem 0}
"""

FILTER_JS = """
document.getElementById('q').addEventListener('input',function(){var q=this.value.toLowerCase();
document.querySelectorAll('#issues tbody tr').forEach(function(r){
r.style.display=r.textContent.toLowerCase().indexOf(q)>-1?'':'none';});});
"""


def render_html(meta: dict[str, Any], summary: dict[str, Any], issues: list[dict[str, Any]]) -> str:
    e = html.escape
    cards = [
        f'<div class="card grade-{summary["grade"]}">Score<b>{summary["score"]}</b>'
        f"grade {summary['grade']}</div>",
        f'<div class="card">Open issues<b>{summary["open"]}</b>of {summary["total"]}</div>',
    ] + [
        f'<div class="card">{s.capitalize()}<b>{summary["by_severity"].get(s, 0)}</b></div>'
        for s in SEVERITIES
    ]
    matrix_rows = "".join(
        f"<tr><td>{e(cat)}</td>"
        + "".join(f'<td class="n">{summary["matrix"][cat].get(s, 0)}</td>' for s in SEVERITIES)
        + "</tr>"
        for cat in summary["categories"]
    )
    issue_rows = "".join(
        "<tr>"
        f"<td>{e(str(i.get('id', '')))}</td>"
        f'<td><span class="sev {e(i["severity"])}">{e(i["severity"])}</span></td>'
        f"<td>{e(i['category'])}</td><td>{e(i['status'])}</td>"
        f"<td><b>{e(str(i.get('title', '')))}</b><br>{e(str(i.get('description') or ''))}</td>"
        f"<td>{e(element_text(i, limit=5))}</td><td>{e(i['_source'])}</td>"
        "</tr>"
        for i in sorted_issues(issues)
    )
    skipped = "".join(
        f"<li>{e(s['check'])} {e(s['title'])} ({e(s['source'])}): {e(s['reason'])}</li>"
        for s in meta["skipped"]
    )
    if skipped:
        skipped = f"<p><b>Not checked</b> (the score does not cover these):</p><ul>{skipped}</ul>"
    return f"""<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>{e(meta["title"])}</title><style>{CSS}</style></head><body>
<h1>{e(meta["title"])}</h1>
<p class="meta">Project: {e(meta["project"] or "-")} &middot; Models: {e(", ".join(meta["models"]) or "-")}
&middot; Generated: {e(meta["generated"])}<br>Checks: {e(", ".join(meta["sources"]))}</p>
<div class="cards">{"".join(cards)}</div>
{skipped}
<h2>Open issues by category</h2>
<table><thead><tr><th>Category</th>{"".join(f'<th class="n">{s}</th>' for s in SEVERITIES)}</tr></thead>
<tbody>{matrix_rows}</tbody></table>
<h2>Issues</h2>
<input id="q" placeholder="Filter issues..." aria-label="Filter issues">
<table id="issues"><thead><tr><th>ID</th><th>Severity</th><th>Category</th><th>Status</th><th>Issue</th>
<th>Elements</th><th>Source</th></tr></thead><tbody>{issue_rows}</tbody></table>
<p class="meta">{e(SCORE_NOTE[summary["mode"]])} Weights: {e(json.dumps(meta["weights"]))}.
Compare like-for-like submissions only.</p>
<script>{FILTER_JS}</script>
</body></html>
"""


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument("inputs", type=Path, nargs="+", help="issues JSON files (bim-skills/issues@1)")
    parser.add_argument("--title", default="BIM QA/QC report")
    parser.add_argument("--project", default="")
    parser.add_argument("--md", type=Path, help="write a Markdown report")
    parser.add_argument("--html", type=Path, help="write a self-contained HTML report")
    parser.add_argument("--merged", type=Path, help="also write all issues as one issues JSON file")
    parser.add_argument("--weights", help="e.g. critical=10,major=5,minor=2,info=0")
    parser.add_argument(
        "--score-mode",
        choices=SCORE_MODES,
        default="pattern",
        help="pattern (default): one penalty per pattern; density: per 100 elements (--elements); "
        "issue: per open issue, the pre-0.9.2 score",
    )
    parser.add_argument("--elements", type=int, help="number of elements checked (for --score-mode density)")
    parser.add_argument(
        "--fail-on",
        choices=SEVERITIES[:3],
        help="exit 1 when an open issue of this severity or worse exists (a submission gate)",
    )
    args = parser.parse_args(argv)
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")

    missing = [p for p in args.inputs if not p.is_file()]
    if missing:
        print(f"error: not found: {', '.join(map(str, missing))}", file=sys.stderr)
        return 2
    try:
        weights = parse_weights(args.weights)
        issues, sources, models, skipped = load_issue_files(args.inputs)
    except (OSError, ValueError, json.JSONDecodeError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2

    meta = {
        "title": args.title,
        "project": args.project,
        "models": models,
        "sources": sources,
        "skipped": skipped,
        "generated": datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC"),
        "weights": weights,
    }
    if args.score_mode == "density" and not (args.elements and args.elements > 0):
        print(
            "error: --score-mode density needs --elements N (the number of elements checked)", file=sys.stderr
        )
        return 2
    summary = summarise(issues, weights, args.score_mode, args.elements)

    if args.md:
        args.md.parent.mkdir(parents=True, exist_ok=True)
        args.md.write_text(render_markdown(meta, summary, issues), encoding="utf-8")
        print(f"wrote {args.md}", file=sys.stderr)
    if args.html:
        args.html.parent.mkdir(parents=True, exist_ok=True)
        args.html.write_text(render_html(meta, summary, issues), encoding="utf-8")
        print(f"wrote {args.html}", file=sys.stderr)
    if args.merged:
        merged = {
            "schema": "bim-skills/issues@1",
            "source": "coordination/qaqc-report",
            "generated": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
            "models": models,
            "skipped_checks": skipped,
            "issues": [
                {k: v for k, v in i.items() if k != "_source"}
                | {
                    "id": f"QA-{n:04d}",
                    "data": (i.get("data") or {})
                    | {"source": i["_source"], "source_id": i.get("id"), "key": issue_key(i)},
                }
                for n, i in enumerate(sorted_issues(issues), start=1)
            ],
        }
        args.merged.parent.mkdir(parents=True, exist_ok=True)
        args.merged.write_text(json.dumps(merged, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        print(f"wrote {args.merged}", file=sys.stderr)

    sev = ", ".join(f"{s} {summary['by_severity'].get(s, 0)}" for s in SEVERITIES)
    print(
        f"Score {summary['score']}/100 (grade {summary['grade']}, {args.score_mode} mode): "
        f"{summary['open']} open issues in {len(summary['patterns'])} pattern(s) ({sev})"
    )
    if skipped:
        print(f"{len(skipped)} check(s) not run or partial: {', '.join(s['check'] for s in skipped)}")
    if summary["overlaps"]:
        print(
            f"note: {summary['overlaps']} finding(s) reported by more than one check were scored once",
            file=sys.stderr,
        )
    if args.fail_on:
        worst = SEVERITIES[: SEVERITIES.index(args.fail_on) + 1]
        if any(summary["by_severity"].get(s, 0) for s in worst):
            return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
