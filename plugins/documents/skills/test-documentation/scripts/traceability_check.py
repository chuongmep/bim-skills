# /// script
# requires-python = ">=3.10"
# dependencies = []
# ///
"""Check requirements traceability between a requirements list and a test case list.

Inputs are CSV files with a header row. UTF-8 (with or without BOM), UTF-16 with BOM and
cp1252 are read; the separator (``,`` ``;`` or tab) is detected, so a CSV saved by Excel
in any locale works. Text is normalised to Unicode NFC.

  requirements  column ``requirement_id`` (or ``id``); other columns are copied into the
                matrix
  test cases    columns ``id`` and ``requirement`` (IDs separated by ``;`` or ``,``),
                optional ``result``: pass/passed, fail/failed, blocked, not run (or empty),
                any case

Findings:
  requirement-not-tested    a requirement that no test case points to
  test-without-requirement  a test case with an empty requirement column
  unknown-requirement       a test case points to an ID that is not in the requirements list
  duplicate-id              the same requirement or test case ID appears twice
  unknown-result            a result that is not one of the values above
                            (e.g. "Passed with remarks"): decide what it means and rename it

IDs match exactly, case-sensitive. The check proves that a link exists, not that the test
really verifies the requirement.

``--matrix OUT.csv`` also writes the traceability matrix: each requirement with its own
columns, its test cases, their results and a status. Status precedence: failing (any fail),
blocked (any blocked), unknown result, not run, passed (all pass), not covered (no test).

``--summary`` adds counts for a test status or completion report: results by kind,
requirements covered and passed, and their percentages.

Examples::

    uv run scripts/traceability_check.py test-cases.csv --requirements traceability.csv
    uv run scripts/traceability_check.py test-cases.csv --requirements reqs.csv --matrix matrix.csv
    uv run scripts/traceability_check.py test-cases.csv --requirements reqs.csv --summary --format json

Exit codes: 0 no findings, 1 findings, 2 usage or read error.
"""

from __future__ import annotations

import argparse
import csv
import io
import json
import re
import sys
import unicodedata
from collections import Counter
from pathlib import Path

SPLIT = re.compile(r"[;,\n]")
RESULTS = {
    "pass": "pass",
    "passed": "pass",
    "fail": "fail",
    "failed": "fail",
    "blocked": "blocked",
    "not run": "not run",
    "not-run": "not run",
    "notrun": "not run",
    "": "not run",
}


def decode(data: bytes, path: Path) -> str:
    """UTF-16 (BOM), UTF-8 (with or without BOM), then cp1252."""
    if data.startswith((b"\xff\xfe", b"\xfe\xff")):
        return data.decode("utf-16")
    for encoding in ("utf-8-sig", "cp1252"):
        try:
            return data.decode(encoding)
        except UnicodeDecodeError:
            continue
    raise ValueError(f"{path}: cannot decode the file (save it as UTF-8 CSV)")


def read_csv(path: Path) -> tuple[list[str], list[dict]]:
    text = unicodedata.normalize("NFC", decode(path.read_bytes(), path))
    first = text.splitlines()[0] if text.strip() else ""
    try:
        delimiter = csv.Sniffer().sniff(first, delimiters=",;\t").delimiter
    except csv.Error:
        delimiter = ","
    reader = csv.DictReader(io.StringIO(text, newline=""), delimiter=delimiter)
    rows = [{k.strip().lower(): (v or "").strip() for k, v in row.items() if k} for row in reader]
    return [f.strip().lower() for f in reader.fieldnames or []], rows


def load(requirements: Path, tests: Path) -> tuple[list[dict], list[dict], list[str]]:
    req_fields, reqs = read_csv(requirements)
    key = "requirement_id" if "requirement_id" in req_fields else "id" if "id" in req_fields else None
    if key is None:
        found = ", ".join(req_fields)
        raise ValueError(f"{requirements}: needs a requirement_id (or id) column (found: {found})")
    test_fields, cases = read_csv(tests)
    if not {"id", "requirement"} <= set(test_fields):
        raise ValueError(f"{tests}: needs the columns id and requirement (found: {', '.join(test_fields)})")
    for row in reqs:
        row["_id"] = row[key]
    for row in cases:
        row["_reqs"] = [r.strip() for r in SPLIT.split(row["requirement"]) if r.strip()]
        raw = row.get("result", "")
        row["_result"] = RESULTS.get(" ".join(raw.lower().split()), "unknown")
    extra = [f for f in req_fields if f != key]
    return [r for r in reqs if r["_id"]], [c for c in cases if c["id"]], extra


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
        if case["_result"] == "unknown":
            findings.append(
                {
                    "rule": "unknown-result",
                    "id": case["id"],
                    "detail": f"result '{case.get('result')}' is not pass, fail, blocked or not run",
                }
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


def status_of(results: list[str]) -> str:
    if not results:
        return "not covered"
    for kind, status in (("fail", "failing"), ("blocked", "blocked"), ("unknown", "unknown result")):
        if kind in results:
            return status
    return "passed" if all(r == "pass" for r in results) else "not run"


def matrix(reqs: list[dict], cases: list[dict], extra: list[str] | None = None) -> list[dict]:
    rows = []
    for req in reqs:
        linked = [c for c in cases if req["_id"] in c["_reqs"]]
        results = [c["_result"] for c in linked]
        row = {"requirement_id": req["_id"]}
        row.update({f: req.get(f, "") for f in extra or []})
        row.update(
            test_cases=";".join(c["id"] for c in linked),
            results=";".join(c.get("result") or "not run" for c in linked).lower(),
            status=status_of(results),
        )
        rows.append(row)
    return rows


def summary(reqs: list[dict], cases: list[dict]) -> dict:
    statuses = Counter(row["status"] for row in matrix(reqs, cases))
    n = len(reqs)
    covered = n - statuses["not covered"]

    def pct(k: int) -> float:
        return round(100.0 * k / n, 1) if n else 0.0

    return {
        "test_cases": len(cases),
        "results": dict(sorted(Counter(c["_result"] for c in cases).items())),
        "requirements": n,
        "covered": covered,
        "passed": statuses["passed"],
        "failing": statuses["failing"],
        "blocked": statuses["blocked"],
        "coverage_pct": pct(covered),
        "passed_pct": pct(statuses["passed"]),
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("tests", type=Path, help="test cases CSV (id, requirement[, result])")
    parser.add_argument("--requirements", type=Path, required=True, help="requirements CSV (requirement_id)")
    parser.add_argument("--matrix", type=Path, metavar="OUT.csv", help="also write the traceability matrix")
    parser.add_argument("--summary", action="store_true", help="add result counts and coverage percentages")
    parser.add_argument("--format", choices=["table", "json"], default="table")
    args = parser.parse_args(argv)
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    for path in (args.tests, args.requirements):
        if not path.is_file():
            print(f"error: {path} not found", file=sys.stderr)
            return 2
    try:
        reqs, cases, extra = load(args.requirements, args.tests)
    except (ValueError, OSError, csv.Error) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    if not reqs or not cases:
        print("warning: no requirements or no test cases found", file=sys.stderr)
    findings = check(reqs, cases)
    if args.matrix:
        rows = matrix(reqs, cases, extra)
        with open(args.matrix, "w", encoding="utf-8", newline="") as fh:
            writer = csv.DictWriter(
                fh, fieldnames=["requirement_id", *extra, "test_cases", "results", "status"]
            )
            writer.writeheader()
            writer.writerows(rows)
        print(f"wrote {args.matrix}", file=sys.stderr)
    stats = summary(reqs, cases) if args.summary else None
    if args.format == "json":
        out: dict = {"file": str(args.tests), "findings": findings}
        if stats is not None:
            out["summary"] = stats
        print(json.dumps(out, indent=2, ensure_ascii=False))
    else:
        for f in findings:
            print(f"  [{f['rule']}] {f['id']}: {f['detail']}")
        if stats is not None:
            for k, v in stats.items():
                print(f"  {k}: {v}")
        print(f"{len(findings)} finding(s): {len(reqs)} requirements, {len(cases)} test cases")
    return 1 if findings else 0


if __name__ == "__main__":
    sys.exit(main())
