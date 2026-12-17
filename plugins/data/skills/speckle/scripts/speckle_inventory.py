# /// script
# requires-python = ">=3.11"
# dependencies = ["specklepy[bundle]==2026.9.3"]
# ///
"""Inventory a Speckle model version: objects per speckle_type, units, missing properties.

Use it to verify an exchange: compare the counts with the element count in the authoring
tool or the IFC, and check units and properties before anyone builds on the data.

Examples::

    set SPECKLE_TOKEN=...   (or export SPECKLE_TOKEN=... ; never pass the token on the command line)
    uv run scripts/speckle_inventory.py "https://app.speckle.systems/projects/P/models/M@V"
    uv run scripts/speckle_inventory.py "https://app.speckle.systems/projects/P/models/M" --format json
    uv run scripts/speckle_inventory.py --from-json dump.json --format csv

A model URL without ``@version`` takes the latest version. ``--from-json`` reads a legacy
object-graph dump (``operations.serialize`` output or any dict tree with ``speckle_type``),
with no server.

Speckle 2026.9 publishes a version as a **bundle** with no root object: the script loads
it with ``operations.receive3`` (the 2026.9 Python path) and reads its ``Model.objects``.
Versions with a legacy ``referencedObject`` (before 2026.9, not converted by the server)
still load through ``operations.receive``. ``--include-display`` counts viewer meshes in
legacy object trees; bundle geometry is held in relations, not as separate objects.

Counted on the bundle path: every object in the version, and as "elements" the objects
with geometry. The report counts how many elements have no properties (instance or type),
how many have no ``applicationId`` (the authoring tool's id, the only stable key across
sends: ``id`` is a content hash and changes whenever the object changes) and which
``units`` they use.

Tested API: specklepy 2026.9.3 (``client.version.get(version_id, project_id)``,
``operations.receive3(account, project_id, model_id, version_id)``). Pin it; names change
between releases, and the script needs Python 3.11 or newer (the SDK's minimum).

Exit codes: 0 inventory written, 2 bad input (no token, bad URL, server or network error).
"""

from __future__ import annotations

import argparse
import csv
import io
import json
import os
import re
import sys
from collections import Counter
from pathlib import Path
from typing import Any

MODEL_URL = re.compile(
    r"^(?P<scheme>https?)://(?P<host>[^/]+)/projects/(?P<project>[^/]+)/models/(?P<model>[^@/?#]+)"
    r"(?:@(?P<version>[^/?#]+))?"
)
SKIP = {"id", "speckle_type", "applicationId", "totalChildrenCount", "__closure"}


class InputError(Exception):
    """Reported as ``error: ...`` with exit code 2."""


def parse_url(url: str) -> dict[str, str | None]:
    match = MODEL_URL.match(url.strip())
    if not match:
        raise InputError(f"not a Speckle model URL (https://HOST/projects/ID/models/ID[@VERSION]): {url}")
    return match.groupdict()


def members(obj: Any) -> dict[str, Any]:
    """Dynamic members of a specklepy Base or of a plain dict."""
    if isinstance(obj, dict):
        return obj
    names = obj.get_member_names() if hasattr(obj, "get_member_names") else []
    return {name: getattr(obj, name, None) for name in names}


def is_object(value: Any) -> bool:
    return hasattr(value, "get_member_names") or (isinstance(value, dict) and "speckle_type" in value)


def walk(root: Any, include_display: bool = False, limit: int = 2_000_000):
    """Yield (object, members) depth first; iterative, so deep trees do not hit the recursion limit."""
    stack, seen = [root], 0
    while stack:
        obj = stack.pop()
        data = members(obj)
        yield obj, data
        seen += 1
        if seen >= limit:
            raise InputError(f"more than {limit} objects; stopped")
        for name, value in data.items():
            if name in SKIP or (name in ("displayValue", "@displayValue") and not include_display):
                continue
            children = value if isinstance(value, list) else [value]
            stack.extend(child for child in children if is_object(child))


def inventory_model(model: Any, include_display: bool = False) -> dict:
    """Inventory a 2026.9 bundle Model: objects, geometry relations, properties, units."""
    del include_display  # bundle geometry is held in relations, not as objects
    types: Counter[str] = Counter()
    units: Counter[str] = Counter()
    elements = no_props = no_app_id = 0
    examples: list[str] = []
    for obj in model.objects:
        types[str(obj["speckle_type"] or "?")] += 1
        if not obj.geometries:
            continue
        elements += 1
        unit = obj["units"] or getattr(model, "units", None)
        if unit:
            units[str(unit)] += 1
        if not (obj.properties or obj.type_properties):
            no_props += 1
            if len(examples) < 5:
                examples.append(str(obj.application_id or "?"))
        if not obj.application_id:
            no_app_id += 1
    return {
        "objects": sum(types.values()),
        "by_speckle_type": dict(types.most_common()),
        "elements_with_display": elements,
        "elements_without_properties": no_props,
        "elements_without_application_id": no_app_id,
        "examples_without_properties": examples,
        "units": dict(units.most_common()),
    }


def inventory(root: Any, include_display: bool = False) -> dict:
    """Inventory a bundle Model or a legacy Base/dict object tree."""
    if hasattr(root, "objects") and hasattr(root, "bundle"):
        return inventory_model(root, include_display)
    types: Counter[str] = Counter()
    units: Counter[str] = Counter()
    elements = no_props = no_app_id = 0
    examples: list[str] = []
    for _obj, data in walk(root, include_display):
        types[str(data.get("speckle_type") or getattr(_obj, "speckle_type", "?"))] += 1
        display = data.get("displayValue", data.get("@displayValue"))
        if not display:
            continue
        elements += 1
        if data.get("units"):
            units[str(data["units"])] += 1
        if not (data.get("properties") or data.get("parameters")):
            no_props += 1
            if len(examples) < 5:
                examples.append(str(data.get("applicationId") or data.get("id") or "?"))
        if not data.get("applicationId"):
            no_app_id += 1
    return {
        "objects": sum(types.values()),
        "by_speckle_type": dict(types.most_common()),
        "elements_with_display": elements,
        "elements_without_properties": no_props,
        "elements_without_application_id": no_app_id,
        "examples_without_properties": examples,
        "units": dict(units.most_common()),
    }


def receive(url: str, token: str):
    """Load a model version: a 2026.9 bundle with receive3, or a legacy object graph."""
    from specklepy.api import operations
    from specklepy.api.client import SpeckleClient
    from specklepy.api.credentials import get_account_from_token
    from specklepy.transports.server import ServerTransport

    parts = parse_url(url)
    client = SpeckleClient(host=parts["host"], use_ssl=parts["scheme"] == "https")
    client.authenticate_with_token(token)
    project, model_id = parts["project"], parts["model"]
    version_id = parts["version"]
    if not version_id:
        latest = client.version.get_versions(model_id, project, limit=1).items
        if not latest:
            raise InputError(f"model {model_id} has no versions")
        version_id = latest[0].id
    version = client.version.get(version_id, project)
    reference = version.referenced_object or ""
    info = {
        "project": project,
        "model": model_id,
        "version": version_id,
        "source_application": version.source_application,
        "created_at": str(version.created_at),
    }
    if reference.startswith("bundle."):
        # 2026.9 versions have no root object: load the bundle as a Model.
        server_url = f"{parts['scheme']}://{parts['host']}"
        account = get_account_from_token(token, server_url)
        root = operations.receive3(account, project, model_id, version_id, mark_received=False)
    else:
        if not reference:
            raise InputError(f"version {version_id} has no referenced object")
        transport = ServerTransport(stream_id=project, client=client)
        root = operations.receive(reference, transport)
    return root, info


def render(result: dict, fmt: str) -> str:
    if fmt == "json":
        return json.dumps(result, indent=2, default=str)
    if fmt == "csv":
        buffer = io.StringIO()
        writer = csv.writer(buffer, lineterminator="\n")
        writer.writerow(["speckle_type", "count"])
        writer.writerows(result["by_speckle_type"].items())
        return buffer.getvalue()
    lines = [f"{k}: {v}" for k, v in (result.get("version_info") or {}).items()]
    lines += [
        f"objects: {result['objects']} (elements with displayValue: {result['elements_with_display']})",
        f"elements without properties: {result['elements_without_properties']}"
        + (
            f"  e.g. {', '.join(result['examples_without_properties'])}"
            if result["examples_without_properties"]
            else ""
        ),
        f"elements without applicationId: {result['elements_without_application_id']}",
        f"units: {', '.join(f'{u} ({n})' for u, n in result['units'].items()) or 'none'}",
        "",
    ]
    width = max((len(t) for t in result["by_speckle_type"]), default=10)
    lines += [f"  {t:<{width}}  {n:>7}" for t, n in result["by_speckle_type"].items()]
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description=__doc__.splitlines()[0],
        epilog="Token: environment variable SPECKLE_TOKEN. Exit codes: 0 done, 2 bad input.",
    )
    parser.add_argument("url", nargs="?", help="model URL: https://HOST/projects/ID/models/ID[@VERSION]")
    parser.add_argument(
        "--from-json", type=Path, help="read a legacy saved Base object tree instead of a server"
    )
    parser.add_argument(
        "--include-display",
        action="store_true",
        help="also count displayValue meshes in legacy object trees (bundle geometry is not objects)",
    )
    parser.add_argument("--format", choices=["table", "json", "csv"], default="table")
    args = parser.parse_args(argv)
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    root: Any = None
    try:
        if args.from_json:
            if not args.from_json.is_file():
                raise InputError(f"{args.from_json} not found")
            raw = args.from_json.read_bytes()
            text = (
                raw.decode("utf-16")
                if raw.startswith((b"\xff\xfe", b"\xfe\xff"))
                else raw.decode("utf-8-sig")
            )
            root, info = json.loads(text), {"source": args.from_json.name}
        elif args.url:
            token = os.environ.get("SPECKLE_TOKEN")
            if not token:
                raise InputError("set the SPECKLE_TOKEN environment variable (a personal access token)")
            parse_url(args.url)
            root, info = receive(args.url, token)
        else:
            raise InputError("give a model URL or --from-json FILE")
        result = {"version_info": info, **inventory(root, args.include_display)}
    except InputError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    except (json.JSONDecodeError, UnicodeDecodeError) as exc:
        print(f"error: cannot read {args.from_json}: {exc}", file=sys.stderr)
        return 2
    except Exception as exc:  # specklepy raises GraphQL, transport and auth errors
        print(f"error: {type(exc).__name__}: {str(exc).splitlines()[0] if str(exc) else ''}", file=sys.stderr)
        return 2
    finally:
        close = getattr(root, "close", None)  # a received bundle Model owns temporary files
        if callable(close):
            close()
    if result["objects"] and not result["elements_with_display"]:
        print("warning: no element has geometry/displayValue; is this the model root?", file=sys.stderr)
    print(render(result, args.format))
    return 0


if __name__ == "__main__":
    sys.exit(main())
