"""Trigger eval sets in evals/triggers/: one per skill, in the shape scripts/eval_triggers.py reads."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
import yaml
from conftest import load_script

ROOT = Path(__file__).resolve().parents[1]
EVALS = ROOT / "evals" / "triggers"
SKILLS = {
    yaml.safe_load(p.read_text(encoding="utf-8").split("---", 2)[1])["name"]
    for p in ROOT.glob("plugins/*/skills/*/SKILL.md")
}


def test_every_skill_has_an_eval_set() -> None:
    present = {p.stem for p in EVALS.glob("*.json")}
    assert SKILLS - present == set(), "skills without evals/triggers/<skill>.json"
    assert present - SKILLS == set(), "eval sets for skills that do not exist"


@pytest.mark.parametrize("path", sorted(EVALS.glob("*.json")), ids=lambda p: p.stem)
def test_eval_set_shape(path: Path) -> None:
    data = json.loads(path.read_text(encoding="utf-8"))
    assert data["skill"] == path.stem
    positives, negatives = data["should_trigger"], data["should_not_trigger"]
    assert 8 <= len(positives) <= 12, "8-12 queries that should trigger"
    assert 8 <= len(negatives) <= 12, "8-12 near-miss queries that should not trigger"
    queries = [q for q in positives] + [n["query"] for n in negatives]
    assert all(isinstance(q, str) and len(q.strip()) >= 10 for q in queries)
    assert len({q.strip().lower() for q in queries}) == len(queries), "duplicate query"
    for case in negatives:
        assert set(case) <= {"query", "better"}
        better = case.get("better")
        assert better is None or (better in SKILLS and better != path.stem), better


def test_runner_dry_run_counts_calls(capsys) -> None:
    runner = load_script("scripts/eval_triggers.py")
    some = sorted(p.stem for p in EVALS.glob("*.json"))[:2]
    args = [arg for name in some for arg in ("--skill", name)]
    assert runner.main([*args, "--dry-run", "--runs", "3"]) == 0
    assert "calls to claude-opus-5-5" in capsys.readouterr().out


def test_runner_rejects_unknown_skill(capsys) -> None:
    runner = load_script("scripts/eval_triggers.py")
    assert runner.main(["--skill", "no-such-skill", "--dry-run"]) == 2
