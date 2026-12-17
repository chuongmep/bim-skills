"""scripts/build_directory.py: plugin groups for the Claude plugin directory, without code or data files."""

from __future__ import annotations

import json
from pathlib import Path

from conftest import load_script

builder = load_script("scripts/build_directory.py")


def test_build_leaves_out_code_and_links_scripts(tmp_path: Path) -> None:
    out = tmp_path / "directory"
    assert builder.main(["--out", str(out), "--ref", "v9.9.9", "--repo", "o/r"]) == 0
    files = [p for p in out.rglob("*") if p.is_file()]
    assert files and not [p for p in files if builder.held_back(p) and p.name != "LICENSE"]
    assert {p.suffix for p in files} <= {".md", ".txt", ".json", ".png", ""}
    construction = out / "project-delivery" / "construction"
    estimate = (construction / "skills" / "cost-estimation" / "SKILL.md").read_text(encoding="utf-8")
    base = "https://raw.githubusercontent.com/o/r/v9.9.9/plugins/construction/skills/"
    assert base + "cost-estimation/assets/rates.csv" in estimate
    skill = (construction / "skills" / "quantity-takeoff" / "SKILL.md").read_text(encoding="utf-8")
    assert base + "quantity-takeoff/scripts/qto_from_ifc.py" in skill
    assert "Directory build" in skill
    assert "uv run scripts/" not in skill
    for md in out.rglob("*.md"):
        text = md.read_text(encoding="utf-8")
        assert "uv run scripts/" not in text and "uv run ../" not in text, md


def test_each_group_is_a_marketplace_under_the_text_limit(tmp_path: Path) -> None:
    out = tmp_path / "directory"
    assert builder.main(["--out", str(out), "--ref", "x", "--repo", "o/r"]) == 0
    listed = []
    for group in builder.GROUPS:
        folder = out / group
        marketplace = json.loads((folder / ".claude-plugin" / "marketplace.json").read_text(encoding="utf-8"))
        assert marketplace["name"] == builder.MARKETPLACE_PREFIX + group
        for entry in marketplace["plugins"]:
            manifest = folder / entry["source"] / ".claude-plugin" / "plugin.json"
            assert json.loads(manifest.read_text(encoding="utf-8"))["name"] == entry["name"]
            listed.append(entry["name"])
        assert (folder / "README.md").is_file() and (folder / "LICENSE").is_file()
        text = sum(p.stat().st_size for p in folder.rglob("*") if p.is_file() and p.suffix != ".png")
        assert text <= builder.MAX_TEXT_TOTAL, group
    plugins = sorted(p.parent.parent.name for p in builder.ROOT.glob("plugins/*/.claude-plugin/plugin.json"))
    assert sorted(listed) == plugins


def test_unknown_plugin_is_an_input_error(tmp_path: Path) -> None:
    assert builder.main(["--out", str(tmp_path), "--plugin", "nope", "--repo", "o/r", "--ref", "x"]) == 2
