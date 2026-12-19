# /// script
# requires-python = ">=3.10"
# dependencies = []
# ///
"""Autodesk Platform Services (APS) from the command line, standard library only.

Gets tokens, browses hubs and projects, uploads to OSS, translates to SVF2, reads
properties, lists Forma/ACC issues, runs AEC Data Model GraphQL queries, reads Design
Automation (Automation API) work items, and lists, creates, deletes and verifies webhooks.

    uv run aps.py hubs
    uv run aps.py upload model.rvt --bucket my-app-models
    uv run aps.py translate <urn> --wait
    uv run aps.py properties <urn> --format csv --output props.csv

Credentials: --token / APS_TOKEN (any token, e.g. 3-legged), otherwise a 2-legged token
from APS_CLIENT_ID and APS_CLIENT_SECRET with the scopes each command needs.
Exit codes: 0 success, 1 the job or query failed, 2 usage, credential or HTTP error.
"""

from __future__ import annotations

import argparse
import base64
import csv
import hashlib
import hmac
import json
import math
import os
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from collections.abc import Callable, Iterator
from pathlib import Path
from typing import Any

BASE = "https://developer.api.autodesk.com"
PART_SIZE = 100 * 1024 * 1024  # bytes per signed S3 part (minimum 5 MB except the last)
URL_BATCH = 25  # most signed part URLs OSS hands out per signeds3upload request
RETRIES = 5
DONE = {"success", "failed", "timeout"}
FRESH_POLLS = 3  # after --force, accept a finished manifest only after the job ran or after this many polls
# Values of the Model Derivative `region` header (job POST reference, read December 2026)
MD_REGIONS = {"US", "EMEA", "AUS", "CAN", "DEU", "IND", "JPN", "GBR"}
DA_BASE = "/da/us-east/v3"  # Design Automation (Automation API); other hosts: DA regionalization guide
DA_RUNNING = {"pending", "inprogress"}


class ApsError(Exception):
    """An HTTP or usage error; message is shown to the user, exit code 2."""


# ---------------------------------------------------------------- HTTP


def _send(request: urllib.request.Request, timeout: float = 120) -> tuple[int, dict[str, str], bytes]:
    """Send one request. Tests replace this function."""
    try:
        with urllib.request.urlopen(request, timeout=timeout) as resp:
            return resp.status, dict(resp.headers.items()), resp.read()
    except urllib.error.HTTPError as err:
        return err.code, dict(err.headers.items()) if err.headers else {}, err.read()


def urn_of(object_id: str) -> str:
    """Base64url without padding, as Model Derivative and the Viewer expect."""
    return base64.urlsafe_b64encode(object_id.encode()).decode().rstrip("=")


def id_of(urn: str) -> str:
    return base64.urlsafe_b64decode(urn + "=" * (-len(urn) % 4)).decode()


def quote(value: str) -> str:
    return urllib.parse.quote(value, safe="")


class Client:
    def __init__(
        self,
        token: str | None = None,
        client_id: str | None = None,
        client_secret: str | None = None,
        region: str = "US",
        sleep: Callable[[float], None] = time.sleep,
    ) -> None:
        self.fixed_token = token
        self.client_id, self.client_secret = client_id, client_secret
        self.region = region.upper()
        self.sleep = sleep
        self._tokens: dict[str, tuple[str, float]] = {}

    # tokens ------------------------------------------------------------
    def token(self, scopes: str) -> str:
        if self.fixed_token:
            return self.fixed_token
        if not (self.client_id and self.client_secret):
            raise ApsError("no credentials: set APS_CLIENT_ID and APS_CLIENT_SECRET, or pass --token")
        cached = self._tokens.get(scopes)
        if cached and cached[1] > time.time() + 60:
            return cached[0]
        basic = base64.b64encode(f"{self.client_id}:{self.client_secret}".encode()).decode()
        body = urllib.parse.urlencode({"grant_type": "client_credentials", "scope": scopes}).encode()
        data = self.call(
            "POST",
            "/authentication/v2/token",
            data=body,
            headers={"Authorization": f"Basic {basic}", "Content-Type": "application/x-www-form-urlencoded"},
        )
        self._tokens[scopes] = (data["access_token"], time.time() + float(data.get("expires_in", 3599)))
        return data["access_token"]

    # requests ----------------------------------------------------------
    def raw(
        self,
        method: str,
        url: str,
        *,
        scopes: str | None = None,
        json_body: Any = None,
        data: bytes | None = None,
        headers: dict[str, str] | None = None,
    ) -> tuple[int, dict[str, str], bytes]:
        if not url.startswith("http"):
            url = BASE + url
        headers = dict(headers or {})
        if scopes is not None:
            headers["Authorization"] = f"Bearer {self.token(scopes)}"
        if json_body is not None:
            data = json.dumps(json_body).encode()
            headers.setdefault("Content-Type", "application/json")
        delay = 2.0
        for attempt in range(RETRIES + 1):
            status, resp_headers, body = _send(
                urllib.request.Request(url, data=data, headers=headers, method=method)
            )
            if (status != 429 and status < 500) or attempt == RETRIES:
                break
            retry_after = {k.lower(): v for k, v in resp_headers.items()}.get("retry-after")
            wait = float(retry_after) if retry_after and retry_after.isdigit() else delay
            print(f"HTTP {status}, retrying in {wait:.0f} s", file=sys.stderr)
            self.sleep(wait)
            delay = min(delay * 2, 60)
        if status >= 400:
            detail = body.decode(errors="replace")[:500]
            raise ApsError(f"{method} {url.split('?')[0]} -> HTTP {status}: {detail}")
        return status, resp_headers, body

    def call(self, method: str, url: str, **kwargs: Any) -> Any:
        status, _, body = self.raw(method, url, **kwargs)
        if not body:
            return {"status": status}
        try:
            return json.loads(body)
        except (json.JSONDecodeError, UnicodeDecodeError) as err:
            detail = body.decode(errors="replace")[:200]
            raise ApsError(
                f"{method} {url.split('?')[0]} -> HTTP {status}, not JSON ({err}): {detail}"
            ) from err

    def pages(self, url: str, scopes: str = "data:read") -> Iterator[dict]:
        """Data Management paging: follow links.next.href."""
        while url:
            page = self.call("GET", url, scopes=scopes)
            yield from page.get("data", [])
            url = ((page.get("links") or {}).get("next") or {}).get("href")

    # regional routes ---------------------------------------------------
    def md(self, path: str) -> str:
        """Model Derivative URL; pair it with md_headers() so the region is never dropped."""
        if self.region not in MD_REGIONS:
            raise ApsError(
                f"region {self.region} is not supported by Model Derivative in this script "
                f"(use one of {', '.join(sorted(MD_REGIONS))})"
            )
        return "/modelderivative/v2/designdata" + path

    def md_headers(self) -> dict[str, str]:
        """The `region` header on every Model Derivative call (job, manifest, metadata, properties)."""
        return {"region": self.region} if self.region != "US" else {}


# ---------------------------------------------------------------- commands


def cmd_token(client: Client, args: argparse.Namespace) -> Any:
    return {"access_token": client.token(args.scopes), "scope": args.scopes}


def cmd_urn(client: Client, args: argparse.Namespace) -> Any:
    if not args.decode:
        return {"urn": urn_of(args.id)}
    try:
        return {"id": id_of(args.id)}
    except ValueError as err:
        raise ApsError(f"{args.id!r} is not a base64url URN ({err})") from err


def _row(item: dict, *fields: str) -> dict:
    attrs = item.get("attributes", {})
    out = {"id": item.get("id"), "type": item.get("type")}
    for field in fields:
        out[field] = attrs.get(field)
    return out


def cmd_hubs(client: Client, args: argparse.Namespace) -> Any:
    return [_row(h, "name", "region") for h in client.pages("/project/v1/hubs")]


def cmd_projects(client: Client, args: argparse.Namespace) -> Any:
    return [_row(p, "name") for p in client.pages(f"/project/v1/hubs/{quote(args.hub)}/projects")]


def cmd_contents(client: Client, args: argparse.Namespace) -> Any:
    if args.folder:
        url = f"/data/v1/projects/{quote(args.project)}/folders/{quote(args.folder)}/contents"
    else:
        hub = args.hub or _hub_of_project(client, args.project)
        if not hub:
            raise ApsError("pass --hub, or a folder id, to list contents")
        url = f"/project/v1/hubs/{quote(hub)}/projects/{quote(args.project)}/topFolders"
    return [_row(i, "displayName", "lastModifiedTime") for i in client.pages(url)]


def _hub_of_project(client: Client, project: str) -> str | None:
    for hub in client.pages("/project/v1/hubs"):
        for proj in client.pages(f"/project/v1/hubs/{quote(hub['id'])}/projects"):
            if proj["id"] == project:
                return hub["id"]
    return None


def cmd_versions(client: Client, args: argparse.Namespace) -> Any:
    url = f"/data/v1/projects/{quote(args.project)}/items/{quote(args.item)}/versions"
    rows = []
    for v in client.pages(url):
        row = _row(v, "versionNumber", "displayName", "lastModifiedTime")
        deriv = ((v.get("relationships") or {}).get("derivatives") or {}).get("data") or {}
        row["urn"] = deriv.get("id")
        rows.append(row)
    return rows


def _check_existing_bucket(client: Client, bucket: str) -> None:
    """After a 409, make sure the bucket is this app's and in the requested region."""
    try:
        details = client.call("GET", f"/oss/v2/buckets/{quote(bucket)}/details", scopes="bucket:read")
    except ApsError as err:
        if "HTTP 403" in str(err) or "HTTP 404" in str(err):
            raise ApsError(
                f"bucket key {bucket!r} is taken by another app (bucket keys are global); "
                "choose another --bucket"
            ) from err
        raise
    owner = details.get("bucketOwner")
    if client.client_id and owner and owner != client.client_id:
        raise ApsError(f"bucket {bucket!r} belongs to app {owner}, not to this client id")
    region = details.get("region")
    if region and region.upper() != client.region:
        raise ApsError(f"bucket {bucket!r} is in region {region}, not {client.region}; use --region {region}")


def cmd_upload(client: Client, args: argparse.Namespace) -> Any:
    path = Path(args.file)
    if not path.is_file():
        raise ApsError(f"file not found: {path}")
    bucket, key = args.bucket, args.object or path.name
    region = {"x-ads-region": client.region}
    try:
        client.raw(
            "POST",
            "/oss/v2/buckets",
            scopes="bucket:create bucket:read",
            json_body={"bucketKey": bucket, "policyKey": args.policy},
            headers=region,
        )
        print(f"created bucket {bucket} ({args.policy}, {client.region})", file=sys.stderr)
    except ApsError as err:
        if "HTTP 409" not in str(err):  # 409: bucket exists (ours, or taken by another app)
            raise
        _check_existing_bucket(client, bucket)
    size = path.stat().st_size
    parts = max(1, math.ceil(size / PART_SIZE))
    signed_path = f"/oss/v2/buckets/{quote(bucket)}/objects/{quote(key)}/signeds3upload"
    upload_key: str | None = None
    uploaded = 0
    with path.open("rb") as fh:
        while uploaded < parts:
            # URLs come in batches (firstPart/parts), fetched just before use so none expire;
            # later batches name the uploadKey of the first so all parts join one upload
            count = min(URL_BATCH, parts - uploaded)
            query = f"?firstPart={uploaded + 1}&parts={count}&minutesExpiration=60"
            if upload_key:
                query += f"&uploadKey={quote(upload_key)}"
            signed = client.call("GET", signed_path + query, scopes="data:write data:create")
            urls = (signed.get("urls") or [])[:count]
            key_now = signed.get("uploadKey") or upload_key
            if not urls or not key_now or (upload_key and key_now != upload_key):
                raise ApsError(
                    f"signeds3upload returned no usable URLs for parts {uploaded + 1}-{uploaded + count} "
                    f"of {parts} (uploadKey {key_now!r}); nothing was completed"
                )
            upload_key = key_now
            for url in urls:
                chunk = fh.read(PART_SIZE)
                client.raw("PUT", url, data=chunk, headers={"Content-Type": "application/octet-stream"})
                uploaded += 1
                print(f"uploaded part {uploaded}/{parts}", file=sys.stderr)
    if uploaded != parts:  # defensive: never complete an upload with parts missing
        raise ApsError(f"uploaded {uploaded} of {parts} parts; upload not completed")
    done = client.call(
        "POST",
        signed_path,
        scopes="data:write data:create",
        json_body={"uploadKey": upload_key},
    )
    object_id = done.get("objectId") or f"urn:adsk.objects:os.object:{bucket}/{key}"
    return {"objectId": object_id, "urn": urn_of(object_id), "size": size}


def cmd_translate(client: Client, args: argparse.Namespace) -> Any:
    job: dict[str, Any] = {
        "input": {"urn": args.urn},
        "output": {"formats": [{"type": args.output_format, "views": args.views}]},
    }
    if args.root:
        job["input"].update(compressedUrn=True, rootFilename=args.root)
    headers = client.md_headers()
    if args.force:
        headers["x-ads-force"] = "true"
    result = client.call(
        "POST", client.md("/job"), scopes="data:read data:write data:create", json_body=job, headers=headers
    )
    if args.wait:
        return _wait(client, args.urn, args.timeout, fresh=args.force)
    return result


def _wait(client: Client, urn: str, timeout: float, fresh: bool = False) -> dict:
    """Poll the manifest until it is done.

    With ``fresh`` (a forced re-translation) the first reads can still show the *old*
    finished manifest: wait one interval first, and accept a finished status only after
    the job was seen running or after a few polls.
    """
    deadline, delay = time.monotonic() + timeout, 5.0
    seen_running, polls = not fresh, 0
    if fresh:
        client.sleep(delay)
    while True:
        manifest = client.call(
            "GET", client.md(f"/{urn}/manifest"), scopes="data:read", headers=client.md_headers()
        )
        polls += 1
        status = manifest.get("status")
        print(f"manifest: {status} {manifest.get('progress', '')}", file=sys.stderr)
        if status not in DONE:
            seen_running = True
        if (status in DONE and (seen_running or polls >= FRESH_POLLS)) or time.monotonic() > deadline:
            return manifest
        client.sleep(delay)
        delay = min(delay * 1.5, 30)


def cmd_manifest(client: Client, args: argparse.Namespace) -> Any:
    if args.wait:
        return _wait(client, args.urn, args.timeout)
    return client.call(
        "GET", client.md(f"/{args.urn}/manifest"), scopes="data:read", headers=client.md_headers()
    )


def _messages(manifest: dict) -> list[str]:
    out = []
    for deriv in manifest.get("derivatives", []):
        for msg in deriv.get("messages", []) or []:
            text = msg.get("message")
            out.append(f"{msg.get('type')}: {' '.join(text) if isinstance(text, list) else text}")
    return out


def cmd_properties(client: Client, args: argparse.Namespace) -> Any:
    guid = args.guid
    if not guid:
        views = client.call(
            "GET", client.md(f"/{args.urn}/metadata"), scopes="data:read", headers=client.md_headers()
        )["data"]["metadata"]
        if not views:
            raise ApsError("no viewables: translate the model first (aps.py translate URN --wait)")
        guid = next((v["guid"] for v in views if v.get("role") == "3d"), views[0]["guid"])
    url = client.md(f"/{args.urn}/metadata/{guid}/properties") + ("?forceget=true" if args.forceget else "")
    for _ in range(30):
        status, _, body = client.raw("GET", url, scopes="data:read", headers=client.md_headers())
        if status != 202:
            break
        print("properties are being prepared, waiting...", file=sys.stderr)
        client.sleep(10)
    else:
        raise ApsError("properties still not ready; try again later")
    try:
        collection = json.loads(body)["data"]["collection"]
    except (json.JSONDecodeError, UnicodeDecodeError, KeyError, TypeError) as err:
        raise ApsError(f"unexpected properties response: {body.decode(errors='replace')[:200]}") from err
    rows = []
    for obj in collection:
        row = {"objectid": obj.get("objectid"), "name": obj.get("name"), "externalId": obj.get("externalId")}
        for group, props in (obj.get("properties") or {}).items():
            if isinstance(props, dict):
                for name, value in props.items():
                    row[f"{group}/{name}"] = value
        rows.append(row)
    return rows


def cmd_issues(client: Client, args: argparse.Namespace) -> Any:
    project = args.project[2:] if args.project.startswith("b.") else args.project
    rows, offset = [], 0
    while True:
        query = f"?limit=100&offset={offset}" + (
            f"&filter[status]={quote(args.status)}" if args.status else ""
        )
        page = client.call(
            "GET", f"/construction/issues/v1/projects/{project}/issues{query}", scopes="data:read"
        )
        for issue in page.get("results", []):
            rows.append(
                {
                    "displayId": issue.get("displayId"),
                    "title": issue.get("title"),
                    "status": issue.get("status"),
                    "assignedTo": issue.get("assignedTo"),  # an id, not a name
                    "assignedToType": issue.get("assignedToType"),  # user, company or role
                    "dueDate": issue.get("dueDate"),
                    "id": issue.get("id"),
                }
            )
        total = (page.get("pagination") or {}).get("totalResults", 0)
        offset += 100
        if offset >= total or not page.get("results"):
            return rows


def cmd_graphql(client: Client, args: argparse.Namespace) -> Any:
    try:
        is_file = Path(args.query).is_file()
    except (OSError, ValueError):  # e.g. an inline query longer than the OS path limit
        is_file = False
    query = Path(args.query).read_text(encoding="utf-8") if is_file else args.query
    variables: dict[str, Any] = {}
    for pair in args.var or []:
        name, sep, value = pair.partition("=")
        if not sep or not name:
            raise ApsError(f"--var expects NAME=VALUE, got {pair!r}")
        try:  # numbers, booleans, null, lists and objects as JSON; anything else as a string
            variables[name] = json.loads(value)
        except json.JSONDecodeError:
            variables[name] = value
    if args.vars_json:
        try:
            loaded = json.loads(Path(args.vars_json).read_text(encoding="utf-8"))
        except ValueError as err:
            raise ApsError(f"--vars-json {args.vars_json}: not valid JSON ({err})") from err
        if not isinstance(loaded, dict):
            raise ApsError(f"--vars-json {args.vars_json}: expected an object of variables")
        variables.update(loaded)
    headers = {"Region": client.region} if client.region != "US" else {}
    result = client.call(
        "POST",
        "/aec/graphql",
        scopes="data:read",
        json_body={"query": query, "variables": variables},
        headers=headers,
    )
    return result


def _get_report_tail(client: Client, url: str, lines: int = 40) -> str:
    """Signed report URL (S3): fetched without the APS bearer token."""
    _, _, body = client.raw("GET", url)
    return "\n".join(body.decode("utf-8", errors="replace").splitlines()[-lines:])


def cmd_workitem(client: Client, args: argparse.Namespace) -> Any:
    url = f"{args.da_base}/workitems/{quote(args.id)}"
    deadline, delay = time.monotonic() + args.timeout, 5.0
    while True:
        item = client.call("GET", url, scopes="code:all")
        status = item.get("status")
        print(f"workitem {args.id}: {status} {item.get('progress', '')}".rstrip(), file=sys.stderr)
        if not args.wait or status not in DA_RUNNING or time.monotonic() > deadline:
            break
        client.sleep(delay)
        delay = min(delay * 1.5, 30)
    result = {
        "id": item.get("id", args.id),
        "status": status,
        "progress": item.get("progress"),
        "reportUrl": item.get("reportUrl"),
        "stats": item.get("stats"),
    }
    if args.report and item.get("reportUrl"):
        result["report_tail"] = _get_report_tail(client, item["reportUrl"])
    return result


def _webhook_headers(client: Client) -> dict[str, str]:
    return {"x-ads-region": client.region} if client.region != "US" else {}


def _webhook_next_url(next_value: Any) -> str | None:
    """Resolve the Webhooks list `links.next` value.

    The Webhooks API returns a relative path such as ``/hooks?pageState=...`` (or a bare
    base64 pageState), unlike Data Management's absolute ``links.next.href``.
    """
    if isinstance(next_value, dict):
        next_value = next_value.get("href") or next_value.get("pageState") or next_value.get("next")
    if not next_value:
        return None
    value = str(next_value)
    if value.startswith("http"):
        return value
    if value.startswith("/webhooks/v1"):
        return value
    if value.startswith("/"):
        return "/webhooks/v1" + value
    if value.startswith("?"):
        return "/webhooks/v1/hooks" + value
    return "/webhooks/v1/hooks?pageState=" + quote(value)


def cmd_webhooks(client: Client, args: argparse.Namespace) -> Any:
    hooks = (
        f"/webhooks/v1/systems/{quote(args.system)}/events/{quote(args.event)}/hooks"
        if getattr(args, "event", None)
        else None
    )
    if args.action == "list":
        rows, url = [], "/webhooks/v1/hooks"
        while url:
            page = client.call("GET", url, scopes="data:read", headers=_webhook_headers(client))
            for hook in page.get("data", []):
                rows.append(
                    {
                        "hookId": hook.get("hookId"),
                        "system": hook.get("system"),
                        "event": hook.get("event"),
                        "status": hook.get("status"),
                        "callbackUrl": hook.get("callbackUrl"),
                        "scope": json.dumps(hook.get("scope"), ensure_ascii=False),
                    }
                )
            url = _webhook_next_url((page.get("links") or {}).get("next"))
        return rows
    if args.action == "create":
        if not args.callback.lower().startswith("https://"):
            raise ApsError("--callback must be an https:// URL reachable from the internet")
        body: dict[str, Any] = {"callbackUrl": args.callback, "scope": {"folder": args.folder}}
        if args.attribute:
            try:
                body["hookAttribute"] = json.loads(Path(args.attribute).read_text(encoding="utf-8"))
            except json.JSONDecodeError as err:
                raise ApsError(f"--attribute {args.attribute}: not valid JSON ({err})") from err
        # Create Hook requires data:read + data:write (APS Webhooks reference).
        status, headers, _ = client.raw(
            "POST",
            hooks,
            scopes="data:read data:write",
            json_body=body,
            headers=_webhook_headers(client),
        )
        location = {k.lower(): v for k, v in headers.items()}.get("location", "")
        return {
            "status": status,
            "hookId": location.rstrip("/").rsplit("/", 1)[-1] or None,
            "location": location,
        }
    # delete (also requires data:read + data:write)
    status, _, _ = client.raw(
        "DELETE",
        f"{hooks}/{quote(args.hook_id)}",
        scopes="data:read data:write",
        headers=_webhook_headers(client),
    )
    return {"status": status, "deleted": args.hook_id}


def verify_signature(body: bytes, secret: str, signature: str) -> bool:
    """APS webhooks: x-adsk-signature is 'sha1hash=' + hex HMAC-SHA1 of the raw body."""
    expected = "sha1hash=" + hmac.new(secret.encode(), body, hashlib.sha1).hexdigest()
    return hmac.compare_digest(expected, signature.strip())


# ---------------------------------------------------------------- output


def emit(result: Any, fmt: str, output: str | None) -> None:
    stream = open(output, "w", encoding="utf-8", newline="") if output else sys.stdout
    try:
        rows = result if isinstance(result, list) else None
        if fmt == "json" or (rows is None and fmt == "table" and not _flat(result)):
            json.dump(result, stream, indent=2, ensure_ascii=False)
            stream.write("\n")
            return
        rows = rows if rows is not None else [result]
        columns: list[str] = []
        for row in rows:
            columns += [c for c in row if c not in columns]
        if fmt == "csv":
            writer = csv.DictWriter(stream, fieldnames=columns)
            writer.writeheader()
            writer.writerows(rows)
            return
        widths = {c: min(60, max([len(c)] + [len(_cell(r.get(c))) for r in rows])) for c in columns}
        stream.write("  ".join(c.ljust(widths[c]) for c in columns).rstrip() + "\n")
        for row in rows:
            stream.write("  ".join(_cell(row.get(c)).ljust(widths[c]) for c in columns).rstrip() + "\n")
        if not rows:
            stream.write("(none)\n")
    finally:
        if output:
            stream.close()


def _flat(value: Any) -> bool:
    return isinstance(value, dict) and all(not isinstance(v, (dict, list)) for v in value.values())


def _cell(value: Any) -> str:
    return "" if value is None else str(value)


# ---------------------------------------------------------------- CLI


def _common(parser: argparse.ArgumentParser, top: bool) -> None:
    """Shared options, accepted before or after the command name."""

    def default(value: Any) -> Any:
        return value if top else argparse.SUPPRESS

    parser.add_argument(
        "--token", default=default(None), help="access token (default: APS_TOKEN, else 2-legged)"
    )
    parser.add_argument(
        "--region",
        default=default(os.environ.get("APS_REGION", "US")),
        help="data region: US (default), EMEA, AUS, CAN, DEU, IND, JPN, GBR",
    )
    parser.add_argument("--format", choices=["table", "json", "csv"], default=default("table"))
    parser.add_argument("--output", default=default(None), help="write the result to this file")


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    _common(parser, top=True)
    subparsers = parser.add_subparsers(dest="command", required=True)

    class Sub:
        @staticmethod
        def add_parser(name: str, **kwargs: Any) -> argparse.ArgumentParser:
            command = subparsers.add_parser(name, **kwargs)
            _common(command, top=False)
            return command

    sub = Sub()

    p = sub.add_parser("token", help="get a 2-legged token")
    p.add_argument("--scopes", default="data:read", help='space-separated, e.g. "data:read bucket:read"')
    p.set_defaults(func=cmd_token)

    p = sub.add_parser("urn", help="object or version id -> base64url URN (or back with --decode)")
    p.add_argument("id")
    p.add_argument("--decode", action="store_true")
    p.set_defaults(func=cmd_urn)

    sub.add_parser("hubs", help="hubs the token can see").set_defaults(func=cmd_hubs)

    p = sub.add_parser("projects", help="projects in a hub")
    p.add_argument("hub", help="hub id, e.g. b.<account-id>")
    p.set_defaults(func=cmd_projects)

    p = sub.add_parser("contents", help="top folders of a project, or the contents of a folder")
    p.add_argument("project", help="project id, e.g. b.<project-id>")
    p.add_argument("folder", nargs="?", help="folder urn (omit for top folders)")
    p.add_argument("--hub", help="hub id (found automatically when omitted)")
    p.set_defaults(func=cmd_contents)

    p = sub.add_parser("versions", help="versions of an item, with their derivative URNs")
    p.add_argument("project")
    p.add_argument("item", help="item (lineage) urn")
    p.set_defaults(func=cmd_versions)

    p = sub.add_parser("upload", help="upload a file to an OSS bucket (signed S3)")
    p.add_argument("file")
    p.add_argument("--bucket", required=True, help="globally unique, lowercase a-z 0-9 _ - .")
    p.add_argument("--object", help="object key (default: file name)")
    p.add_argument("--policy", choices=["transient", "temporary", "persistent"], default="temporary")
    p.set_defaults(func=cmd_upload)

    for name, func, text in [
        ("translate", cmd_translate, "start a translation job"),
        ("manifest", cmd_manifest, "translation status and derivatives"),
    ]:
        p = sub.add_parser(name, help=text)
        p.add_argument("urn")
        p.add_argument("--wait", action="store_true", help="poll until success, failed or timeout")
        p.add_argument("--timeout", type=float, default=1800, help="seconds to wait (default 1800)")
        if name == "translate":
            p.add_argument("--output-format", default="svf2", help="svf2 (default), svf, ifc, obj, stl, ...")
            p.add_argument("--views", nargs="+", default=["2d", "3d"])
            p.add_argument("--root", help="root file name inside an uploaded zip")
            p.add_argument("--force", action="store_true", help="translate again even if derivatives exist")
        p.set_defaults(func=func)

    p = sub.add_parser("properties", help="properties of every object in a translated model")
    p.add_argument("urn")
    p.add_argument("--guid", help="viewable guid (default: the first 3D view)")
    p.add_argument("--forceget", action="store_true", help="allow responses over 20 MB")
    p.set_defaults(func=cmd_properties)

    p = sub.add_parser("issues", help="Forma/ACC issues of a project")
    p.add_argument("project", help="project id (with or without b.)")
    p.add_argument("--status", help="draft, open, pending, in_progress, in_review, completed, closed, ...")
    p.set_defaults(func=cmd_issues)

    p = sub.add_parser("graphql", help="AEC Data Model GraphQL query (3-legged token)")
    p.add_argument("query", help="a .graphql file or the query text")
    p.add_argument(
        "--var",
        action="append",
        metavar="NAME=VALUE",
        help='query variable (repeatable); VALUE is parsed as JSON when it can be (100, true, "[1,2]")',
    )
    p.add_argument("--vars-json", metavar="FILE", help="JSON file with an object of query variables")
    p.set_defaults(func=cmd_graphql)

    p = sub.add_parser("workitem", help="Design Automation (Automation API) work item status and report")
    p.add_argument("id")
    p.add_argument("--wait", action="store_true", help="poll while pending or inprogress")
    p.add_argument("--timeout", type=float, default=3600, help="seconds to wait (default 3600)")
    p.add_argument("--report", action="store_true", help="also fetch the last 40 lines of reportUrl")
    p.add_argument("--da-base", default=DA_BASE, help=f"Design Automation base path (default {DA_BASE})")
    p.set_defaults(func=cmd_workitem)

    p = sub.add_parser("webhooks", help="list, create or delete webhooks; verify a callback signature")
    hook_sub = p.add_subparsers(dest="action", required=True)
    h = hook_sub.add_parser("list", help="webhooks of this app (2-legged) or user (3-legged)")
    _common(h, top=False)
    h.set_defaults(func=cmd_webhooks)
    for action, text in [("create", "create a webhook on a folder"), ("delete", "delete a webhook")]:
        h = hook_sub.add_parser(action, help=text)
        _common(h, top=False)
        if action == "delete":
            h.add_argument("hook_id")
        h.add_argument("--system", default="data", help="system, default data (Data Management)")
        h.add_argument("--event", required=True, help="e.g. dm.version.added, dm.folder.added")
        if action == "create":
            h.add_argument("--callback", required=True, help="https URL APS posts the event to")
            h.add_argument("--folder", required=True, help="folder URN to watch (scope.folder)")
            h.add_argument("--attribute", help="JSON file with hookAttribute data echoed in each event")
        h.set_defaults(func=cmd_webhooks)
    h = hook_sub.add_parser("verify", help="check x-adsk-signature of a saved callback body (offline)")
    _common(h, top=False)
    h.add_argument("body", help="file with the raw request body, byte for byte")
    h.add_argument(
        "--secret", default=os.environ.get("APS_WEBHOOK_SECRET"), help="secret token (APS_WEBHOOK_SECRET)"
    )
    h.add_argument("--signature", required=True, help="x-adsk-signature header value, sha1hash=...")
    h.set_defaults(func=None)
    return parser


def main(argv: list[str] | None = None, client: Client | None = None) -> int:
    args = build_parser().parse_args(argv)
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    if args.command == "webhooks" and args.action == "verify":
        if not args.secret:
            print("error: --secret or APS_WEBHOOK_SECRET is required", file=sys.stderr)
            return 2
        try:
            body = Path(args.body).read_bytes()
        except OSError as err:
            print(f"error: {err}", file=sys.stderr)
            return 2
        if verify_signature(body, args.secret, args.signature):
            print("signature ok")
            return 0
        print(
            "signature does not match: wrong secret, or the body was changed (use the raw bytes)",
            file=sys.stderr,
        )
        return 1
    if client is None and args.region.upper() not in MD_REGIONS:
        print(
            f"error: region {args.region} is not one of {', '.join(sorted(MD_REGIONS))}",
            file=sys.stderr,
        )
        return 2
    client = client or Client(
        token=args.token or os.environ.get("APS_TOKEN"),
        client_id=os.environ.get("APS_CLIENT_ID"),
        client_secret=os.environ.get("APS_CLIENT_SECRET"),
        region=args.region,
    )
    try:
        result = args.func(client, args)
    except ApsError as err:
        print(f"error: {err}", file=sys.stderr)
        return 2
    except OSError as err:
        print(f"error: {err}", file=sys.stderr)
        return 2

    failed = False
    if (
        args.command in {"translate", "manifest"}
        and isinstance(result, dict)
        and (args.wait or "derivatives" in result)
    ):
        for line in _messages(result):
            print(line, file=sys.stderr)
        failed = args.wait and result.get("status") != "success"
        if args.format == "table":
            result = {"status": result.get("status"), "progress": result.get("progress"), "urn": args.urn}
    if args.command == "workitem" and isinstance(result, dict):
        status = str(result.get("status"))
        failed = status.startswith("failed") or status == "cancelled" or (args.wait and status in DA_RUNNING)
        for line in (result.get("report_tail") or "").splitlines() if failed else []:
            print(f"report: {line}", file=sys.stderr)
    if args.command == "graphql" and isinstance(result, dict) and result.get("errors"):
        for err in result["errors"]:
            print(f"graphql error: {err.get('message')}", file=sys.stderr)
        failed = True
    emit(result, args.format, args.output)
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
