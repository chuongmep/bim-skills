# /// script
# requires-python = ">=3.10"
# dependencies = []
# ///
"""Scan C# and Python Revit code for APIs removed or deprecated up to a target Revit year.

Static, regex-based and standard library only: it reads `.cs` and `.py` files (an add-in,
a pyRevit extension, the Python of Dynamo nodes saved as files) and reports each use of
an API that a Revit release removed or deprecated, with the replacement. Lines inside a
`#if REVIT20xx...` block (either branch) are skipped, and in Python a line guarded by
`getattr`/`hasattr`/`AttributeError` on that line or the two lines above is skipped. Comments
and Python docstrings are ignored; other strings are scanned.

Examples::

    uv run scripts/revit_compat_scan.py src/ --from 2024 --to 2027
    uv run scripts/revit_compat_scan.py MyExt.extension --format json
    uv run scripts/revit_compat_scan.py src/ --format issues > compat.issues.json

Severity: `critical` when the API is already gone in the oldest year you support
(`--from`), `major` when it goes between `--from` and `--to`, `minor` when it is only
deprecated. A regex scan does not compile your code: it misses removed members it has no
rule for, and a hit in dead code is still reported. Build every configuration as well.

Exit codes: 0 no hits, 1 hits, 2 usage or input error.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
import unicodedata
from collections import Counter
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path


@dataclass(frozen=True)
class Rule:
    id: str
    pattern: str
    year: int  # Revit release that removed (or deprecated) it
    removed: bool  # False: deprecated only
    fix: str
    languages: tuple[str, ...] = ("cs", "py")


# Sources: Revit "What's New" API pages per year (help.autodesk.com, rvtdocs.com);
# Revit 2027 SDK notes (blog.autodesk.io), RevitAPI.xml 2027. Last verified: 2026-12-19.
RULES = [
    Rule(
        "display-unit-type",
        r"\bDisplayUnitType\b|\bUnitType\.UT_",
        2022,
        True,
        "ForgeTypeId: UnitTypeId / SpecTypeId",
    ),
    Rule(
        "parameter-type",
        r"\bParameterType\b",
        2023,
        True,
        "ForgeTypeId: SpecTypeId, Definition.GetDataType()",
    ),
    Rule(
        "analytical-model",
        r"\.GetAnalyticalModel(?:Id)?\s*\(|\bAnalyticalModel(?:Stick|Column|Surface|Support)\b",
        2023,
        True,
        "AnalyticalMember / AnalyticalPanel, linked through AnalyticalToPhysicalAssociationManager",
    ),
    Rule(
        "new-floor",
        r"\.New(?:Floor|Slab|FoundationSlab)\s*\(",
        2023,
        True,
        "Floor.Create(doc, curveLoops, floorTypeId, levelId) (Revit 2022+)",
    ),
    Rule(
        "built-in-parameter-group",
        r"\bBuiltInParameterGroup\b|\.ParameterGroup\b",
        2025,
        True,
        "GroupTypeId, Definition.GetGroupTypeId()",
    ),
    Rule(
        "appdomain-remoting",
        r"\bAppDomain\.CreateDomain\b|System\.Runtime\.Remoting|\b\w*[Tt]hread\w*\.Abort\(\)",
        2025,
        True,
        ".NET 8 has no AppDomains, Remoting or Thread.Abort: AssemblyLoadContext, IPC, CancellationToken",
        ("cs",),
    ),
    Rule("element-id-integer-value", r"\.IntegerValue\b", 2026, True, "ElementId.Value (long, Revit 2024+)"),
    Rule(
        "element-id-int",
        r"new\s+ElementId\s*\(\s*\(int\)|\(int\)\s*[\w.]*Id\.Value\b",
        2026,
        True,
        "ids are long: new ElementId(long), store Value as long",
        ("cs",),
    ),
    Rule(
        "binary-formatter",
        r"\bBinaryFormatter\b",
        2027,
        True,
        "always throws on .NET 9+ (Revit 2027 and 2025.5/2026.5 on .NET 10): System.Text.Json",
    ),
    Rule(
        "mechanical-zone",
        r"\.NewZone\s*\(|\bZoneServiceType\b|\bZone\.(AddSpaces|RemoveSpaces)\b",
        2027,
        True,
        "GenericZone",
    ),
    Rule("mass-surface-data", r"\bMassSurfaceData\w*", 2027, True, "removed without a direct replacement"),
    Rule(
        "rebar-hook-orientation",
        r"\bRebarHookOrientation\b|\bHookOrient[01]\b",
        2027,
        True,
        "RebarTerminationOrientation",
    ),
    Rule("viewport-positioning", r"\bViewportPositioning\b", 2027, True, "see the 2027 What's New API page"),
    Rule("stairs-curve-type", r"\bSTAIRS_CURVE_TYPE\b", 2027, True, "see the 2027 What's New API page"),
    Rule(
        "cloud-region-constant",
        r"\bCloudRegion(US|EMEA)\b",
        2026,
        False,
        "ModelPathUtils.GetAllCloudRegions() (Revit 2026.3+)",
    ),
    Rule("axm-import", r"\bAXMImportOptions\b", 2027, False, "AXM import is deprecated; plan a replacement"),
]

SEVERITY_ORDER = {"critical": 0, "major": 1, "minor": 2}


def read_text(path: Path) -> str:
    """UTF-8 (BOM or not), UTF-16 with BOM, else cp1252; NFC-normalised."""
    raw = path.read_bytes()
    if raw.startswith((b"\xff\xfe", b"\xfe\xff")):
        text = raw.decode("utf-16")
    else:
        try:
            text = raw.decode("utf-8-sig")
        except UnicodeDecodeError:
            text = raw.decode("cp1252")
    return unicodedata.normalize("NFC", text)


# C# strings (raw, verbatim, normal, char) and comments; a "//" or "/*" inside a string is kept.
_CS_TOKEN = re.compile(
    r""""{3}.*?"{3}|(?:@\$?|\$@)"(?:""|[^"])*"|"(?:\\.|[^"\\\n])*"?"""
    r"""|'(?:\\[^\n][^'\n]{0,8}|[^'\\\n])'|//[^\n]*|/\*.*?(?:\*/|\Z)""",
    re.S,
)
_PY_GUARD = re.compile(r"getattr\(|hasattr\(|AttributeError")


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


def csharp_code_lines(text: str) -> list[str]:
    """Lines of C# code with comments blanked; line numbers do not change."""

    def blank(match: re.Match[str]) -> str:
        token = match.group(0)
        return (" " + "\n" * token.count("\n")) if token.startswith(("//", "/*")) else token

    return _CS_TOKEN.sub(blank, "\n".join(text.splitlines())).split("\n")


def _code_lines(text: str, lang: str) -> list[tuple[int, str, bool]]:
    """(line number, code without comments, guarded) for each line."""
    out: list[tuple[int, str, bool]] = []
    lines = text.splitlines()
    stack: list[bool] = []  # one entry per open #if: True when it tests a REVIT symbol
    clean = csharp_code_lines(text) if lang == "cs" else python_code_lines(text)
    for number, code in enumerate(clean, 1):
        if lang == "cs":
            stripped = code.strip()
            if stripped.startswith("#if"):
                stack.append(bool(re.search(r"REVIT\d{4}", stripped)))
                continue
            if stripped.startswith("#endif"):
                if stack:
                    stack.pop()
                continue
            if stripped.startswith(("#else", "#elif")):
                continue
            guarded = any(stack)
        else:
            window = lines[max(0, number - 3) : number]
            guarded = any(_PY_GUARD.search(w) for w in window)
        out.append((number, code, guarded))
    return out


def scan_file(path: Path, root: Path, year_from: int, year_to: int) -> list[dict]:
    lang = "cs" if path.suffix.lower() == ".cs" else "py"
    hits = []
    rel = path.relative_to(root).as_posix() if path != root else path.name
    for number, code, guarded in _code_lines(read_text(path), lang):
        if guarded:
            continue
        for rule in RULES:
            if lang not in rule.languages or rule.year > year_to:
                continue
            match = re.search(rule.pattern, code)
            if not match:
                continue
            if not rule.removed:
                severity = "minor"
            elif rule.year <= year_from:
                severity = "critical"
            else:
                severity = "major"
            verb = "removed" if rule.removed else "deprecated"
            hits.append(
                {
                    "file": rel,
                    "line": number,
                    "rule": rule.id,
                    "severity": severity,
                    "match": match.group(0),
                    "message": f"{match.group(0)} {verb} in Revit {rule.year}",
                    "fix": rule.fix,
                    "year": rule.year,
                    "code": code.strip()[:160],
                }
            )
    return hits


def collect(paths: list[Path]) -> list[tuple[Path, Path]]:
    files: list[tuple[Path, Path]] = []
    for path in paths:
        if path.is_file():
            files.append((path, path.parent))
        elif path.is_dir():
            for f in sorted(path.rglob("*")):
                parts = set(f.parts)
                if f.suffix.lower() in (".cs", ".py") and f.is_file() and not parts & {"bin", "obj", ".git"}:
                    files.append((f, path))
    return files


def to_issues(hits: list[dict], paths: list[Path]) -> dict:
    issues = []
    seen: Counter[str] = Counter()
    for n, hit in enumerate(hits, 1):
        identity = f"revit-compat|{hit['rule']}|{hit['file']}|{hit['code']}"
        seen[identity] += 1
        if seen[identity] > 1:  # the same code line again in this file: its own key
            identity += f"|{seen[identity]}"
        key = hashlib.sha1(identity.encode()).hexdigest()[:12]
        issues.append(
            {
                "id": f"RC-{n:04d}",
                "title": f"{hit['file']}:{hit['line']} {hit['message']}",
                "description": f"Replace with {hit['fix']}. Code: {hit['code']}",
                "category": "other",
                "severity": hit["severity"],
                "status": "open",
                "location": None,
                "elements": [],
                "labels": ["revit-api", f"revit-{hit['year']}"],
                "assigned_to": None,
                "data": {"key": key, "rule": hit["rule"], "file": hit["file"], "line": hit["line"]},
            }
        )
    return {
        "schema": "bim-skills/issues@1",
        "source": "programming/revit-api/revit_compat_scan",
        "generated": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "models": [str(p) for p in paths],
        "issues": issues,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("paths", nargs="+", type=Path, help=".cs/.py files or folders (searched recursively)")
    parser.add_argument(
        "--from", dest="year_from", type=int, default=2024, help="oldest Revit year supported"
    )
    parser.add_argument("--to", dest="year_to", type=int, default=2027, help="newest Revit year targeted")
    parser.add_argument("--format", choices=["table", "json", "issues"], default="table")
    args = parser.parse_args(argv)
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    if args.year_from > args.year_to:
        print("error: --from is later than --to", file=sys.stderr)
        return 2
    missing = [p for p in args.paths if not p.exists()]
    if missing:
        print(f"error: {missing[0]} does not exist", file=sys.stderr)
        return 2
    files = collect(args.paths)
    if not files:
        print("error: no .cs or .py files found", file=sys.stderr)
        return 2
    hits: list[dict] = []
    for path, root in files:
        try:
            hits += scan_file(path, root, args.year_from, args.year_to)
        except (OSError, UnicodeDecodeError) as err:
            print(f"error: cannot read {path}: {err}", file=sys.stderr)
            return 2
    hits.sort(key=lambda h: (SEVERITY_ORDER[h["severity"]], h["file"], h["line"]))
    print(f"scanned {len(files)} file(s) for Revit {args.year_from}-{args.year_to}", file=sys.stderr)
    if args.format == "json":
        print(json.dumps(hits, indent=2, ensure_ascii=False))
    elif args.format == "issues":
        print(json.dumps(to_issues(hits, args.paths), indent=2, ensure_ascii=False))
    else:
        for hit in hits:
            print(f"{hit['file']}:{hit['line']}  {hit['severity']:<8} {hit['message']}  ->  {hit['fix']}")
        print(f"{len(hits)} hit(s)")
    return 1 if hits else 0


if __name__ == "__main__":
    sys.exit(main())
