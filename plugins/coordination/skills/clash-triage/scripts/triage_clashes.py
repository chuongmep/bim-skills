# /// script
# requires-python = ">=3.10"
# dependencies = []
# ///
"""Triage clash results: group them, set severity and assign a responsible discipline.

Input is bim-skills issues JSON (from ``ifc_clash.py --format issues`` or
``navisworks_xml_to_issues.py``). Output is issues JSON again, one issue per group,
ready for BCF export or a coordination tracker.

Rules (all overridable with ``--rules rules.json``):

* **Discipline** of each element comes from its IFC class (``IfcDuctSegment`` -> HVAC).
* **Responsible discipline** for a clash is the one with the *lower* priority rank:
  the more flexible system moves. Default ranks: STR 100 > ARC 80 > DRN 70 > HVAC 60 >
  PLU 50 > FP 40 > ELE 30 > OTHER 10. Same discipline on both sides = internal clash.
* **Severity** of hard clashes from penetration depth: >= 0.10 m critical, >= 0.025 m major,
  otherwise minor. Clearance clashes are minor, duplicates major.
* **Grouping**: ``element`` puts each clash under the element it shares with the most
  other clashes (one beam hit by 12 ducts = one issue); ``cell`` buckets clashes in a
  spatial grid (``--cell`` m in plan, ``--cell-z`` m in height); ``none`` keeps one issue
  per clash.
  Closed and resolved clashes are never grouped: they pass through with their own id
  and status.
* **Project rules**: ``disciplines`` and ``name_overrides`` entries from ``--rules`` are
  checked before the defaults. Name keywords match the element name (case-insensitive),
  not the model file name.

Examples::

    uv run scripts/triage_clashes.py clashes.json --output triaged.json
    uv run scripts/triage_clashes.py clashes.json --group-by cell --cell 6 --format table
    uv run scripts/triage_clashes.py clashes.json --group-by none --output annotated.json

Exit codes: 0 nothing to triage, 1 issues written, 2 usage or input error.
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import math
import sys
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any

DEFAULT_RULES: dict[str, Any] = {
    "ranks": {"STR": 100, "ARC": 80, "DRN": 70, "HVAC": 60, "PLU": 50, "FP": 40, "ELE": 30, "OTHER": 10},
    # Checked in order with is-a semantics on the class name prefix list below; first match wins.
    "disciplines": {
        "STR": [
            "IfcBeam",
            "IfcColumn",
            "IfcMember",
            "IfcPlate",
            "IfcFooting",
            "IfcPile",
            "IfcReinforcingBar",
            "IfcReinforcingMesh",
            "IfcTendon",
            "IfcStructural",
        ],
        "ARC": [
            "IfcWall",
            "IfcSlab",
            "IfcRoof",
            "IfcDoor",
            "IfcWindow",
            "IfcStair",
            "IfcRamp",
            "IfcRailing",
            "IfcCovering",
            "IfcCurtainWall",
            "IfcFurniture",
            "IfcFurnishingElement",
            "IfcBuildingElementProxy",
        ],
        "HVAC": [
            "IfcDuct",
            "IfcAirTerminal",
            "IfcDamper",
            "IfcFan",
            "IfcAirToAirHeatRecovery",
            "IfcCoil",
            "IfcUnitaryEquipment",
            "IfcChiller",
            "IfcBoiler",
            "IfcCoolingTower",
        ],
        "FP": ["IfcFireSuppressionTerminal"],
        "PLU": [
            "IfcPipe",
            "IfcValve",
            "IfcPump",
            "IfcSanitaryTerminal",
            "IfcTank",
            "IfcWasteTerminal",
            "IfcInterceptor",
        ],
        "ELE": [
            "IfcCableCarrier",
            "IfcCableSegment",
            "IfcCableFitting",
            "IfcLightFixture",
            "IfcLamp",
            "IfcElectric",
            "IfcOutlet",
            "IfcSwitchingDevice",
            "IfcJunctionBox",
            "IfcDistributionBoard",
            "IfcProtectiveDevice",
            "IfcCommunicationsAppliance",
            "IfcAlarm",
            "IfcSensor",
        ],
    },
    # Element-name keywords that override the class-based discipline (case-insensitive).
    "name_overrides": {"DRN": ["drain", "sewer", "waste", "soil", "storm"], "FP": ["sprinkler", "fire"]},
    "severity": {"critical": 0.10, "major": 0.025},
}

SEVERITY_ORDER = {"info": 0, "minor": 1, "major": 2, "critical": 3}
# Issues in these states are passed through as they are, never regrouped (and so never reopened).
DONE_STATUSES = {"closed", "resolved"}
# First match wins in these maps, so project entries are checked before the defaults.
ORDERED_RULES = ("disciplines", "name_overrides")


def load_rules(path: Path | None) -> dict[str, Any]:
    rules = json.loads(json.dumps(DEFAULT_RULES))
    if path:
        user = json.loads(path.read_text(encoding="utf-8"))
        for key, value in user.items():
            if isinstance(value, dict) and key in ORDERED_RULES and isinstance(rules.get(key), dict):
                rules[key] = {**value, **{k: v for k, v in rules[key].items() if k not in value}}
            elif isinstance(value, dict) and isinstance(rules.get(key), dict):
                rules[key].update(value)
            else:
                rules[key] = value
    return rules


def discipline(element: dict[str, Any], rules: dict[str, Any]) -> str:
    # Only the element's own name: a model file name such as "Firestation-STR.ifc" says nothing
    # about the element.
    text = str(element.get("name") or "").lower()
    for disc, words in rules["name_overrides"].items():
        if any(str(w).lower() in text for w in words):
            return disc
    cls = str(element.get("ifc_class") or "")
    for disc, prefixes in rules["disciplines"].items():
        if any(cls.startswith(p) for p in prefixes):
            return disc
    model = str(element.get("model") or "").upper()
    for disc in rules["ranks"]:
        if disc != "OTHER" and disc in model:
            return disc
    return "OTHER"


def responsible(discs: list[str], rules: dict[str, Any]) -> str:
    ranks = rules["ranks"]
    return min(discs, key=lambda d: (ranks.get(d, 0), d)) if discs else "OTHER"


def severity_for(issue: dict[str, Any], rules: dict[str, Any]) -> str:
    data = issue.get("data") or {}
    mode = str(data.get("mode") or "").lower()
    dist = data.get("distance")
    if mode.startswith("dup"):
        return "major"
    if mode.startswith("clearance"):
        return "minor"
    if dist is None:
        return issue.get("severity") or "major"
    depth = abs(float(dist))
    thresholds = rules["severity"]
    if depth >= thresholds["critical"]:
        return "critical"
    if depth >= thresholds["major"]:
        return "major"
    return "minor"


def element_key(e: dict[str, Any], owner: str = "") -> str:
    """Identity of an element. Without guid, element_id or path, a name (often a type name such
    as "Basic Wall: Generic 200mm") is not unique, so the element is keyed to its issue ``owner``.
    """
    ident = e.get("guid") or e.get("element_id") or e.get("path")
    if ident:
        return f"{e.get('model')}:{ident}"
    return f"{e.get('model')}:{owner}:{e.get('name')}"


def issue_elements(issue: dict[str, Any]) -> list[tuple[str, dict[str, Any]]]:
    return [(element_key(e, f"{issue.get('id')}#{n}"), e) for n, e in enumerate(issue.get("elements", []))]


def is_done(issue: dict[str, Any]) -> bool:
    return str(issue.get("status") or "open").lower() in DONE_STATUSES


def annotate(issues: list[dict[str, Any]], rules: dict[str, Any]) -> None:
    for issue in issues:
        discs = [discipline(e, rules) for e in issue.get("elements", [])]
        issue.setdefault("data", {})
        issue["data"]["disciplines"] = discs
        owner = responsible(discs, rules)
        issue["data"]["responsible"] = owner
        issue["data"]["internal"] = len(set(discs)) == 1
        issue["severity"] = severity_for(issue, rules)
        issue["assigned_to"] = issue.get("assigned_to") or owner
        pair = "-".join(sorted(set(discs))) or "OTHER"
        issue["labels"] = sorted(set(issue.get("labels") or []) | set(discs) | {pair})


def group_by_element(issues: list[dict[str, Any]]) -> dict[str, list[dict[str, Any]]]:
    counts = Counter(key for i in issues for key, _ in issue_elements(i))
    groups: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for issue in issues:
        keys = [key for key, _ in issue_elements(issue)]
        if not keys:
            groups["(no elements)"].append(issue)
            continue
        anchor = max(keys, key=lambda k: (counts[k], k))
        groups[anchor].append(issue)
    return groups


def group_by_cell(
    issues: list[dict[str, Any]], cell: float, cell_z: float
) -> dict[str, list[dict[str, Any]]]:
    groups: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for issue in issues:
        loc = issue.get("location")
        if not loc:
            groups["(no location)"].append(issue)
            continue
        ix, iy, iz = math.floor(loc[0] / cell), math.floor(loc[1] / cell), math.floor(loc[2] / cell_z)
        groups[f"cell {ix},{iy},{iz}"].append(issue)
    return groups


def collapse(name: str, members: list[dict[str, Any]], n: int, by: str) -> dict[str, Any]:
    if len(members) == 1:
        single = dict(members[0])
        single["id"] = f"CG-{n:04d}"
        single["data"] = {**single.get("data", {}), "group": name, "members": [members[0]["id"]]}
        return single
    severity = max((m["severity"] for m in members), key=lambda s: SEVERITY_ORDER.get(s, 0))
    owners = Counter(m["data"]["responsible"] for m in members)
    owner = owners.most_common(1)[0][0]
    elements: dict[str, dict[str, Any]] = {}
    for m in members:
        for key, e in issue_elements(m):
            elements.setdefault(key, e)
    locs = [m["location"] for m in members if m.get("location")]
    centre = [round(sum(c) / len(locs), 4) for c in zip(*locs, strict=False)] if locs else None
    if by == "element":
        anchor = elements.get(name, {})
        label = f"{anchor.get('ifc_class', 'Element')} {anchor.get('name') or anchor.get('guid')}"
        title = f"{label}: {len(members)} clashes"
    else:
        title = f"{name}: {len(members)} clashes"
    labels = sorted({lab for m in members for lab in m.get("labels", [])})
    return {
        "id": f"CG-{n:04d}",
        "title": title,
        "description": f"{len(members)} clashes grouped by {by}. Responsible: {owner}. "
        + "Members: "
        + ", ".join(m["id"] for m in members),
        "category": "clash",
        "severity": severity,
        "status": "open",
        "location": centre,
        "elements": list(elements.values()),
        "labels": labels,
        "assigned_to": owner,
        "data": {
            "group": name,
            "grouped_by": by,
            "responsible": owner,
            "members": [m["id"] for m in members],
            "max_distance": max((abs(m["data"].get("distance") or 0) for m in members), default=None),
        },
    }


def triage(doc: dict[str, Any], rules: dict[str, Any], by: str, cell: float, cell_z: float) -> dict[str, Any]:
    issues = [i for i in doc.get("issues", []) if i.get("category", "clash") == "clash"]
    annotate(issues, rules)
    if by == "none":
        out = issues
    else:
        # Closed and resolved clashes keep their own issue and status; only live ones are grouped.
        live = [i for i in issues if not is_done(i)]
        done = [i for i in issues if is_done(i)]
        groups = group_by_element(live) if by == "element" else group_by_cell(live, cell, cell_z)
        ordered = sorted(
            groups.items(),
            key=lambda kv: (-max(SEVERITY_ORDER.get(i["severity"], 0) for i in kv[1]), -len(kv[1]), kv[0]),
        )
        out = [collapse(name, members, n, by) for n, (name, members) in enumerate(ordered, 1)]
        out += done
    return {
        "schema": "bim-skills/issues@1",
        "source": "coordination/clash-triage",
        "generated": dt.datetime.now(dt.timezone.utc)
        .replace(microsecond=0)
        .isoformat()
        .replace("+00:00", "Z"),
        "models": doc.get("models", []),
        "issues": out,
    }


def summary_table(result: dict[str, Any]) -> str:
    issues = result["issues"]
    if not issues:
        return "Nothing to triage."
    by_owner: dict[str, Counter] = defaultdict(Counter)
    for i in issues:
        by_owner[i.get("assigned_to") or "OTHER"][i["severity"]] += 1
    sev = ["critical", "major", "minor", "info"]
    head = ["responsible", *sev, "total"]
    rows = [
        [owner, *(str(c[s]) for s in sev), str(sum(c.values()))]
        for owner, c in sorted(by_owner.items(), key=lambda kv: -sum(kv[1].values()))
    ]
    widths = [max(len(x) for x in col) for col in zip(head, *rows, strict=False)]
    fmt = lambda cells: "  ".join(c.ljust(w) for c, w in zip(cells, widths, strict=False))  # noqa: E731
    lines = [fmt(head), fmt(["-" * w for w in widths]), *map(fmt, rows), ""]
    lines += [
        f"{i['id']}  {i['severity']:<8}  {i.get('assigned_to') or '':<6}  {i.get('title', '')}"
        for i in issues
    ]
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description="Group clashes, set severity and assign responsibility.")
    p.add_argument("issues", type=Path, help="issues JSON (bim-skills/issues@1)")
    p.add_argument("--group-by", choices=("element", "cell", "none"), default="element")
    p.add_argument("--cell", type=float, default=5.0, help="plan grid cell size in m (group-by cell)")
    p.add_argument("--cell-z", type=float, default=3.0, help="vertical cell size in m (group-by cell)")
    p.add_argument("--rules", type=Path, help="JSON overriding ranks, disciplines, name_overrides, severity")
    p.add_argument("--format", choices=("issues", "table"), default="issues")
    p.add_argument("--output", type=Path, help="write to this file instead of stdout")
    args = p.parse_args(argv)

    try:
        doc = json.loads(args.issues.read_text(encoding="utf-8"))
        rules = load_rules(args.rules)
    except (OSError, json.JSONDecodeError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    if doc.get("schema") != "bim-skills/issues@1":
        print("error: input is not bim-skills/issues@1 JSON", file=sys.stderr)
        return 2
    if args.cell <= 0 or args.cell_z <= 0:
        print("error: --cell and --cell-z must be positive", file=sys.stderr)
        return 2

    result = triage(doc, rules, args.group_by, args.cell, args.cell_z)
    text = summary_table(result) if args.format == "table" else json.dumps(result, indent=2)
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(text + "\n", encoding="utf-8")
        print(summary_table(result), file=sys.stderr)
    else:
        print(text)
    return 1 if result["issues"] else 0


if __name__ == "__main__":
    sys.exit(main())
