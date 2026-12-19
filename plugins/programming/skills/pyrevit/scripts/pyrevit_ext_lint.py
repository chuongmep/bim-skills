# /// script
# requires-python = ">=3.10"
# dependencies = ["pyyaml>=6"]
# ///
"""Lint a pyRevit extension folder before you push it to the team's git repo.

Checks, per bundle folder (`.tab`, `.panel`, `.pushbutton`, `.pulldown`, ...):

* `bundle.yaml` / `bundle.yml` that is not valid YAML;
* buttons with no script (`script.py`, `script.cs`, ...), `.urlbutton` without
  `hyperlink`, `.invokebutton`/`.linkbutton` without `assembly`;
* buttons and menus without `icon.png`;
* children missing from the parent's `layout` list (from the pyRevit develop branch
  after 7.1 such children are hidden; 6.0-7.1 show them after the listed ones), and
  `layout` entries that name no child;
* Python files anywhere in the extension (scripts, `lib/`, `startup.py`) that read
  `ElementId.IntegerValue` (removed in Revit 2026) without a `getattr`/`hasattr`
  fallback on that line or the two above (comments and docstrings are ignored);
* a `#! python3` first line together with an `engine:` key (the key wins).

Examples::

    uv run scripts/pyrevit_ext_lint.py MyExt.extension
    uv run scripts/pyrevit_ext_lint.py MyExt.extension --format issues > lint.issues.json

It reads files only: it does not load pyRevit or check that scripts run.

Exit codes: 0 no findings, 1 findings, 2 usage or input error.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
import unicodedata
from datetime import datetime, timezone
from pathlib import Path

import yaml

BUTTONS = {".pushbutton", ".smartbutton", ".urlbutton", ".invokebutton", ".linkbutton", ".content"}
CONTAINERS = {".tab", ".panel", ".pulldown", ".splitbutton", ".splitpushbutton", ".stack"}
NEEDS_ICON = BUTTONS | {".pulldown", ".splitbutton", ".splitpushbutton"}
SCRIPT_EXTS = {".py", ".cs", ".vb", ".dyn", ".lsp", ".rb", ".gh"}
GUARD_RE = re.compile(r"getattr\(|hasattr\(|AttributeError")
LAYOUT_DIRECTIVE_RE = re.compile(r"(.+)\[(.+):(.*)\]")  # "Name[title:New title]", as in genericcomps.py
SEVERITY_ORDER = {"critical": 0, "major": 1, "minor": 2, "info": 3}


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


def layout_name(entry: object) -> str:
    """Component name of a layout entry, without its `[directive:value]`."""
    text = str(entry).strip()
    match = LAYOUT_DIRECTIVE_RE.match(text)
    return (match.group(1) if match else text).strip().lower()


def bundle_kind(path: Path) -> str | None:
    suffix = path.suffix.lower()
    return suffix if suffix in BUTTONS | CONTAINERS else None


def load_bundle(folder: Path, add) -> dict:
    for name in ("bundle.yaml", "bundle.yml"):
        f = folder / name
        if f.is_file():
            try:
                data = yaml.safe_load(read_text(f)) or {}
            except yaml.YAMLError as err:
                add("bundle-yaml", "major", f"{name} is not valid YAML: {str(err).splitlines()[0]}", f)
                return {}
            if not isinstance(data, dict):
                add("bundle-yaml", "major", f"{name} is not a mapping of keys", f)
                return {}
            return data
    return {}


def lint(root: Path) -> list[dict]:
    findings: list[dict] = []

    def add(rule: str, severity: str, message: str, where: Path) -> None:
        rel = where.relative_to(root).as_posix() if where != root else root.name
        findings.append({"rule": rule, "severity": severity, "message": message, "path": rel})

    folders = [root, *sorted(p for p in root.rglob("*") if p.is_dir())]
    for folder in folders:
        kind = bundle_kind(folder)
        if kind is None:
            continue
        bundle = load_bundle(folder, add)
        files = {f.name.lower(): f for f in folder.iterdir() if f.is_file()}
        scripts = [
            f for f in files.values() if f.stem.lower().endswith("script") and f.suffix.lower() in SCRIPT_EXTS
        ]
        if kind in (".pushbutton", ".smartbutton") and not scripts:
            add("no-script", "major", f"{kind} without a script file (script.py, script.cs, ...)", folder)
        if kind == ".urlbutton" and not bundle.get("hyperlink"):
            add("no-hyperlink", "major", ".urlbutton without 'hyperlink' in bundle.yaml", folder)
        if kind in (".invokebutton", ".linkbutton") and not bundle.get("assembly"):
            add("no-assembly", "major", f"{kind} without 'assembly' in bundle.yaml", folder)
        if kind in NEEDS_ICON and "icon.png" not in files:
            add("no-icon", "minor", "no icon.png (the button shows a blank image)", folder)

        children = [c for c in folder.iterdir() if c.is_dir() and bundle_kind(c)]
        layout = bundle.get("layout")
        if layout and not isinstance(layout, list):
            where = next(files[n] for n in ("bundle.yaml", "bundle.yml") if n in files)
            add("bundle-yaml", "major", "layout is not a list: the order was not checked", where)
        if isinstance(layout, list) and children:
            listed = {layout_name(e) for e in layout}
            names = {c.stem.lower(): c for c in children} | {c.name.lower(): c for c in children}
            for child in children:
                if child.stem.lower() not in listed and child.name.lower() not in listed:
                    add(
                        "not-in-layout",
                        "minor",
                        f"{child.name} is not in the layout of {folder.name}: hidden from pyRevit after 7.1 "
                        "(develop branch), shown last in 6.0-7.1",
                        child,
                    )
            for entry in listed:
                if entry and not set(entry) <= set("->|_ ") and entry not in names:
                    add("layout-unknown", "minor", f"layout entry {entry!r} names no child folder", folder)

        engine_key = "engine" in bundle
        for script in scripts:
            if script.suffix.lower() != ".py":
                continue
            lines = read_text(script).splitlines()
            if engine_key and lines and lines[0].startswith("#!") and "python3" in lines[0]:
                add(
                    "engine-conflict",
                    "minor",
                    "'#! python3' and an engine key in bundle.yaml: the key wins",
                    script,
                )

    for source in sorted(p for p in root.rglob("*") if p.is_file() and p.suffix.lower() == ".py"):
        text = read_text(source)
        lines = text.splitlines()
        for i, line in enumerate(python_code_lines(text)):
            if ".IntegerValue" not in line:
                continue
            if not any(GUARD_RE.search(w) for w in lines[max(0, i - 2) : i + 1]):
                add(
                    "integer-value",
                    "major",
                    f"line {i + 1}: ElementId.IntegerValue is removed in Revit 2026; "
                    "read Value with a fallback",
                    source,
                )
    return findings


def to_issues(findings: list[dict], root: Path) -> dict:
    issues = []
    for n, f in enumerate(findings, 1):
        key = hashlib.sha1(f"pyrevit|{f['rule']}|{f['path']}|{f['message']}".encode()).hexdigest()[:12]
        issues.append(
            {
                "id": f"PR-{n:04d}",
                "title": f"{f['path']}: {f['message']}",
                "description": f["message"],
                "category": "naming"
                if f["rule"] in ("not-in-layout", "layout-unknown", "no-icon")
                else "other",
                "severity": f["severity"],
                "status": "open",
                "location": None,
                "elements": [],
                "labels": ["pyrevit", f["rule"]],
                "assigned_to": None,
                "data": {"key": key, "rule": f["rule"], "path": f["path"]},
            }
        )
    return {
        "schema": "bim-skills/issues@1",
        "source": "programming/pyrevit/pyrevit_ext_lint",
        "generated": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "models": [str(root)],
        "issues": issues,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("extension", type=Path, help="the .extension folder (or any folder holding bundles)")
    parser.add_argument("--format", choices=["table", "json", "issues"], default="table")
    args = parser.parse_args(argv)
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    root = args.extension
    if not root.is_dir():
        print(f"error: {root} is not a folder", file=sys.stderr)
        return 2
    if not any(bundle_kind(p) for p in root.rglob("*") if p.is_dir()) and not bundle_kind(root):
        print(f"error: no pyRevit bundles (.tab, .panel, .pushbutton, ...) under {root}", file=sys.stderr)
        return 2
    try:
        findings = lint(root)
    except (OSError, UnicodeDecodeError) as err:
        print(f"error: {err}", file=sys.stderr)
        return 2
    findings.sort(key=lambda f: (SEVERITY_ORDER[f["severity"]], f["path"]))
    if args.format == "json":
        print(json.dumps(findings, indent=2, ensure_ascii=False))
    elif args.format == "issues":
        print(json.dumps(to_issues(findings, root), indent=2, ensure_ascii=False))
    else:
        for f in findings:
            print(f"{f['severity']:<8} {f['path']}: {f['message']}")
        print(f"{len(findings)} finding(s)")
    return 1 if findings else 0


if __name__ == "__main__":
    sys.exit(main())
