"""Repository-level checks: structure validator, packaging, sample model."""

from __future__ import annotations

import zipfile
from pathlib import Path

import ifcopenshell
from conftest import load_script

validate = load_script("scripts/validate_repo.py")
package = load_script("scripts/package_skills.py")


def test_repository_is_valid(capsys) -> None:
    code = validate.main([])
    output = capsys.readouterr().out
    assert code == 0, output


def test_links_must_stay_inside_the_skill(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setattr(validate, "ROOT", tmp_path)
    skill = tmp_path / "plugins" / "p" / "skills" / "a"
    (skill / "references").mkdir(parents=True)
    (skill / "references" / "ok.md").write_text("x", encoding="utf-8")
    other = tmp_path / "plugins" / "p" / "skills" / "b" / "SKILL.md"
    other.parent.mkdir(parents=True)
    other.write_text("x", encoding="utf-8")
    report = validate.Report()
    text = "[ok](references/ok.md) [out](../b/SKILL.md) [gone](missing.md)"
    validate.check_links(skill / "SKILL.md", text, report, inside=skill)
    assert len(report.errors) == 2
    assert "leaves the skill folder: ../b/SKILL.md" in report.errors[0]
    assert "broken relative link: missing.md" in report.errors[1]


def test_every_skill_packages_with_skill_md_at_top(tmp_path: Path) -> None:
    assert package.main(["--out", str(tmp_path)]) == 0
    archives = sorted(tmp_path.glob("*.zip"))
    assert len(archives) >= 20
    for archive in archives:
        with zipfile.ZipFile(archive) as zf:
            names = zf.namelist()
        assert f"{archive.stem}/SKILL.md" in names, archive.name
        assert not any("__pycache__" in n for n in names)


def test_package_rejects_unknown_plugin(tmp_path: Path) -> None:
    assert package.main(["--plugin", "does-not-exist", "--out", str(tmp_path)]) == 2


def test_sample_model_has_planted_defects(sample_ifc: Path) -> None:
    model = ifcopenshell.open(str(sample_ifc))
    names = [w.Name for w in model.by_type("IfcWall")]
    assert "Wall" in names
    assert [c.Name for c in model.by_type("IfcColumn")].count("COL-300x300-01") == 2
    assert model.by_type("IfcDuctSegment") and model.by_type("IfcBeam")
    chair = model.by_type("IfcFurniture")[0]
    assert not chair.ContainedInStructure


def test_not_for_names_must_exist(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setattr(validate, "ROOT", tmp_path)
    skill = tmp_path / "plugins" / "p" / "skills" / "a-skill"
    skill.mkdir(parents=True)
    (skill / "SKILL.md").write_text(
        "---\nname: a-skill\ndescription: Does a. Use when a. Not for b (b-skill) or c (gone-skill).\n---\n",
        encoding="utf-8",
    )
    report = validate.Report()
    validate.check_cross_references({"a-skill": skill}, {"b-skill"}, report)
    assert len(report.warnings) == 1 and "gone-skill" in report.warnings[0]


def test_stale_last_verified_warns(tmp_path: Path, monkeypatch) -> None:
    from datetime import date

    monkeypatch.setattr(validate, "ROOT", tmp_path)
    skill = tmp_path / "plugins" / "p" / "skills" / "a"
    (skill / "references").mkdir(parents=True)
    (skill / "references" / "law.md").write_text("# Law\n\nLast verified: 2025-06.\n", encoding="utf-8")
    report = validate.Report()
    validate.check_freshness({"a": skill}, report, today=date(2026, 5, 1))
    assert report.warnings == []
    validate.check_freshness({"a": skill}, report, today=date(2026, 6, 1))
    assert len(report.warnings) == 1 and "2025-06" in report.warnings[0]


def test_country_specific_content_is_an_error(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setattr(validate, "ROOT", tmp_path)
    skill = tmp_path / "plugins" / "p" / "skills" / "a"
    skill.mkdir(parents=True)
    (skill / "SKILL.md").write_text("Grids such as OSGB36 or VN-2000.\nSee QCVN 06.\n", encoding="utf-8")
    report = validate.Report()
    validate.check_country_neutral({"a": skill}, report)
    assert len(report.errors) == 1 and "line 2" in report.errors[0]
    report = validate.Report()
    validate.check_country_neutral({"prompt-injection-scan": skill}, report)
    assert report.errors == []


def test_directory_listing_needs_a_square_png_icon(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setattr(validate, "ROOT", tmp_path)
    plugin = tmp_path / "plugins" / "p"
    (plugin / ".claude-plugin").mkdir(parents=True)
    (plugin / "README.md").write_text("word " * 40, encoding="utf-8")
    report = validate.Report()
    validate.check_directory_listing(plugin, {}, report)
    assert len(report.errors) == 1 and "icon" in report.errors[0]

    png = b"\x89PNG\r\n\x1a\n" + b"\x00\x00\x00\x0dIHDR" + (600).to_bytes(4, "big") + (400).to_bytes(4, "big")
    (plugin / ".claude-plugin" / "icon.png").write_bytes(png)
    report = validate.Report()
    validate.check_directory_listing(plugin, {"icon": "./.claude-plugin/icon.png"}, report)
    assert len(report.errors) == 1 and "square" in report.errors[0]


def test_directory_listing_limits_text_file_size(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setattr(validate, "ROOT", tmp_path)
    plugin = tmp_path / "plugins" / "p"
    (plugin / ".claude-plugin").mkdir(parents=True)
    (plugin / "README.md").write_text("too short", encoding="utf-8")
    (plugin / "big.md").write_text("x" * (257 * 1024), encoding="utf-8")
    report = validate.Report()
    validate.check_directory_listing(plugin, {}, report)
    text = "\n".join(report.errors)
    assert "40 words" in text and "256 KiB" in text


def _skill(tmp_path: Path, monkeypatch, frontmatter: str, body: str = "") -> Path:
    monkeypatch.setattr(validate, "ROOT", tmp_path)
    skill = tmp_path / "plugins" / "p" / "skills" / "a-skill"
    skill.mkdir(parents=True)
    description = '"Does a. Use when a. Not for b (b-skill)."'
    (skill / "SKILL.md").write_text(
        f"---\nname: a-skill\ndescription: {description}\n{frontmatter}---\n{body}", encoding="utf-8"
    )
    return skill


def test_missing_license_is_an_error(tmp_path: Path, monkeypatch) -> None:
    skill = _skill(tmp_path, monkeypatch, "")
    report = validate.Report()
    validate.check_skill(skill, report)
    assert len(report.errors) == 1 and "license is required" in report.errors[0]


def test_file_not_named_in_skill_md_is_an_error(tmp_path: Path, monkeypatch) -> None:
    body = "Read [references/used.md](references/used.md).\n"
    skill = _skill(tmp_path, monkeypatch, "license: MIT\n", body)
    (skill / "references").mkdir()
    (skill / "assets").mkdir()
    (skill / "references" / "used.md").write_text("x", encoding="utf-8")
    (skill / "assets" / "orphan.csv").write_text("a,b\n", encoding="utf-8")
    report = validate.Report()
    validate.check_skill(skill, report)
    assert len(report.errors) == 1 and "assets/orphan.csv: not named in SKILL.md" in report.errors[0]


def test_compatibility_length_is_checked(tmp_path: Path, monkeypatch) -> None:
    skill = _skill(tmp_path, monkeypatch, f'license: MIT\ncompatibility: "{"x" * 501}"\n')
    report = validate.Report()
    validate.check_skill(skill, report)
    assert len(report.errors) == 1 and "compatibility must be a string of 1-500" in report.errors[0]
    (skill / "SKILL.md").write_text(
        '---\nname: a-skill\ndescription: "Does a. Use when a. Not for b (b-skill)."\n'
        'license: MIT\ncompatibility: "Needs Revit 2024 or later."\n---\n',
        encoding="utf-8",
    )
    report = validate.Report()
    validate.check_skill(skill, report)
    assert report.errors == []


def test_description_must_be_double_quoted(tmp_path: Path, monkeypatch) -> None:
    skill = _skill(tmp_path, monkeypatch, "license: MIT\ncompatibility: Needs Revit.\n")
    text = (skill / "SKILL.md").read_text(encoding="utf-8")
    plain = text.replace('"Does a. Use when a. Not for b (b-skill)."', "Does a. Use when a.")
    (skill / "SKILL.md").write_text(plain, encoding="utf-8")
    report = validate.Report()
    validate.check_skill(skill, report)
    assert len(report.errors) == 2
    assert "description must be one double-quoted line" in report.errors[0]
    assert "compatibility must be one double-quoted line" in report.errors[1]
