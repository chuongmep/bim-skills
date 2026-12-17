# /// script
# requires-python = ">=3.10"
# dependencies = ["pyyaml>=6.0"]
# ///
"""Validate the repository structure: marketplace, plugin manifests, skills, commands, agents.

Run from anywhere::

    uv run scripts/validate_repo.py

Exits 1 and lists every problem when something is wrong. CI runs this on every push.
"""

from __future__ import annotations

import ast
import json
import re
import sys
from datetime import date
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
KEBAB = re.compile(r"^[a-z0-9]+(-[a-z0-9]+)*$")
SEMVER = re.compile(r"^\d+\.\d+\.\d+([-+][0-9A-Za-z.-]+)?$")
LINK = re.compile(r"\[[^\]]*\]\(([^)\s]+)\)")
MAX_SKILL_LINES = 200
MAX_COMPATIBILITY = 500
SPEC_KEYS = {"name", "description", "license", "compatibility", "metadata", "allowed-tools"}
QUOTED_KEYS = ("description", "compatibility")
BUNDLED_FOLDERS = ("references", "assets", "scripts")
SKIP_PARTS = {"__pycache__", ".pytest_cache", ".ruff_cache"}
# National law and codes go stale fast and are noise for most users: skills stay country-neutral.
COUNTRY_SPECIFIC = re.compile(
    r"\bViet ?nam\b|Việt Nam|\bQCVN\b|\bTCVN\b|Nghị định|Thông tư|Bộ Xây dựng|thuvienphapluat",
    re.IGNORECASE,
)
# Skills whose job needs the terms (multilingual attack patterns).
COUNTRY_ALLOWED = {"prompt-injection-scan"}
IMAGE_SUFFIXES = {".png", ".jpg", ".jpeg", ".gif", ".webp"}
TEXT_SUFFIXES = {".md", ".py", ".json", ".csv", ".yaml", ".yml", ".txt", ".xml", ".html"}


class Report:
    def __init__(self) -> None:
        self.errors: list[str] = []
        self.warnings: list[str] = []

    def error(self, path: Path, message: str) -> None:
        self.errors.append(f"{path.relative_to(ROOT).as_posix()}: {message}")

    def warn(self, path: Path, message: str) -> None:
        self.warnings.append(f"{path.relative_to(ROOT).as_posix()}: {message}")


def frontmatter(path: Path, report: Report) -> tuple[dict, str] | None:
    text = path.read_text(encoding="utf-8")
    if not text.startswith("---\n"):
        report.error(path, "must start with YAML frontmatter ('---' on the first line)")
        return None
    end = text.find("\n---", 4)
    if end == -1:
        report.error(path, "frontmatter is not closed with '---'")
        return None
    try:
        meta = yaml.safe_load(text[4:end]) or {}
    except yaml.YAMLError as exc:
        report.error(path, f"invalid YAML frontmatter: {exc}")
        return None
    if not isinstance(meta, dict):
        report.error(path, "frontmatter must be a mapping")
        return None
    return meta, text[end + 4 :]


def check_links(path: Path, text: str, report: Report, inside: Path | None = None) -> None:
    """Report broken relative links; with ``inside``, also links that leave that folder.

    Skills are installed one by one (installers, ``npx skills add``), so a link out of the
    skill folder breaks once the skill is copied on its own.
    """
    for target in LINK.findall(text):
        if target.startswith(("http://", "https://", "mailto:", "#")):
            continue
        clean = target.split("#", 1)[0]
        if not clean:
            continue
        resolved = (path.parent / clean).resolve()
        if not resolved.exists():
            report.error(path, f"broken relative link: {target}")
        elif inside is not None and not resolved.is_relative_to(inside.resolve()):
            report.error(
                path, f"link leaves the skill folder: {target} (name the other skill in text instead)"
            )


def check_spec_fields(skill_md: Path, meta: dict, report: Report) -> None:
    """Optional Agent Skills fields (agentskills.io/specification); this repo requires license."""
    license_ = meta.get("license")
    if not isinstance(license_, str) or not license_.strip():
        report.error(skill_md, "license is required (license: MIT)")
    if "compatibility" in meta:
        compatibility = meta["compatibility"]
        if not isinstance(compatibility, str) or not 1 <= len(compatibility) <= MAX_COMPATIBILITY:
            report.error(skill_md, f"compatibility must be a string of 1-{MAX_COMPATIBILITY} characters")
        elif "<" in compatibility or ">" in compatibility:
            report.error(skill_md, "compatibility must not contain angle brackets")
    if "metadata" in meta:
        metadata = meta["metadata"]
        if not isinstance(metadata, dict) or not all(
            isinstance(k, str) and isinstance(v, str) for k, v in metadata.items()
        ):
            report.error(skill_md, "metadata must map strings to strings")


def check_quoted(skill_md: Path, meta: dict, report: Report) -> None:
    """description and compatibility are one-line double-quoted YAML strings.

    Plain scalars with ': ', '#' or a leading quote are misread by some frontmatter parsers
    (the Claude plugin directory warns "Frontmatter value may be misread").
    """
    head = skill_md.read_text(encoding="utf-8").split("\n---", 1)[0]
    for key in QUOTED_KEYS:
        if key not in meta:
            continue
        line = next((x for x in head.splitlines() if x.startswith(f"{key}:")), "")
        value = line[len(key) + 1 :].strip()
        if len(value) < 2 or not value.startswith('"') or not value.endswith('"'):
            report.error(skill_md, f'{key} must be one double-quoted line ({key}: "...")')


def check_files_named(skill_dir: Path, body: str, report: Report) -> None:
    """Every file in references/, assets/ and scripts/ is named in SKILL.md.

    The agent only reads SKILL.md up front, so a file it never names is a file it never
    loads (references stay one level deep from SKILL.md).
    """
    for folder in BUNDLED_FOLDERS:
        root = skill_dir / folder
        if not root.is_dir():
            continue
        for path in sorted(root.rglob("*")):
            if path.is_file() and not (SKIP_PARTS & set(path.parts)) and path.name not in body:
                report.error(path, "not named in SKILL.md (link it and say when to read or use it)")


def check_skill(skill_dir: Path, report: Report) -> str | None:
    skill_md = skill_dir / "SKILL.md"
    if not skill_md.is_file():
        report.error(skill_dir, "skill folder without SKILL.md")
        return None
    parsed = frontmatter(skill_md, report)
    if parsed is None:
        return None
    meta, body = parsed
    name, description = meta.get("name"), meta.get("description")
    if name != skill_dir.name:
        report.error(skill_md, f"name {name!r} must equal the folder name {skill_dir.name!r}")
    if not isinstance(name, str) or not KEBAB.match(name) or len(name) > 64:
        report.error(skill_md, "name must be kebab-case and at most 64 characters")
    if not isinstance(description, str) or not description.strip():
        report.error(skill_md, "description is required")
    else:
        if len(description) > 1024:
            report.error(skill_md, f"description is {len(description)} characters (max 1024)")
        if "<" in description or ">" in description:
            report.error(
                skill_md, "description must not contain angle brackets (rejected by Claude.ai upload)"
            )
        if "use when" not in description.lower():
            report.warn(skill_md, "description should say when to use the skill ('Use when ...')")
        if "not for" not in description.lower():
            report.warn(skill_md, "description should end with 'Not for X (see Y)'")
    extra = set(meta) - SPEC_KEYS
    if extra:
        report.warn(skill_md, f"unknown frontmatter keys: {sorted(extra)}")
    check_spec_fields(skill_md, meta, report)
    check_quoted(skill_md, meta, report)
    check_files_named(skill_dir, body, report)
    lines = body.count("\n")
    if lines > MAX_SKILL_LINES:
        report.warn(skill_md, f"{lines} lines; move detail to references/ (target < {MAX_SKILL_LINES})")
    check_links(skill_md, body, report, inside=skill_dir)
    for md in sorted(skill_dir.rglob("*.md")):
        if md != skill_md:
            check_links(md, md.read_text(encoding="utf-8"), report, inside=skill_dir)

    for script in sorted((skill_dir / "scripts").glob("*.py")) if (skill_dir / "scripts").is_dir() else []:
        source = script.read_text(encoding="utf-8")
        try:
            tree = ast.parse(source, filename=str(script))
        except SyntaxError as exc:
            report.error(script, f"syntax error: {exc}")
            continue
        if not source.startswith("# /// script"):
            report.error(script, "missing PEP 723 header ('# /// script' on the first line)")
        if not any(isinstance(n, ast.FunctionDef) and n.name == "main" for n in tree.body):
            report.error(script, "must define main(argv=None) so tests can call it")
        header = source.split("# ///", 2)[1] if source.count("# ///") >= 2 else ""
        for dep in re.findall(r'"(ifcopenshell|ifctester)([^"]*)"', header):
            if "<0.9" not in dep[1]:
                report.error(script, f"pin {dep[0]} below 0.9 ('{dep[0]}>=0.8.4,<0.9'): 0.9 changed the API")
        if "print(" in source and "reconfigure(" not in source:
            report.warn(script, "call sys.stdout.reconfigure(encoding='utf-8') in main() (cp1252 pipes)")
        for node in ast.walk(tree):
            if isinstance(node, ast.ImportFrom) and node.level > 0:
                report.error(script, "relative imports are not allowed: skills must be self-contained")
    for json_file in skill_dir.rglob("*.json"):
        try:
            json.loads(json_file.read_text(encoding="utf-8"))
        except json.JSONDecodeError as exc:
            report.error(json_file, f"invalid JSON: {exc}")
    return name if isinstance(name, str) else None


def check_markdown_entries(folder: Path, required: tuple[str, ...], report: Report) -> None:
    if not folder.is_dir():
        return
    for path in sorted(folder.glob("*.md")):
        parsed = frontmatter(path, report)
        if parsed is None:
            continue
        meta, _ = parsed
        for key in required:
            if not meta.get(key):
                report.error(path, f"frontmatter needs '{key}'")
        if "name" in required and meta.get("name") and meta["name"] != path.stem:
            report.error(path, f"name {meta['name']!r} must equal the file name {path.stem!r}")


NOT_FOR = re.compile(r"not for (.*)$", re.IGNORECASE | re.DOTALL)
NAMED = re.compile(r"\(([a-z0-9][a-z0-9, -]*)\)|`([a-z0-9-]+)`")
VERIFIED = re.compile(r"^Last verified: (\d{4})-(\d{2})", re.MULTILINE)
STALE_MONTHS = 12


def check_cross_references(skills: dict[str, Path], plugins: set[str], report: Report) -> None:
    """Skill names given in a description's "Not for ... (name)" part must exist."""
    known = set(skills) | plugins
    for name, skill_dir in skills.items():
        text = (skill_dir / "SKILL.md").read_text(encoding="utf-8")
        description = str((yaml.safe_load(text.split("---", 2)[1]) or {}).get("description", ""))
        match = NOT_FOR.search(description)
        if not match:
            continue
        for group in NAMED.findall(match.group(1)):
            for token in re.split(r"[, ]+", group[0] or group[1]):
                if "-" in token and token not in known and token != name:
                    report.warn(skill_dir / "SKILL.md", f"'Not for' names unknown skill {token!r}")


def check_freshness(skills: dict[str, Path], report: Report, today: date | None = None) -> None:
    """Files that say "Last verified: YYYY-MM" warn once that date is a year old."""
    today = today or date.today()
    for skill_dir in skills.values():
        for md in sorted(skill_dir.rglob("*.md")):
            match = VERIFIED.search(md.read_text(encoding="utf-8"))
            if match:
                months = (today.year - int(match.group(1))) * 12 + today.month - int(match.group(2))
                if months >= STALE_MONTHS:
                    report.warn(md, f"last verified {match.group(1)}-{match.group(2)}; check the facts again")


def check_country_neutral(skills: dict[str, Path], report: Report) -> None:
    """Skills carry no national law, decree or code references (see COUNTRY_SPECIFIC)."""
    for name, skill_dir in skills.items():
        if name in COUNTRY_ALLOWED:
            continue
        for path in sorted(skill_dir.rglob("*")):
            if path.suffix not in TEXT_SUFFIXES or not path.is_file():
                continue
            for number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
                match = COUNTRY_SPECIFIC.search(line)
                if match:
                    report.error(path, f"line {number}: country-specific content {match.group(0)!r}")


def check_directory_listing(source: Path, manifest: dict, report: Report) -> None:
    """Rules of the Claude plugin directory that the repo can check (claude.com pre-submission checklist)."""
    manifest_path = source / ".claude-plugin" / "plugin.json"
    icon = manifest.get("icon")
    icon_path = (source / icon).resolve() if isinstance(icon, str) else None
    if not icon_path or not icon_path.is_file():
        report.error(manifest_path, "set 'icon' to a square PNG in the plugin (./.claude-plugin/icon.png)")
    else:
        head = icon_path.read_bytes()[:24]
        width, height = int.from_bytes(head[16:20], "big"), int.from_bytes(head[20:24], "big")
        if head[:8] != b"\x89PNG\r\n\x1a\n" or width != height or not 512 <= width <= 2048:
            report.error(icon_path, "icon must be a square PNG of 512-2048 px")
        elif icon_path.stat().st_size >= 2 * 1024 * 1024:
            report.error(icon_path, "icon must be under 2 MB")
    readme = source / "README.md"
    if readme.is_file() and len(readme.read_text(encoding="utf-8").split()) < 40:
        report.error(readme, "the directory needs a README of at least 40 words")
    files = [f for f in source.rglob("*") if f.is_file() and "__pycache__" not in f.parts]
    if len(files) > 512:
        report.error(source, f"{len(files)} files; the directory holds plugins over 512 files")
    for f in files:
        if f.suffix.lower() not in IMAGE_SUFFIXES and f.stat().st_size > 256 * 1024:
            report.error(f, "files other than images must stay under 256 KiB for the directory")


def main(argv: list[str] | None = None) -> int:
    del argv
    report = Report()
    marketplace_path = ROOT / ".claude-plugin" / "marketplace.json"
    try:
        marketplace = json.loads(marketplace_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        print(f"error: cannot read {marketplace_path}: {exc}", file=sys.stderr)
        return 1
    for key in ("name", "owner", "plugins"):
        if key not in marketplace:
            report.error(marketplace_path, f"missing '{key}'")

    listed: set[Path] = set()
    seen_plugins: set[str] = set()
    skill_names: dict[str, Path] = {}
    for entry in marketplace.get("plugins", []):
        name = entry.get("name", "")
        if not KEBAB.match(name):
            report.error(marketplace_path, f"plugin name {name!r} is not kebab-case")
        if name in seen_plugins:
            report.error(marketplace_path, f"duplicate plugin {name!r}")
        seen_plugins.add(name)
        source = (ROOT / entry.get("source", "")).resolve()
        listed.add(source)
        manifest_path = source / ".claude-plugin" / "plugin.json"
        if not manifest_path.is_file():
            report.error(marketplace_path, f"{name}: {manifest_path.relative_to(ROOT)} not found")
            continue
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        if manifest.get("name") != name:
            report.error(
                manifest_path, f"name {manifest.get('name')!r} differs from marketplace entry {name!r}"
            )
        if manifest.get("version") != entry.get("version"):
            report.error(manifest_path, "version differs from the marketplace entry")
        if not SEMVER.match(str(manifest.get("version", ""))):
            report.error(manifest_path, "version must be semantic (MAJOR.MINOR.PATCH)")
        if not manifest.get("description"):
            report.error(manifest_path, "description is required")
        check_directory_listing(source, manifest, report)
        readme = source / "README.md"
        if not readme.is_file():
            report.error(source, "plugin README.md is missing")
        else:
            check_links(readme, readme.read_text(encoding="utf-8"), report)

        skills_dir = source / "skills"
        if not skills_dir.is_dir():
            report.error(source, "plugin has no skills/ folder")
        for skill_dir in sorted(p for p in skills_dir.iterdir() if p.is_dir()) if skills_dir.is_dir() else []:
            skill = check_skill(skill_dir, report)
            if skill and skill in skill_names:
                report.error(
                    skill_dir, f"skill name {skill!r} already used by {skill_names[skill].relative_to(ROOT)}"
                )
            elif skill:
                skill_names[skill] = skill_dir
        check_markdown_entries(source / "commands", ("description",), report)
        check_markdown_entries(source / "agents", ("name", "description"), report)

    check_cross_references(skill_names, seen_plugins, report)
    check_freshness(skill_names, report)
    check_country_neutral(skill_names, report)

    for plugin_dir in sorted((ROOT / "plugins").iterdir()):
        if plugin_dir.is_dir() and plugin_dir.resolve() not in listed:
            report.error(plugin_dir, "plugin folder is not listed in .claude-plugin/marketplace.json")

    for warning in report.warnings:
        print(f"warning: {warning}")
    for error in report.errors:
        print(f"error: {error}")
    print(
        f"\n{len(seen_plugins)} plugin(s), {len(skill_names)} skill(s): "
        f"{len(report.errors)} error(s), {len(report.warnings)} warning(s)"
    )
    return 1 if report.errors else 0


if __name__ == "__main__":
    sys.exit(main())
