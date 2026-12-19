# /// script
# requires-python = ">=3.10"
# ///
"""Check a firm technology-radar register and export it to a radar renderer.

The register is a CSV with one row per entry. Required columns: name, quadrant, ring.
Optional columns: description, previous_ring, ring_date, owner, next_review, evidence,
pilot_report, exit_plan, and 1-5 criteria scores (maturity, fit, security, cost, skills,
lock_in; 5 is best). Dates are YYYY-MM-DD (ring_date may also be YYYY-MM or YYYY-Qn).

Checks (each finding is an issue; exit 1 when there is any):
  quadrant-count    not exactly four quadrants (both renderers draw exactly four)
  ring-count        more than four rings
  unknown-ring      a ring outside --rings
  duplicate-name    the same entry name twice
  trial-no-owner    a Trial entry without an owner
  adopt-no-report   an Adopt entry without a pilot_report (or evidence) link
  review-overdue    next_review is before --today
  stale-entry       ring_date older than --stale-months and next_review not in the future
  bad-score         a criteria score that is not a number from 1 to 5 ("1.0", "1/5" and
                    "1 - none" are read as 1)
  gate-security     security score below 2 on a Trial or Adopt entry (column security)
  gate-lock-in      lock_in score below 2 on a Trial or Adopt entry without an exit_plan
  hosted-names      with --hosted: a quadrant or ring name the hosted
                    radar.thoughtworks.com app does not accept
"TBD", "n/a", "none" and similar placeholders count as empty. Trial and Adopt entries with no
security or lock_in score are named on stderr: their gates were not checked.

An entry without previous_ring is "New" only when its ring_date is in the current period
(from --period-start, default the first day of the quarter of --today) or is empty.

Exit codes: 0 no issues, 1 issues or the radar cannot render, 2 bad input or an output path
that cannot be written.

Formats:
  table    human summary of entries and issues (default)
  byor     CSV for thoughtworks/build-your-own-radar: name,ring,quadrant,isNew,status,description
  zalando  JSON config fragment for zalando/tech-radar: quadrants, rings, entries with
           quadrant and ring as indexes and moved = -1/0/1/2
  json     entries plus issues
  issues   bim-skills/issues@1 (stable data.key per check and entry name)

byor and zalando output is written only when the radar can render (four quadrants, at
most four rings, known rings); otherwise the issues are printed and nothing is written.
Standard library only.

Examples::

    uv run scripts/radar_export.py register.csv
    uv run scripts/radar_export.py register.csv --format byor --output radar.csv
    uv run scripts/radar_export.py register.csv --format zalando --output entries.json
    uv run scripts/radar_export.py register.csv --format issues --today 2027-01-15
"""

from __future__ import annotations

import argparse
import csv
import datetime as dt
import hashlib
import io
import json
import re
import sys
import unicodedata
from pathlib import Path

DEFAULT_RINGS = ["Adopt", "Trial", "Assess", "Hold"]
HOSTED_QUADRANTS = {"techniques", "platforms", "tools", "languages & frameworks"}
HOSTED_RINGS = {"adopt", "trial", "assess", "caution", "hold"}
BLOCKING = {"quadrant-count", "ring-count", "unknown-ring", "duplicate-name"}
CRITERIA = ("maturity", "fit", "security", "cost", "skills", "lock_in")
SCORE = re.compile(r"(\d+(?:\.\d+)?)(?:\s*/\s*5)?(?=$|\s|[(:])")
# Placeholders people type instead of leaving a cell empty.
BLANK = {
    "",
    "-",
    "--",
    "\u2013",
    "?",
    "none",
    "n/a",
    "na",
    "n.a.",
    "nil",
    "tbd",
    "tbc",
    "todo",
    "unknown",
    "missing",
}
SEVERITY = {
    "quadrant-count": "critical",
    "ring-count": "critical",
    "unknown-ring": "critical",
    "duplicate-name": "major",
    "trial-no-owner": "major",
    "adopt-no-report": "major",
    "review-overdue": "minor",
    "stale-entry": "minor",
    "hosted-names": "major",
    "bad-score": "major",
    "gate-security": "major",
    "gate-lock-in": "major",
}


class InputError(Exception):
    pass


def read_text(path: Path) -> str:
    try:
        raw = path.read_bytes()
    except OSError as exc:
        raise InputError(f"cannot read {path}: {exc.strerror or exc}") from exc
    if raw.startswith((b"\xff\xfe", b"\xfe\xff")):
        try:
            text = raw.decode("utf-16")
        except UnicodeDecodeError as exc:
            raise InputError(f"{path}: broken UTF-16 text") from exc
    else:
        try:
            text = raw.decode("utf-8-sig")
        except UnicodeDecodeError:
            try:
                text = raw.decode("cp1252")
            except UnicodeDecodeError as exc:
                raise InputError(f"{path}: not UTF-8, UTF-16 or cp1252 text") from exc
    return unicodedata.normalize("NFC", text)


def check_row_lengths(path: Path, rows: list[dict]) -> None:
    """csv.DictReader puts surplus cells under None: an unquoted comma has shifted the columns."""
    for number, row in enumerate(rows, start=1):
        if any((cell or "").strip() for cell in row.get(None) or []):
            raise InputError(f"{path}: row {number} has more cells than the header (quote text with commas)")


def parse_date(value: str, *, end: bool = False) -> dt.date | None:
    """YYYY-MM-DD, YYYY-MM or YYYY-Qn. With end=True, a month or quarter maps to its last day."""
    value = value.strip()
    if not value:
        return None
    if re.fullmatch(r"\d{4}-\d{2}-\d{2}", value):
        return dt.date.fromisoformat(value)
    match = re.fullmatch(r"(\d{4})-(\d{2})", value)
    quarter = re.fullmatch(r"(\d{4})-?Q([1-4])", value, re.IGNORECASE)
    if match:
        year, month = int(match[1]), int(match[2])
    elif quarter:
        year, month = int(quarter[1]), int(quarter[2]) * 3 - (0 if end else 2)
    else:
        raise ValueError(value)
    if not 1 <= month <= 12:
        raise ValueError(value)
    if not end:
        return dt.date(year, month, 1)
    nxt = dt.date(year + (month == 12), month % 12 + 1, 1)
    return nxt - dt.timedelta(days=1)


def months_between(a: dt.date, b: dt.date) -> int:
    return (b.year - a.year) * 12 + (b.month - a.month)


def load(path: Path) -> list[dict[str, str]]:
    rows = list(csv.DictReader(io.StringIO(read_text(path))))
    if not rows:
        raise InputError(f"{path}: no entries (a header and at least one row are needed)")
    check_row_lengths(path, rows)
    header = {(k or "").strip().lower() for k in rows[0]}
    missing = {"name", "quadrant", "ring"} - header
    if missing:
        raise InputError(f"{path}: missing column(s) {', '.join(sorted(missing))}")
    clean = []
    for row in rows:
        entry = {(k or "").strip().lower(): (v or "").strip() for k, v in row.items() if k}
        if any(entry.values()):
            clean.append(entry)
    return clean


def filled(value: str | None) -> str:
    """The cell text, or "" when it is empty or only a placeholder such as "TBD"."""
    text = (value or "").strip()
    return "" if text.casefold() in BLANK else text


def read_score(value: str) -> float | None:
    """A 1-5 score such as "1", "1.0", "1/5" or "1 - none"; None when it cannot be read."""
    match = SCORE.match(value)
    score = float(match[1]) if match else 0.0
    return score if 1 <= score <= 5 else None


def find_ring(name: str, rings: list[str]) -> int | None:
    lowered = [r.lower() for r in rings]
    key = name.strip().lower()
    if key in lowered:
        return lowered.index(key)
    if key == "caution" and "hold" in lowered:  # BYOR's newer name for Hold
        return lowered.index("hold")
    return None


def analyse(
    entries: list[dict[str, str]],
    rings: list[str],
    quadrants: list[str] | None,
    today: dt.date,
    stale_months: int,
    hosted: bool,
    period_start: dt.date,
) -> tuple[list[dict], list[dict], list[str], list[str]]:
    issues: list[dict] = []
    unchecked: list[str] = []

    def add(check: str, entry: str, message: str) -> None:
        issues.append({"check": check, "entry": entry, "message": message})

    seen_quadrants: list[str] = []
    for e in entries:
        q = e.get("quadrant", "")
        if q and q.lower() not in [s.lower() for s in seen_quadrants]:
            seen_quadrants.append(q)
    order = quadrants or seen_quadrants
    if quadrants:
        unknown = [q for q in seen_quadrants if q.lower() not in [s.lower() for s in quadrants]]
        for q in unknown:
            add("quadrant-count", q, f"quadrant {q!r} is not one of --quadrants")
    if len(order) != 4:
        add(
            "quadrant-count",
            "",
            f"{len(order)} quadrant(s) {order}; both renderers need exactly 4 "
            "(add at least one entry per quadrant or merge quadrants)",
        )
    if len(rings) > 4:
        add("ring-count", "", f"{len(rings)} rings; both renderers draw at most 4")

    out: list[dict] = []
    names: set[str] = set()
    for e in entries:
        name = e.get("name", "")
        if not name:
            add("duplicate-name", "", "an entry without a name")
            continue
        if name.casefold() in names:
            add("duplicate-name", name, f"{name!r} appears more than once")
        names.add(name.casefold())
        if not e.get("quadrant"):
            add("quadrant-count", name, f"{name!r} has no quadrant")
        ring_i = find_ring(e.get("ring", ""), rings)
        if ring_i is None:
            add("unknown-ring", name, f"ring {e.get('ring', '')!r} is not one of {rings}")
        prev = filled(e.get("previous_ring"))
        prev_i = find_ring(prev, rings) if prev else None
        if prev and prev_i is None:
            add("unknown-ring", name, f"previous_ring {prev!r} is not one of {rings}")
        try:
            next_review = parse_date(e.get("next_review", ""), end=True)
            ring_date = parse_date(e.get("ring_date", ""))
            ring_set_by = parse_date(e.get("ring_date", ""), end=True)
        except ValueError as exc:
            raise InputError(f"{name}: unreadable date {exc} (use YYYY-MM-DD, YYYY-MM or YYYY-Qn)") from exc
        if not prev and (ring_set_by is None or ring_set_by >= period_start):
            status, moved = "New", 2
        elif not prev:
            status, moved = "No Change", 0
        elif ring_i is None or prev_i is None or ring_i == prev_i:
            status, moved = "No Change", 0
        elif ring_i < prev_i:
            status, moved = "Moved In", 1
        else:
            status, moved = "Moved Out", -1
        ring_name = rings[ring_i] if ring_i is not None else e.get("ring", "")
        if ring_i is not None and ring_name.lower() == "trial" and not filled(e.get("owner")):
            add("trial-no-owner", name, "Trial needs a named owner (and a pilot plan)")
        if (
            ring_i is not None
            and ring_name.lower() == "adopt"
            and not (filled(e.get("pilot_report")) or filled(e.get("evidence")))
        ):
            add("adopt-no-report", name, "Adopt needs a link to the pilot report or project evidence")
        scores: dict[str, float] = {}
        unreadable = []
        for criterion in CRITERIA:
            cell = filled(e.get(criterion))
            score = read_score(cell) if cell else None
            if score is not None:
                scores[criterion] = score
            elif cell:
                unreadable.append(f"{criterion} {cell!r}")
        if unreadable:
            add("bad-score", name, f"not a number from 1 to 5: {', '.join(unreadable)}")
        if ring_i is not None and ring_name.lower() in {"adopt", "trial"}:
            if scores.get("security", 5) < 2:
                add("gate-security", name, "security or data-location score 1 blocks Trial and Adopt")
            if scores.get("lock_in", 5) < 2 and not filled(e.get("exit_plan")):
                add("gate-lock-in", name, "lock-in score 1 needs a written exit_plan before Trial")
            unscored = [c for c in ("security", "lock_in") if not filled(e.get(c))]
            if unscored:
                unchecked.append(f"{name}: {', '.join(unscored)} not scored, gate not checked")
        if next_review and next_review < today:
            add("review-overdue", name, f"next_review {next_review} is before {today}")
        if (
            ring_date
            and months_between(ring_date, today) > stale_months
            and not (next_review and next_review >= today)
        ):
            add(
                "stale-entry",
                name,
                f"ring set {e.get('ring_date')} (> {stale_months} months) with no review planned; "
                "review it, move it to Hold or remove it",
            )
        q = e.get("quadrant", "")
        q_index = next((i for i, s in enumerate(order) if s.lower() == q.lower()), None)
        out.append(
            {
                "name": name,
                "quadrant": q,
                "quadrant_index": q_index,
                "ring": ring_name,
                "ring_index": ring_i,
                "status": status,
                "moved": moved,
                "isNew": "TRUE" if status == "New" else "FALSE",
                "description": e.get("description", ""),
                "owner": e.get("owner", ""),
                "next_review": e.get("next_review", ""),
                "link": filled(e.get("pilot_report")),
            }
        )
    if hosted:
        for q in order:
            if q.lower() not in HOSTED_QUADRANTS:
                add(
                    "hosted-names",
                    q,
                    f"quadrant {q!r} is not accepted by radar.thoughtworks.com "
                    "(Techniques, Platforms, Tools, Languages & Frameworks); "
                    "self-host BYOR with QUADRANTS set",
                )
        for r in rings:
            if r.lower() not in HOSTED_RINGS:
                add(
                    "hosted-names",
                    r,
                    f"ring {r!r} is not accepted by radar.thoughtworks.com (Adopt, Trial, Assess, Caution)",
                )
    return out, issues, order, unchecked


def issue_key(check: str, entry: str) -> str:
    return hashlib.sha1(f"{check}|{entry.casefold()}".encode()).hexdigest()[:12]


def issues_doc(issues: list[dict], source: Path) -> dict:
    return {
        "schema": "bim-skills/issues@1",
        "source": "digital/tech-radar-aec",
        "generated": dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "models": [source.name],
        "issues": [
            {
                "id": f"TR-{i:04d}",
                "title": f"{x['check']}: {x['entry']}" if x["entry"] else x["check"],
                "description": x["message"],
                "category": "data",
                "severity": SEVERITY[x["check"]],
                "status": "open",
                "elements": [],
                "labels": ["tech-radar"],
                "assigned_to": None,
                "data": {"key": issue_key(x["check"], x["entry"]), "check": x["check"], "entry": x["entry"]},
            }
            for i, x in enumerate(issues, start=1)
        ],
    }


def render(
    fmt: str, entries: list[dict], issues: list[dict], order: list[str], rings: list[str], source: Path
) -> str:
    if fmt == "byor":
        buf = io.StringIO()
        writer = csv.writer(buf, lineterminator="\n")
        writer.writerow(["name", "ring", "quadrant", "isNew", "status", "description"])
        for e in entries:
            writer.writerow([e["name"], e["ring"], e["quadrant"], e["isNew"], e["status"], e["description"]])
        return buf.getvalue()
    if fmt == "zalando":
        doc = {
            "quadrants": [{"name": q} for q in order],
            "rings": [{"name": r} for r in rings],
            "entries": [
                {
                    "label": e["name"],
                    "quadrant": e["quadrant_index"],
                    "ring": e["ring_index"],
                    "moved": e["moved"],
                    **({"link": e["link"]} if e["link"] else {}),
                }
                for e in entries
            ],
        }
        return json.dumps(doc, indent=2, ensure_ascii=False) + "\n"
    if fmt == "json":
        return (
            json.dumps(
                {"quadrants": order, "rings": rings, "entries": entries, "issues": issues},
                indent=2,
                ensure_ascii=False,
            )
            + "\n"
        )
    if fmt == "issues":
        return json.dumps(issues_doc(issues, source), indent=2, ensure_ascii=False) + "\n"
    lines = [f"{len(entries)} entries, quadrants: {', '.join(order) or '-'}; rings: {', '.join(rings)}", ""]
    for q in order:
        group = [e for e in entries if e["quadrant"].lower() == q.lower()]
        lines.append(f"{q} ({len(group)})")
        for e in sorted(
            group, key=lambda x: (x["ring_index"] if x["ring_index"] is not None else 9, x["name"])
        ):
            lines.append(f"  {e['ring']:<8} {e['name']}  [{e['status']}]")
    lines.append("")
    if issues:
        lines.append(f"{len(issues)} issue(s):")
        lines += [f"  {x['check']:<16} {x['entry'] or '-'}: {x['message']}" for x in issues]
    else:
        lines.append("No issues.")
    return "\n".join(lines) + "\n"


def main(argv: list[str] | None = None) -> int:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("register", type=Path, help="radar register CSV")
    parser.add_argument("--format", choices=["table", "byor", "zalando", "json", "issues"], default="table")
    parser.add_argument("--output", type=Path, help="write here instead of stdout")
    parser.add_argument(
        "--rings",
        default=",".join(DEFAULT_RINGS),
        help="ring names, inner to outer (default: Adopt,Trial,Assess,Hold)",
    )
    parser.add_argument(
        "--quadrants", help="exactly four quadrant names in drawing order (default: order of first use)"
    )
    parser.add_argument("--today", help="date for review checks, YYYY-MM-DD (default: today)")
    parser.add_argument(
        "--period-start",
        help="first day of the current radar period, YYYY-MM-DD (default: start of the quarter of --today)",
    )
    parser.add_argument(
        "--stale-months", type=int, default=12, help="flag entries whose ring is older (default 12)"
    )
    parser.add_argument(
        "--hosted", action="store_true", help="also check names against what radar.thoughtworks.com accepts"
    )
    args = parser.parse_args(argv)
    try:
        today = dt.date.fromisoformat(args.today) if args.today else dt.date.today()
    except ValueError:
        print(f"error: --today {args.today!r} is not YYYY-MM-DD", file=sys.stderr)
        return 2
    try:
        period_start = (
            dt.date.fromisoformat(args.period_start)
            if args.period_start
            else dt.date(today.year, (today.month - 1) // 3 * 3 + 1, 1)
        )
    except ValueError:
        print(f"error: --period-start {args.period_start!r} is not YYYY-MM-DD", file=sys.stderr)
        return 2
    rings = [r.strip() for r in args.rings.split(",") if r.strip()]
    quadrants = [q.strip() for q in args.quadrants.split(",") if q.strip()] if args.quadrants else None
    if not rings:
        print("error: --rings is empty", file=sys.stderr)
        return 2
    try:
        entries, issues, order, unchecked = analyse(
            load(args.register), rings, quadrants, today, args.stale_months, args.hosted, period_start
        )
    except InputError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    for line in unchecked:
        print(f"warning: {line}", file=sys.stderr)
    blocking = [x for x in issues if x["check"] in BLOCKING]
    if args.format in {"byor", "zalando"} and blocking:
        print("error: the radar cannot render; fix these first:", file=sys.stderr)
        for x in blocking:
            print(f"  {x['check']}: {x['message']}", file=sys.stderr)
        return 1
    text = render(args.format, entries, issues, order, rings, args.register)
    if args.output:
        try:
            args.output.write_text(text, encoding="utf-8", newline="")
        except OSError as exc:
            print(f"error: cannot write {args.output}: {exc.strerror or exc}", file=sys.stderr)
            return 2
        print(f"wrote {args.output}", file=sys.stderr)
    else:
        sys.stdout.write(text)
    if issues and args.format in {"byor", "zalando"}:
        for x in issues:
            print(f"warning: {x['check']} {x['entry']}: {x['message']}", file=sys.stderr)
    return 1 if issues else 0


if __name__ == "__main__":
    sys.exit(main())
