# /// script
# requires-python = ">=3.10"
# dependencies = []
# ///
"""Check the Mermaid diagrams in Markdown (.md) and Mermaid (.mmd) files.

Every ```mermaid block of a .md file, and every whole .mmd file, is one diagram. A folder
is searched recursively. A finding gives the first line of its diagram. Static findings
(no renderer needed):

  end-node-id      a lower-case ``end`` used as a node id (breaks flowcharts)
  unquoted-label   a node label with ( ) or quotes that is not in double quotes
  too-many-nodes   a flowchart with more than --max-nodes nodes (default 15)
  no-acc-title     no ``accTitle:`` line (screen readers and alt text need it)
  needs-mermaid-13 ``architecture`` without ``-beta`` (Mermaid 13 and later only)

``--render`` also renders each diagram with ``mmdc`` (mermaid-cli) when it is on the PATH
and reports ``render-error`` with the renderer's message. Without mmdc it warns and keeps
the static checks. The static checks do not parse the full grammar: only a render on the
target proves the syntax.

Examples::

    uv run scripts/mermaid_check.py report.md
    uv run scripts/mermaid_check.py docs/ --render --format json

Exit codes: 0 no findings, 1 findings, 2 usage or read error.
"""

from __future__ import annotations

import argparse
import json
import re
import shutil
import subprocess
import sys
import tempfile
import unicodedata
from pathlib import Path

FENCE = re.compile(r"^(?P<indent>[ \t]*)(?P<fence>`{3,}|~{3,})[ \t]*mermaid[ \t]*$", re.MULTILINE)
ARROW = r"(?:-{2,3}>?|-\.+->?|={2,3}>?|--[ox]|<-->)"
NODE_SHAPE = re.compile(r"(?<![\w-])([A-Za-z_][\w]*)\s*(?=\[|\(|\{|>[^>])")
NODE_ARROW_LEFT = re.compile(rf"(?<![\w-])([A-Za-z_][\w]*)\s*{ARROW}")
NODE_ARROW_RIGHT = re.compile(rf"{ARROW}\s*(?:\|[^|]*\|\s*)?([A-Za-z_][\w]*)")
KEYWORDS = {
    "flowchart", "graph", "subgraph", "end", "direction", "classDef", "class", "style",
    "linkStyle", "click", "accTitle", "accDescr", "TD", "TB", "BT", "LR", "RL", "call", "href",
}  # fmt: skip
END_ID = re.compile(
    ARROW + r"\s*(?:\|[^|]*\|\s*)?end\b|(?:^|\s|&)end\s*(?:[\[({]|" + ARROW + ")", re.MULTILINE
)
LABEL = re.compile(r"[A-Za-z_]\w*\s*\[(?![\[(/\\])([^\]\n]*)\]")


def decode(data: bytes, path: Path) -> str:
    if data.startswith((b"\xff\xfe", b"\xfe\xff")):
        return data.decode("utf-16")
    for encoding in ("utf-8-sig", "cp1252"):
        try:
            return data.decode(encoding)
        except UnicodeDecodeError:
            continue
    raise ValueError(f"{path}: cannot decode the file")


def blocks(path: Path) -> list[tuple[int, str]]:
    """(first line number, source) of each diagram in the file."""
    text = unicodedata.normalize("NFC", decode(path.read_bytes(), path)).replace("\r\n", "\n")
    if path.suffix.lower() == ".mmd":
        return [(1, text)] if text.strip() else []
    found = []
    for m in FENCE.finditer(text):
        start = text.count("\n", 0, m.end()) + 2
        closing = re.compile(rf"^[ \t]*{re.escape(m['fence'][0])}{{{len(m['fence'])},}}[ \t]*$", re.MULTILINE)
        end = closing.search(text, m.end())
        body = text[m.end() + 1 : end.start() if end else len(text)]
        found.append((start, body))
    return found


def diagram_type(source: str) -> str:
    lines = [ln.strip() for ln in source.splitlines()]
    in_front = False
    for line in lines:
        if line == "---":
            in_front = not in_front
            continue
        if in_front or not line or line.startswith("%%"):
            continue
        return line.split()[0]
    return ""


def static_findings(source: str, max_nodes: int) -> list[tuple[str, str]]:
    out: list[tuple[str, str]] = []
    kind = diagram_type(source)
    body = "\n".join(ln for ln in source.splitlines() if not ln.strip().startswith(("%%", "acc")))
    if kind in ("flowchart", "graph"):
        if END_ID.search(body):
            out.append(("end-node-id", "a node is called 'end': rename it or capitalise it (End)"))
        for m in LABEL.finditer(body):
            label = m.group(1).strip()
            if label and not label.startswith('"') and re.search(r"[()\"]", label):
                out.append(("unquoted-label", f'quote the label: ["{label}"]'))
        ids = set()
        for rx in (NODE_SHAPE, NODE_ARROW_LEFT, NODE_ARROW_RIGHT):
            ids |= {m.group(1) for m in rx.finditer(body)}
        ids -= KEYWORDS
        if len(ids) > max_nodes:
            detail = f"{len(ids)} nodes (over {max_nodes}): split into overview and detail"
            out.append(("too-many-nodes", detail))
    if kind == "architecture":
        detail = "'architecture' needs Mermaid 13+; use 'architecture-beta' for older renderers"
        out.append(("needs-mermaid-13", detail))
    if not re.search(r"^\s*accTitle\s*:", source, re.MULTILINE):
        out.append(("no-acc-title", "add accTitle: and accDescr: lines"))
    return out


def render(source: str, mmdc: str) -> str | None:
    """Renderer error message, or None when the diagram renders."""
    with tempfile.TemporaryDirectory() as tmp:
        src, out = Path(tmp) / "d.mmd", Path(tmp) / "d.svg"
        src.write_text(source, encoding="utf-8")
        try:
            run = subprocess.run(
                [mmdc, "-i", str(src), "-o", str(out), "-q"], capture_output=True, text=True, timeout=120
            )
        except (OSError, subprocess.TimeoutExpired) as exc:
            return f"mmdc did not run: {exc}"
        if run.returncode != 0 or not out.is_file():
            lines = [ln for ln in (run.stderr or run.stdout).splitlines() if ln.strip()]
            return " | ".join(lines[-3:]) or f"mmdc exit {run.returncode}"
    return None


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("paths", nargs="+", type=Path, help=".md or .mmd files, or folders")
    parser.add_argument("--render", action="store_true", help="also render each diagram with mmdc")
    parser.add_argument("--max-nodes", type=int, default=15, help="flowchart node limit (default 15)")
    parser.add_argument("--format", choices=["table", "json"], default="table")
    args = parser.parse_args(argv)
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    files: list[Path] = []
    for path in args.paths:
        if path.is_dir():
            files += sorted(p for p in path.rglob("*") if p.suffix.lower() in (".md", ".mmd") and p.is_file())
        elif path.is_file() and path.suffix.lower() in (".md", ".mmd"):
            files.append(path)
        else:
            print(f"error: {path} is not a .md/.mmd file or a folder", file=sys.stderr)
            return 2
    mmdc = shutil.which("mmdc") if args.render else None
    if args.render and mmdc is None:
        print("warning: mmdc not found on PATH (npm i -g @mermaid-js/mermaid-cli); static checks only",
              file=sys.stderr)  # fmt: skip
    findings: list[dict] = []
    n_diagrams = 0
    for path in files:
        try:
            diagrams = blocks(path)
        except (OSError, ValueError) as exc:
            print(f"error: {exc}", file=sys.stderr)
            return 2
        for line, source in diagrams:
            n_diagrams += 1
            for rule, detail in static_findings(source, args.max_nodes):
                findings.append({"rule": rule, "file": str(path), "line": line, "detail": detail})
            if mmdc:
                error = render(source, mmdc)
                if error:
                    finding = {"rule": "render-error", "file": str(path), "line": line, "detail": error}
                    findings.append(finding)
    if not n_diagrams:
        print("warning: no Mermaid diagrams found; nothing was checked", file=sys.stderr)
    if args.format == "json":
        print(json.dumps({"diagrams": n_diagrams, "findings": findings}, indent=2, ensure_ascii=False))
    else:
        for f in findings:
            print(f"  [{f['rule']}] {f['file']}:{f['line']}: {f['detail']}")
        print(f"{len(findings)} finding(s) in {n_diagrams} diagram(s)")
    return 1 if findings else 0


if __name__ == "__main__":
    sys.exit(main())
