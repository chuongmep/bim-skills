# /// script
# requires-python = ">=3.10"
# dependencies = []
# ///
"""Check the on-page basics of saved HTML pages before publishing.

Per page: a title (warns outside 30-60 characters, where search results usually cut it),
a meta description (info outside 70-160 characters), exactly one H1, images without an
``alt`` attribute (``alt=""`` is fine for decorative images), a canonical link, an
``html lang``, a ``robots`` or ``googlebot`` meta tag with ``noindex`` or ``none`` (the same as
``noindex, nofollow``), and JSON-LD blocks that do not parse. A
``FAQPage`` block is reported as info: Google no longer shows FAQ rich results (since
2026-05) and needs no special markup for AI features. Duplicate titles across the pages
given are reported.

Reads local files only (save the page, or the build output of the site). It does not
render JavaScript, fetch the live page, see an ``X-Robots-Tag`` header or robots.txt, measure
speed or judge content quality; length limits are display heuristics, not ranking rules.

Exit codes: 0 no issues above info, 1 issues found, 2 usage or input error.

Examples:
    uv run scripts/page_seo_check.py dist/index.html dist/services.html
    uv run scripts/page_seo_check.py dist/ --format json
"""

from __future__ import annotations

import argparse
import codecs
import json
import re
import sys
import unicodedata
from html.parser import HTMLParser
from pathlib import Path


def blocks_indexing(content: str) -> bool:
    """True for a noindex or none rule; ``max-image-preview:none`` is another rule."""
    rules = re.split(r"[,\s]+", re.sub(r"\s*:\s*", ":", content.lower()))
    return bool({"noindex", "none"} & set(rules))


class Page(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.title = ""
        self.in_title = False
        self.svg = 0  # depth: an <svg> has its own <title>
        self.h1 = 0
        self.description: str | None = None
        self.canonical = False
        self.lang = ""
        self.noindex = False
        self.images_without_alt = 0
        self.jsonld: list[str] = []
        self.in_jsonld = False
        self.buffer = ""

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        a = {k.lower(): (v or "") for k, v in attrs}
        if tag == "html":
            self.lang = a.get("lang", "")
        elif tag == "svg":
            self.svg += 1
        elif tag == "title":
            self.in_title = not self.svg
        elif tag == "h1":
            self.h1 += 1
        elif tag == "meta":
            name = a.get("name", "").strip().lower()
            if name == "description":
                self.description = a.get("content", "")
            elif name in {"robots", "googlebot"} and blocks_indexing(a.get("content", "")):
                self.noindex = True
        elif tag == "link" and "canonical" in a.get("rel", "").lower().split():
            self.canonical = bool(a.get("href"))
        elif tag == "img" and "alt" not in a:
            self.images_without_alt += 1
        elif tag == "script" and a.get("type", "").lower() == "application/ld+json":
            self.in_jsonld, self.buffer = True, ""

    def handle_endtag(self, tag: str) -> None:
        if tag == "title":
            self.in_title = False
        elif tag == "svg":
            self.svg = max(0, self.svg - 1)
        elif tag == "script" and self.in_jsonld:
            self.in_jsonld = False
            self.jsonld.append(self.buffer)

    def handle_data(self, data: str) -> None:
        if self.in_title:
            self.title += data
        if self.in_jsonld:
            self.buffer += data


def decode(data: bytes) -> str:
    if data.startswith((codecs.BOM_UTF16_LE, codecs.BOM_UTF16_BE)):
        return data.decode("utf-16")
    try:
        return data.decode("utf-8-sig")
    except UnicodeDecodeError:
        return data.decode("cp1252")


def types_in(node: object) -> set[str]:
    found: set[str] = set()
    if isinstance(node, dict):
        kind = node.get("@type")
        found |= set(kind) if isinstance(kind, list) else {kind} if isinstance(kind, str) else set()
        for value in node.values():
            found |= types_in(value)
    elif isinstance(node, list):
        for value in node:
            found |= types_in(value)
    return found


def check_page(text: str) -> tuple[list[dict], str]:
    page = Page()
    page.feed(text)
    page.close()
    if page.in_jsonld:  # no </script>: check what is there instead of dropping it
        page.jsonld.append(page.buffer)
    found: list[dict] = []

    def add(name: str, severity: str, message: str) -> None:
        found.append({"check": name, "severity": severity, "message": message})

    title = unicodedata.normalize("NFC", " ".join(page.title.split()))
    if not title:
        add("title", "major", "no <title>")
    elif not 30 <= len(title) <= 60:
        add(
            "title-length",
            "minor",
            f"title is {len(title)} characters (results usually show about 30-60)",
        )
    if page.description is None or not page.description.strip():
        add("meta-description", "minor", "no meta description (search engines then pick a snippet)")
    elif not 70 <= len(page.description.strip()) <= 160:
        add(
            "meta-description-length",
            "info",
            f"meta description is {len(page.description.strip())} characters",
        )
    if page.h1 != 1:
        add("h1", "minor", f"{page.h1} <h1> elements (use exactly one)")
    if page.images_without_alt:
        add("img-alt", "minor", f'{page.images_without_alt} <img> without alt (use alt="" if decorative)')
    if not page.canonical:
        add("canonical", "info", "no rel=canonical link")
    if not page.lang:
        add("lang", "minor", "<html> has no lang attribute")
    if page.noindex:
        add("noindex", "major", "robots or googlebot meta noindex/none: the page will not be indexed")
    for block in page.jsonld:
        try:
            data = json.loads(block)
        except json.JSONDecodeError as exc:
            add("json-ld", "major", f"JSON-LD does not parse: {exc.msg} (line {exc.lineno})")
            continue
        if "FAQPage" in types_in(data):
            add(
                "faqpage",
                "info",
                "FAQPage markup: Google no longer shows FAQ rich results; harmless, but no feature",
            )
    return found, title


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument("paths", type=Path, nargs="+", help="HTML files or folders (searched recursively)")
    parser.add_argument("--format", choices=["table", "json"], default="table", help="output format")
    args = parser.parse_args(argv)
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    files: list[Path] = []
    for path in args.paths:
        files += sorted(path.rglob("*.htm*")) if path.is_dir() else [path]
    files = list({path.resolve(): path for path in files}.values())
    if not files:
        print("error: no HTML files found", file=sys.stderr)
        return 2
    results: dict[str, list[dict]] = {}
    titles: dict[str, list[str]] = {}
    for path in files:
        try:
            findings, title = check_page(decode(path.read_bytes()))
        except (OSError, UnicodeDecodeError) as exc:
            print(f"error: cannot read {path}: {exc}", file=sys.stderr)
            return 2
        results[str(path)] = findings
        if title:
            titles.setdefault(title.lower(), []).append(str(path))
    for paths in titles.values():
        for path in paths if len(paths) > 1 else []:
            results[path].append(
                {
                    "check": "duplicate-title",
                    "severity": "minor",
                    "message": f"same title as {len(paths) - 1} other page(s)",
                }
            )
    if args.format == "json":
        print(json.dumps(results, indent=2, ensure_ascii=False))
    else:
        for path, findings in results.items():
            print(f"{path}: {'ok' if not findings else f'{len(findings)} finding(s)'}")
            for item in findings:
                print(f"  [{item['severity']}] {item['check']}: {item['message']}")
    serious = any(f["severity"] != "info" for findings in results.values() for f in findings)
    return 1 if serious else 0


if __name__ == "__main__":
    sys.exit(main())
