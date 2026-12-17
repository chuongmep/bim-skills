# /// script
# requires-python = ">=3.10"
# dependencies = ["dnspython>=2.4"]
# ///
"""Check the DNS records a bulk email sender needs: SPF, DKIM and DMARC.

SPF: exactly one ``v=spf1`` TXT record, at most 10 DNS-querying terms (include, a, mx, ptr,
exists, redirect) counted through nested includes, and an ``-all`` or ``~all`` ending.
DKIM: a TXT record with a non-empty ``p=`` key at ``<selector>._domainkey.<domain>`` for
each ``--selector`` (selectors cannot be discovered from DNS: read them from the email
platform's set-up page or from the DKIM-Signature ``s=`` tag of a sent message).
DMARC: one ``v=DMARC1`` record with a ``p=`` policy, looked up at ``_dmarc.<domain>`` and,
when that name has none, at the organizational domain (``_dmarc.example.com`` for
``news.example.com``); ``p=none`` is reported because Google gives bulk senders with
p=none no delivery support or mitigation; a missing ``rua=`` (aggregate reports) is
reported as info.

This reads public DNS only. It does not check alignment of a real message, the spam
complaint rate or one-click unsubscribe headers: send a test message to a Gmail inbox and
read "Show original" for SPF, DKIM and DMARC PASS.

Exit codes: 0 no issues above info, 1 issues found, 2 usage or DNS error.

Examples:
    uv run scripts/email_auth_check.py example.com --selector s1 --selector google
    uv run scripts/email_auth_check.py example.com --selector k1 --format json > issues.json
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
from collections.abc import Callable
from datetime import datetime, timezone

LOOKUP_TERMS = re.compile(r"^[+?~-]?(include:|a\b|a:|a/|mx\b|mx:|mx/|ptr\b|ptr:|exists:)|^redirect=", re.I)
DOMAIN = re.compile(r"^(?=.{1,253}$)([a-z0-9]([a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z]{2,63}$", re.I)
# Common two-label public suffixes: the organizational domain keeps the label before them.
MULTI_PART_SUFFIXES = {
    "co.uk", "org.uk", "ac.uk", "gov.uk", "me.uk", "ltd.uk", "plc.uk", "net.uk", "sch.uk",
    "com.au", "net.au", "org.au", "edu.au", "gov.au", "co.nz", "net.nz", "org.nz", "govt.nz",
    "co.jp", "ne.jp", "or.jp", "ac.jp", "go.jp", "com.br", "com.cn", "com.hk", "com.sg",
    "com.my", "com.tr", "com.mx", "com.ar", "co.in", "co.za", "co.kr", "co.il", "com.pl",
    "com.es", "com.fr", "com.pt", "com.gr", "com.ua", "com.vn", "com.ph", "com.tw",
}  # fmt: skip


def organizational_domain(domain: str) -> str:
    """The DMARC fallback domain: example.com for news.example.com, example.co.uk for a.co.uk."""
    parts = domain.lower().strip(".").split(".")
    if len(parts) >= 3 and ".".join(parts[-2:]) in MULTI_PART_SUFFIXES:
        return ".".join(parts[-3:])
    return ".".join(parts[-2:]) if len(parts) >= 2 else domain


Resolver = Callable[[str], list[str]]


def dns_txt(name: str) -> list[str]:
    """TXT strings at ``name`` (each record's chunks joined); [] when the name has none."""
    import dns.exception
    import dns.resolver

    try:
        answer = dns.resolver.resolve(name, "TXT", lifetime=10)
    except (dns.resolver.NXDOMAIN, dns.resolver.NoAnswer):
        return []
    except dns.exception.DNSException as exc:
        raise OSError(f"DNS lookup for {name} failed: {exc}") from exc
    return [b"".join(r.strings).decode("utf-8", "replace") for r in answer]


def spf_lookups(record: str, resolve: Resolver, seen: set[str], depth: int = 0) -> int:
    count = 0
    for term in record.split()[1:]:
        if not LOOKUP_TERMS.match(term):
            continue
        count += 1
        target = None
        if term.lower().lstrip("+?~-").startswith("include:"):
            target = term.split(":", 1)[1]
        elif term.lower().startswith("redirect="):
            target = term.split("=", 1)[1]
        if target and target not in seen and depth < 10:
            seen.add(target)
            nested = [r for r in resolve(target) if r.lower().startswith("v=spf1")]
            if nested:
                count += spf_lookups(nested[0], resolve, seen, depth + 1)
    return count


def tags(record: str) -> dict[str, str]:
    out = {}
    for part in record.split(";"):
        name, sep, value = part.strip().partition("=")
        if sep:
            out[name.strip().lower()] = value.strip()
    return out


def check(domain: str, selectors: list[str], resolve: Resolver) -> list[dict]:
    found: list[dict] = []

    def add(name: str, severity: str, message: str, record: str = "") -> None:
        found.append({"check": name, "severity": severity, "message": message, "record": record})

    spf = [r for r in resolve(domain) if r.lower().startswith("v=spf1")]
    if not spf:
        add("spf-missing", "major", f"no SPF (v=spf1) TXT record on {domain}")
    elif len(spf) > 1:
        add("spf-multiple", "major", f"{len(spf)} SPF records on {domain}: SPF fails with more than one")
    else:
        record = spf[0]
        lookups = spf_lookups(record, resolve, {domain})
        if lookups > 10:
            add("spf-lookups", "major", f"SPF needs {lookups} DNS lookups (limit 10: permerror)", record)
        ending = record.split()[-1].lower()
        if ending in {"+all", "all"}:
            add("spf-all", "major", "SPF ends with +all: anyone may send as this domain", record)
        elif ending == "?all":
            add("spf-all", "minor", "SPF ends with ?all (neutral); use ~all or -all", record)
        elif not ending.endswith("all") and not ending.startswith("redirect="):
            add("spf-all", "minor", "SPF has no 'all' term; end it with ~all or -all", record)
    if not selectors:
        add(
            "dkim-unchecked",
            "info",
            "no --selector given: DKIM not checked (selectors are not discoverable)",
        )
    for selector in selectors:
        name = f"{selector}._domainkey.{domain}"
        records = resolve(name)
        keys = [tags(r).get("p") for r in records if "p=" in r.replace(" ", "")]
        if not records:
            add("dkim-missing", "major", f"no DKIM record at {name}")
        elif not any(keys):
            add(
                "dkim-revoked",
                "major",
                f"DKIM record at {name} has an empty p= (revoked key)",
                records[0],
            )
    dmarc = [r for r in resolve(f"_dmarc.{domain}") if r.lower().replace(" ", "").startswith("v=dmarc1")]
    dmarc_at = domain
    if not dmarc:
        org = organizational_domain(domain)
        if org != domain:
            inherited = [
                r for r in resolve(f"_dmarc.{org}") if r.lower().replace(" ", "").startswith("v=dmarc1")
            ]
            if inherited:
                dmarc, dmarc_at = inherited, org
    if not dmarc:
        where = f"_dmarc.{domain}"
        org = organizational_domain(domain)
        if org != domain:
            where += f" or _dmarc.{org}"
        add("dmarc-missing", "major", f"no DMARC record at {where}")
    elif len(dmarc) > 1:
        add("dmarc-multiple", "major", f"{len(dmarc)} DMARC records: receivers ignore DMARC then")
    else:
        policy = tags(dmarc[0])
        record_note = f" (record at _dmarc.{dmarc_at})" if dmarc_at != domain else ""
        p = policy.get("p", "").lower()
        if p not in {"none", "quarantine", "reject"}:
            add("dmarc-policy", "major", "DMARC record without a valid p= policy", dmarc[0])
        elif p == "none":
            add(
                "dmarc-none",
                "minor",
                "DMARC p=none meets the minimum, but Google gives bulk senders with p=none no delivery "
                f"support or mitigation; move to quarantine or reject once reports are clean{record_note}",
                dmarc[0],
            )
        if "rua" not in policy:
            add(
                "dmarc-rua",
                "info",
                "no rua= address: you get no aggregate reports to see who sends as you",
            )
    return found


def to_issues(domain: str, findings: list[dict]) -> dict:
    issues = []
    for number, item in enumerate(findings, start=1):
        issues.append(
            {
                "id": f"EML-{number:04d}",
                "title": f"{domain}: {item['check']}",
                "description": item["message"],
                "category": "other",
                "severity": item["severity"],
                "status": "open",
                "elements": [],
                "labels": ["email", "dns"],
                "assigned_to": None,
                "data": {
                    "key": hashlib.sha1(f"{item['check']}|{domain}".encode()).hexdigest()[:12],
                    "record": item["record"],
                },
            }
        )
    return {
        "schema": "bim-skills/issues@1",
        "source": "marketing/content-marketing/email_auth_check",
        "generated": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "models": [domain],
        "issues": issues,
    }


def main(argv: list[str] | None = None, resolve: Resolver | None = None) -> int:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument("domain", help="sending domain (the From: domain), e.g. example.com")
    parser.add_argument("--selector", action="append", default=[], help="DKIM selector (repeatable)")
    parser.add_argument("--format", choices=["table", "json"], default="table", help="output format")
    args = parser.parse_args(argv)
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    domain = args.domain.strip().lower().rstrip(".")
    if not DOMAIN.match(domain) or any(not re.match(r"^[a-z0-9_-]+$", s, re.I) for s in args.selector):
        print("error: give a domain such as example.com and plain selectors", file=sys.stderr)
        return 2
    try:
        findings = check(domain, args.selector, resolve or dns_txt)
    except (OSError, ImportError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    if args.format == "json":
        print(json.dumps(to_issues(domain, findings), indent=2, ensure_ascii=False))
    else:
        for item in findings:
            print(f"[{item['severity']}] {item['check']}: {item['message']}")
        print(f"{domain}: {sum(f['severity'] != 'info' for f in findings)} issue(s)")
    return 1 if any(f["severity"] != "info" for f in findings) else 0


if __name__ == "__main__":
    sys.exit(main())
