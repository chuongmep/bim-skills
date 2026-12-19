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


def test_render_failure_keeps_full_stderr_and_cause(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    stderr = (
        "Bundling...\nError: Could not find composition with ID Update\n    at selectComposition\n"
        "npm error A complete log of this run can be found in: C:/npm/log.txt\n"
    )

    def fake_run(command, **kwargs):  # noqa: ANN001, ANN003
        return subprocess.CompletedProcess(command, 1, stdout="", stderr=stderr)

    monkeypatch.setattr(render_batch.shutil, "which", lambda name: "npx")
    monkeypatch.setattr(render_batch, "run_command", fake_run)
    rows = write_csv(tmp_path / "rows.csv", [["id", "title"], ["a", "Hi"]])
    assert render(tmp_path, rows, remotion_project(tmp_path)) == 1
    entry = read_log(tmp_path)["a"]
    assert entry["status"] == "failed"
    assert "Could not find composition" in entry["error"]
    assert (tmp_path / "out" / "a.log").read_text(encoding="utf-8") == stderr


def test_render_failure_keeps_both_stdout_and_stderr(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    stdout = "Bundling...\nRendering frames...\n"
    stderr = "Error: Could not find composition with ID Update\n    at selectComposition\n"

    def fake_run(command, **kwargs):  # noqa: ANN001, ANN003
        return subprocess.CompletedProcess(command, 1, stdout=stdout, stderr=stderr)

    monkeypatch.setattr(render_batch.shutil, "which", lambda name: "npx")
    monkeypatch.setattr(render_batch, "run_command", fake_run)
    rows = write_csv(tmp_path / "rows.csv", [["id", "title"], ["a", "Hi"]])
    assert render(tmp_path, rows, remotion_project(tmp_path)) == 1
    text = (tmp_path / "out" / "a.log").read_text(encoding="utf-8")
    assert "Rendering frames..." in text and "Could not find composition" in text
    assert "--- stdout ---" in text and "--- stderr ---" in text
    assert "Could not find composition" in read_log(tmp_path)["a"]["error"]


def test_render_creates_log_parent_directory(tmp_path: Path) -> None:
    rows = write_csv(tmp_path / "rows.csv", [["id", "title"], ["a", "Hi"]])
    log = tmp_path / "logs" / "nested" / "render-log.csv"
    code = render_batch.main(
        [
            str(rows),
            "--composition",
            "Update",
            "--data-dir",
            str(tmp_path / "data"),
            "--log",
            str(log),
            "--dry-run",
        ]
    )
    assert code == 0 and log.is_file()


def test_render_outside_a_remotion_project_exits_2(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setattr(render_batch.shutil, "which", lambda name: "npx")
    calls: list[object] = []
    monkeypatch.setattr(render_batch, "run_command", lambda *a, **k: calls.append(a))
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
    monkeypatch.setattr(render_batch, "run_command", fake_run)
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
    monkeypatch.setattr(render_batch, "run_command", fake_run)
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
    assert json.loads((tmp_path / "data" / "a.json").read_text(encoding="utf-8"))["title"] == "Mise à jour"


def test_undecodable_input_exits_2(tmp_path: Path) -> None:
    path = tmp_path / "rows.csv"
    path.write_bytes(b"id,title\na,\x81\x8d\x8f\x90\x9d\n")
    assert dry(tmp_path, path) == 2


def test_semicolon_delimiter_is_sniffed(tmp_path: Path) -> None:
    rows = write_csv(tmp_path / "rows.csv", [["id", "title", "value"], ["a", "Hi", "3,5"]], delimiter=";")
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


# --- check_media ---------------------------------------------------------------------------

check_media = load_script("plugins/marketing/skills/programmatic-video/scripts/check_media.py")

EBUR128 = """[Parsed_ebur128_0 @ 000001] t: 9.9  M: -15.0 S: -15.2  I: -70.0 LUFS  LRA: 0.0 LU
[Parsed_ebur128_0 @ 000001] Summary:

  Integrated loudness:
    I:         -18.4 LUFS
    Threshold: -28.6 LUFS

  Loudness range:
    LRA:         6.1 LU
    Threshold: -38.7 LUFS
    LRA low:   -22.0 LUFS
    LRA high:  -15.9 LUFS

  True peak:
    Peak:       -0.3 dBFS
"""


def probe_info(**video: object) -> dict:
    stream = {
        "codec_type": "video",
        "codec_name": "h264",
        "pix_fmt": "yuv420p",
        "width": 1080,
        "height": 1920,
        "r_frame_rate": "30/1",
        "avg_frame_rate": "30/1",
        **video,
    }
    audio = {"codec_type": "audio", "codec_name": "aac"}
    return {"streams": [stream, audio], "format": {"duration": "42.0", "size": "9000000"}}


def test_parse_loudness_reads_the_summary_not_the_frames() -> None:
    assert check_media.parse_loudness(EBUR128) == {
        "integrated_lufs": -18.4,
        "lra_lu": 6.1,
        "true_peak_dbtp": -0.3,
    }
    assert check_media.parse_loudness("no summary") is None


def run_check(info: dict, loudness: dict | None, preset: str = "vertical", **kw: object) -> set[str]:
    args = {"min_duration": None, "max_duration": None, "max_size_mb": None, **kw}
    found = check_media.check("a.mp4", info, loudness, preset, -15.0, 1.0, -1.0, **args)
    return {f["check"] for f in found}


def test_check_media_clean_file_passes() -> None:
    assert run_check(probe_info(), {"integrated_lufs": -15.2, "lra_lu": 5, "true_peak_dbtp": -1.5}) == set()


def test_check_media_flags_spec_problems() -> None:
    info = probe_info(
        codec_name="hevc", pix_fmt="yuv422p10le", width=1081, height=1920, avg_frame_rate="2500/100"
    )
    loud = check_media.parse_loudness(EBUR128)
    checks = run_check(info, loud, max_duration=30)
    assert checks == {
        "video-codec",
        "pixel-format",
        "odd-dimensions",
        "resolution",
        "variable-frame-rate",
        "loudness",
        "true-peak",
        "duration",
    }


def test_check_media_audio_only_skips_picture_checks() -> None:
    info = {"streams": [{"codec_type": "audio", "codec_name": "pcm_s16le"}], "format": {"duration": "3"}}
    assert run_check(info, {"integrated_lufs": -15.0, "lra_lu": 2, "true_peak_dbtp": -2}, "any") == set()
    assert "no-video" in run_check(info, None, "web")


def test_check_media_main_issues_json(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    media = tmp_path / "a.mp4"
    media.write_bytes(b"\0")
    monkeypatch.setattr(check_media.shutil, "which", lambda name: name)

    def fake_run(command, **kwargs):  # noqa: ANN001, ANN003
        if command[0] == "ffprobe":
            return subprocess.CompletedProcess(command, 0, stdout=json.dumps(probe_info()), stderr="")
        return subprocess.CompletedProcess(command, 0, stdout="", stderr=EBUR128)

    monkeypatch.setattr(check_media.subprocess, "run", fake_run)
    assert check_media.main([str(tmp_path), "--preset", "vertical", "--format", "json"]) == 1
    doc = json.loads(capsys.readouterr().out)
    assert doc["schema"] == "bim-skills/issues@1"
    assert {i["data"]["key"] for i in doc["issues"]} == {
        check_media.key("loudness", "a.mp4"),
        check_media.key("true-peak", "a.mp4"),
    }


def test_check_media_without_ffmpeg_exits_2(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(check_media.shutil, "which", lambda name: None)
    assert check_media.main([str(tmp_path)]) == 2


# --- subtitle_check -----------------------------------------------------------------------

subtitle_check = load_script("plugins/marketing/skills/video-production/scripts/subtitle_check.py")

GOOD_SRT = """1
00:00:01,000 --> 00:00:03,500
Welcome to the Revit tutorial.

2
00:00:03,600 --> 00:00:06,000
<i>Open the model first.</i>
"""


def test_subtitles_clean_file_passes(tmp_path: Path) -> None:
    path = tmp_path / "a.srt"
    path.write_text(GOOD_SRT, encoding="utf-8")
    assert subtitle_check.main([str(path)]) == 0


def test_subtitles_flag_each_rule(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    srt = """1
00:00:01,000 --> 00:00:01,500
This line is far too long to read on a phone screen comfortably

2
00:00:01,400 --> 00:00:02,000
one
two
three

3
00:00:02,040 --> 00:00:10,000
In revit we start.
"""
    path = tmp_path / "a.srt"
    path.write_text(srt, encoding="utf-8")
    glossary = write_csv(tmp_path / "terms.csv", [["term", "variants"], ["Revit", "Revitt"]])
    assert subtitle_check.main([str(path), "--glossary", str(glossary), "--format", "json"]) == 1
    issues = json.loads(capsys.readouterr().out)["issues"]
    checks = {i["title"].rsplit(": ", 1)[1] for i in issues}
    assert checks == {"cpl", "short", "cps", "overlap", "lines", "gap", "long", "glossary"}
    assert len({i["data"]["key"] for i in issues}) == len(issues)


def test_subtitles_vtt_utf16_and_nfc(tmp_path: Path) -> None:
    vtt = "WEBVTT\n\nNOTE comment\n\n00:01.000 --> 00:04.000\nCafe\u0301 Revit\n"
    path = tmp_path / "a.vtt"
    path.write_text(vtt, encoding="utf-16")
    assert subtitle_check.main([str(path), "--max-cpl", "11"]) == 0
    cues = subtitle_check.parse(subtitle_check.decode(path.read_bytes()))
    assert cues[0]["lines"] == ["Caf\u00e9 Revit"] and cues[0]["start"] == 1.0


def test_subtitles_input_errors(tmp_path: Path) -> None:
    empty = tmp_path / "e.srt"
    empty.write_text("nothing here", encoding="utf-8")
    assert subtitle_check.main([str(empty)]) == 2
    assert subtitle_check.main([str(tmp_path / "missing.srt")]) == 2


# --- utm_build ----------------------------------------------------------------------------

utm_build = load_script("plugins/marketing/skills/marketing-plan/scripts/utm_build.py")


@pytest.mark.parametrize(
    ("source", "medium", "channel"),
    [
        ("linkedin", "paid_social", "Paid Social"),
        ("linkedin", "social", "Organic Social"),
        ("www.linkedin.com", "referral", "Organic Social"),
        ("google", "cpc", "Paid Search"),
        ("google.co.uk", "cpc", "Paid Search"),
        ("www.google.com.au", "cpc", "Paid Search"),
        ("www.linkedin.co.uk", "paid_social", "Paid Social"),
        ("youtube.co.uk", "video", "Organic Video"),
        ("newsletter", "email", "Email"),
        ("partner-site", "referral", "Referral"),
        ("adnetwork", "cpm", "Display"),
        ("adnetwork", "paid", "Paid Other"),
        ("youtube", "video", "Organic Video"),
        ("chatgpt", "ai-assistant", "AI Assistant"),
        ("linkedin-post", "post", "Unassigned"),
    ],
)
def test_utm_channel_prediction(source: str, medium: str, channel: str) -> None:
    assert utm_build.predict_channel(source, medium, "q3-launch") == channel


def test_utm_build_tags_and_flags(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    rows = write_csv(
        tmp_path / "links.csv",
        [
            ["url", "source", "medium", "campaign", "content", "channel"],
            ["https://example.com/p?x=1#top", "LinkedIn", "Paid Social", "Q3 Launch", "", "Paid Social"],
            ["https://example.com/", "partner", "post", "q3", "", ""],
            ["https://example.com/", "example.com", "referral", "q3", "", ""],
            ["ftp://example.com", "linkedin", "social", "q3", "", ""],
            ["https://example.com/?utm_source=old", "google", "cpc", "q3", "", "Organic Search"],
        ],
    )
    assert utm_build.main([str(rows), "--own-domain", "www.example.com", "--format", "json"]) == 1
    out = json.loads(capsys.readouterr().out)
    first = out[0]
    assert first["tagged_url"] == (
        "https://example.com/p?x=1&utm_source=linkedin&utm_medium=paid-social&utm_campaign=q3-launch#top"
    )
    assert first["status"] == "warning" and first["predicted_channel"] == "Paid Social"
    assert "Unassigned" in out[1]["messages"]
    assert "own site" in out[2]["messages"]
    assert "http(s)" in out[3]["messages"]
    assert "expected 'Organic Search'" in out[4]["messages"]
    assert all(r["tagged_url"] == "" for r in out[1:])


def test_utm_own_domain_compares_full_hosts_not_second_level_labels() -> None:
    def row(source: str, medium: str = "referral") -> dict[str, str]:
        return {
            "url": "https://example.co.uk/launch",
            "source": source,
            "medium": medium,
            "campaign": "q3",
            "content": "",
            "term": "",
        }

    other_tld = utm_build.build(row("partner.co.uk"), {"example.co.uk"})
    assert other_tld["status"] == "ok" and other_tld["tagged_url"]
    subdomain = utm_build.build(row("sub.example.co.uk"), {"example.co.uk"})
    assert subdomain["status"] == "error" and "own site" in subdomain["messages"]
    different_tld = utm_build.build(row("example.org"), {"example.com"})
    assert different_tld["status"] == "ok" and "own site" not in different_tld["messages"]
    full_url = utm_build.build(row("https://www.example.com/launch"), {"example.com"})
    assert full_url["status"] == "error" and "own site" in full_url["messages"]
    not_own = utm_build.build(row("notexample.com"), {"example.com"})
    assert not_own["status"] == "ok"


def test_utm_build_csv_output_and_errors(tmp_path: Path) -> None:
    rows = write_csv(
        tmp_path / "links.csv",
        [["url", "source", "medium", "campaign"], ["https://example.com", "newsletter", "email", "jan"]],
        encoding="utf-16",
    )
    out = tmp_path / "tagged.csv"
    assert utm_build.main([str(rows), "--output", str(out)]) == 0
    with out.open(encoding="utf-8") as handle:
        row = next(csv.DictReader(handle))
    assert row["predicted_channel"] == "Email" and row["tagged_url"].endswith("utm_campaign=jan")
    bad = write_csv(tmp_path / "bad.csv", [["url", "source"], ["https://example.com", "x"]])
    assert utm_build.main([str(bad)]) == 2


# --- email_auth_check ---------------------------------------------------------------------

email_auth_check = load_script("plugins/marketing/skills/content-marketing/scripts/email_auth_check.py")


def fake_dns(records: dict[str, list[str]]):  # noqa: ANN201
    return lambda name: records.get(name, [])


def test_email_auth_good_domain_passes(capsys: pytest.CaptureFixture[str]) -> None:
    dns = fake_dns(
        {
            "example.com": ["v=spf1 include:_spf.mail.test -all", "google-site-verification=x"],
            "_spf.mail.test": ["v=spf1 ip4:192.0.2.0/24 -all"],
            "s1._domainkey.example.com": ["v=DKIM1; k=rsa; p=MIGfMA0"],
            "_dmarc.example.com": ["v=DMARC1; p=quarantine; rua=mailto:dmarc@example.com"],
        }
    )
    assert email_auth_check.main(["example.com", "--selector", "s1"], resolve=dns) == 0


def test_email_auth_flags_problems(capsys: pytest.CaptureFixture[str]) -> None:
    includes = {f"i{n}.test": [f"v=spf1 include:j{n}.test ~all"] for n in range(6)}
    dns = fake_dns(
        {
            "example.com": ["v=spf1 " + " ".join(f"include:i{n}.test" for n in range(6)) + " +all"],
            **includes,
            **{f"j{n}.test": ["v=spf1 -all"] for n in range(6)},
            "s1._domainkey.example.com": ["v=DKIM1; p="],
            "_dmarc.example.com": ["v=DMARC1; p=none"],
        }
    )
    assert (
        email_auth_check.main(
            ["example.com", "--selector", "s1", "--selector", "s2", "--format", "json"], resolve=dns
        )
        == 1
    )
    issues = json.loads(capsys.readouterr().out)["issues"]
    titles = {i["title"].split(": ")[1] for i in issues}
    assert titles == {
        "spf-lookups",
        "spf-all",
        "dkim-revoked",
        "dkim-missing",
        "dmarc-none",
        "dmarc-rua",
    }


def test_email_auth_missing_records_and_bad_input() -> None:
    assert email_auth_check.main(["example.com"], resolve=fake_dns({})) == 1
    assert email_auth_check.main(["not a domain"], resolve=fake_dns({})) == 2


def test_email_auth_dmarc_falls_back_to_organizational_domain(capsys: pytest.CaptureFixture[str]) -> None:
    dns = fake_dns(
        {
            "news.example.com": ["v=spf1 -all"],
            "s1._domainkey.news.example.com": ["v=DKIM1; k=rsa; p=MIGfMA0"],
            "_dmarc.example.com": ["v=DMARC1; p=reject; rua=mailto:dmarc@example.com"],
        }
    )
    assert email_auth_check.main(["news.example.com", "--selector", "s1"], resolve=dns) == 0
    capsys.readouterr()

    dns_uk = fake_dns(
        {
            "news.example.co.uk": ["v=spf1 -all"],
            "s1._domainkey.news.example.co.uk": ["v=DKIM1; k=rsa; p=MIGfMA0"],
            "_dmarc.example.co.uk": ["v=DMARC1; p=reject; rua=mailto:dmarc@example.co.uk"],
        }
    )
    assert email_auth_check.main(["news.example.co.uk", "--selector", "s1"], resolve=dns_uk) == 0


def test_email_auth_dmarc_on_the_sending_domain_takes_precedence(capsys: pytest.CaptureFixture[str]) -> None:
    dns = fake_dns(
        {
            "news.example.com": ["v=spf1 -all"],
            "s1._domainkey.news.example.com": ["v=DKIM1; k=rsa; p=MIGfMA0"],
            "_dmarc.news.example.com": ["v=DMARC1; p=none"],
            "_dmarc.example.com": ["v=DMARC1; p=reject; rua=mailto:dmarc@example.com"],
        }
    )
    assert (
        email_auth_check.main(["news.example.com", "--selector", "s1", "--format", "json"], resolve=dns) == 1
    )
    issues = json.loads(capsys.readouterr().out)["issues"]
    titles = {i["title"] for i in issues}
    assert "news.example.com: dmarc-none" in titles
    assert not any("dmarc-missing" in title for title in titles)


# --- page_seo_check -----------------------------------------------------------------------

page_seo_check = load_script("plugins/marketing/skills/content-marketing/scripts/page_seo_check.py")

GOOD_PAGE = """<!doctype html><html lang="en"><head>
<title>BIM coordination services for hospital projects</title>
<meta name="description"
 content="How we coordinate architecture, structure and MEP models for hospitals, with clashes.">
<link rel="canonical" href="https://example.com/services">
<script type="application/ld+json">{"@context":"https://schema.org","@type":"Organization","name":"X"}</script>
</head><body><h1>BIM coordination</h1><img src="a.png" alt=""></body></html>"""


def test_page_seo_good_page(tmp_path: Path) -> None:
    (tmp_path / "a.html").write_text(GOOD_PAGE, encoding="utf-8")
    assert page_seo_check.main([str(tmp_path / "a.html")]) == 0


def test_page_seo_flags(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    bad = (
        "<html><head><title>Hi</title><meta name='robots' content='noindex'>"
        '<script type=\'application/ld+json\'>{"@type": "FAQPage"}</script>'
        "<script type='application/ld+json'>{bad</script></head>"
        "<body><h1>a</h1><h1>b</h1><img src='x.png'></body></html>"
    )
    (tmp_path / "b.html").write_text(bad, encoding="utf-8")
    (tmp_path / "c.html").write_text(bad, encoding="utf-8")
    assert page_seo_check.main([str(tmp_path), "--format", "json"]) == 1
    result = json.loads(capsys.readouterr().out)
    checks = {f["check"] for f in result[str(tmp_path / "b.html")]}
    assert checks == {
        "title-length", "meta-description", "h1", "img-alt", "canonical", "lang", "noindex",
        "faqpage", "json-ld", "duplicate-title",
    }  # fmt: skip


def test_page_seo_no_files(tmp_path: Path) -> None:
    assert page_seo_check.main([str(tmp_path)]) == 2


@pytest.mark.skipif(
    not (check_media.shutil.which("ffmpeg") and check_media.shutil.which("ffprobe")),
    reason="needs ffmpeg",
)
def test_check_media_real_ffmpeg(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    clip = tmp_path / "clip.mp4"
    subprocess.run(
        [
            "ffmpeg", "-v", "error", "-f", "lavfi", "-i", "testsrc=size=1080x1920:rate=30:duration=2",
            "-f", "lavfi", "-i", "sine=frequency=440:duration=2", "-c:v", "libx264", "-pix_fmt", "yuv420p",
            "-c:a", "aac", "-shortest", str(clip),
        ],
        check=True,
    )  # fmt: skip
    code = check_media.main([str(clip), "--preset", "vertical", "--format", "json"])
    issues = json.loads(capsys.readouterr().out)["issues"]
    assert {i["title"].split(": ")[1] for i in issues} <= {"loudness", "true-peak"}
    assert code == (1 if issues else 0)
