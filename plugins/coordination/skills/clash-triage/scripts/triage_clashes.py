# /// script
# requires-python = ">=3.10"
# dependencies = ["ifcopenshell>=0.8.4,<0.9"]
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
* **Name keywords** (``name_overrides``) only re-classify distribution elements
  (``IfcPipe*``, ``IfcFlow*``, ``IfcDistribution*``...), proxies and elements without an IFC
  class (Navisworks items): a wall named "WAL-FIRE-200" stays ARC.
* **Walls and slabs** take the discipline token of their model file name when it has one
  (``PRJ-STR-01.ifc`` -> STR), because load-bearing walls and slabs belong to structure.
* **Severity** of hard clashes from penetration depth: >= 0.10 m critical, >= 0.025 m major,
  otherwise minor. Clearance clashes are minor, duplicates major. Any clash with an element
  of a ``critical_classes`` class (empty by default) is critical. A hard clash between a
  ``structural_review_classes`` element (beams and columns by default) and another
  discipline is at least major and labelled ``STR-review`` (``data.structural_review``):
  an opening in a primary member is a structural decision whatever its depth.
  ``test_severity`` (test name or glob -> severity) overrides all of this per test.
* **People and disciplines**: ``data.discipline`` is the responsible discipline;
  ``assigned_to`` keeps a person given by the source (Navisworks Assigned To) and falls back
  to the discipline only when there is none. The summary groups by ``data.discipline``.
* **Location** (``--locate model.ifc ...``): the storey of the clashing elements, read from
  the IFC models by GlobalId, goes to ``data.area`` (the tracker's ``area`` column).
* **Grouping**: ``element`` puts each clash under the element it shares with the most
  other clashes (one beam hit by 12 ducts = one issue); ``cell`` buckets clashes in a
  spatial grid (``--cell`` m in plan, ``--cell-z`` m in height); ``none`` keeps one issue
  per clash.
  Closed and resolved clashes are never grouped: they pass through with their own id
  and status.
* **Stable keys**: every output issue has ``data.key`` (kept from the clash for single
  issues, a hash of the anchor element or cell for groups) and ``data.member_keys``. Ids
  (``CG-0001``) are renumbered each run, and a revision or date at the end of a model file
  name (``STR_v2.ifc``) is left out of the hash; use ``key`` to follow an issue across runs and as
  the BCF topic GUID source.
* **Project rules**: ``disciplines`` and ``name_overrides`` entries from ``--rules`` are
  checked before the defaults. Every discipline they name needs a rank. Name keywords match
  the element name (case-insensitive),
  not the model file name.

Examples::

    uv run scripts/triage_clashes.py clashes.json --output triaged.json
    uv run scripts/triage_clashes.py clashes.json --group-by cell --cell 6 --format table
    uv run scripts/triage_clashes.py clashes.json --group-by none --output annotated.json
    uv run scripts/triage_clashes.py clashes.json --locate STR.ifc MEP.ifc --output triaged.json

Exit codes: 0 nothing to triage, 1 issues written, 2 usage or input error.
"""

from __future__ import annotations

import argparse
import datetime as dt
import fnmatch
import hashlib
import json
import math
import re
import sys
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any

DEFAULT_RULES: dict[str, Any] = {
    "ranks": {
        "STR": 100,
        "ARC": 80,
        "DRN": 70,
        "HVAC": 60,
        "PLU": 50,
        "MEP": 45,
        "FP": 40,
        "ELE": 30,
        "OTHER": 10,
    },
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
            "IfcBearing",
            "IfcCaissonFoundation",
            "IfcDeepFoundation",
            "IfcFastener",
            "IfcMechanicalFastener",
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
            "IfcSystemFurnitureElement",
            "IfcShadingDevice",
            "IfcChimney",
            "IfcTransportElement",  # lifts and escalators: fixed shafts, services go around them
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
            "IfcSpaceHeater",
            "IfcHumidifier",
            "IfcCooledBeam",
            "IfcCondenser",
            "IfcCompressor",
            "IfcEvaporat",
            "IfcHeatExchanger",
            "IfcBurner",
            "IfcTubeBundle",
            "IfcFilter",
        ],
        "DRN": ["IfcDistributionChamberElement", "IfcStackTerminal"],
        "FP": ["IfcFireSuppressionTerminal"],
        "PLU": [
            "IfcPipe",
            "IfcValve",
            "IfcPump",
            "IfcSanitaryTerminal",
            "IfcTank",
            "IfcWasteTerminal",
            "IfcInterceptor",
            "IfcLiquidTerminal",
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
            "IfcProtectiveDevice",
            "IfcCommunicationsAppliance",
            "IfcAlarm",
            "IfcSensor",
            "IfcTransformer",
            "IfcMotorConnection",
            "IfcSolarDevice",
            "IfcDistributionBoard",
            "IfcAudioVisualAppliance",
            "IfcMobileTelecommunicationsAppliance",
            "IfcSignal",
            "IfcActuator",
            "IfcController",
            "IfcUnitaryControlElement",
        ],
        # Equipment of no single service: sits between the named services (rank 45).
        "MEP": ["IfcFlowMeter", "IfcFlowInstrument", "IfcEngine", "IfcMedicalDevice", "IfcVibrationIsolator"],
    },
    # Element-name keywords that override the class-based discipline (case-insensitive).
    # Only applied to the classes below, to proxies and to elements without an IFC class: a
    # wall called "WAL-FIRE-200" is still architecture.
    "name_overrides": {"DRN": ["drain", "sewer", "waste", "soil", "storm"], "FP": ["sprinkler", "fp-"]},
    "name_override_classes": [
        "IfcPipe",
        "IfcFlow",
        "IfcDistribution",
        "IfcFireSuppression",
        "IfcSanitary",
        "IfcWaste",
        "IfcValve",
        "IfcBuildingElementProxy",
    ],
    # IFC2X3 exports MEP as generic classes (IfcFlowSegment for ducts, pipes and cable trays).
    # For them: model file token first, then these name keywords, else "MEP".
    "generic_mep_classes": [
        "IfcFlowSegment",
        "IfcFlowFitting",
        "IfcFlowTerminal",
        "IfcFlowController",
        "IfcFlowMovingDevice",
        "IfcFlowStorageDevice",
        "IfcFlowTreatmentDevice",
        "IfcEnergyConversionDevice",
        "IfcDistributionControlElement",
        "IfcDistributionFlowElement",
        "IfcDistributionElement",
    ],
    "generic_mep_keywords": {
        "HVAC": ["duct", "air", "ventil", "ahu", "fan", "damper", "diffuser", "grille"],
        "PLU": ["pipe", "water", "valve", "pump", "sanitary", "plumb"],
        "ELE": ["cable", "tray", "light", "electr", "conduit", "busbar", "trunking"],
    },
    # For these classes a discipline token in the model file name wins (STR walls and slabs).
    "model_first_classes": ["IfcWall", "IfcSlab"],
    # Any clash that involves one of these classes is critical (e.g. ["IfcColumn", "IfcBeam"]).
    "critical_classes": [],
    # A hard clash between one of these and another discipline is at least major and goes to
    # structural review: an opening in a primary member is a structural decision.
    "structural_review_classes": ["IfcBeam", "IfcColumn"],
    # Severity per clash test (name or glob), applied last: {"13 HVAC x ELE*": "major"}.
    "test_severity": {},
    "severity": {"critical": 0.10, "major": 0.025},
}

SEVERITY_ORDER = {"info": 0, "minor": 1, "major": 2, "critical": 3}
# Issues in these states are passed through as they are, never regrouped (and so never reopened).
DONE_STATUSES = {"closed", "resolved"}
# First match wins in these maps, so project entries are checked before the defaults.
ORDERED_RULES = ("disciplines", "name_overrides", "generic_mep_keywords")


class RulesError(ValueError):
    """A --rules file with missing or malformed keys."""


def load_rules(path: Path | None) -> dict[str, Any]:
    rules = json.loads(json.dumps(DEFAULT_RULES))
    if path:
        user = json.loads(path.read_bytes())
        if not isinstance(user, dict):
            raise RulesError("rules file must be a JSON object")
        unknown = sorted(k for k in user if k not in rules and not k.startswith("_"))
        if unknown:
            raise RulesError(f"unknown key(s) {', '.join(unknown)}; known: {', '.join(rules)}")
        for key, value in user.items():
            if isinstance(value, dict) and key in ORDERED_RULES and isinstance(rules.get(key), dict):
                rules[key] = {**value, **{k: v for k, v in rules[key].items() if k not in value}}
            elif isinstance(value, dict) and isinstance(rules.get(key), dict):
                rules[key].update(value)
            else:
                rules[key] = value
    validate_rules(rules)
    return rules


def validate_rules(rules: dict[str, Any]) -> None:
    for key in (
        "ranks",
        "disciplines",
        "name_overrides",
        "severity",
        "generic_mep_keywords",
        "test_severity",
    ):
        if not isinstance(rules.get(key), dict):
            raise RulesError(f"'{key}' must be an object")
    for pattern, value in rules["test_severity"].items():
        if value not in SEVERITY_ORDER:
            raise RulesError(f"'test_severity.{pattern}' must be one of {', '.join(SEVERITY_ORDER)}")
    for key in ("critical", "major"):
        if not isinstance(rules["severity"].get(key), (int, float)):
            raise RulesError(f"'severity.{key}' must be a number (metres)")
    for key in (
        "name_override_classes",
        "model_first_classes",
        "critical_classes",
        "generic_mep_classes",
        "structural_review_classes",
    ):
        if not isinstance(rules.get(key), list):
            raise RulesError(f"'{key}' must be a list of IFC class names")
    for key in ("disciplines", "name_overrides", "generic_mep_keywords"):
        for disc, words in rules[key].items():
            if not isinstance(words, list):
                raise RulesError(f"'{key}.{disc}' must be a list")
            # Without a rank the discipline would lose to every other one and always move.
            if disc not in rules["ranks"]:
                raise RulesError(f"'{key}' uses discipline '{disc}', which has no entry in 'ranks'")
    for disc, rank in rules["ranks"].items():
        if isinstance(rank, bool) or not isinstance(rank, (int, float)):
            raise RulesError(f"'ranks.{disc}' must be a number")


def model_discipline(element: dict[str, Any], rules: dict[str, Any]) -> str | None:
    """Discipline token in the model file name ("PRJ-STR-01.ifc" -> STR), whole tokens only."""
    tokens = set(re.split(r"[^A-Z0-9]+", str(element.get("model") or "").upper()))
    return next((d for d in rules["ranks"] if d != "OTHER" and d in tokens), None)


def discipline(element: dict[str, Any], rules: dict[str, Any]) -> str:
    cls = str(element.get("ifc_class") or "")
    is_ifc = cls.lower().startswith("ifc")
    # Name keywords only for distribution elements, proxies and non-IFC items (Navisworks
    # "Solid"); only the element's own name, never the model file name.
    if not is_ifc or any(cls.startswith(p) for p in rules["name_override_classes"]):
        text = str(element.get("name") or "").lower()
        for disc, words in rules["name_overrides"].items():
            if any(str(w).lower() in text for w in words):
                return disc
    if cls in rules["generic_mep_classes"]:
        from_model = model_discipline(element, rules)
        if from_model:
            return from_model
        text = str(element.get("name") or "").lower()
        for disc, words in rules["generic_mep_keywords"].items():
            if any(str(w).lower() in text for w in words):
                return disc
        return "MEP"
    if any(cls.startswith(p) for p in rules["model_first_classes"]):
        from_model = model_discipline(element, rules)
        if from_model:
            return from_model
    for disc, prefixes in rules["disciplines"].items():
        if any(cls.startswith(p) for p in prefixes):
            return disc
    return model_discipline(element, rules) or "OTHER"


def responsible(discs: list[str], rules: dict[str, Any]) -> str:
    ranks = rules["ranks"]
    return min(discs, key=lambda d: (ranks.get(d, 0), d)) if discs else "OTHER"


def test_severity(issue: dict[str, Any], rules: dict[str, Any]) -> str | None:
    """Severity set for the issue's clash test in ``test_severity`` (exact name or glob)."""
    test = str((issue.get("data") or {}).get("test") or "")
    for pattern, value in rules.get("test_severity", {}).items():
        if test == pattern or fnmatch.fnmatchcase(test, pattern):
            return value
    return None


def structural_review(issue: dict[str, Any], discs: list[str], rules: dict[str, Any]) -> bool:
    """A hard clash between a primary structural member and another discipline."""
    data = issue.get("data") or {}
    mode = str(data.get("mode") or "intersection").lower()
    if mode.startswith(("clearance", "dup")):
        return False
    review = tuple(rules.get("structural_review_classes") or ())
    classes = [str(e.get("ifc_class") or "") for e in issue.get("elements", [])]
    hit = [c.startswith(review) for c in classes] if review else []
    return any(hit) and len(set(discs)) > 1


def severity_for(issue: dict[str, Any], rules: dict[str, Any]) -> str:
    data = issue.get("data") or {}
    mode = str(data.get("mode") or "").lower()
    dist = data.get("distance")
    critical = tuple(rules.get("critical_classes") or ())
    classes = [str(e.get("ifc_class") or "") for e in issue.get("elements", [])]
    if critical and any(c.startswith(critical) for c in classes):
        return "critical"
    if mode.startswith("dup"):
        return "major"
    if mode.startswith("clearance") and data.get("clash_type") == "collision":
        return "major"  # solids overlap; the clearance run cannot measure the depth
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


# Revision or date at the end of a model file name: STR_v2.ifc, STR-P03.ifc, STR_2026-12-01.ifc.
# Keep this function identical in ifc_clash.py and triage_clashes.py.
REVISION_SUFFIX = re.compile(
    r"([-_. ]+(v|ver|r|rev|p|c)[-_. ]?\d+(\.\d+)*|[-_. ]+20\d\d-?\d\d-?\d\d)+$", re.I
)


def stable_model_name(name: str | None) -> str:
    """Model file name without its revision suffix, so keys survive the next issue of a model."""
    stem, dot, ext = str(name).rpartition(".")
    if not dot or not ext.isalnum() or ext.isdigit():
        stem, dot, ext = str(name), "", ""
    return (REVISION_SUFFIX.sub("", stem) or stem) + dot + ext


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
        issue["data"]["discipline"] = owner
        issue["data"]["internal"] = len(set(discs)) == 1
        severity = severity_for(issue, rules)
        review = structural_review(issue, discs, rules)
        issue["data"]["structural_review"] = review
        if review and SEVERITY_ORDER[severity] < SEVERITY_ORDER["major"]:
            severity = "major"
        issue["severity"] = test_severity(issue, rules) or severity
        issue["assigned_to"] = issue.get("assigned_to") or owner
        pair = "-".join(sorted(set(discs))) or "OTHER"
        extra = {"STR-review"} if review else set()
        issue["labels"] = sorted(set(issue.get("labels") or []) | set(discs) | {pair} | extra)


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


def member_key(issue: dict[str, Any]) -> str:
    """The stable key of one clash: ``data.key`` from the clash run, else its elements."""
    key = (issue.get("data") or {}).get("key")
    if key:
        return str(key)
    stable = {**issue}
    stable["elements"] = [
        {**e, "model": stable_model_name(e.get("model"))} for e in issue.get("elements", [])
    ]
    idents = sorted(k for k, _ in issue_elements(stable))
    return hashlib.sha1("|".join(idents or [str(issue.get("id"))]).encode()).hexdigest()[:12]


def group_key(name: str, by: str, anchor: dict[str, Any] | None = None) -> str:
    """Key of a group: the cell, or the anchor element without the revision of its model file."""
    model = str((anchor or {}).get("model"))
    if anchor and name.startswith(model + ":"):
        name = stable_model_name(model) + name[len(model) :]
    return hashlib.sha1(f"group:{by}:{name}".encode()).hexdigest()[:12]


def issue_tests(issue: dict[str, Any]) -> list[str]:
    """Clash test names of an issue (a group can carry several)."""
    data = issue.get("data") or {}
    if isinstance(data.get("tests"), list):
        return [str(t).strip() for t in data["tests"] if str(t).strip()]
    return [t.strip() for t in str(data.get("test") or "").split(";") if t.strip()]


def collapse(name: str, members: list[dict[str, Any]], n: int, by: str) -> dict[str, Any]:
    keys = [member_key(m) for m in members]
    if len(members) == 1:
        single = dict(members[0])
        single["id"] = f"CG-{n:04d}"
        single["data"] = {
            **single.get("data", {}),
            "key": keys[0],
            "group": name,
            "members": [members[0]["id"]],
            "member_keys": keys,
        }
        return single
    severity = max((m["severity"] for m in members), key=lambda s: SEVERITY_ORDER.get(s, 0))
    owners = Counter(m["data"]["responsible"] for m in members)
    owner = owners.most_common(1)[0][0]
    tests = sorted({t for m in members for t in issue_tests(m) if t})
    modes = sorted({str((m.get("data") or {}).get("mode") or "intersection").lower() for m in members})
    clash_types = sorted({str((m.get("data") or {}).get("clash_type") or "") for m in members} - {""})
    # Keep a person a source assigned (Navisworks); fall back to the discipline.
    people = Counter(
        str(m.get("assigned_to"))
        for m in members
        if m.get("assigned_to") and m.get("assigned_to") not in owners
    )
    assigned = people.most_common(1)[0][0] if people else owner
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
    category = "geometry" if all(m.get("category") == "geometry" for m in members) else "clash"
    max_distance = max(
        (
            abs(m["data"].get("distance") or 0)
            for m in members
            if not str(m["data"].get("mode") or "intersection").lower().startswith(("clearance", "dup"))
        ),
        default=None,
    )
    data = {
        "key": group_key(name, by, elements.get(name)),
        "group": name,
        "grouped_by": by,
        "responsible": owner,
        "discipline": owner,
        "structural_review": any(m["data"].get("structural_review") for m in members),
        "area": next((m["data"]["area"] for m in members if m["data"].get("area")), None),
        "members": [m["id"] for m in members],
        "member_keys": keys,
        # provenance kept from the members: tracker rows, test-run guards and QA patterns need it
        "test": "; ".join(tests),
        "tests": tests,
        "mode": modes[0] if len(modes) == 1 else "mixed",
        "modes": modes,
        # penetration depth only: clearance gaps measure something else
        "max_distance": max_distance,
        "distance": max_distance,
    }
    if len(clash_types) == 1:
        data["clash_type"] = clash_types[0]
    elif clash_types:
        data["clash_types"] = clash_types
    return {
        "id": f"CG-{n:04d}",
        "title": title,
        "description": f"{len(members)} clashes grouped by {by}. Responsible: {owner}. "
        + "Members: "
        + ", ".join(m["id"] for m in members),
        "category": category,
        "severity": severity,
        "status": "open",
        "location": centre,
        "elements": list(elements.values()),
        "labels": labels,
        "assigned_to": assigned,
        "data": data,
    }


def locate(issues: list[dict[str, Any]], paths: list[Path]) -> int:
    """Write the storey of each issue's elements to ``data.area``; return issues located."""
    import ifcopenshell
    import ifcopenshell.util.element as uel

    storeys: dict[str, str] = {}
    for path in paths:
        model = ifcopenshell.open(str(path))
        for el in model.by_type("IfcElement"):
            current, seen = el, set()
            while current is not None and current.id() not in seen:
                seen.add(current.id())
                container = uel.get_container(current)
                if container is not None:
                    storeys[el.GlobalId] = str(container.Name or container.GlobalId)
                    break
                current = uel.get_aggregate(current)
    located = 0
    for issue in issues:
        names = sorted({storeys[e["guid"]] for e in issue.get("elements", []) if e.get("guid") in storeys})
        if names:
            issue.setdefault("data", {})["area"] = " / ".join(names)
            located += 1
    return located


def is_clash(issue: dict[str, Any]) -> bool:
    mode = str((issue.get("data") or {}).get("mode") or "")
    return issue.get("category", "clash") == "clash" or mode.startswith("dup")


def triage(
    doc: dict[str, Any],
    rules: dict[str, Any],
    by: str,
    cell: float,
    cell_z: float,
    models: list[Path] | None = None,
) -> dict[str, Any]:
    issues = [i for i in doc.get("issues", []) if is_clash(i)]
    dropped = len(doc.get("issues", [])) - len(issues)
    if dropped:
        print(f"warning: {dropped} non-clash issue(s) left out (category is not 'clash')", file=sys.stderr)
    annotate(issues, rules)
    other = Counter(
        str(e.get("ifc_class") or e.get("item_type") or "(no class)")
        for i in issues
        for e, disc in zip(i.get("elements", []), i["data"]["disciplines"], strict=False)
        if disc == "OTHER"
    )
    if other:
        print(
            "warning: no discipline rule for "
            + ", ".join(f"{cls} ({n})" for cls, n in other.most_common())
            + ": treated as OTHER, the lowest rank, so these move for everything; add them to "
            "'disciplines' or 'name_overrides' in --rules",
            file=sys.stderr,
        )
    if models:
        located = locate(issues, models)
        if located < len(issues):
            print(
                f"warning: {len(issues) - located} of {len(issues)} issue(s) have no element in the "
                "--locate models (GlobalIds differ?)",
                file=sys.stderr,
            )
    for issue in issues:
        issue["data"]["key"] = member_key(issue)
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
        used: set[str] = set()
        for issue in out:  # two issues of one model loaded together: the names must tell them apart
            data = issue["data"]
            if data["key"] in used and data.get("grouped_by"):
                data["key"] = group_key(data["group"], by)
            used.add(data["key"])
    return {
        "schema": "bim-skills/issues@1",
        "source": "coordination/clash-triage",
        "generated": dt.datetime.now(dt.timezone.utc)
        .replace(microsecond=0)
        .isoformat()
        .replace("+00:00", "Z"),
        "models": doc.get("models", []),
        # tests that ran (from clash-detection): update_tracker.py closes rows of these only.
        # Keep a present-but-empty coverage list: it means no test ran, not "no coverage".
        **({"coverage": doc["coverage"]} if doc.get("coverage") is not None else {}),
        **({"skipped_checks": doc["skipped_checks"]} if doc.get("skipped_checks") else {}),
        "issues": out,
    }


def owner_of(issue: dict[str, Any]) -> str:
    data = issue.get("data") or {}
    return str(data.get("discipline") or data.get("responsible") or issue.get("assigned_to") or "OTHER")


def summary_table(result: dict[str, Any]) -> str:
    issues = result["issues"]
    if not issues:
        return "Nothing to triage."
    by_owner: dict[str, Counter] = defaultdict(Counter)
    for i in issues:
        by_owner[owner_of(i)][i["severity"]] += 1
    sev = ["critical", "major", "minor", "info"]
    head = ["discipline", *sev, "total"]
    rows = [
        [owner, *(str(c[s]) for s in sev), str(sum(c.values()))]
        for owner, c in sorted(by_owner.items(), key=lambda kv: -sum(kv[1].values()))
    ]
    widths = [max(len(x) for x in col) for col in zip(head, *rows, strict=False)]
    fmt = lambda cells: "  ".join(c.ljust(w) for c, w in zip(cells, widths, strict=False))  # noqa: E731
    lines = [fmt(head), fmt(["-" * w for w in widths]), *map(fmt, rows), ""]
    lines += [f"{i['id']}  {i['severity']:<8}  {owner_of(i):<6}  {i.get('title', '')}" for i in issues]
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description="Group clashes, set severity and assign responsibility.")
    p.add_argument("issues", type=Path, help="issues JSON (bim-skills/issues@1)")
    p.add_argument("--group-by", choices=("element", "cell", "none"), default="element")
    p.add_argument("--cell", type=float, default=5.0, help="plan grid cell size in m (group-by cell)")
    p.add_argument("--cell-z", type=float, default=3.0, help="vertical cell size in m (group-by cell)")
    p.add_argument("--rules", type=Path, help="JSON overriding ranks, disciplines, name_overrides, severity")
    p.add_argument(
        "--locate",
        type=Path,
        nargs="+",
        metavar="MODEL",
        help="IFC models of the clash run: write the elements' storey to data.area",
    )
    p.add_argument("--format", choices=("issues", "table"), default="issues")
    p.add_argument("--output", type=Path, help="write to this file instead of stdout")
    args = p.parse_args(argv)
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")

    try:
        doc = json.loads(args.issues.read_bytes())
        rules = load_rules(args.rules)
    except (OSError, ValueError) as exc:  # bad JSON, undecodable text, RulesError
        print(f"error: {exc}", file=sys.stderr)
        return 2
    if not isinstance(doc, dict) or doc.get("schema") != "bim-skills/issues@1":
        print("error: input is not bim-skills/issues@1 JSON", file=sys.stderr)
        return 2
    if not isinstance(doc.get("issues"), list):
        print("error: input has no 'issues' list", file=sys.stderr)
        return 2
    if args.cell <= 0 or args.cell_z <= 0:
        print("error: --cell and --cell-z must be positive", file=sys.stderr)
        return 2
    missing = [str(p) for p in args.locate or [] if not p.is_file()]
    if missing:
        print(f"error: --locate model not found: {', '.join(missing)}", file=sys.stderr)
        return 2

    try:
        result = triage(doc, rules, args.group_by, args.cell, args.cell_z, args.locate)
    except Exception as exc:  # unreadable --locate model
        print(f"error: {exc}", file=sys.stderr)
        return 2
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
