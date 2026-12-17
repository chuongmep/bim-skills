"""Tests for the infrastructure plugin's admin scripts (prompt-injection-scan: test_security.py).

All inputs are synthetic and built here.
"""

from __future__ import annotations

import codecs
import filecmp
import json
from pathlib import Path

import pytest
from conftest import load_script

ROOT = Path(__file__).resolve().parents[1]
SKILLS = "plugins/infrastructure/skills"
ADDIN = f"{SKILLS}/software-deployment/scripts/addin_inventory.py"


# ---------------------------------------------------------------- addin_inventory


def manifest(path: Path, name: str, addin_id: str, assembly: str, encoding: str = "utf-8") -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    xml = (
        '<?xml version="1.0" encoding="utf-8"?>\n<RevitAddIns>\n  <AddIn Type="Application">\n'
        f"    <Name>{name}</Name>\n    <Assembly>{assembly}</Assembly>\n"
        f"    <AddInId>{addin_id}</AddInId>\n    <FullClassName>X.App</FullClassName>\n"
        "    <VendorId>ACME</VendorId>\n  </AddIn>\n</RevitAddIns>\n"
    )
    path.write_bytes(
        xml.encode(encoding) if encoding != "utf-16" else codecs.BOM_UTF16_LE + xml.encode("utf-16-le")
    )
    return path


def dll(path: Path, framework: str) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(b"MZ\x00\x00" + framework.encode() + b"\x00padding")
    return path


@pytest.fixture()
def machine(tmp_path: Path) -> Path:
    """A fake C: drive with per-user, ProgramData and Program Files add-in folders."""
    pd = tmp_path / "ProgramData" / "Autodesk" / "Revit" / "Addins"
    pf = tmp_path / "Program Files" / "Autodesk" / "Revit" / "Addins"
    user = tmp_path / "Users" / "ann" / "AppData" / "Roaming" / "Autodesk" / "Revit" / "Addins"
    dll(pd / "2026" / "Tools" / "Tools.dll", ".NETCoreApp,Version=v8.0")
    manifest(
        pd / "2026" / "Tools.addin", "Firm Tools", "11111111-1111-1111-1111-111111111111", "Tools\\Tools.dll"
    )
    # Copied forward to 2027 in the old folder: Revit 2027 never reads it.
    dll(pd / "2027" / "Tools" / "Tools.dll", ".NETCoreApp,Version=v10.0")
    manifest(
        pd / "2027" / "Tools.addin", "Firm Tools", "22222222-2222-2222-2222-222222222222", "Tools\\Tools.dll"
    )
    # Missing DLL, UTF-16 manifest.
    manifest(
        pf / "2027" / "Ghost.addin", "Ghost", "33333333-3333-3333-3333-333333333333", "Ghost.dll", "utf-16"
    )
    # Same AddInId twice for 2026, and a .NET Framework DLL on 2026.
    dll(user / "2026" / "Old.dll", ".NETFramework,Version=v4.8")
    manifest(user / "2026" / "Old.addin", "Old Tools", "11111111-1111-1111-1111-111111111111", "Old.dll")
    # Unreadable manifest.
    (user / "2026" / "Broken.addin").write_text("<RevitAddIns><AddIn>", encoding="utf-8")
    return tmp_path


@pytest.fixture(scope="module")
def inventory():
    return load_script(ADDIN)


def test_addin_inventory_flags(inventory, machine, capsys):
    assert inventory.main(["--root", str(machine), "--format", "json"]) == 1
    rows = json.loads(capsys.readouterr().out)
    flags = {(r["year"], r["scope"], r["name"]): " | ".join(r["flags"]) for r in rows}
    assert "programdata-2027" in flags[("2027", "programdata", "Firm Tools")]
    assert "missing-assembly" in flags[("2027", "programfiles", "Ghost")]
    assert "duplicate-id" in flags[("2026", "programdata", "Firm Tools")]
    assert "duplicate-id" in flags[("2026", "user", "Old Tools")]
    assert "framework" in flags[("2026", "user", "Old Tools")]
    assert any("unreadable" in f for f in flags.values())
    ok = next(r for r in rows if r["year"] == "2026" and r["scope"] == "programdata")
    assert ok["framework"] == "net8.0"


def test_addin_inventory_expect_and_issues(inventory, machine, tmp_path, capsys):
    expect = tmp_path / "standard.json"
    expect.write_text(json.dumps({"2026": ["Firm Tools", "Clash Helper"]}), encoding="utf-8")
    out = tmp_path / "issues.json"
    assert (
        inventory.main(
            ["--root", str(machine), "--expect", str(expect), "--format", "issues", "-o", str(out)]
        )
        == 1
    )
    report = json.loads(out.read_text(encoding="utf-8"))
    assert report["schema"] == "bim-skills/issues@1"
    labels = {i["labels"][-1] for i in report["issues"]}
    assert {"missing-standard", "not-standard", "programdata-2027"} <= labels
    keys = [i["data"]["key"] for i in report["issues"]]
    assert len(keys) == len(set(keys))
    # Stable keys across runs.
    assert (
        inventory.main(
            ["--root", str(machine), "--expect", str(expect), "--format", "issues", "-o", str(out)]
        )
        == 1
    )
    again = json.loads(out.read_text(encoding="utf-8"))
    assert keys == [i["data"]["key"] for i in again["issues"]]
    capsys.readouterr()


def test_addin_inventory_clean_and_errors(inventory, tmp_path, capsys):
    good = tmp_path / "Program Files" / "Autodesk" / "Revit" / "Addins" / "2027"
    dll(good / "A.dll", ".NETCoreApp,Version=v10.0")
    manifest(good / "A.addin", "A", "44444444-4444-4444-4444-444444444444", "A.dll")
    assert inventory.main(["--root", str(tmp_path)]) == 0
    assert "0 flagged" in capsys.readouterr().out
    assert inventory.main(["--root", str(tmp_path / "nope")]) == 2
    bad = tmp_path / "bad.json"
    bad.write_text("[1, 2]", encoding="utf-8")
    assert inventory.main(["--root", str(tmp_path), "--expect", str(bad)]) == 2
    assert "error:" in capsys.readouterr().err
    empty = tmp_path / "empty"
    empty.mkdir()
    assert inventory.main(["--root", str(empty)]) == 0
    assert "warning: no .addin" in capsys.readouterr().err


def test_addin_inventory_copies_are_identical():
    """it-support ships the same script; the skills stay self-contained."""
    other = ROOT / SKILLS / "it-support" / "scripts" / "addin_inventory.py"
    assert filecmp.cmp(ROOT / ADDIN, other, shallow=False)
