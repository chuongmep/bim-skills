# /// script
# requires-python = ">=3.10"
# dependencies = []
# ///
"""Check requirements traceability between a requirements list and a test case list.

Inputs are CSV files (UTF-8, header row):
  requirements  column ``requirement_id`` (or ``id``); other columns are kept in the matrix
  test cases    columns ``id`` and ``requirement`` (IDs separated by ``;`` or ``,``),
                optional ``result`` (pass, fail, blocked, not run)

Findings:
  requirement-not-tested    a requirement that no test case points to
  test-without-requirement  a test case with an empty requirement column
  unknown-requirement       a test case points to an ID that is not in the requirements list
  duplicate-id              the same requirement or test case ID appears twice

``--matrix OUT.csv`` also writes the traceability matrix: each requirement with its test
cases, their results and a status (not covered, not run, failing, passed).

Examples::

    uv run scripts/traceability_check.py test-cases.csv --requirements traceability.csv
    uv run scripts/traceability_check.py test-cases.csv --requirements reqs.csv --matrix matrix.csv

Exit codes: 0 no findings, 1 findings, 2 usage or read error.
"""

from __future__ import annotations

import argparse
import csv
import json
import re
import sys
from collections import Counter
from pathlib import Path

SPLIT = re.compile(r"[;,\n]")


def read_csv(path: Path) -> tuple[list[str], list[dict]]:
    with open(path, encoding="utf-8-sig", newline="") as fh:
        reader = csv.DictReader(fh)
        rows = [{k.strip().lower(): (v or "").strip() for k, v in row.items() if k} for row in reader]
        return [f.strip().lower() for f in reader.fieldnames or []], rows


def load(requirements: Path, tests: Path) -> tuple[list[dict], list[dict]]:
    req_fields, reqs = read_csv(requirements)
    key = "requirement_id" if "requirement_id" in req_fields else "id" if "id" in req_fields else None
    if key is None:
        raise ValueError(f"{requirements}: needs a requirement_id (or id) column")
    test_fields, cases = read_csv(tests)
    if not {"id", "requirement"} <= set(test_fields):
        raise ValueError(f"{tests}: needs the columns id and requirement")
    for row in reqs:
        row["_id"] = row[key]
    for row in cases:
        row["_reqs"] = [r.strip() for r in SPLIT.split(row["requirement"]) if r.strip()]
    return [r for r in reqs if r["_id"]], [c for c in cases if c["id"]]


def check(reqs: list[dict], cases: list[dict]) -> list[dict]:
    findings = []
    known = {r["_id"] for r in reqs}
    for kind, ids in (("requirement", [r["_id"] for r in reqs]), ("test case", [c["id"] for c in cases])):
        for value, n in Counter(ids).items():
            if n > 1:
                findings.append({"rule": "duplicate-id", "id": value, "detail": f"{kind} ID used {n} times"})
    covered = set()
    for case in cases:
        if not case["_reqs"]:
            findings.append(
                {"rule": "test-without-requirement", "id": case["id"], "detail": "no requirement"}
            )
        for req in case["_reqs"]:
            if req in known:
                covered.add(req)
            else:
                findings.append(
                    {"rule": "unknown-requirement", "id": case["id"], "detail": f"points to {req}"}
                )
    for req in reqs:
        if req["_id"] not in covered:
            findings.append({"rule": "requirement-not-tested", "id": req["_id"], "detail": "no test case"})
    return findings


def matrix(reqs: list[dict], cases: list[dict]) -> list[dict]:
    rows = []
    for req in reqs:
        linked = [c for c in cases if req["_id"] in c["_reqs"]]
        results = [(c.get("result") or "not run").lower() for c in linked]
        if not linked:
            status = "not covered"
        elif any(r in ("fail", "failed", "blocked") for r in results):
            status = "failing"
        elif all(r in ("pass", "passed") for r in results):
            status = "passed"
        else:
            status = "not run"
        rows.append(
            {
                "requirement_id": req["_id"],
                "test_cases": ";".join(c["id"] for c in linked),
                "results": ";".join(results),
                "status": status,
            }
        )
    return rows


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("tests", type=Path, help="test cases CSV (id, requirement[, result])")
    parser.add_argument("--requirements", type=Path, required=True, help="requirements CSV (requirement_id)")
    parser.add_argument("--matrix", type=Path, metavar="OUT.csv", help="also write the traceability matrix")
    parser.add_argument("--format", choices=["table", "json"], default="table")
    args = parser.parse_args(argv)
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    for path in (args.tests, args.requirements):
        if not path.is_file():
            print(f"error: {path} not found", file=sys.stderr)
            return 2
    try:
        reqs, cases = load(args.requirements, args.tests)
    except (ValueError, OSError, csv.Error, UnicodeDecodeError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    if not reqs or not cases:
        print("warning: no requirements or no test cases found", file=sys.stderr)
    findings = check(reqs, cases)
    if args.matrix:
        rows = matrix(reqs, cases)
        with open(args.matrix, "w", encoding="utf-8", newline="") as fh:
            writer = csv.DictWriter(fh, fieldnames=["requirement_id", "test_cases", "results", "status"])
            writer.writeheader()
            writer.writerows(rows)
        print(f"wrote {args.matrix}", file=sys.stderr)
    if args.format == "json":
        print(json.dumps({"file": str(args.tests), "findings": findings}, indent=2, ensure_ascii=False))
    else:
        for f in findings:
            print(f"  [{f['rule']}] {f['id']}: {f['detail']}")
        print(f"{len(findings)} finding(s): {len(reqs)} requirements, {len(cases)} test cases")
    return 1 if findings else 0


if __name__ == "__main__":
    sys.exit(main())
