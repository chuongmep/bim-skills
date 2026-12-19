"""Edge cases of the marketing scripts: bad input must never look like a clean result."""

from __future__ import annotations

import csv
import json
import os
import subprocess
import sys
import time
from pathlib import Path

import pytest
from conftest import load_script

SKILLS = "plugins/marketing/skills"
email_auth_check = load_script(f"{SKILLS}/content-marketing/scripts/email_auth_check.py")
page_seo_check = load_script(f"{SKILLS}/content-marketing/scripts/page_seo_check.py")
utm_build = load_script(f"{SKILLS}/marketing-plan/scripts/utm_build.py")
check_media = load_script(f"{SKILLS}/programmatic-video/scripts/check_media.py")
render_batch = load_script(f"{SKILLS}/programmatic-video/scripts/render_batch.py")
subtitle_check = load_script(f"{SKILLS}/video-production/scripts/subtitle_check.py")


def write_csv(path: Path, rows: list[list[str]]) -> Path:
    with path.open("w", encoding="utf-8", newline="") as handle:
        csv.writer(handle).writerows(rows)
    return path


# --- email_auth_check: DMARC (RFC 9989) ------------------------------------------------------

RUA = "rua=mailto:d@example.com"


def dmarc(
    records: dict[str, str | list[str]], domain: str, missing: set[str] = frozenset()
) -> dict[str, dict]:
    """Findings of check() that concern DMARC, by check name."""
    zone = {f"_dmarc.{k}": v if isinstance(v, list) else [v] for k, v in records.items()}
    zone[domain] = ["v=spf1 -all"]
    found = email_auth_check.check(domain, [], lambda n: zone.get(n, []), lambda n: n not in missing)
    return {f["check"]: f for f in found if f["check"].startswith("dmarc")}


def test_dmarc_inherited_record_uses_sp() -> None:
    found = dmarc({"example.com": f"v=DMARC1; p=reject; sp=none; {RUA}"}, "news.example.com")
    assert "sp=none" in found["dmarc-none"]["message"]
    assert "_dmarc.example.com" in found["dmarc-none"]["message"]
    assert dmarc({"example.com": f"v=DMARC1; p=none; sp=reject; {RUA}"}, "news.example.com") == {}
    # The domain's own record: p applies, sp is for subdomains.
    assert dmarc({"example.com": f"v=DMARC1; p=reject; sp=none; {RUA}"}, "example.com") == {}


def test_dmarc_np_applies_to_a_domain_that_does_not_exist() -> None:
    records = {"example.com": f"v=DMARC1; p=reject; sp=reject; np=none; {RUA}"}
    assert dmarc(records, "news.example.com") == {}
    assert "np=none" in dmarc(records, "gone.example.com", {"gone.example.com"})["dmarc-none"]["message"]
    fallback = {"example.com": f"v=DMARC1; p=reject; sp=none; {RUA}"}
    assert "sp=none" in dmarc(fallback, "gone.example.com", {"gone.example.com"})["dmarc-none"]["message"]


def test_dmarc_tree_walk_finds_intermediate_records_and_prefers_the_organizational_domain() -> None:
    middle = {"b.example.com": f"v=DMARC1; p=quarantine; {RUA}"}
    assert dmarc(middle, "a.b.example.com") == {}
    both = {**middle, "example.com": f"v=DMARC1; p=none; {RUA}"}
    assert "_dmarc.example.com" in dmarc(both, "a.b.example.com")["dmarc-none"]["message"]
    stop = {"b.example.com": f"v=DMARC1; p=reject; psd=n; {RUA}", "example.com": f"v=DMARC1; p=none; {RUA}"}
    assert dmarc(stop, "a.b.example.com") == {}


def test_dmarc_public_suffix_record_applies_only_without_an_organizational_record() -> None:
    psd = {"com": f"v=DMARC1; p=none; psd=y; {RUA}"}
    assert "_dmarc.com" in dmarc(psd, "news.example.com")["dmarc-none"]["message"]
    assert dmarc({**psd, "example.com": f"v=DMARC1; p=reject; {RUA}"}, "news.example.com") == {}


def test_dmarc_tree_walk_makes_at_most_eight_queries() -> None:
    asked: list[str] = []
    domain = "a.b.c.d.e.f.g.h.i.j.mail.example.com"
    email_auth_check.check(domain, [], lambda n: asked.append(n) or [], lambda n: True)
    walk = [n for n in asked if n.startswith("_dmarc.")]
    assert walk[:2] == [f"_dmarc.{domain}", "_dmarc.g.h.i.j.mail.example.com"]
    assert walk[-1] == "_dmarc.com" and len(walk) == 8


def test_dmarc_test_mode_lowers_the_policy_one_level() -> None:
    assert "dmarc-none" in dmarc({"example.com": f"v=DMARC1; p=quarantine; t=y; {RUA}"}, "example.com")
    found = dmarc({"example.com": f"v=DMARC1; p=reject; t=y; {RUA}"}, "example.com")
    assert list(found) == ["dmarc-testing"] and "quarantine" in found["dmarc-testing"]["message"]


def test_dmarc_removed_tags_are_reported_as_info() -> None:
    found = dmarc({"example.com": f"v=DMARC1; p=reject; pct=20; ri=3600; {RUA}"}, "example.com")
    assert found["dmarc-removed-tags"]["severity"] == "info"
    assert "pct" in found["dmarc-removed-tags"]["message"] and "ri" in found["dmarc-removed-tags"]["message"]


@pytest.mark.parametrize(
    "record",
    ["v=DMARC1; p=rejct; " + RUA, "v=DMARC1; " + RUA, "v=DMARC1; p=reject; sp=nne; " + RUA, "v=DMARC1"],
)
def test_dmarc_invalid_policy_tags(record: str) -> None:
    assert dmarc({"example.com": record}, "example.com")["dmarc-policy"]["severity"] == "major"


@pytest.mark.parametrize("record", ["v=dmarc1; p=reject", "p=reject; v=DMARC1"])
def test_dmarc_records_receivers_ignore(record: str) -> None:
    found = dmarc({"example.com": record}, "example.com")
    assert found["dmarc-ignored"]["severity"] == "major" and "dmarc-missing" in found


def test_dmarc_multiple_records_are_discarded_and_the_walk_continues() -> None:
    two = ["v=DMARC1; p=reject", "v=DMARC1; p=none"]
    assert "dmarc-multiple" in dmarc({"example.com": two}, "example.com")
    found = dmarc({"news.example.com": two, "example.com": f"v=DMARC1; p=none; {RUA}"}, "news.example.com")
    assert {"dmarc-multiple", "dmarc-none"} <= set(found)


# --- email_auth_check: SPF -------------------------------------------------------------------


def spf(zone: dict[str, str | list[str]], domain: str = "example.com") -> dict[str, list[dict]]:
    txt = {k: v if isinstance(v, list) else [v] for k, v in zone.items()}
    out: dict[str, list[dict]] = {}
    for item in email_auth_check.check(domain, [], lambda n: txt.get(n, []), lambda n: True):
        if item["check"].startswith("spf"):
            out.setdefault(item["check"], []).append(item)
    return out


def test_spf_include_without_a_record_is_a_permerror(capsys: pytest.CaptureFixture[str]) -> None:
    zone = {"example.com": "v=spf1 include:gone.test include:ok.test -all", "ok.test": "v=spf1 -all"}
    assert "gone.test" in spf(zone)["spf-include-missing"][0]["message"]
    nested = {"example.com": "v=spf1 include:ok.test -all", "ok.test": "v=spf1 include:gone.test -all"}
    assert "spf-include-missing" in spf(nested)
    assert "spf-include-missing" in spf({"example.com": "v=spf1 redirect=gone.test"})
    two = {"example.com": "v=spf1 include:a.test -all", "a.test": ["v=spf1 -all", "v=spf1 ~all"]}
    assert "a.test" in spf(two)["spf-multiple"][0]["message"]


def test_spf_two_broken_includes_have_different_issue_keys(capsys: pytest.CaptureFixture[str]) -> None:
    zone = {"example.com": ["v=spf1 include:a.test include:b.test -all"]}
    email_auth_check.main(
        ["example.com", "--selector", "s1", "--selector", "s2", "--format", "json"],
        resolve=lambda n: zone.get(n, []),
    )
    keys = [i["data"]["key"] for i in json.loads(capsys.readouterr().out)["issues"]]
    assert len(keys) == len(set(keys))


def test_spf_counts_repeated_includes_every_time() -> None:
    zone = {
        "example.com": "v=spf1 include:a.test include:b.test include:c.test -all",
        **{f"{n}.test": "v=spf1 include:shared.test -all" for n in "abc"},
        "shared.test": "v=spf1 a:1.test a:2.test a:3.test a:4.test -all",
    }
    assert "18" in spf(zone)["spf-lookups"][0]["message"]


def test_spf_include_loop_is_reported_and_terminates() -> None:
    loop = {"example.com": "v=spf1 include:a.test -all", "a.test": "v=spf1 include:example.com -all"}
    assert "spf-loop" in spf(loop)


def test_spf_terms_after_all_are_ignored() -> None:
    # RFC 7208: redirect is ignored when "all" is present, and nothing after "all" is tested.
    assert spf({"example.com": "v=spf1 ip4:192.0.2.1 -all redirect=gone.test"}) == {}


def test_spf_redirect_target_ending_is_checked() -> None:
    zone = {"example.com": "v=spf1 redirect=_spf.example.com", "_spf.example.com": "v=spf1 mx +all"}
    assert spf(zone)["spf-all"][0]["severity"] == "major"


def test_spf_unknown_term_and_macro_are_named() -> None:
    assert "inlcude:a.test" in spf({"example.com": "v=spf1 inlcude:a.test -all"})["spf-syntax"][0]["message"]
    macro = spf({"example.com": "v=spf1 include:%{i}._spf.example.com -all"})
    assert list(macro) == ["spf-macro"] and macro["spf-macro"][0]["severity"] == "info"
    assert "spf-missing" in spf({"example.com": "v=spf10 -all"})


# --- page_seo_check --------------------------------------------------------------------------


def seo(head: str, body: str = "<h1>x</h1>") -> set[str]:
    found, _ = page_seo_check.check_page(f'<html lang="en"><head>{head}</head><body>{body}</body></html>')
    return {f["check"] for f in found}


@pytest.mark.parametrize(
    ("meta", "blocked"),
    [
        ('name="robots" content="none"', True),
        ('name="googlebot" content="noindex"', True),
        ('name="Googlebot" content="NOFOLLOW, NONE"', True),
        ('name="robots" content="noindex,nofollow"', True),
        ('name="robots" content="index, follow, max-image-preview:none"', False),
        ('name="robots" content="max-image-preview: none"', False),
        ('name="googlebot-news" content="noindex"', False),
    ],
)
def test_seo_noindex_variants(meta: str, blocked: bool) -> None:
    assert ("noindex" in seo(f"<meta {meta}>")) is blocked


def test_seo_svg_title_is_not_the_page_title() -> None:
    assert "title" in seo(
        "", "<h1>x</h1><svg><title>An icon with a fairly long accessible name</title></svg>"
    )
    title = "<title>BIM coordination services for hospitals</title>"
    assert not {"title", "title-length"} & seo(title, "<h1>x</h1><svg><title>Icon</title><path/></svg>")


def test_seo_unclosed_json_ld_is_checked() -> None:
    page = '<html lang="en"><body><h1>x</h1><script type="application/ld+json">{"@type": '
    assert "json-ld" in {f["check"] for f in page_seo_check.check_page(page)[0]}


def test_seo_same_file_given_twice_is_not_a_duplicate_title(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    page = tmp_path / "a.html"
    page.write_text("<title>BIM coordination services for hospitals</title>", encoding="utf-8")
    page_seo_check.main([str(page), str(tmp_path)])
    assert "duplicate-title" not in capsys.readouterr().out


# --- utm_build -------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("source", "medium", "channel"),
    [
        ("email-blast", "post", "Unassigned"),
        ("partner-email-list", "post", "Unassigned"),
        ("newsletter", "e_mail", "Email"),
        ("e-mail", "newsletter", "Email"),
    ],
)
def test_utm_email_needs_the_whole_value(source: str, medium: str, channel: str) -> None:
    assert utm_build.predict_channel(source, medium, "q3") == channel


def test_utm_malformed_rows_are_errors_not_tracebacks(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    rows = tmp_path / "links.csv"
    rows.write_text(
        "url,source,medium,campaign\n"
        "http://[bad,newsletter,email,q3\n"
        "https://example.com/?a=1,2,newsletter,email,q3\n"
        "https://example.com/,http://[bad,email,q3\n",
        encoding="utf-8",
    )
    assert utm_build.main([str(rows), "--own-domain", "example.com", "--format", "json"]) == 1
    out = json.loads(capsys.readouterr().out)
    assert [r["status"] for r in out] == ["error", "error", "error"]
    assert "more cells" in out[1]["messages"]


def test_utm_duplicate_header_exits_2(tmp_path: Path) -> None:
    rows = write_csv(
        tmp_path / "links.csv",
        [["url", "source", "medium", "campaign", "source"], ["https://example.com", "a", "email", "q", "b"]],
    )
    assert utm_build.main([str(rows)]) == 2


# --- subtitle_check --------------------------------------------------------------------------


def subs(tmp_path: Path, text: str, *extra: str) -> int:
    path = tmp_path / "a.srt"
    path.write_text(text, encoding="utf-8")
    return subtitle_check.main([str(path), *extra])


GOOD_CUE = "1\n00:00:01,000 --> 00:00:03,500\nOpen the model first.\n\n"


@pytest.mark.parametrize(
    "timing",
    ["00:00:05 --> 00:00:07", "00:00:05,000 --> 00:00:07", "0:00:75,000 --> 0:01:20,000", "5.0 --> 7.0"],
)
def test_subtitle_unreadable_timing_is_a_finding(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], timing: str
) -> None:
    long = "This caption is much too long to fit on a single line of the screen"
    assert subs(tmp_path, f"{GOOD_CUE}2\n{timing}\n{long}\n", "--format", "json") == 1
    issues = json.loads(capsys.readouterr().out)["issues"]
    assert {i["title"].rsplit(": ", 1)[1] for i in issues} == {"bad-timing", "cpl"}
    assert subs(tmp_path, f"1\n{timing}\nHi\n") == 1  # no readable cue at all
    assert "bad-timing" in capsys.readouterr().out


def test_subtitle_missing_or_extra_blank_line(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    merged = "1\n00:00:01,000 --> 00:00:03,500\nOne\n2\n00:00:04,000 --> 00:00:06,000\nTwo\n"
    assert subs(tmp_path, merged) == 1
    assert "bad-timing" in capsys.readouterr().out
    assert subs(tmp_path, GOOD_CUE + "A second paragraph after a blank line\n") == 1
    assert "stray-text" in capsys.readouterr().out
    vtt = "WEBVTT - talk\n\nNOTE a --> b\n\nSTYLE\n::cue {}\n\n00:01.000 --> 00:03.000\nA --> B\n"
    assert subs(tmp_path, vtt) == 0


def test_subtitle_cjk_text_with_latin_limits_warns(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    text = "1\n00:00:01,000 --> 00:00:04,000\n\u65e5\u672c\u8a9e\u306e\u5b57\u5e55\u3067\u3059\n"
    assert subs(tmp_path, text) == 0
    assert "--max-cpl" in capsys.readouterr().err
    assert subs(tmp_path, text, "--max-cpl", "16", "--max-cps", "9") == 0
    assert capsys.readouterr().err == ""


def test_subtitle_glossary_without_terms_exits_2(tmp_path: Path) -> None:
    glossary = write_csv(tmp_path / "terms.csv", [["term", "variants"], ["", "Revitt"]])
    assert subs(tmp_path, GOOD_CUE, "--glossary", str(glossary)) == 2


# --- check_media -----------------------------------------------------------------------------


def test_media_missing_probe_values_are_reported() -> None:
    video = {"codec_type": "video", "codec_name": "h264", "pix_fmt": "yuv420p", "width": 2, "height": 2}
    info = {"streams": [{**video, "r_frame_rate": "0/0", "avg_frame_rate": "0/0"}], "format": {}}
    found = check_media.check("a.mp4", info, None, "any", -15, 1, -1, None, 60, 10)
    assert {f["check"] for f in found} == {
        "no-audio", "frame-rate-unknown", "duration-unknown", "file-size-unknown"
    }  # fmt: skip


# --- render_batch ----------------------------------------------------------------------------


def batch(tmp_path: Path, rows: Path, *extra: str) -> int:
    return render_batch.main(
        [
            str(rows), "--composition", "Update", "--data-dir", str(tmp_path / "data"),
            "--out-dir", str(tmp_path / "out"), "--log", str(tmp_path / "log.csv"), *extra,
        ]
    )  # fmt: skip


def log_rows(tmp_path: Path) -> list[dict[str, str]]:
    with (tmp_path / "log.csv").open(encoding="utf-8", newline="") as handle:
        return list(csv.DictReader(handle))


def remotion_project(tmp_path: Path) -> Path:
    project = tmp_path / "project"
    project.mkdir()
    (project / "package.json").write_text('{"dependencies": {"remotion": "4.0.0"}}', encoding="utf-8")
    return project


def test_render_timeout_stops_the_whole_process_tree(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    beat = tmp_path / "beat.txt"
    child = tmp_path / "child.py"
    child.write_text(
        "import sys, time\n"
        "print('error-free progress', flush=True)\n"
        "for _ in range(200):\n"
        "    open(sys.argv[1], 'a').write('x')\n"
        "    time.sleep(0.1)\n",
        encoding="utf-8",
    )
    if os.name == "nt":
        npx = tmp_path / "npx.cmd"
        npx.write_text(f'@"{sys.executable}" "{child}" "{beat}"\n@echo done\n', encoding="utf-8")
    else:
        npx = tmp_path / "npx"
        npx.write_text(f'#!/bin/sh\n"{sys.executable}" "{child}" "{beat}"\necho done\n', encoding="utf-8")
        npx.chmod(0o755)
    monkeypatch.setattr(render_batch.shutil, "which", lambda name: str(npx))
    rows = write_csv(tmp_path / "rows.csv", [["id"], ["a"]])
    start = time.monotonic()
    code = batch(tmp_path, rows, "--project", str(remotion_project(tmp_path)), "--timeout", "3")
    assert code == 1 and time.monotonic() - start < 15  # the child alone would run 20 s
    assert "timed out after 3 s" in log_rows(tmp_path)[0]["error"]
    assert "progress" in (tmp_path / "out" / "a.log").read_text(encoding="utf-8")
    size = beat.stat().st_size
    assert size > 0
    time.sleep(0.6)
    assert beat.stat().st_size == size  # nothing is still running


def test_render_ids_that_differ_only_in_case_are_duplicates(tmp_path: Path) -> None:
    rows = write_csv(tmp_path / "rows.csv", [["id", "t"], ["Row", "1"], ["row", "2"]])
    assert batch(tmp_path, rows, "--dry-run") == 1
    assert [r["status"] for r in log_rows(tmp_path)] == ["validated", "invalid"]
    assert json.loads((tmp_path / "data" / "Row.json").read_text(encoding="utf-8"))["t"] == "1"


def test_only_failed_does_not_overwrite_a_row_rendered_earlier(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    rows = write_csv(tmp_path / "rows.csv", [["id", "t"], ["Row", "1"], ["row", "2"]])
    previous = write_csv(tmp_path / "old.csv", [["id", "status"], ["Row", "rendered"], ["row", "invalid"]])
    assert batch(tmp_path, rows, "--dry-run", "--only-failed", str(previous)) == 1
    assert not (tmp_path / "data" / "row.json").exists()


def test_validation_does_not_overwrite_the_render_log(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.chdir(tmp_path)
    write_csv(tmp_path / "rows.csv", [["id"], ["a"]])
    render_log = write_csv(tmp_path / "render-log.csv", [["id", "status"], ["a", "failed"]])
    before = render_log.read_bytes()
    args = ["rows.csv", "--composition", "Update"]
    assert render_batch.main([*args, "--dry-run"]) == 0
    assert render_batch.main([*args, "--emit-node-script", "x.mjs"]) == 0
    assert render_log.read_bytes() == before
    assert (tmp_path / "validate-log.csv").is_file()
    monkeypatch.setattr(render_batch.shutil, "which", lambda name: "npx")
    monkeypatch.setattr(
        render_batch, "run_command", lambda command, **k: subprocess.CompletedProcess(command, 0, "", "")
    )
    assert render_batch.main([*args, "--project", str(remotion_project(tmp_path))]) == 0
    assert b"rendered" in render_log.read_bytes()


def test_render_manifest_id_does_not_collide_with_the_manifest(tmp_path: Path) -> None:
    rows = write_csv(tmp_path / "rows.csv", [["id"], ["Manifest"], ["b"]])
    assert batch(tmp_path, rows, "--emit-node-script", str(tmp_path / "x.mjs")) == 1
    manifest = json.loads((tmp_path / "data" / "manifest.json").read_text(encoding="utf-8"))
    assert [m["id"] for m in manifest] == ["b"]


def test_render_row_with_too_many_cells_is_invalid(tmp_path: Path) -> None:
    rows = tmp_path / "rows.csv"
    rows.write_text("id,title\na,Fast, safe, cheap\n", encoding="utf-8")
    assert batch(tmp_path, rows, "--dry-run") == 1
    assert "more cells" in log_rows(tmp_path)[0]["error"]


def test_render_duplicate_header_exits_2(tmp_path: Path) -> None:
    rows = write_csv(tmp_path / "rows.csv", [["id", "title", "title"], ["a", "x", "y"]])
    assert batch(tmp_path, rows, "--dry-run") == 2


def test_only_failed_names_rows_that_left_the_csv(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    rows = write_csv(tmp_path / "rows.csv", [["id"], ["a"]])
    previous = write_csv(tmp_path / "old.csv", [["id", "status"], ["a", "failed"], ["b", "failed"]])
    batch(tmp_path, rows, "--dry-run", "--only-failed", str(previous))
    err = capsys.readouterr().err
    assert "warning" in err and " b" in err
