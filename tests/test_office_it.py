"""Tests for the digital, infrastructure, hr and marketing plugins (scripts and templates)."""

from __future__ import annotations

import csv
import json
from pathlib import Path

import pytest
from conftest import ROOT, load_script

render_batch = load_script("plugins/marketing/skills/programmatic-video/scripts/render_batch.py")


def write_csv(path: Path, rows: list[list[str]]) -> Path:
    with path.open("w", encoding="utf-8", newline="") as handle:
        csv.writer(handle).writerows(rows)
    return path


def run(tmp_path: Path, csv_path: Path, *extra: str) -> int:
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


def test_valid_rows_write_props_json(tmp_path: Path) -> None:
    rows = write_csv(
        tmp_path / "rows.csv",
        [["id", "title", "value"], ["r1", "Q3 update", "42"], ["r2", "Cập nhật", "3.5"]],
    )
    assert run(tmp_path, rows, "--required", "title", "--max-length", "title=20", "--numeric", "value") == 0
    props = json.loads((tmp_path / "data" / "r1.json").read_text(encoding="utf-8"))
    assert props == {"id": "r1", "title": "Q3 update", "value": 42}
    assert json.loads((tmp_path / "data" / "r2.json").read_text(encoding="utf-8"))["value"] == 3.5
    assert {row["status"] for row in read_log(tmp_path).values()} == {"validated"}


def test_invalid_rows_are_logged_and_exit_1(tmp_path: Path) -> None:
    rows = write_csv(
        tmp_path / "rows.csv",
        [
            ["id", "title", "value"],
            ["ok", "Fine", "1"],
            ["long", "A title that is far too long", "1"],
            ["empty", "", "1"],
            ["ok", "Duplicate id", "1"],
            ["bad id", "Spaces in id", "1"],
            ["nan", "Not a number", "abc"],
        ],
    )
    assert run(tmp_path, rows, "--required", "title", "--max-length", "title=10", "--numeric", "value") == 1
    with (tmp_path / "log.csv").open(encoding="utf-8") as handle:
        statuses = [(row["id"], row["status"]) for row in csv.DictReader(handle)]
    assert statuses[0] == ("ok", "validated")
    assert statuses[3] == ("ok", "invalid")  # the duplicate
    log = read_log(tmp_path)
    assert "max 10" in log["long"]["error"]
    assert "missing title" in log["empty"]["error"]
    assert "not a number" in log["nan"]["error"]
    assert not (tmp_path / "data" / "long.json").exists()
    with (tmp_path / "log.csv").open(encoding="utf-8") as handle:
        errors = " ".join(row["error"] for row in csv.DictReader(handle))
    assert "duplicate id" in errors
    assert "must use letters" in errors


@pytest.mark.parametrize(
    ("rows", "extra"),
    [
        ([["id", "title"]], []),  # no data rows
        ([["id", "title"], ["a", "b"]], ["--required", "subtitle"]),  # unknown column
        ([["id", "title"], ["a", "b"]], ["--max-length", "title"]),  # malformed limit
    ],
)
def test_input_errors_exit_2(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], rows: list[list[str]], extra: list[str]
) -> None:
    path = write_csv(tmp_path / "rows.csv", rows)
    assert run(tmp_path, path, *extra) == 2
    assert "error:" in capsys.readouterr().err


def test_missing_file_exit_2(tmp_path: Path) -> None:
    assert run(tmp_path, tmp_path / "nope.csv") == 2


TEMPLATES = sorted(
    p
    for group in ("digital", "infrastructure", "hr", "marketing")
    for p in (ROOT / "plugins" / group / "skills").glob("*/templates/*.csv")
)


@pytest.mark.parametrize("path", TEMPLATES, ids=lambda p: f"{p.parent.parent.name}/{p.name}")
def test_csv_templates_are_rectangular(path: Path) -> None:
    with path.open(encoding="utf-8", newline="") as handle:
        rows = list(csv.reader(handle))
    assert len(rows) >= 2, "template needs a header and at least one example row"
    assert all(len(row) == len(rows[0]) for row in rows), "every row must have as many cells as the header"
