# /// script
# requires-python = ">=3.10"
# dependencies = []
# ///
"""Inspect Dynamo graphs (.dyn, .dyf) without Dynamo: versions, Python engines, packages, risks.

A Dynamo 2.x+ graph is JSON, so this reads it with the standard library. It reports the
Dynamo version the graph was saved with, every Python node with its engine, the package
dependencies and their versions, the Dynamo Player inputs, stored element bindings and
model-bound selections, and checks the graph against a target Revit year:

* Python engine available in that year's Dynamo (IronPython2/3 are packages from Revit
  2023; PythonNet3 is the default in Revit 2027 and a package on Revit 2025.4+/2026;
  Dynamo 4 in Revit 2027 has no CPython3 and moves those nodes to PythonNet3 on opening);
* `.IntegerValue` in Python code without a `getattr`/`hasattr` fallback (removed in 2026);
* hard-coded paths and element ids in Python code and string inputs;
* Dynamo 1.x XML graphs, which need migration.

Examples::

    uv run scripts/dyn_inspect.py "Place doors.dyn"
    uv run scripts/dyn_inspect.py graphs/ --target 2027 --format json
    uv run scripts/dyn_inspect.py graphs/ --format issues > dynamo.issues.json

It reads the file only (a custom node is a .dyf of its own: pass it too). It cannot tell
whether a package has a build for the target Dynamo, whether OOTB nodes changed
behaviour, or whether the Python runs. Open the graph in the target Revit to confirm.

Exit codes: 0 ready for the target (only minor or info findings), 1 at least one critical
or major finding, 2 usage or input error.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
import unicodedata
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

PYTHON_TYPES = ("PythonNodeModels.PythonNode", "PythonNodeModels.PythonStringNode")
PATH_RE = re.compile(r"(?<![A-Za-z])[A-Za-z]:[\\/]|\\\\[A-Za-z0-9_.$-]+\\")  # C:\ or C:/ or \\server\
ID_RE = re.compile(r"ElementId\(\s*\d{2,}\s*\)")
GUARD_RE = re.compile(r"getattr\(|hasattr\(|AttributeError")
SEVERITY_ORDER = {"critical": 0, "major": 1, "minor": 2, "info": 3}


def dynamo_major(revit_year: int) -> int:
    """Dynamo major version shipped with a Revit year (see references/python-engines.md)."""
    if revit_year >= 2027:
        return 4
    if revit_year >= 2025:
        return 3
    return 2


def read_text(path: Path) -> str:
    raw = path.read_bytes()
    if raw.startswith((b"\xff\xfe", b"\xfe\xff")):
        text = raw.decode("utf-16")
    else:
        try:
            text = raw.decode("utf-8-sig")
        except UnicodeDecodeError:
            text = raw.decode("cp1252")
    return unicodedata.normalize("NFC", text)


# Triple-quoted strings, other strings, comments: strings come first so a "#" inside one is kept.
_PY_TOKEN = re.compile(
    r"""[rRbBuUfF]{0,2}("{3}|'{3})(?:\\.|.)*?(?:\1|\Z)|"(?:\\.|[^"\\\n])*"?|'(?:\\.|[^'\\\n])*'?|#[^\n]*""",
    re.S,
)


def python_code_lines(text: str) -> list[str]:
    """Lines of Python code with comments and docstrings blanked; line numbers do not change."""
    text = "\n".join(text.splitlines())

    def blank(match: re.Match[str]) -> str:
        token = match.group(0)
        if token.startswith("#"):
            return ""
        if match.group(1):
            before = text[: match.start()].rstrip(" \t")
            # a string that starts a line is a docstring unless it continues an expression
            if before[-1:] in ("", "\n") and before.rstrip()[-1:] not in tuple("(,=[{+%\\"):
                return "\n" * token.count("\n")
        return token

    return _PY_TOKEN.sub(blank, text).split("\n")


def engine_finding(engine: str, year: int) -> tuple[str, str] | None:
    """(severity, message) for a Python engine in the target Revit year, or None when fine."""
    major = dynamo_major(year)
    if engine in ("IronPython2", "IronPython3"):
        if year >= 2023:
            sev = "major" if major >= 4 else "minor"
            new = {2: "CPython3", 3: "PythonNet3 or CPython3"}.get(major, "PythonNet3")
            return sev, f"{engine} is a package from Revit 2023; migrate the node to {new}"
        return None
    if engine == "CPython3":
        if major >= 4:
            return (
                "major",
                "Dynamo 4 has no CPython3 and moves this node to PythonNet3 when the graph opens: "
                "run it and compare OUT with the old result before saving",
            )
        return None
    if engine == "PythonNet3":
        if major <= 2:
            return "major", "PythonNet3 does not exist in Dynamo 2.x (Revit 2023-2024)"
        if major == 3:
            return (
                "minor",
                "PythonNet3 needs the PythonNet3 Engine package on Dynamo 3.3+ (Revit 2025.4+/2026)",
            )
        return None
    return "minor", f"unknown Python engine {engine!r}"


def inspect_graph(path: Path, year: int) -> dict:
    text = read_text(path)
    findings: list[dict] = []

    def add(rule: str, severity: str, message: str, node_id: str = "", node_name: str = "") -> None:
        findings.append(
            {"rule": rule, "severity": severity, "message": message, "node_id": node_id, "node": node_name}
        )

    if text.lstrip().startswith("<"):
        add("legacy-xml", "major", "Dynamo 1.x XML graph: open and save it in Dynamo 2.x first")
        return {
            "file": str(path),
            "dynamo_version": None,
            "python_nodes": [],
            "packages": [],
            "inputs": [],
            "findings": findings,
        }
    try:
        graph = json.loads(text)
    except json.JSONDecodeError as err:
        raise ValueError(f"not a Dynamo JSON graph: {err}") from err
    if not isinstance(graph, dict) or "Nodes" not in graph:
        raise ValueError("not a Dynamo graph: no 'Nodes'")

    view = graph.get("View") or {}
    version = ((view.get("Dynamo") or {}).get("Version")) or None
    names = {v.get("Id"): v.get("Name", "") for v in view.get("NodeViews") or []}
    inputs = [v.get("Name", "") for v in view.get("NodeViews") or [] if v.get("IsSetAsInput")]

    saved_major = int(version.split(".")[0]) if version and version.split(".")[0].isdigit() else None
    target_major = dynamo_major(year)
    if saved_major is not None and saved_major > target_major:
        add("newer-dynamo", "major", f"saved in Dynamo {version}; Revit {year} ships Dynamo {target_major}.x")

    python_nodes = []
    for node in graph.get("Nodes") or []:
        kind = str(node.get("ConcreteType", ""))
        node_id = str(node.get("Id", ""))
        name = names.get(node.get("Id"), "")
        if kind.startswith(PYTHON_TYPES):
            engine = node.get("Engine") or "IronPython2"  # nodes saved before Dynamo 2.7 have no Engine
            python_nodes.append({"id": node_id, "name": name, "engine": engine})
            problem = engine_finding(engine, year)
            if problem:
                add("python-engine", problem[0], problem[1], node_id, name)
            source = str(node.get("Code") or "")
            if kind.startswith("PythonNodeModels.PythonStringNode"):
                add("code-not-checked", "info", "code comes from an input port: not checked", node_id, name)
            lines = source.splitlines()
            for i, line in enumerate(python_code_lines(source)):
                if ".IntegerValue" in line and year >= 2026:
                    window = lines[max(0, i - 2) : i + 1]
                    if not any(GUARD_RE.search(w) for w in window):
                        add(
                            "integer-value",
                            "major",
                            f"line {i + 1}: ElementId.IntegerValue is removed in Revit 2026; use .Value",
                            node_id,
                            name,
                        )
                if PATH_RE.search(line):
                    add(
                        "hard-coded-path",
                        "minor",
                        f"line {i + 1}: hard-coded path; make it an input",
                        node_id,
                        name,
                    )
                if ID_RE.search(line):
                    add("hard-coded-id", "minor", f"line {i + 1}: hard-coded element id", node_id, name)
        elif kind.startswith("CoreNodeModels.Input.") and isinstance(node.get("InputValue"), str):
            if PATH_RE.search(node["InputValue"]):
                add(
                    "hard-coded-path",
                    "minor",
                    f"input value {node['InputValue']!r} is a fixed path",
                    node_id,
                    name,
                )
        if node.get("InstanceId"):
            add(
                "bound-selection",
                "info",
                "selection stored in the graph: it points to elements of one model",
                node_id,
                name,
            )

    packages = [
        {"name": dep.get("Name"), "version": dep.get("Version")}
        for dep in graph.get("NodeLibraryDependencies") or []
        if dep.get("ReferenceType") == "Package"
    ]
    for pkg in packages:
        if saved_major is not None and saved_major < 4 <= target_major:
            add(
                "package",
                "minor",
                f"package {pkg['name']} {pkg['version']}: check it has a Dynamo 4.x (.NET 10) build",
            )
        else:
            add(
                "package",
                "info",
                f"package {pkg['name']} {pkg['version']}: install the same version everywhere",
            )
    if graph.get("Bindings"):
        add(
            "element-binding",
            "info",
            f"{len(graph['Bindings'])} node(s) store element binding: re-running "
            "modifies or replaces the same elements",
        )
    if not inputs and not graph.get("IsCustomNode"):
        add("no-player-inputs", "info", "no node is marked Is Input: Dynamo Player shows no inputs")
    return {
        "file": str(path),
        "dynamo_version": version,
        "python_nodes": python_nodes,
        "packages": packages,
        "inputs": inputs,
        "findings": findings,
    }


def key_names(files: list[str]) -> dict[str, str]:
    """File name for the issue key; the path as given when two files share that name."""
    counts = Counter(Path(f).name for f in files)
    return {f: Path(f).name if counts[Path(f).name] == 1 else Path(f).as_posix() for f in files}


def to_issues(reports: list[dict]) -> dict:
    issues = []
    names = key_names([r["file"] for r in reports])
    category = {
        "python-engine": "other",
        "integer-value": "other",
        "hard-coded-path": "data",
        "hard-coded-id": "data",
        "package": "other",
        "legacy-xml": "other",
        "newer-dynamo": "other",
        "element-binding": "other",
        "bound-selection": "data",
        "no-player-inputs": "other",
    }
    for report in reports:
        graph = Path(report["file"]).name
        for f in report["findings"]:
            identity = f"dyn|{f['rule']}|{names[report['file']]}|{f['node_id']}|{f['message']}"
            key = hashlib.sha1(identity.encode()).hexdigest()[:12]
            issues.append(
                {
                    "id": f"DY-{len(issues) + 1:04d}",
                    "title": f"{graph} {f['node'] or ''}: {f['message']}".replace("  ", " "),
                    "description": f["message"],
                    "category": category.get(f["rule"], "other"),
                    "severity": f["severity"],
                    "status": "open",
                    "location": None,
                    "elements": [],
                    "labels": ["dynamo", f["rule"]],
                    "assigned_to": None,
                    "data": {"key": key, "rule": f["rule"], "graph": graph, "node_id": f["node_id"]},
                }
            )
    return {
        "schema": "bim-skills/issues@1",
        "source": "programming/dynamo/dyn_inspect",
        "generated": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "models": [r["file"] for r in reports],
        "issues": issues,
    }


def print_table(reports: list[dict], year: int) -> None:
    for r in reports:
        print(f"{r['file']}  (saved in Dynamo {r['dynamo_version'] or '?'}, target Revit {year})")
        for node in r["python_nodes"]:
            print(f"  python  {node['engine']:<12} {node['name'] or node['id']}")
        for pkg in r["packages"]:
            print(f"  package {pkg['name']} {pkg['version']}")
        if r["inputs"]:
            print(f"  inputs  {', '.join(r['inputs'])}")
        for f in sorted(r["findings"], key=lambda f: SEVERITY_ORDER[f["severity"]]):
            where = f" [{f['node']}]" if f["node"] else ""
            print(f"  {f['severity']:<8} {f['rule']}{where}: {f['message']}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument(
        "paths", nargs="+", type=Path, help=".dyn/.dyf files or folders (searched recursively)"
    )
    parser.add_argument("--target", type=int, default=2027, help="Revit year to check against (default 2027)")
    parser.add_argument("--format", choices=["table", "json", "issues"], default="table")
    args = parser.parse_args(argv)
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    files: list[Path] = []
    for p in args.paths:
        if p.is_file():
            files.append(p)
        elif p.is_dir():
            files += sorted(f for f in p.rglob("*") if f.suffix.lower() in (".dyn", ".dyf") and f.is_file())
        else:
            print(f"error: {p} does not exist", file=sys.stderr)
            return 2
    if not files:
        print("error: no .dyn or .dyf files found", file=sys.stderr)
        return 2
    reports = []
    for f in files:
        try:
            reports.append(inspect_graph(f, args.target))
        except (OSError, ValueError) as err:
            print(f"error: {f}: {err}", file=sys.stderr)
            return 2
        except (AttributeError, TypeError) as err:  # valid JSON, but not the shape of a graph
            print(f"error: {f}: malformed graph: {err}", file=sys.stderr)
            return 2
    if args.format == "json":
        print(json.dumps(reports, indent=2, ensure_ascii=False))
    elif args.format == "issues":
        print(json.dumps(to_issues(reports), indent=2, ensure_ascii=False))
    else:
        print_table(reports, args.target)
    blocking = any(f["severity"] in ("critical", "major") for r in reports for f in r["findings"])
    return 1 if blocking else 0


if __name__ == "__main__":
    sys.exit(main())
