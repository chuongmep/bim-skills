# /// script
# requires-python = ">=3.10"
# ///
"""Build the plugin folders submitted to the Claude plugin directory.

The directory takes scripts and other code only from Verified organizations, so this build
copies each plugin without its code files (Python scripts, C# and installer templates) and
points every mention of a removed file at its copy on GitHub, pinned to one commit or tag:

    uv run scripts/build_directory.py --out dist/directory --ref v0.9.0

`uv run scripts/qto_from_ifc.py model.ifc` in a SKILL.md becomes
`uv run https://raw.githubusercontent.com/<repo>/<ref>/plugins/.../scripts/qto_from_ifc.py model.ifc`,
which uv runs the same way. The GitHub install (marketplace) keeps the scripts in the plugin.

Exit codes: 0 built, 1 a built plugin breaks a directory rule, 2 usage or input error.
"""

from __future__ import annotations

import argparse
import json
import re
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CODE_SUFFIXES = {".py", ".cs", ".iss", ".ps1", ".sh", ".bat", ".cmd", ".js", ".ts", ".vb", ".lsp", ".tmdl"}
ALLOWED_SUFFIXES = {".md", ".txt", ".json", ".yml", ".yaml", ".csv", ".xml", ".ids", ".png", ".svg"}
IMAGE_SUFFIXES = {".png", ".svg"}
NOTE = (
    "> **Directory build.** The scripts and code templates of this skill are not bundled here;"
    " the commands below run them from {repo} at `{ref}`. Installing from GitHub"
    " (`/plugin marketplace add {repo}`) keeps them in the plugin.\n\n"
)


def is_code(path: Path) -> bool:
    if path.suffix.lower() in CODE_SUFFIXES:
        return True
    try:
        return path.read_bytes()[:2] == b"#!"
    except OSError:
        return False


def git(*args: str) -> str:
    return subprocess.run(["git", *args], cwd=ROOT, capture_output=True, text=True, check=True).stdout.strip()


def default_repo() -> str:
    url = git("remote", "get-url", "origin")
    match = re.search(r"github\.com[:/]([^/]+/[^/]+?)(?:\.git)?$", url)
    if not match:
        raise ValueError(f"origin is not a GitHub URL: {url}")
    return match.group(1)


def insert_note(text: str, note: str) -> str:
    """Put the note after the frontmatter and the first heading, if any."""
    body_start = 0
    if text.startswith("---"):
        end = text.find("\n---", 3)
        body_start = text.find("\n", end + 4) + 1 if end != -1 else 0
    heading = re.compile(r"\s*# [^\n]*\n\n?").match(text, body_start)
    at = heading.end() if heading else body_start
    return text[:at] + note + text[at:]


def build_plugin(plugin: Path, out: Path, repo: str, ref: str) -> list[str]:
    """Copy one plugin without code files; return the removed paths (plugin-relative)."""
    target = out / plugin.name
    if target.exists():
        shutil.rmtree(target)
    removed: dict[Path, list[Path]] = {}
    for src in sorted(p for p in plugin.rglob("*") if p.is_file()):
        rel = src.relative_to(plugin)
        if "__pycache__" in rel.parts:
            continue
        if is_code(src):
            in_skill = rel.parts[0] == "skills" and len(rel.parts) > 2
            skill_dir = plugin / "skills" / rel.parts[1] if in_skill else plugin
            removed.setdefault(skill_dir, []).append(src)
            continue
        dest = target / rel
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(src, dest)
    base = f"https://raw.githubusercontent.com/{repo}/{ref}"
    note = NOTE.format(repo=repo, ref=ref)
    for md in sorted(target.rglob("*.md")):
        text = original = md.read_text(encoding="utf-8")
        own = plugin / md.relative_to(target).parent
        for skill_dir, files in removed.items():
            for f in files:
                url = f"{base}/{f.relative_to(ROOT).as_posix()}"
                from_plugin = f.relative_to(plugin).as_posix()  # skills/<s>/scripts/x.py
                patterns = [rf"(?<![\w.-])(?:[^\s\"'`()]*/)?{re.escape(from_plugin)}(?![\w-])"]
                if skill_dir != plugin:
                    sibling = f.relative_to(skill_dir.parent).as_posix()  # <s>/scripts/x.py
                    patterns.append(rf"(?<![\w/.-])\.\./{re.escape(sibling)}(?![\w-])")
                if own == skill_dir or skill_dir in own.parents:
                    local = f.relative_to(skill_dir).as_posix()  # scripts/x.py
                    patterns.append(rf"(?<![\w/.-])(?:\.\./)?{re.escape(local)}(?![\w-])")
                for pattern in patterns:
                    text = re.sub(pattern, url, text)
        if md.name == "SKILL.md" and plugin / md.relative_to(target).parent in removed:
            text = insert_note(text, note)
        if text != original:
            md.write_text(text, encoding="utf-8", newline="\n")
    return [f.relative_to(plugin).as_posix() for files in removed.values() for f in files]


def check_plugin(folder: Path) -> list[str]:
    problems = []
    files = [p for p in folder.rglob("*") if p.is_file()]
    for p in files:
        rel = p.relative_to(folder).as_posix()
        if p.suffix.lower() not in ALLOWED_SUFFIXES or is_code(p):
            problems.append(f"{folder.name}/{rel}: file type the directory holds back")
        elif p.suffix.lower() not in IMAGE_SUFFIXES and p.stat().st_size > 256 * 1024:
            problems.append(f"{folder.name}/{rel}: over 256 KiB")
    if len(files) > 512:
        problems.append(f"{folder.name}: {len(files)} files (over 512)")
    manifest = json.loads((folder / ".claude-plugin" / "plugin.json").read_text(encoding="utf-8"))
    if not (folder / str(manifest.get("icon", "-"))).is_file():
        problems.append(f"{folder.name}: icon missing")
    return problems


def main(argv: list[str] | None = None) -> int:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    fmt = argparse.RawDescriptionHelpFormatter
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=fmt)
    parser.add_argument("--out", type=Path, default=ROOT / "dist" / "directory", help="output folder")
    parser.add_argument("--ref", help="git tag or commit the script links use (default: HEAD commit)")
    parser.add_argument("--repo", help="GitHub owner/name (default: from the origin remote)")
    parser.add_argument("--plugin", action="append", default=[], help="plugin to build (repeat); default all")
    args = parser.parse_args(argv)
    try:
        repo = args.repo or default_repo()
        ref = args.ref or git("rev-parse", "HEAD")
    except (subprocess.CalledProcessError, FileNotFoundError, ValueError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    plugins = sorted(p.parent.parent for p in ROOT.glob("plugins/*/.claude-plugin/plugin.json"))
    if args.plugin:
        unknown = set(args.plugin) - {p.name for p in plugins}
        if unknown:
            print(f"error: unknown plugin(s): {sorted(unknown)}", file=sys.stderr)
            return 2
        plugins = [p for p in plugins if p.name in args.plugin]
    args.out.mkdir(parents=True, exist_ok=True)
    problems = []
    for plugin in plugins:
        removed = build_plugin(plugin, args.out, repo, ref)
        problems += check_plugin(args.out / plugin.name)
        print(f"{plugin.name}: {len(removed)} code file(s) linked to GitHub instead of bundled")
    for problem in problems:
        print(f"problem: {problem}", file=sys.stderr)
    print(f"built {len(plugins)} plugin(s) in {args.out} for {repo}@{ref}", file=sys.stderr)
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
