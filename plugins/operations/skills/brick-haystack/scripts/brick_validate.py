# /// script
# requires-python = ">=3.10"
# dependencies = ["brickschema>=0.7", "rdflib>=7"]
# ///
"""Validate a Brick model (Turtle) with the Brick SHACL shapes and report only your own violations.

The SHACL report of a Brick graph also lists violations inside the ontology itself (QUDT
quantity kinds and the like). This script keeps the results whose focus node is an entity
of the input file (a subject in it, or an IRI under ``--namespace``), and counts the
entities per class.

The Brick version is the one bundled with the installed ``brickschema`` package, unless
``--brick`` gives the Brick.ttl of the release you target (for example the v1.5.0 file from
the BrickSchema/Brick GitHub release); the version used is printed.

Examples::

    uv run scripts/brick_validate.py building.ttl
    uv run scripts/brick_validate.py building.ttl --brick Brick-v1.5.0.ttl --format issues > brick.issues.json

Exit codes: 0 no violation on your entities, 1 violations (or no entity found), 2 usage or
read error.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

SH = "http://www.w3.org/ns/shacl#"
SEVERITY = {"Violation": "major", "Warning": "minor", "Info": "info"}


def own_results(report, own: set[str], namespace: str | None = None) -> list[dict]:
    """SHACL results (from a results graph) whose focus node is one of the user's entities."""
    from rdflib import Namespace, URIRef
    from rdflib.namespace import RDF

    sh = Namespace(SH)
    out = []
    for result in report.subjects(RDF.type, sh.ValidationResult):
        focus = report.value(result, sh.focusNode)
        if focus is None:
            continue
        name = str(focus)
        if name not in own and not (namespace and isinstance(focus, URIRef) and name.startswith(namespace)):
            continue
        severity = report.value(result, sh.resultSeverity)
        out.append(
            {
                "focus": name,
                "path": str(report.value(result, sh.resultPath) or ""),
                "message": str(report.value(result, sh.resultMessage) or ""),
                "severity": str(severity).rsplit("#", 1)[-1] if severity else "Violation",
                "shape": str(report.value(result, sh.sourceShape) or ""),
            }
        )
    return sorted(out, key=lambda r: (r["focus"], r["path"], r["message"]))


def class_counts(graph) -> dict[str, int]:
    from rdflib.namespace import RDF

    counts = Counter(str(o).rsplit("#", 1)[-1] for o in graph.objects(None, RDF.type))
    return dict(sorted(counts.items()))


def to_issues(results: list[dict], source_name: str) -> dict:
    issues = []
    for i, r in enumerate(results, start=1):
        key = hashlib.sha1(f"brick-shacl|{r['focus']}|{r['path']}|{r['shape']}".encode()).hexdigest()[:12]
        issues.append(
            {
                "id": f"BRICK-{i:04d}",
                "title": f"SHACL {r['severity']}: {r['focus'].rsplit('#', 1)[-1].rsplit(':', 1)[-1]}",
                "description": r["message"],
                "category": "data",
                "severity": SEVERITY.get(r["severity"], "major"),
                "status": "open",
                "elements": [],
                "labels": ["Brick"],
                "assigned_to": None,
                "data": {"key": key, **r},
            }
        )
    return {
        "schema": "bim-skills/issues@1",
        "source": "operations/brick-haystack",
        "generated": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "models": [source_name],
        "issues": issues,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("model", type=Path, help="Brick model in Turtle (.ttl)")
    parser.add_argument("--brick", type=Path, help="Brick.ttl of the release to validate against")
    parser.add_argument("--namespace", help="also keep results for IRIs under this prefix")
    parser.add_argument("--format", choices=["table", "json", "issues"], default="table")
    args = parser.parse_args(argv)
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    for path in filter(None, (args.model, args.brick)):
        if not path.is_file():
            print(f"error: {path} not found", file=sys.stderr)
            return 2
    try:
        import brickschema
        import rdflib

        mine = rdflib.Graph().parse(args.model, format="turtle")
        if args.brick:
            graph = brickschema.Graph()
            graph.load_file(str(args.brick))
            version = str(args.brick.name)
        else:
            graph = brickschema.Graph(load_brick=True)
            version = f"bundled with brickschema {getattr(brickschema, '__version__', '?')}"
        graph.load_file(str(args.model))
        _, report, _ = graph.validate()
    except Exception as exc:  # unreadable Turtle, broken ontology file
        print(f"error: {exc}", file=sys.stderr)
        return 2
    own = {str(s) for s in mine.subjects() if isinstance(s, rdflib.URIRef)}
    results = own_results(report, own, args.namespace)
    print(f"Brick: {version}", file=sys.stderr)
    if args.format == "issues":
        print(json.dumps(to_issues(results, args.model.name), indent=2, ensure_ascii=False))
    elif args.format == "json":
        out = {"file": str(args.model), "brick": version, "classes": class_counts(mine), "results": results}
        print(json.dumps(out, indent=2, ensure_ascii=False))
    else:
        print(f"{args.model}: {len(own)} entities, {len(results)} SHACL result(s) on them")
        for cls, n in class_counts(mine).items():
            print(f"  {cls}: {n}")
        for r in results[:30]:
            print(f"  {r['severity']}: {r['focus']} {r['path']} {r['message']}".rstrip())
        if len(results) > 30:
            print(f"  ... and {len(results) - 30} more (use --format json or issues)")
    if not own:
        print("warning: no entity in the model: nothing was checked", file=sys.stderr)
        return 1
    return 1 if any(r["severity"] == "Violation" for r in results) else 0


if __name__ == "__main__":
    sys.exit(main())
