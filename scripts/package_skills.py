# /// script
# requires-python = ">=3.10"
# dependencies = []
# ///
"""Package every skill as a standalone .zip (for Claude.ai upload or manual install).

Each archive contains one top-level folder named after the skill, with SKILL.md inside,
which is the layout Claude.ai "Upload skill" and ~/.claude/skills/ expect.

    uv run scripts/package_skills.py              # -> dist/skills/<skill>.zip
    uv run scripts/package_skills.py --plugin data --out build/
    uv run scripts/package_skills.py --bundle dist   # also dist/bim-skills.{zip,tar.gz}

The bundle keeps the repository layout (plugins/<plugin>/skills/<skill>/) so install.sh
and install.ps1 install from a release bundle and from a clone with the same logic.
"""

from __future__ import annotations

import argparse
import sys
import tarfile
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SKIP_PARTS = {"__pycache__", ".pytest_cache", ".ruff_cache"}
SKIP_SUFFIXES = {".pyc", ".bak"}


def _files(skill_dir: Path):
    for path in sorted(skill_dir.rglob("*")):
        if path.is_dir() or SKIP_PARTS & set(path.parts) or path.suffix in SKIP_SUFFIXES:
            continue
        yield path


def bundle(skill_dirs: list[Path], out_dir: Path) -> list[Path]:
    """Write bim-skills.zip and bim-skills.tar.gz holding every skill in repo layout."""
    out_dir.mkdir(parents=True, exist_ok=True)
    entries = [(path, path.relative_to(ROOT).as_posix()) for d in skill_dirs for path in _files(d)]
    zip_path, tar_path = out_dir / "bim-skills.zip", out_dir / "bim-skills.tar.gz"
    with zipfile.ZipFile(zip_path, "w", zipfile.ZIP_DEFLATED) as zf:
        for path, arc in entries:
            zf.write(path, arc)
    with tarfile.open(tar_path, "w:gz") as tf:
        for path, arc in entries:
            tf.add(path, arc)
    return [zip_path, tar_path]


def package(skill_dir: Path, out_dir: Path) -> Path:
    archive = out_dir / f"{skill_dir.name}.zip"
    with zipfile.ZipFile(archive, "w", zipfile.ZIP_DEFLATED) as zf:
        for path in _files(skill_dir):
            zf.write(path, Path(skill_dir.name) / path.relative_to(skill_dir))
    return archive


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--plugin", action="append", help="only these plugins (repeatable)")
    parser.add_argument("--out", type=Path, default=ROOT / "dist" / "skills")
    parser.add_argument(
        "--bundle", type=Path, metavar="DIR", help="also write bim-skills.zip/.tar.gz (all skills) to DIR"
    )
    args = parser.parse_args(argv)

    args.out.mkdir(parents=True, exist_ok=True)
    plugins = sorted(p for p in (ROOT / "plugins").iterdir() if p.is_dir())
    if args.plugin:
        plugins = [p for p in plugins if p.name in args.plugin]
        missing = set(args.plugin) - {p.name for p in plugins}
        if missing:
            print(f"error: unknown plugin(s): {', '.join(sorted(missing))}", file=sys.stderr)
            return 2
    count = 0
    skill_dirs: list[Path] = []
    for plugin in plugins:
        for skill_dir in sorted(p for p in (plugin / "skills").glob("*") if (p / "SKILL.md").is_file()):
            skill_dirs.append(skill_dir)
            archive = package(skill_dir, args.out)
            print(
                f"{plugin.name:<16} {archive.relative_to(ROOT) if archive.is_relative_to(ROOT) else archive}"
            )
            count += 1
    print(f"\n{count} skill archive(s) in {args.out}", file=sys.stderr)
    if args.bundle:
        for path in bundle(skill_dirs, args.bundle):
            print(f"bundle           {path}", file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main())
