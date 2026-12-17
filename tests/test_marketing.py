"""Tests for the marketing plugin scripts (render_batch fixes and the check scripts)."""

from __future__ import annotations

import csv
import json
import subprocess
from pathlib import Path

import pytest
from conftest import load_script

render_batch = load_script("plugins/marketing/skills/programmatic-video/scripts/render_batch.py")


def write_csv(path: Path, rows: list[list[str]], delimiter: str = ",", encoding: str = "utf-8") -> Path:
    with path.open("w", encoding=encoding, newline="") as handle:
        csv.writer(handle, delimiter=delimiter).writerows(rows)
    return path


def dry(tmp_path: Path, csv_path: Path, *extra: str) -> int:
    return render_batch.main(
        [
            str(csv_path),
            "--composition",
            "Update",
            "--data-dir",
            str(tmp_path / "data"),
            "--log",
            str(tmp_path / "log.csv"),
            "--dry-run",
            *extra,
        ]
    )


def read_log(tmp_path: Path) -> dict[str, dict[str, str]]:
    with (tmp_path / "log.csv").open(encoding="utf-8") as handle:
        return {row["id"]: row for row in csv.DictReader(handle)}


# --- render_batch: severe bugs -------------------------------------------------------------


@pytest.mark.parametrize("value", ["nan", "inf", "-Infinity", "NaN"])
def test_non_finite_numbers_are_invalid(tmp_path: Path, value: str) -> None:
    rows = write_csv(tmp_path / "rows.csv", [["id", "value"], ["a", value]])
    assert dry(tmp_path, rows, "--numeric", "value") == 1
    assert "not a finite number" in read_log(tmp_path)["a"]["error"]
    assert not (tmp_path / "data" / "a.json").exists()


def remotion_project(tmp_path: Path, dependency: str = "remotion") -> Path:
    project = tmp_path / "project"
    project.mkdir()
    (project / "package.json").write_text(
        json.dumps({"dependencies": {dependency: "4.0.0", "react": "19.0.0"}}), encoding="utf-8"
    )
    return project


def render(tmp_path: Path, csv_path: Path, project: Path, *extra: str) -> int:
    return render_batch.main(
        [
            str(csv_path),
            "--composition",
            "Update",
            "--project",
            str(project),
            "--data-dir",
            str(tmp_path / "data"),
            "--out-dir",
            str(tmp_path / "out"),
            "--log",
            str(tmp_path / "log.csv"),
            *extra,
        ]
    )


def test_render_failure_keeps_full_stderr_and_cause(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    stderr = (
        "Bundling...\nError: Could not find composition with ID Update\n    at selectComposition\n"
        "npm error A complete log of this run can be found in: C:/npm/log.txt\n"
    )

    def fake_run(command, **kwargs):  # noqa: ANN001, ANN003
        return subprocess.CompletedProcess(command, 1, stdout="", stderr=stderr)

    monkeypatch.setattr(render_batch.shutil, "which", lambda name: "npx")
    monkeypatch.setattr(render_batch.subprocess, "run", fake_run)
    rows = write_csv(tmp_path / "rows.csv", [["id", "title"], ["a", "Hi"]])
    assert render(tmp_path, rows, remotion_project(tmp_path)) == 1
    entry = read_log(tmp_path)["a"]
    assert entry["status"] == "failed"
    assert "Could not find composition" in entry["error"]
    assert (tmp_path / "out" / "a.log").read_text(encoding="utf-8") == stderr


def test_render_outside_a_remotion_project_exits_2(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setattr(render_batch.shutil, "which", lambda name: "npx")
    calls: list[object] = []
    monkeypatch.setattr(render_batch.subprocess, "run", lambda *a, **k: calls.append(a))
    rows = write_csv(tmp_path / "rows.csv", [["id", "title"], ["a", "Hi"]])
    empty = tmp_path / "empty"
    empty.mkdir()
    assert render(tmp_path, rows, empty) == 2
    assert render(tmp_path, rows, remotion_project(tmp_path, dependency="react-dom")) == 2
    assert "remotion" in capsys.readouterr().err
    assert calls == []


def test_render_success_runs_in_project_with_absolute_paths(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    seen: list[tuple[list[str], dict]] = []

    def fake_run(command, **kwargs):  # noqa: ANN001, ANN003
        seen.append((command, kwargs))
        return subprocess.CompletedProcess(command, 0, stdout="done", stderr="")

    monkeypatch.setattr(render_batch.shutil, "which", lambda name: "npx")
    monkeypatch.setattr(render_batch.subprocess, "run", fake_run)
    project = remotion_project(tmp_path)
    rows = write_csv(tmp_path / "rows.csv", [["id", "title"], ["a", "Hi"]])
    assert render(tmp_path, rows, project, "--timeout", "60", "--render-arg=--crf=18") == 0
    command, kwargs = seen[0]
    assert kwargs["cwd"] == str(project.resolve())
    assert kwargs["timeout"] == 60
    assert Path(command[4]).is_absolute() and command[-1] == "--crf=18"
    assert read_log(tmp_path)["a"]["status"] == "rendered"


def test_render_timeout_is_a_failed_row(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    def fake_run(command, **kwargs):  # noqa: ANN001, ANN003
        raise subprocess.TimeoutExpired(command, kwargs["timeout"])

    monkeypatch.setattr(render_batch.shutil, "which", lambda name: "npx")
    monkeypatch.setattr(render_batch.subprocess, "run", fake_run)
    rows = write_csv(tmp_path / "rows.csv", [["id", "title"], ["a", "Hi"]])
    assert render(tmp_path, rows, remotion_project(tmp_path), "--timeout", "5") == 1
    assert "timed out" in read_log(tmp_path)["a"]["error"]


@pytest.mark.parametrize("bad", ["--crf=18&calc", "a b", '--x="y"'])
def test_render_args_must_be_plain(tmp_path: Path, bad: str) -> None:
    rows = write_csv(tmp_path / "rows.csv", [["id"], ["a"]])
    assert dry(tmp_path, rows, f"--render-arg={bad}") == 2


# --- render_batch: text input conventions ------------------------------------------------


def test_nfc_before_length_check(tmp_path: Path) -> None:
    decomposed = "Cafe\u0301 update"  # 11 characters once composed
    rows = write_csv(tmp_path / "rows.csv", [["id", "title"], ["a", decomposed]])
    assert dry(tmp_path, rows, "--max-length", "title=11") == 0
    props = json.loads((tmp_path / "data" / "a.json").read_text(encoding="utf-8"))
    assert props["title"] == "Caf\u00e9 update"


def test_length_counts_user_perceived_characters(tmp_path: Path) -> None:
    family = "\U0001f468\u200d\U0001f469\u200d\U0001f467"  # one emoji made of 5 code points
    rows = write_csv(tmp_path / "rows.csv", [["id", "title"], ["a", f"Hi {family}"]])
    assert dry(tmp_path, rows, "--max-length", "title=4") == 0


@pytest.mark.parametrize("encoding", ["utf-16", "cp1252", "utf-8-sig"])
def test_reads_utf16_and_cp1252(tmp_path: Path, encoding: str) -> None:
    rows = write_csv(tmp_path / "rows.csv", [["id", "title"], ["a", "Mise à jour"]], encoding=encoding)
    assert dry(tmp_path, rows, "--required", "title") == 0
    assert (
        json.loads((tmp_path / "data" / "a.json").read_text(encoding="utf-8"))["title"] == "Mise à jour"
    )


def test_undecodable_input_exits_2(tmp_path: Path) -> None:
    path = tmp_path / "rows.csv"
    path.write_bytes(b"id,title\na,\x81\x8d\x8f\x90\x9d\n")
    assert dry(tmp_path, path) == 2


def test_semicolon_delimiter_is_sniffed(tmp_path: Path) -> None:
    rows = write_csv(
        tmp_path / "rows.csv", [["id", "title", "value"], ["a", "Hi", "3,5"]], delimiter=";"
    )
    assert dry(tmp_path, rows, "--required", "title") == 0
    assert dry(tmp_path, rows, "--required", "title", "--delimiter", ";") == 0


def test_empty_numeric_is_null_and_booleans(tmp_path: Path) -> None:
    rows = write_csv(
        tmp_path / "rows.csv",
        [["id", "value", "dark"], ["a", "", "true"], ["b", "2", "No"], ["c", "1", "maybe"]],
    )
    assert dry(tmp_path, rows, "--numeric", "value", "--boolean", "dark") == 1
    a = json.loads((tmp_path / "data" / "a.json").read_text(encoding="utf-8"))
    b = json.loads((tmp_path / "data" / "b.json").read_text(encoding="utf-8"))
    assert a["value"] is None and a["dark"] is True and b["dark"] is False
    assert "not a boolean" in read_log(tmp_path)["c"]["error"]


def test_summary_as_json(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    rows = write_csv(tmp_path / "rows.csv", [["id", "title"], ["a", "Hi"], ["b", ""]])
    assert dry(tmp_path, rows, "--required", "title", "--format", "json") == 1
    summary = json.loads(capsys.readouterr().out)
    assert summary["rows"] == 2 and summary["ok"] == 1 and summary["failed"] == 1


def test_emit_node_script_bundles_once(tmp_path: Path) -> None:
    rows = write_csv(tmp_path / "rows.csv", [["id", "title"], ["a", "Hi"], ["b", "Yo"]])
    script = tmp_path / "render-dataset.mjs"
    assert dry(tmp_path, rows, "--emit-node-script", str(script)) == 0
    text = script.read_text(encoding="utf-8")
    assert text.count("await bundle(") == 1
    assert "selectComposition" in text and "renderMedia" in text and '"Update"' in text
    manifest = json.loads((tmp_path / "data" / "manifest.json").read_text(encoding="utf-8"))
    assert [m["id"] for m in manifest] == ["a", "b"]
