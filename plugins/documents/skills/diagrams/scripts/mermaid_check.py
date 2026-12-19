# /// script
# requires-python = ">=3.10"
# dependencies = []
# ///
"""Check the Mermaid diagrams in Markdown (.md) and Mermaid (.mmd) files.

Every ```mermaid block of a .md file, and every whole .mmd file, is one diagram. A folder
is searched recursively. A finding gives the first line of its diagram. Static findings
(no renderer needed):

  end-node-id      a lower-case ``end`` used as a node id (breaks flowcharts)
  unquoted-label   a flowchart node label (any shape), ``|edge label|`` or subgraph title
                   with brackets, a pipe or quotes that is not in double quotes
  too-many-nodes   a flowchart with more than --max-nodes nodes (default 15)
  no-acc-title     no ``accTitle:`` line (screen readers and alt text need it)
  acc-title-unsupported  ``accTitle``/``accDescr`` in a type that has none (mindmap, sankey,
                   kanban, block ...): a syntax error, or drawn as a node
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

FENCE = re.compile(r"^(?P<indent>[ \t]*)(?P<fence>`{3,}|~{3,})[ \t]*\{?\.?mermaid\b[^`\n]*$", re.MULTILINE)
ARROW = r"(?:-{2,3}>?|-\.+->?|={2,3}>?|--[ox]|<-->)"
ID = r"(?<!\w)(\w+(?:-\w+)*)"
NODE_SHAPE = re.compile(ID + r"[ \t]*(?=[\[({]|>[^>\s])")
NODE_LINKED = [
    re.compile(rf"{ID}[ \t]*(?:{ARROW}|&)"),
    re.compile(rf"(?:{ARROW}[ \t]*(?:\|[^|\n]*\|[ \t]*)?|&[ \t]*){ID}"),
]
KEYWORDS = {
    "flowchart", "graph", "subgraph", "end", "direction", "classDef", "class", "style",
    "linkStyle", "click", "accTitle", "accDescr", "TD", "TB", "BT", "LR", "RL", "call", "href",
}  # fmt: skip
END_ID = re.compile(
    rf"(?:{ARROW}[ \t]*(?:\|[^|\n]*\|[ \t]*)?|&[ \t]*)end\b"
    rf"|(?:^|[\s;&])end(?:-\w|[ \t]*(?:[\[({{&]|{ARROW}))",
    re.MULTILINE,
)
SHAPES = [  # longest first
    ("(((", ")))"), ("((", "))"), ("([", "])"), ("(", ")"), ("[(", ")]"), ("[[", "]]"), ("[/", "/]"),
    ("[/", "\\]"), ("[\\", "\\]"), ("[\\", "/]"), ("[", "]"), ("{{", "}}"), ("{", "}"), (">", "]"),
]  # fmt: skip
CLOSERS = {"(": ")", "[": "]", "{": "}", ">": "]"}
QUOTED = re.compile(r"""(?<=[\[({|/\\>\s:,=.-])"[^"]*\"""")
EDGE_LABEL = re.compile(ARROW + r"[ \t]*\|([^|\n]*)\|")
EDGE_TEXT = re.compile(
    r"(?<![-=.<])(?:--|==|-\.)(?![->.=]|[xo][\s|])([^|\n]*?)(?=-{2,}[>xo-]|={2,}[>xo=]|\.+->?)"
)
# lines whose text is not graph structure
NOT_GRAPH = re.compile(r"\s*(?:%%|accTitle\s*:|accDescr\s*:|(?:style|classDef|linkStyle|click|class)\s)")
ACC_LINE = re.compile(r"^\s*acc(?:Title\s*:|Descr\s*[:{])", re.MULTILINE)
# Types without accTitle/accDescr (checked with the Mermaid 12.2 and 13.0 parsers): a syntax
# error in most; kanban and ishikawa draw the line as a column or a node.
NO_ACC_TITLE = {
    "mindmap", "sankey", "sankey-beta", "block", "block-beta", "kanban", "venn-beta", "ishikawa",
    "ishikawa-beta", "eventmodeling", "info",
}  # fmt: skip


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


def blank(text: str) -> str:
    """Same length, so positions in the masked text still point into the original."""
    return "\0" * len(text)


def flowchart_body(source: str) -> str:
    text = re.sub(r"\A\s*---\n.*?\n[ \t]*---[ \t]*\n", "", source, flags=re.DOTALL)
    text = re.sub(r"^\s*accDescr\s*\{[^}]*\}", "", text, flags=re.MULTILINE)
    return "\n".join(ln for ln in text.splitlines() if not NOT_GRAPH.match(ln))


def shape_end(masked: str, start: int) -> int:
    """Index after the bracket that closes the shape on the same line, or -1."""
    opener, depth = masked[start], 0
    closer = CLOSERS[opener]
    for i in range(start, len(masked)):
        if masked[i] == "\n":
            break
        if masked[i] == opener:
            depth += 1
        elif masked[i] == closer:
            depth -= 1
            if not depth:
                return i + 1
    return -1


def needs_quotes(masked_label: str) -> bool:
    return bool(re.search(r'[()\[\]{}|"]', masked_label)) and not re.fullmatch('"\0*"', masked_label)


def scan_flowchart(source: str) -> tuple[str, set[str], list[str]]:
    """(text with every label blanked, ids of nodes drawn with a shape, labels to quote)."""
    body = flowchart_body(source)
    masked = QUOTED.sub(lambda m: f'"{blank(m.group()[2:])}"', body)
    # A@{ shape: rect, label: "..." } becomes A[...]; e1@{ animate: true } and :::class vanish
    masked = re.sub(
        r"@\{[^}]*\}",
        lambda m: f"[{blank(m[0][2:])}]" if re.search(r"shape|label|icon|img", m[0]) else " " * len(m[0]),
        masked,
    )
    masked = re.sub(r":::\w[\w-]*|(?<=\w)@(?=[-=<.])", lambda m: " " * len(m.group()), masked)
    ids: set[str] = set()
    labels: list[str] = []
    pos = 0
    while m := NODE_SHAPE.search(masked, pos):
        start = m.end()
        end = shape_end(masked, start)
        if end < 0:  # the label goes on in the next line, or a bracket is missing
            pos = start + 1
            ids.add(m.group(1))
            continue
        shape = masked[start:end]
        inner = next(
            (len(o), len(shape) - len(c))
            for o, c in SHAPES
            if shape.startswith(o) and shape.endswith(c) and len(shape) >= len(o) + len(c)
        )
        if m.group(1) != "subgraph":
            ids.add(m.group(1))
        if needs_quotes(shape[inner[0] : inner[1]]):
            labels.append(body[start + inner[0] : start + inner[1]])
        masked = masked[: start + 1] + blank(shape[2:]) + masked[end - 1 :]
        pos = end
    for m in EDGE_LABEL.finditer(masked):
        if needs_quotes(m.group(1)):
            labels.append(body[m.start(1) : m.end(1)])
    for m in re.finditer(r"^[ \t]*subgraph[ \t]+(.*)$", masked, re.MULTILINE):
        if re.search(r"[(){}]", m.group(1)):
            labels.append(body[m.start(1) : m.end(1)])
    masked = re.sub(r"(\|)([^|\n]*)(\|)", lambda m: f"|{blank(m[2])}|", masked)
    # "A -- text --> B" is an arrow with text, unless the dashes were inside a label
    masked = EDGE_TEXT.sub(lambda m: "  " + blank(m.group(1)), masked)
    return masked, ids, labels


def static_findings(source: str, max_nodes: int) -> list[tuple[str, str]]:
    out: list[tuple[str, str]] = []
    kind = diagram_type(source)
    if kind in ("flowchart", "graph", "flowchart-elk"):
        body, ids, labels = scan_flowchart(source)
        if END_ID.search(body):
            out.append(("end-node-id", "a node is called 'end': rename it or capitalise it (End)"))
        for label in labels:
            text = label.strip().strip('"').replace('"', "#quot;")
            out.append(("unquoted-label", f'quote the label, with no space before the quote: "{text}"'))
        for rx in NODE_LINKED:
            ids |= {m.group(1) for m in rx.finditer(body)}
        ids -= KEYWORDS
        if len(ids) > max_nodes:
            detail = f"{len(ids)} nodes (over {max_nodes}): split into overview and detail"
            out.append(("too-many-nodes", detail))
    if kind == "architecture":
        detail = "'architecture' needs Mermaid 13+; use 'architecture-beta' for older renderers"
        out.append(("needs-mermaid-13", detail))
    if kind in NO_ACC_TITLE:
        if ACC_LINE.search(source):
            detail = f"{kind} has no accTitle/accDescr: remove them and use the image's alt text"
            out.append(("acc-title-unsupported", detail))
    elif not re.search(r"^\s*accTitle\s*:", source, re.MULTILINE):
        out.append(("no-acc-title", "add accTitle: and accDescr: lines"))
    return out


def render(source: str, mmdc: str) -> str | None:
    """Renderer error message, or None when the diagram renders."""
    with tempfile.TemporaryDirectory() as tmp:
        src, out = Path(tmp) / "d.mmd", Path(tmp) / "d.svg"
        src.write_text(source, encoding="utf-8")
        try:
            run = subprocess.run(
                [mmdc, "-i", str(src), "-o", str(out), "-q"],
                capture_output=True, encoding="utf-8", errors="replace", timeout=120,
            )  # fmt: skip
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
