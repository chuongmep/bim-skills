# /// script
# requires-python = ">=3.10"
# dependencies = ["ifcopenshell>=0.8.4,<0.9"]
# ///
"""Link schedule tasks to IFC elements and check the links before building a 4D model.

Tasks come from a CSV exported from the scheduling tool (MS Project, Primavera P6...):
``id,name,start,finish[,selector]`` with ISO dates (YYYY-MM-DD). Elements are linked in
one of two ways:

* ``--task-property Pset.Prop``: each element carries the task id in a property;
* a ``selector`` column: conditions joined by ``;`` that all must match, for example
  ``class=IfcWall;storey=Level 1`` or ``type=WAL-EXT-200`` or ``Pset_X.Zone=A`` or
  ``name~CORE``.

Findings: duplicate-task, bad-dates, task-no-elements, unlinked-elements,
multiple-tasks (an element linked to more than one task), unknown-task (a property value
that is not a task id).

Examples::

    uv run scripts/link_schedule.py model.ifc tasks.csv --out links.csv
    uv run scripts/link_schedule.py model.ifc tasks.csv --task-property Pset_Construction.TaskId

Exit codes: 0 clean, 1 findings, 2 usage or read error.
"""

from __future__ import annotations

import argparse
import csv
import json
import sys
from collections import defaultdict
from datetime import date
from pathlib import Path


def parse_tasks(path: Path) -> tuple[list[dict], list[dict]]:
    findings: list[dict] = []
    with path.open(encoding="utf-8-sig", newline="") as fh:
        rows = list(csv.DictReader(fh))
    if not rows or not {"id", "name", "start", "finish"} <= set(rows[0]):
        raise ValueError("tasks CSV needs the columns id, name, start, finish")
    seen: set[str] = set()
    tasks = []
    for row in rows:
        tid = (row.get("id") or "").strip()
        if tid in seen:
            findings.append({"rule": "duplicate-task", "detail": tid})
            continue
        seen.add(tid)
        try:
            start, finish = (
                date.fromisoformat(row["start"].strip()),
                date.fromisoformat(row["finish"].strip()),
            )
            if finish < start:
                findings.append(
                    {"rule": "bad-dates", "detail": f"{tid}: finish {finish} before start {start}"}
                )
        except ValueError:
            findings.append({"rule": "bad-dates", "detail": f"{tid}: dates must be YYYY-MM-DD"})
            start = finish = None
        tasks.append(
            {
                "id": tid,
                "name": row["name"],
                "start": start,
                "finish": finish,
                "selector": (row.get("selector") or "").strip(),
            }
        )
    return tasks, findings


def element_facts(element) -> dict:
    import ifcopenshell.util.element as ue

    etype = ue.get_type(element)
    storey = ue.get_container(element)
    return {
        "class": element,
        "type": etype.Name if etype else "",
        "storey": storey.Name if storey else "",
        "name": element.Name or "",
        "psets": ue.get_psets(element),
    }


def matches(facts: dict, selector: str) -> bool:
    for cond in filter(None, (c.strip() for c in selector.split(";"))):
        if "~" in cond and "=" not in cond:
            key, value = cond.split("~", 1)
            if key.strip() != "name" or value.strip().lower() not in facts["name"].lower():
                return False
            continue
        if "=" not in cond:
            raise ValueError(f"bad selector condition {cond!r}")
        key, value = (s.strip() for s in cond.split("=", 1))
        if key == "class":
            if not facts["class"].is_a(value):
                return False
        elif key in ("type", "storey", "name"):
            if facts[key] != value:
                return False
        elif "." in key:
            pset, prop = key.split(".", 1)
            if str(facts["psets"].get(pset, {}).get(prop)) != value:
                return False
        else:
            raise ValueError(f"unknown selector key {key!r}")
    return True


def link(ifc_path: Path, tasks_path: Path, task_property: str | None) -> dict:
    import ifcopenshell

    tasks, findings = parse_tasks(tasks_path)
    by_id = {t["id"]: t for t in tasks}
    model = ifcopenshell.open(str(ifc_path))
    elements = [
        e
        for e in model.by_type("IfcElement")
        if not e.is_a("IfcFeatureElement") and not e.is_a("IfcVirtualElement")
    ]
    links: dict[str, list[str]] = defaultdict(list)
    info = {}
    for element in elements:
        facts = element_facts(element)
        info[element.GlobalId] = (element.is_a(), element.Name)
        if task_property:
            pset, prop = task_property.split(".", 1)
            value = facts["psets"].get(pset, {}).get(prop)
            if value in (None, ""):
                continue
            if str(value) not in by_id:
                findings.append({"rule": "unknown-task", "detail": f"{element.GlobalId}: {value}"})
                continue
            links[element.GlobalId].append(str(value))
        else:
            for task in tasks:
                if task["selector"] and matches(facts, task["selector"]):
                    links[element.GlobalId].append(task["id"])

    per_task = defaultdict(int)
    for gid, tids in links.items():
        for tid in tids:
            per_task[tid] += 1
        if len(tids) > 1:
            findings.append({"rule": "multiple-tasks", "detail": f"{gid}: {', '.join(tids)}"})
    for task in tasks:
        if not per_task.get(task["id"]):
            findings.append({"rule": "task-no-elements", "detail": f"{task['id']} {task['name']}"})
    unlinked = [gid for gid in info if gid not in links]
    if unlinked:
        findings.append(
            {
                "rule": "unlinked-elements",
                "detail": f"{len(unlinked)} of {len(info)}: "
                + ", ".join(f"{info[g][0]} {info[g][1]}" for g in unlinked[:10]),
            }
        )
    rows = [
        {
            "GlobalId": gid,
            "class": info[gid][0],
            "name": info[gid][1],
            "task": tid,
            "start": str(by_id[tid]["start"]),
            "finish": str(by_id[tid]["finish"]),
        }
        for gid, tids in links.items()
        for tid in tids
    ]
    return {
        "tasks": len(tasks),
        "elements": len(info),
        "linked": len(links),
        "per_task": dict(per_task),
        "links": rows,
        "findings": findings,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("ifc", type=Path)
    parser.add_argument("tasks", type=Path, help="CSV: id,name,start,finish[,selector]")
    parser.add_argument("--task-property", help="Pset.Property holding the task id on each element")
    parser.add_argument("--out", type=Path, help="write element-task links to this CSV")
    parser.add_argument("--format", choices=["table", "json"], default="table")
    args = parser.parse_args(argv)
    for p in (args.ifc, args.tasks):
        if not p.is_file():
            print(f"error: {p} not found", file=sys.stderr)
            return 2
    if args.task_property and "." not in args.task_property:
        print("error: --task-property must be Pset.Property", file=sys.stderr)
        return 2
    try:
        result = link(args.ifc, args.tasks, args.task_property)
    except Exception as exc:  # bad CSV, bad selector, unreadable IFC
        print(f"error: {exc}", file=sys.stderr)
        return 2
    if args.out:
        with args.out.open("w", newline="", encoding="utf-8") as fh:
            writer = csv.DictWriter(fh, fieldnames=["GlobalId", "class", "name", "task", "start", "finish"])
            writer.writeheader()
            writer.writerows(result["links"])
    if args.format == "json":
        print(json.dumps({k: v for k, v in result.items() if k != "links"}, indent=2))
    else:
        print(f"{result['tasks']} task(s), {result['linked']} of {result['elements']} element(s) linked")
        for tid, n in result["per_task"].items():
            print(f"  {tid}: {n} element(s)")
        for f in result["findings"]:
            print(f"  [{f['rule']}] {f['detail']}")
        print(f"{len(result['findings'])} finding(s)")
    return 1 if result["findings"] else 0


if __name__ == "__main__":
    sys.exit(main())
