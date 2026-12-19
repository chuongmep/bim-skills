# /// script
# requires-python = ">=3.10"
# dependencies = []
# ///
"""Build UTM-tagged links from a CSV and predict the GA4 default channel of each.

Input CSV columns: ``url``, ``source``, ``medium``, ``campaign`` and optional ``content``,
``term`` and ``channel`` (the GA4 channel you expect, e.g. "Paid Social"). Values are
trimmed, lower-cased and spaces become ``-``; every change is reported as a warning, so the
naming sheet can be fixed at the source.

Errors (exit 1): missing url/source/medium/campaign, a row with more cells than the header, a
URL that is not http(s), a link whose
predicted GA4 channel is "Unassigned", a predicted channel different from ``channel``, or a
source that is one of your own domains (``--own-domain``: UTM tags on links placed on your
own site start a new session and overwrite the real source). Existing query strings and
#fragments are kept; existing utm_* parameters are replaced (warning).

The channel prediction uses the manual-traffic rules of GA4's default channel group (help
page 9756891, last verified 2026-12-19) with short source lists (major search engines,
social and video sites). Source host names are matched on a label, so multi-part public
suffixes such as ``google.co.uk`` or ``www.google.com.au`` predict Paid Search correctly.
Own-domain errors compare full host names (a source is yours when its host equals, or is a
subdomain of, an ``--own-domain`` value), so ``example.org`` is not treated as
``example.com`` and ``partner.co.uk`` is not treated as ``example.co.uk``. GA4 matches
sources against its own, longer category list and does not document the order in which it
applies the rules (this script checks specific paid channels first, then Display, Paid
Other and the organic channels), so treat the prediction as a check, not as the final
answer.

Input: UTF-8 (with or without BOM), UTF-16 with BOM or cp1252. Exit codes: 0 all links
built without errors, 1 errors in one or more rows, 2 usage or input error.

Examples:
    uv run scripts/utm_build.py links.csv
    uv run scripts/utm_build.py links.csv --own-domain example.com --output tagged.csv
    uv run scripts/utm_build.py links.csv --format json
"""

from __future__ import annotations

import argparse
import codecs
import csv
import io
import json
import re
import sys
import unicodedata
from pathlib import Path
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

PAID = re.compile(r"^(.*cp.*|ppc|retargeting|paid.*)$")
SEARCH = {"google", "bing", "duckduckgo", "yahoo", "baidu", "yandex", "ecosia", "naver", "brave"}
SOCIAL = {
    "facebook", "fb", "instagram", "ig", "linkedin", "lnkd.in", "x", "twitter", "t.co", "tiktok",
    "pinterest", "reddit", "threads", "bluesky", "mastodon", "xing", "snapchat", "whatsapp",
    "wechat", "weibo", "line", "telegram", "discord", "quora", "medium",
}  # fmt: skip
VIDEO = {"youtube", "vimeo", "dailymotion", "twitch", "wistia", "youku", "bilibili"}
SOCIAL_MEDIUMS = {"social", "social-network", "social-media", "sm", "social network", "social media"}
# GA4 writes "Source = email|e-mail|...", not "contains": email-blast is not Email.
EMAIL = re.compile(r"email|e-mail|e_mail|e mail")
FIELDS = ["url", "source", "medium", "campaign", "content", "term"]
OUTPUT_FIELDS = ["tagged_url", "predicted_channel", "status", "messages"]


def decode(data: bytes) -> str:
    if data.startswith((codecs.BOM_UTF16_LE, codecs.BOM_UTF16_BE)):
        text = data.decode("utf-16")
    else:
        try:
            text = data.decode("utf-8-sig")
        except UnicodeDecodeError:
            text = data.decode("cp1252")
    return unicodedata.normalize("NFC", text)


# Common two-label public suffixes: the registrable domain keeps the label before them.
MULTI_PART_SUFFIXES = {
    "co.uk", "org.uk", "ac.uk", "gov.uk", "me.uk", "ltd.uk", "plc.uk", "net.uk", "sch.uk",
    "com.au", "net.au", "org.au", "edu.au", "gov.au", "co.nz", "net.nz", "org.nz", "govt.nz",
    "co.jp", "ne.jp", "or.jp", "ac.jp", "go.jp", "com.br", "com.cn", "com.hk", "com.sg",
    "com.my", "com.tr", "com.mx", "com.ar", "co.in", "co.za", "co.kr", "co.il", "com.pl",
    "com.es", "com.fr", "com.pt", "com.gr", "com.ua", "com.vn", "com.ph", "com.tw",
}  # fmt: skip


def normalize_host(value: str) -> str:
    """Host part of a source/domain: lower case, no scheme, path, credentials or www/m prefix."""
    text = (value or "").strip().lower()
    if "://" in text:
        try:
            host = urlsplit(text).hostname or ""
        except ValueError:  # for example an unclosed [ in the host
            host = ""
    else:
        host = text.split("/", 1)[0].split("?", 1)[0].split("#", 1)[0]
        if "@" in host:
            host = host.rsplit("@", 1)[-1]
    host = host.strip().rstrip(".")
    if host.startswith("www.") and host.count(".") > 1:
        host = host[4:]
    if host.startswith("m.") and host.count(".") > 1:
        host = host[2:]
    return host


def registrable_domain(host: str) -> str:
    parts = [part for part in host.split(".") if part]
    if len(parts) >= 3 and ".".join(parts[-2:]) in MULTI_PART_SUFFIXES:
        return ".".join(parts[-3:])
    return ".".join(parts[-2:]) if len(parts) >= 2 else host


def site(source: str) -> str:
    """Platform label for a source: 'www.linkedin.com' -> 'linkedin', 'google.co.uk' -> 'google'."""
    host = normalize_host(source)
    if host in SOCIAL | SEARCH | VIDEO:
        return host
    for label in host.split("."):
        if label in SOCIAL | SEARCH | VIDEO:
            return label
    return registrable_domain(host)


def is_own_source(source: str, own: set[str]) -> bool:
    """True when the source host is an own domain or a subdomain of one."""
    host = normalize_host(source)
    return bool(host) and any(host == domain or host.endswith("." + domain) for domain in own)


def predict_channel(source: str, medium: str, campaign: str) -> str:
    """GA4 default channel group, in GA4's evaluation order (short source lists)."""
    name = site(source)
    paid = bool(PAID.match(medium))
    if medium == "ai-assistant":
        return "AI Assistant"
    if "cross-network" in campaign:
        return "Cross-network"
    if re.search(r"^(.*(([^a-df-z]|^)shop|shopping).*)$", campaign) and paid:
        return "Paid Shopping"
    if name in SEARCH and paid:
        return "Paid Search"
    if name in SOCIAL and paid:
        return "Paid Social"
    if name in VIDEO and paid:
        return "Paid Video"
    if medium in {"display", "banner", "expandable", "interstitial", "cpm"}:
        return "Display"  # before Paid Other: 'cpm' also matches the paid pattern
    if paid:
        return "Paid Other"
    if name in SOCIAL or medium in SOCIAL_MEDIUMS:
        return "Organic Social"
    if name in VIDEO or "video" in medium:
        return "Organic Video"
    if name in SEARCH or medium == "organic":
        return "Organic Search"
    if medium in {"referral", "app", "link"}:
        return "Referral"
    if EMAIL.fullmatch(source) or EMAIL.fullmatch(medium):
        return "Email"
    if medium == "affiliate":
        return "Affiliates"
    if medium == "audio":
        return "Audio"
    if source == "sms" or medium == "sms":
        return "SMS"
    if medium.endswith("push") or "mobile" in medium or "notification" in medium or source == "firebase":
        return "Mobile Push Notifications"
    return "Unassigned"


def clean(value: str) -> str:
    return re.sub(r"\s+", "-", value.strip().lower())


def build(row: dict[str, str], own: set[str]) -> dict[str, str]:
    errors: list[str] = []
    warnings: list[str] = []
    url = (row.get("url") or "").strip()
    values: dict[str, str] = {}
    for field in FIELDS[1:]:
        raw = row.get(field) or ""
        value = clean(raw)
        if raw and value != raw:
            warnings.append(f"{field} {raw!r} -> {value!r}")
        values[field] = value
    for field in FIELDS[:4]:
        if not (url if field == "url" else values[field]):
            errors.append(f"missing {field}")
    if None in row:
        errors.append("more cells than the header: quote values that contain a comma")
        row = {k: v for k, v in row.items() if k is not None}
    try:
        parts = urlsplit(url)
    except ValueError:
        parts = urlsplit("")
    if url and (parts.scheme not in {"http", "https"} or not parts.netloc):
        errors.append(f"not an http(s) URL: {url!r}")
    if "://" in values["source"] and not normalize_host(values["source"]):
        errors.append(f"cannot read the host in source {values['source']!r}")
    if values["source"] and is_own_source(values["source"], own):
        errors.append(
            f"source {values['source']!r} is your own site: do not tag internal links "
            "(a UTM click starts a new session and overwrites the real source)"
        )
    channel = predict_channel(values["source"], values["medium"], values["campaign"])
    if channel == "Unassigned" and values["source"] and values["medium"]:
        errors.append(
            f"medium {values['medium']!r} with source {values['source']!r} lands in GA4 'Unassigned'; "
            "use e.g. social, email, cpc, paid_social, referral, organic"
        )
    expected = (row.get("channel") or "").strip()
    if expected and expected.lower() != channel.lower():
        errors.append(f"predicted GA4 channel {channel!r}, expected {expected!r}")
    tagged = ""
    if not errors:
        query = [(k, v) for k, v in parse_qsl(parts.query, keep_blank_values=True)]
        if any(k.startswith("utm_") for k, _ in query):
            warnings.append("existing utm_* parameters replaced")
        query = [(k, v) for k, v in query if not k.startswith("utm_")]
        query += [(f"utm_{f}", values[f]) for f in FIELDS[1:] if values[f]]
        tagged = urlunsplit((parts.scheme, parts.netloc, parts.path or "/", urlencode(query), parts.fragment))
    return {
        **row,
        "tagged_url": tagged,
        "predicted_channel": channel,
        "status": "error" if errors else ("warning" if warnings else "ok"),
        "messages": "; ".join(errors + warnings),
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument(
        "csv", type=Path, help="CSV with url, source, medium, campaign[, content, term, channel]"
    )
    parser.add_argument(
        "--own-domain", action="append", default=[], metavar="DOMAIN", help="your own site (repeatable)"
    )
    parser.add_argument("--output", type=Path, help="write the result CSV here instead of stdout")
    parser.add_argument("--format", choices=["csv", "json"], default="csv", help="output format")
    args = parser.parse_args(argv)
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    try:
        text = decode(args.csv.read_bytes())
        reader = csv.DictReader(io.StringIO(text, newline=""))
        header = reader.fieldnames or []
        rows = list(reader)
    except (OSError, UnicodeDecodeError, csv.Error) as exc:
        print(f"error: cannot read {args.csv}: {exc}", file=sys.stderr)
        return 2
    missing = [f for f in FIELDS[:4] if f not in header]
    if missing:
        print(f"error: column(s) not in the CSV header: {', '.join(missing)}", file=sys.stderr)
        return 2
    if any(f and header.count(f) > 1 for f in header):
        print("error: the CSV header has duplicate column names", file=sys.stderr)
        return 2
    if not rows:
        print(f"error: {args.csv} has no data rows", file=sys.stderr)
        return 2
    own = {normalize_host(d) for d in args.own_domain}
    if "" in own:
        print("error: --own-domain needs a domain such as example.com", file=sys.stderr)
        return 2
    results = [build(row, own) for row in rows]
    for number, result in enumerate(results, start=2):
        if result["status"] != "ok":
            print(f"line {number}: {result['status']}: {result['messages']}", file=sys.stderr)
    if args.format == "json":
        out = json.dumps(results, indent=2, ensure_ascii=False) + "\n"
    else:
        buffer = io.StringIO()
        fields = [f for f in header if f not in OUTPUT_FIELDS] + OUTPUT_FIELDS
        writer = csv.DictWriter(buffer, fieldnames=fields, extrasaction="ignore", lineterminator="\n")
        writer.writeheader()
        writer.writerows(results)
        out = buffer.getvalue()
    if args.output:
        try:
            args.output.write_text(out, encoding="utf-8", newline="")
        except OSError as exc:
            print(f"error: cannot write {args.output}: {exc}", file=sys.stderr)
            return 2
    else:
        sys.stdout.write(out)
    errors = sum(r["status"] == "error" for r in results)
    print(f"{len(results) - errors} of {len(results)} links built; {errors} with errors", file=sys.stderr)
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())
