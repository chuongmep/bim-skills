"""scripts/build_directory.py: plugin folders for the Claude plugin directory, without code or data files."""

from __future__ import annotations

import json
from pathlib import Path

from conftest import load_script

builder = load_script("scripts/build_directory.py")


def test_build_leaves_out_code_and_links_scripts(tmp_path: Path) -> None:
    out = tmp_path / "directory"
    assert builder.main(["--out", str(out), "--ref", "v9.9.9", "--repo", "o/r"]) == 0
    files = [p for p in out.rglob("*") if p.is_file()]
    marketplace = json.loads((out / ".claude-plugin" / "marketplace.json").read_text(encoding="utf-8"))
    sources = [e["source"] for e in marketplace["plugins"]]
    assert len(sources) == 16 and all((out / s / ".claude-plugin" / "plugin.json").is_file() for s in sources)
    manifests = [out / s / ".claude-plugin" / "plugin.json" for s in sources]
    names = {json.loads(m.read_text(encoding="utf-8"))["name"] for m in manifests}
    assert {e["name"] for e in marketplace["plugins"]} == names
    assert files and not [p for p in files if builder.held_back(p)]
    assert {p.suffix for p in files} <= {".md", ".txt", ".json", ".png"}
    estimate = (out / "construction" / "skills" / "cost-estimation" / "SKILL.md").read_text(encoding="utf-8")
    base = "https://raw.githubusercontent.com/o/r/v9.9.9/plugins/construction/skills/"
    assert base + "cost-estimation/assets/rates.csv" in estimate
    skill = (out / "construction" / "skills" / "quantity-takeoff" / "SKILL.md").read_text(encoding="utf-8")
    url = "https://raw.githubusercontent.com/o/r/v9.9.9/plugins/construction/skills/quantity-takeoff/scripts/"
    assert url + "qto_from_ifc.py" in skill
    assert "Directory build" in skill
    assert "uv run scripts/" not in skill
    for md in out.rglob("*.md"):
        text = md.read_text(encoding="utf-8")
        assert "uv run scripts/" not in text and "uv run ../" not in text, md


def test_unknown_plugin_is_an_input_error(tmp_path: Path) -> None:
    assert builder.main(["--out", str(tmp_path), "--plugin", "nope", "--repo", "o/r", "--ref", "x"]) == 2
