# /// script
# requires-python = ">=3.10"
# dependencies = []
# ///
"""List the dependencies of a Grasshopper definition saved as .ghx (XML) and check the note.

Reads a Grasshopper 1 ``.ghx`` file (the XML form of GH_IO archives) with the standard
library and reports:

* plug-in libraries (the ``GHALibraries`` chunk: name, author, version, id);
* script packages: ``# r: package==version`` lines of Python 3 script components and
  ``#r "nuget: Package, version"`` lines of C# script components (also inside
  base64-encoded script text);
* Hops and other remote URLs (http/https values in component data);
* the note text: everything typed into Panel and Scribble objects.

A dependency counts as documented when its name (plug-in name, package name or URL host)
appears in the note text, case-insensitively. Undocumented dependencies are findings, so
the script turns the "list dependencies in a note" rule into a check.

Binary ``.gh`` files cannot be read without Rhino (GH_IO): save a ``.ghx`` copy first
(*File > Save As*, type *Grasshopper Xml*). Grasshopper 2 files are not supported.

    uv run scripts/gh_deps.py facade.ghx
    uv run scripts/gh_deps.py facade.ghx --format json
    uv run scripts/gh_deps.py facade.ghx --ignore Kangaroo2 --ignore Hops

Exit codes: 0 every dependency is named in a note, 1 undocumented dependencies (or no
note at all while dependencies exist), 2 usage or input error.
"""

from __future__ import annotations

import argparse
import base64
import binascii
import json
import re
import sys
import unicodedata
import xml.etree.ElementTree as ET
from pathlib import Path
from urllib.parse import urlparse

PY_REQ = re.compile(r"^\s*#\s*r\s*:\s*(.+?)\s*$", re.MULTILINE)
CS_NUGET = re.compile(r'^\s*#r\s+"nuget:\s*([^,"]+)(?:,\s*([^"]+))?"', re.MULTILINE)
URL = re.compile(r"https?://[^\s\"'<>]+")
NOTE_OBJECTS = {"panel", "scribble"}
NOTE_ITEMS = {"usertext", "text"}


def _read_text(path: Path) -> str:
    raw = path.read_bytes()
    if raw.startswith((b"\xff\xfe", b"\xfe\xff")):
        text = raw.decode("utf-16")
    else:
        try:
            text = raw.decode("utf-8-sig")
        except UnicodeDecodeError:
            text = raw.decode("cp1252")
    return unicodedata.normalize("NFC", text)


def _maybe_base64(value: str) -> str | None:
    compact = value.strip()
    if len(compact) < 16 or len(compact) % 4 or not re.fullmatch(r"[A-Za-z0-9+/=\s]+", compact):
        return None
    try:
        decoded = base64.b64decode(compact, validate=False).decode("utf-8")
    except (binascii.Error, UnicodeDecodeError):
        return None
    return decoded if decoded.isprintable() or "\n" in decoded else None


def _chunk_items(chunk: ET.Element) -> dict[str, str]:
    items = chunk.find("items")
    out: dict[str, str] = {}
    for item in items if items is not None else []:
        name = item.get("name")
        if name:
            out[name.lower()] = (item.text or "").strip()
    return out


def _package_name(requirement: str) -> str:
    return re.split(r"[=<>!~\[;\s]", requirement.strip(), maxsplit=1)[0]


def analyse(root: ET.Element) -> dict:
    libraries = []
    for chunk in root.iter("chunk"):
        if (chunk.get("name") or "").lower() != "ghalibraries":
            continue
        for lib in chunk.iter("chunk"):
            if lib is chunk:
                continue
            items = _chunk_items(lib)
            if items.get("name"):
                libraries.append(
                    {
                        "name": items["name"],
                        "author": items.get("author", ""),
                        "version": items.get("version", ""),
                        "id": items.get("id", ""),
                    }
                )

    notes: list[str] = []
    for obj in root.iter("chunk"):
        if (obj.get("name") or "").lower() != "object":
            continue
        kind = _chunk_items(obj).get("name", "").lower()
        if kind in NOTE_OBJECTS:
            for item in obj.iter("item"):
                if (item.get("name") or "").lower() in NOTE_ITEMS and item.text:
                    notes.append(item.text.strip())

    texts: list[str] = []
    for item in root.iter("item"):
        value = item.text or ""
        if not value.strip():
            continue
        texts.append(value)
        decoded = _maybe_base64(value)
        if decoded:
            texts.append(decoded)

    packages: dict[str, dict] = {}
    urls: set[str] = set()
    note_blob = "\n".join(notes)
    for text in texts:
        if text in notes:
            continue
        for match in PY_REQ.finditer(text):
            for requirement in match.group(1).split(","):
                if requirement.strip():
                    name = _package_name(requirement)
                    packages.setdefault(name, {"name": name, "spec": requirement.strip(), "kind": "python"})
        for match in CS_NUGET.finditer(text):
            name = match.group(1).strip()
            spec = f"{name} {match.group(2).strip()}" if match.group(2) else name
            packages.setdefault(name, {"name": name, "spec": spec, "kind": "nuget"})
        for url in URL.findall(text):
            if not url.lower().startswith(("http://www.w3.org", "https://www.w3.org")):
                urls.add(url.rstrip(".,;)"))

    lowered = note_blob.lower()
    findings = []
    for lib in libraries:
        if lib["name"].lower() not in lowered:
            findings.append({"rule": "undocumented-plugin", "name": lib["name"], "version": lib["version"]})
    for pkg in packages.values():
        if pkg["name"].lower() not in lowered:
            findings.append(
                {"rule": "undocumented-script-package", "name": pkg["name"], "version": pkg["spec"]}
            )
    for url in sorted(urls):
        host = urlparse(url).netloc.lower()
        if url.lower() not in lowered and (not host or host not in lowered):
            findings.append({"rule": "undocumented-url", "name": url, "version": ""})
    return {
        "libraries": libraries,
        "script_packages": sorted(packages.values(), key=lambda p: p["name"].lower()),
        "urls": sorted(urls),
        "notes": len(notes),
        "findings": findings,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description=__doc__.split("\n\n", 1)[0],
        epilog=__doc__.split("\n\n", 1)[1],
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument("definition", type=Path, help="Grasshopper definition saved as .ghx")
    parser.add_argument(
        "--ignore",
        action="append",
        default=[],
        metavar="NAME",
        help="library or package to skip (repeatable)",
    )
    parser.add_argument("--format", choices=["table", "json"], default="table")
    args = parser.parse_args(argv)
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    path: Path = args.definition
    if not path.is_file():
        print(f"error: {path} is not an existing file", file=sys.stderr)
        return 2
    if path.suffix.lower() == ".gh":
        print("error: binary .gh needs Rhino to read; save a .ghx copy (Grasshopper Xml)", file=sys.stderr)
        return 2
    try:
        root = ET.fromstring(_read_text(path))
    except (UnicodeDecodeError, ET.ParseError) as exc:
        print(f"error: cannot parse {path} as Grasshopper XML: {exc}", file=sys.stderr)
        return 2
    if root.tag != "Archive":
        print(f"error: {path} is XML but not a GH_IO archive (root <{root.tag}>)", file=sys.stderr)
        return 2
    info = analyse(root)
    ignored = {name.lower() for name in args.ignore}
    info["findings"] = [f for f in info["findings"] if f["name"].lower() not in ignored]
    info["file"] = str(path)
    dependencies = len(info["libraries"]) + len(info["script_packages"]) + len(info["urls"])
    if dependencies and not info["notes"]:
        print("warning: the definition has dependencies but no Panel or Scribble note", file=sys.stderr)
    if not dependencies:
        print("note: no plug-in libraries, script packages or URLs found", file=sys.stderr)

    if args.format == "json":
        print(json.dumps(info, indent=2, ensure_ascii=False))
    else:
        print(f"File: {path}  notes: {info['notes']}")
        print(f"Plug-in libraries ({len(info['libraries'])})")
        for lib in info["libraries"]:
            print(f"  {lib['name']:<30} {lib['version']:<14} {lib['author']}")
        print(f"Script packages ({len(info['script_packages'])})")
        for pkg in info["script_packages"]:
            print(f"  {pkg['kind']:<7} {pkg['spec']}")
        print(f"URLs ({len(info['urls'])})")
        for url in info["urls"]:
            print(f"  {url}")
        print(f"Findings ({len(info['findings'])})")
        for f in info["findings"]:
            print(f"  [{f['rule']}] {f['name']} {f['version']}".rstrip())
    return 1 if info["findings"] else 0


if __name__ == "__main__":
    sys.exit(main())
