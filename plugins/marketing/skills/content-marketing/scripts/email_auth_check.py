# /// script
# requires-python = ">=3.10"
# dependencies = ["dnspython>=2.4"]
# ///
"""Check the DNS records a bulk email sender needs: SPF, DKIM and DMARC.

SPF (RFC 7208): exactly one ``v=spf1`` TXT record, at most 10 DNS-querying terms (include, a,
mx, ptr, exists, redirect) counted through nested includes (an include used twice counts
twice), every include and redirect target with an SPF record of its own, no include loop, no
unknown term, and an ``-all`` or ``~all`` ending. Targets with ``%{...}`` macros depend on the
message and are listed as not checked.
DKIM: a TXT record with a non-empty ``p=`` key at ``<selector>._domainkey.<domain>`` for
each ``--selector`` (selectors cannot be discovered from DNS: read them from the email
platform's set-up page or from the DKIM-Signature ``s=`` tag of a sent message).
DMARC (RFC 9989, which replaced RFC 7489 in May 2026): the record at ``_dmarc.<domain>``,
else the organizational domain's record found by walking up the DNS tree (``psd=`` tags stop
the walk; at most 8 queries). The policy is ``p=`` of the domain's own record; for an inherited
record ``sp=`` applies, or ``np=`` when the domain does not exist (NXDOMAIN), else ``p=``;
``t=y`` lowers it one level. An effective policy of ``none`` is reported because Google gives
bulk senders with p=none no delivery support or mitigation; a missing ``rua=`` (aggregate
reports) and tags that RFC 9989 removed (pct, rf, ri) are info. Receivers still on RFC 7489
use a public suffix list instead of the tree walk and can pick another record: publish one on
every From domain to avoid the difference.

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

SPF_RECORD = re.compile(r"v=spf1( |$)", re.I)
SPF_LOOKUP = re.compile(r"[+?~-]?((include|exists):.|(a|mx|ptr)([:/].*)?$)", re.I)
SPF_OTHER = re.compile(r"[+?~-]?(all$|ip4:.|ip6:.)|[a-z][a-z0-9._-]*=", re.I)  # or any modifier
DMARC_RECORD = re.compile(r"\s*v\s*=\s*DMARC1\s*(;|$)")  # first tag, value case-sensitive
POLICIES = ("none", "quarantine", "reject")
REMOVED_TAGS = ("pct", "rf", "ri")
DOMAIN = re.compile(r"^(?=.{1,253}$)([a-z0-9]([a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z]{2,63}$", re.I)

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


def dns_exists(name: str) -> bool:
    """False when DNS answers NXDOMAIN: the RFC 9989 test for a non-existent domain."""
    import dns.exception
    import dns.resolver

    try:
        dns.resolver.resolve(name, "TXT", lifetime=10)
    except dns.resolver.NXDOMAIN:
        return False
    except dns.resolver.NoAnswer:
        return True
    except dns.exception.DNSException as exc:
        raise OSError(f"DNS lookup for {name} failed: {exc}") from exc
    return True


Add = Callable[..., None]


def walk_spf(
    domain: str, record: str, resolve: Resolver, add: Add, path: tuple[str, ...], done: dict[str, int]
) -> tuple[int, str]:
    """(DNS lookups, ending) of an SPF record, following include and redirect.

    The ending is the "all" term, "" when there is none, or "?" when it cannot be known.
    ``done`` keeps the count per include target, so a problem is reported once while a
    repeated include still counts every time.
    """
    terms = record.split()[1:]
    stop = next((i for i, term in enumerate(terms) if term.lower().lstrip("+?~-") == "all"), None)
    for term in terms:
        if not SPF_LOOKUP.match(term) and not SPF_OTHER.match(term):
            add("spf-syntax", "major", f"{domain}: unknown SPF term {term!r} (permerror)", record, term)
    count, redirect = 0, None
    for term in terms[:stop]:  # nothing after "all" is evaluated
        low = term.lower()
        if low.startswith("redirect="):
            redirect = low.split("=", 1)[1].rstrip(".")
            continue
        if not SPF_LOOKUP.match(term):
            continue
        count += 1
        if low.lstrip("+?~-").startswith("include:"):
            target = low.split(":", 1)[1].rstrip(".")
            if target not in done:
                done[target] = follow_spf(domain, target, "include", resolve, add, path, done)[0]
            count += done[target]
    if stop is not None:
        return count, terms[stop].lower()
    if redirect is not None:  # ignored when "all" is present
        nested, ending = follow_spf(domain, redirect, "redirect", resolve, add, path, done)
        return count + 1 + nested, ending
    return count, ""


def follow_spf(
    domain: str,
    target: str,
    kind: str,
    resolve: Resolver,
    add: Add,
    path: tuple[str, ...],
    done: dict[str, int],
) -> tuple[int, str]:
    if "%" in target:
        add("spf-macro", "info", f"{domain}: {kind} {target} uses macros: target not checked", "", target)
        return 0, "?"
    if target in path:
        add("spf-loop", "major", f"{domain}: {kind} {target} loops back (permerror)", "", target)
        return 0, "?"
    if len(path) > 20:
        return 0, "?"  # already far over the limit of 10 lookups
    records = [r for r in resolve(target) if SPF_RECORD.match(r)] if target else []
    if len(records) == 1:
        return walk_spf(target, records[0], resolve, add, (*path, target), done)
    if records:
        message = f"{domain}: {kind} target {target} has {len(records)} SPF records (permerror)"
        add("spf-multiple", "major", message, "", target)
    else:
        message = f"{domain}: {kind} target {target or '(empty)'} has no SPF record (permerror)"
        add("spf-include-missing", "major", message, "", target)
    return 0, "?"


def dmarc_record(name: str, resolve: Resolver, add: Add) -> str | None:
    """The one valid DMARC record at _dmarc.<name>; reports records that receivers discard."""
    texts = resolve(f"_dmarc.{name}")
    valid = [r for r in texts if DMARC_RECORD.match(r)]
    for text in texts:
        if text not in valid and "v=dmarc1" in text.lower().replace(" ", ""):
            message = f"record at _dmarc.{name} is ignored: it must start with v=DMARC1 (upper case)"
            add("dmarc-ignored", "major", message, text, name)
    if len(valid) > 1:
        message = f"{len(valid)} DMARC records at _dmarc.{name}: receivers discard all of them"
        add("dmarc-multiple", "major", message, "", name)
    return valid[0] if len(valid) == 1 else None


def find_dmarc(domain: str, resolve: Resolver, add: Add) -> tuple[str, str] | None:
    """(publishing domain, record) that applies to a From domain: RFC 9989, 4.10 and 4.10.1."""
    own = dmarc_record(domain, resolve, add)
    if own:
        return domain, own
    all_labels = domain.split(".")
    labels = all_labels[1:] if len(all_labels) < 8 else all_labels[-7:]
    found: list[tuple[str, str]] = []
    while labels:
        record = dmarc_record(".".join(labels), resolve, add)
        if record:
            found.append((".".join(labels), record))
            psd = tags(record).get("psd", "").lower()
            if psd == "n":
                break
            if psd == "y":  # the organizational domain is one label below the public suffix domain
                org = ".".join(all_labels[-len(labels) - 1 :])
                return next((f for f in found if f[0] == org), found[-1])
        labels = labels[1:]
    return found[-1] if found else None  # psd=n, else the name with the fewest labels


def tags(record: str) -> dict[str, str]:
    out = {}
    for part in record.split(";"):
        name, sep, value = part.strip().partition("=")
        if sep:
            out[name.strip().lower()] = value.strip()
    return out


def check_dmarc(domain: str, resolve: Resolver, exists: Callable[[str], bool], add: Add) -> None:
    hit = find_dmarc(domain, resolve, add)
    if hit is None:
        add("dmarc-missing", "major", f"no usable DMARC record at _dmarc.{domain} or a parent domain")
        return
    at, record = hit
    policy = tags(record)
    where = f" (record at _dmarc.{at})" if at != domain else ""
    tag = "p"
    if at != domain:
        if "np" in policy and not exists(domain):
            tag = "np"
        elif "sp" in policy:
            tag = "sp"
    values = {name: policy[name].lower() for name in ("p", "sp", "np") if name in policy}
    bad = [f"{name}={value}" for name, value in values.items() if value not in POLICIES]
    if "p" not in values or bad:
        problem = f"invalid {', '.join(bad)}" if bad else "no p= policy"
        add(
            "dmarc-policy",
            "major",
            f"DMARC record with {problem}: receivers treat it as p=none, or ignore it without a valid "
            f"rua={where}",
            record,
        )
    else:
        level = POLICIES.index(values[tag])
        testing = level > 0 and policy.get("t", "").lower() == "y"
        source = f"{tag}={values[tag]}" + (" with t=y (one level lower)" if testing else "")
        if level - testing == 0:
            add(
                "dmarc-none",
                "minor",
                f"DMARC {source}: the policy for {domain} is none. It meets the minimum, but Google gives "
                "bulk senders with p=none no delivery support or mitigation; move to quarantine or "
                f"reject once reports are clean{where}",
                record,
            )
        elif testing:
            message = f"DMARC {source}: receivers apply {POLICIES[level - 1]}; remove t=y when done{where}"
            add("dmarc-testing", "info", message, record)
    removed = [name for name in REMOVED_TAGS if name in policy]
    if removed:
        message = f"tag(s) {', '.join(removed)} were removed in RFC 9989 and are ignored{where}"
        add("dmarc-removed-tags", "info", message, record)
    if not policy.get("rua"):
        add("dmarc-rua", "info", "no rua= address: you get no aggregate reports to see who sends as you")


def check(
    domain: str, selectors: list[str], resolve: Resolver, exists: Callable[[str], bool] = dns_exists
) -> list[dict]:
    found: list[dict] = []

    def add(name: str, severity: str, message: str, record: str = "", subject: str = "") -> None:
        item = {"check": name, "severity": severity, "message": message, "record": record}
        found.append({**item, "subject": subject})

    spf = [r for r in resolve(domain) if SPF_RECORD.match(r)]
    if not spf:
        add("spf-missing", "major", f"no SPF (v=spf1) TXT record on {domain}")
    elif len(spf) > 1:
        add("spf-multiple", "major", f"{len(spf)} SPF records on {domain}: SPF fails with more than one")
    else:
        record = spf[0]
        lookups, ending = walk_spf(domain, record, resolve, add, (domain,), {})
        if lookups > 10:
            add("spf-lookups", "major", f"SPF needs {lookups} DNS lookups (limit 10: permerror)", record)
        if ending in {"+all", "all"}:
            add("spf-all", "major", "SPF ends with +all: anyone may send as this domain", record)
        elif ending == "?all":
            add("spf-all", "minor", "SPF ends with ?all (neutral); use ~all or -all", record)
        elif not ending:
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
            add("dkim-missing", "major", f"no DKIM record at {name}", "", selector)
        elif not any(keys):
            add(
                "dkim-revoked",
                "major",
                f"DKIM record at {name} has an empty p= (revoked key)",
                records[0],
                selector,
            )
    check_dmarc(domain, resolve, exists, add)
    return found


def to_issues(domain: str, findings: list[dict]) -> dict:
    issues = []
    for number, item in enumerate(findings, start=1):
        subject = f"|{item['subject']}" if item["subject"] else ""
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
                    "key": hashlib.sha1(f"{item['check']}|{domain}{subject}".encode()).hexdigest()[:12],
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


def main(
    argv: list[str] | None = None,
    resolve: Resolver | None = None,
    exists: Callable[[str], bool] | None = None,
) -> int:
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
    if exists is None:
        exists = (lambda name: True) if resolve else dns_exists
    try:
        findings = check(domain, args.selector, resolve or dns_txt, exists)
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
