# /// script
# requires-python = ">=3.10"
# dependencies = ["ifcopenshell>=0.8.4,<0.9", "ifctester>=0.8.4,<0.9"]
# ///
"""Validate an IFC model against an IDS (Information Delivery Specification) file.

Wraps buildingSMART-compliant IfcTester and writes the reports you need for a
QA/QC workflow:

    uv run scripts/ids_validate.py requirements.ids model.ifc
    uv run scripts/ids_validate.py requirements.ids model.ifc \
        --json ids-report.json --html ids-report.html --issues ids-issues.json --bcf ids-issues.bcf
    uv run scripts/ids_validate.py requirements.ids --check-ids     # only validate the IDS file

A console summary is always printed to stdout. Issues (``--issues``) carry a stable
``data.key`` (hash of the specification identifier or name and the element GlobalId).
``--bcf`` is IfcTester's BCF 2.1 with random topic GUIDs: good for one review, but it
cannot update the same topics next round; for tracked rounds use ``--issues`` and
``bcf_tool.py from-issues`` (bcf-workflow).

Exit codes: 0 all specifications pass, 1 at least one fails, 2 usage, IDS or IFC error.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

SOURCE = "coordination/ids-validation"


def finding_key(*parts: Any) -> str:
    """Stable identity of a finding across runs (conventions: issues data.key)."""
    return hashlib.sha1("|".join(str(p) for p in parts).encode("utf-8")).hexdigest()[:12]


def load_ids(path: Path):
    import ifctester.ids

    # validate=True checks the file against the official IDS XSD before parsing.
    return ifctester.ids.open(str(path), validate=True)


def validate(ids_path: Path, model_path: Path, filter_version: bool = False):
    """Return (ids_object, results_dict, model) after validating model_path.

    Keep ``model`` referenced until every reporter has run: IfcTester stores entity
    instances, and with IfcOpenShell 0.9 an instance whose file was garbage-collected
    crashes the HTML and BCF reporters (access violation in ``get_type``).
    """
    import ifcopenshell
    import ifctester.reporter

    specs = load_ids(ids_path)
    model = ifcopenshell.open(str(model_path))
    specs.validate(model, should_filter_version=filter_version)
    reporter = ifctester.reporter.Json(specs)
    reporter.report()
    return specs, json.loads(reporter.to_string()), model


def to_issues(results: dict[str, Any], model_name: str) -> dict[str, Any]:
    """One issue per failing (specification, element) pair."""
    issues: list[dict[str, Any]] = []
    for spec in results["specifications"]:
        if spec.get("is_skipped"):
            continue
        per_element: dict[str, dict[str, Any]] = {}
        for req in spec.get("requirements", []):
            for failed in req.get("failed_entities", []) or []:
                key = failed.get("global_id") or str(failed.get("id"))
                entry = per_element.setdefault(key, {"entity": failed, "reasons": []})
                entry["reasons"].append(f"{req.get('label')}: {failed.get('reason')}")
        # A prohibited specification (applicability maxOccurs="0") fails because elements
        # apply to it at all; there are no failed requirements, so report the applicable ones.
        if not spec["status"] and not per_element and spec.get("total_applicable", 0) > 0:
            reason = (
                "prohibited specification: element must not be present"
                if spec.get("cardinality") == "prohibited"
                else "element fails the specification"
            )
            for entity in spec.get("applicable_entities") or []:
                key = entity.get("global_id") or str(entity.get("id"))
                per_element.setdefault(key, {"entity": entity, "reasons": [reason]})
            if not per_element:
                per_element["(summary)"] = {
                    "entity": {"class": "Specification", "name": spec["name"]},
                    "reasons": [f"{spec.get('total_applicable')} applicable element(s): {reason}"],
                    "summary": True,
                }
        spec_id = spec.get("identifier") or spec["name"]
        for entry in per_element.values():
            e = entry["entity"]
            issues.append(
                {
                    "id": f"IDS-{len(issues) + 1:04d}",
                    "title": f"{e.get('class')} '{e.get('name')}' fails '{spec['name']}'",
                    "description": "; ".join(entry["reasons"]),
                    "category": "data",
                    "severity": "major",
                    "status": "open",
                    "location": None,
                    "elements": []
                    if entry.get("summary")
                    else [
                        {
                            "guid": e.get("global_id"),
                            "ifc_class": e.get("class"),
                            "name": e.get("name"),
                            "model": model_name,
                            "step_id": e.get("id"),
                        }
                    ],
                    "labels": ["IDS"] + ([spec["identifier"]] if spec.get("identifier") else []),
                    "assigned_to": None,
                    "data": {
                        "specification": spec["name"],
                        "instructions": spec.get("instructions"),
                        "key": finding_key(
                            "ids",
                            spec_id,
                            "(summary)" if entry.get("summary") else (e.get("global_id") or e.get("id")),
                        ),
                    },
                }
            )
        # A specification with cardinality "required" fails when nothing applies to it.
        if not spec["status"] and not per_element and spec.get("total_applicable", 0) == 0:
            issues.append(
                {
                    "id": f"IDS-{len(issues) + 1:04d}",
                    "title": f"No element applies to required specification '{spec['name']}'",
                    "description": (
                        "The specification is required but the model contains no applicable element."
                    ),
                    "category": "data",
                    "severity": "major",
                    "status": "open",
                    "location": None,
                    "elements": [],
                    "labels": ["IDS"],
                    "assigned_to": None,
                    "data": {"specification": spec["name"], "key": finding_key("ids-empty", spec_id)},
                }
            )
    return {
        "schema": "bim-skills/issues@1",
        "source": SOURCE,
        "generated": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "models": [model_name],
        "issues": issues,
    }


def summary_text(results: dict[str, Any], limit: int = 10) -> str:
    lines = [
        f"IDS: {results.get('title')}",
        f"Specifications: {results['total_specifications_pass']}/{results['total_specifications']} pass  "
        f"Requirements: {results['total_requirements_pass']}/{results['total_requirements']} pass  "
        f"Checks: {results['total_checks_pass']}/{results['total_checks']} pass",
        "",
    ]
    for spec in results["specifications"]:
        if spec.get("is_skipped"):
            status = "SKIP"
        else:
            status = "PASS" if spec["status"] else "FAIL"
        lines.append(
            f"[{status}] {spec['name']}  "
            f"({spec.get('total_applicable_pass', 0)}/{spec.get('total_applicable', 0)} "
            "applicable elements pass)"
        )
        shown = 0
        for req in spec.get("requirements", []):
            for failed in req.get("failed_entities", []) or []:
                if shown < limit:
                    lines.append(
                        f"       - {failed.get('class')} '{failed.get('name')}' {failed.get('global_id')}: "
                        f"{req.get('label')}: {failed.get('reason')}"
                    )
                shown += 1
        if shown > limit:
            lines.append(f"       ... and {shown - limit} more failures")
    return "\n".join(lines)


def write(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    print(f"wrote {path}", file=sys.stderr)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument("ids", type=Path, help="IDS file (.ids)")
    parser.add_argument("model", type=Path, nargs="?", help="IFC model to validate")
    parser.add_argument("--check-ids", action="store_true", help="only check the IDS file against the XSD")
    parser.add_argument("--json", type=Path, help="write the full IfcTester JSON report")
    parser.add_argument("--html", type=Path, help="write IfcTester's HTML report")
    parser.add_argument("--issues", type=Path, help="write failures as bim-skills issues JSON")
    parser.add_argument("--bcf", type=Path, help="write failures as a BCF file (IfcTester BCF reporter)")
    parser.add_argument(
        "--filter-version",
        action="store_true",
        help="skip specifications whose ifcVersion does not match the model schema",
    )
    args = parser.parse_args(argv)
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")

    if not args.ids.is_file():
        print(f"error: {args.ids} not found", file=sys.stderr)
        return 2
    if args.check_ids:
        try:
            specs = load_ids(args.ids)
        except Exception as exc:
            print(f"INVALID IDS {args.ids}: {exc}", file=sys.stderr)
            return 1  # the check ran and found the file invalid (same as ids_from_spec.py --check)
        print(f"VALID IDS {args.ids}: {len(specs.specifications)} specification(s)")
        return 0
    if args.model is None or not args.model.is_file():
        print("error: an existing IFC model path is required (or use --check-ids)", file=sys.stderr)
        return 2

    try:
        specs, results, model = validate(args.ids, args.model, args.filter_version)
    except Exception as exc:
        print(f"error: validation failed: {exc}", file=sys.stderr)
        return 2

    print(summary_text(results))
    if args.json:
        write(args.json, json.dumps(results, indent=2, ensure_ascii=False, default=str))
    if args.issues:
        write(args.issues, json.dumps(to_issues(results, args.model.name), indent=2, ensure_ascii=False))
    if args.html:
        import ifctester.reporter

        reporter = ifctester.reporter.Html(specs)
        reporter.report()
        reporter.to_file(str(args.html))
        print(f"wrote {args.html}", file=sys.stderr)
    if args.bcf:
        import ifctester.reporter

        reporter = ifctester.reporter.Bcf(specs)
        reporter.report()
        reporter.to_file(str(args.bcf))
        print(f"wrote {args.bcf}", file=sys.stderr)

    del model  # held until here on purpose (see validate)
    return 0 if results["status"] else 1


if __name__ == "__main__":
    sys.exit(main())
