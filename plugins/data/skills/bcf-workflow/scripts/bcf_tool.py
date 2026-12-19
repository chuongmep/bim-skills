# /// script
# requires-python = ">=3.10"
# dependencies = []
# ///
"""Create, list and convert BCF issue files (BIM Collaboration Format).

Writes BCF 2.1 (the version every major tool imports). Reads BCF 2.1 and 3.0.
Standard library only.

Subcommands::

    from-issues  issues JSON (bim-skills/issues@1) -> .bcf (one topic per issue,
                 one viewpoint selecting the issue's elements, camera aimed at its location)
    list         print the topics of a .bcf
    to-issues    .bcf -> issues JSON
    validate     check a .bcf before sending: bcf.version, required topic, comment and
                 viewpoint fields, GUIDs, viewpoint files; with ``--extensions`` also the
                 TopicType, TopicStatus, Priority and Labels against the project's lists

Examples::

    uv run scripts/bcf_tool.py from-issues triaged.json -o round-03.bcf --project P001 \\
        --author "coordinator@example.com"
    uv run scripts/bcf_tool.py list clashes.bcf
    uv run scripts/bcf_tool.py to-issues returned.bcf -o returned.json
    uv run scripts/bcf_tool.py validate round-03.bcf --extensions extensions.xsd

Topic GUIDs are UUID5 of (project, issue key). The key is ``data.key`` (stable across
runs, written by clash-detection, clash-triage and qaqc-report); without it the tool falls
back to ``source:id`` and warns, because ids such as ``CL-0001`` are renumbered every run.

Unknown ``status``, ``severity`` or ``category`` values are written as Open, Normal and
Issue with a warning per issue. ``validate`` is a structural check written from the BCF 2.1
and 3.0 schemas; it does not run the official XSD.

Exit codes: 0 success (validate: no problems), 1 validate found problems, 2 bad input
(missing or unreadable file, not issues JSON, an issue missing its title, malformed
elements/location/labels/data, or two issues with the same key).
"""

from __future__ import annotations

import argparse
import json
import math
import re
import sys
import uuid
import zipfile
from datetime import datetime, timezone
from pathlib import Path
from xml.etree import ElementTree as ET

STATUS_TO_BCF = {"open": "Open", "in-progress": "In Progress", "resolved": "Resolved", "closed": "Closed"}
SEVERITY_TO_PRIORITY = {"critical": "Critical", "major": "Major", "minor": "Minor", "info": "Normal"}
CATEGORY_TO_TYPE = {
    "clash": "Clash",
    "data": "Issue",
    "naming": "Issue",
    "geometry": "Issue",
    "classification": "Issue",
    "model-health": "Issue",
    "other": "Comment",
}
XSI = "http://www.w3.org/2001/XMLSchema-instance"


def read_text(path: Path) -> str:
    """UTF-8 (with or without BOM), UTF-16 with BOM, else cp1252."""
    raw = path.read_bytes()
    if raw.startswith((b"\xff\xfe", b"\xfe\xff")):
        return raw.decode("utf-16")
    try:
        return raw.decode("utf-8-sig")
    except UnicodeDecodeError:
        return raw.decode("cp1252")


def _now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def _sub(parent: ET.Element, tag: str, text: str | None = None, **attrs: str) -> ET.Element:
    element = ET.SubElement(parent, tag, {k: v for k, v in attrs.items() if v is not None})
    if text is not None:
        element.text = str(text)
    return element


def _xml(root: ET.Element) -> bytes:
    ET.indent(root)
    return ET.tostring(root, encoding="utf-8", xml_declaration=True)


CAMERA_OFFSET = (-4.0, -4.0, 3.0)  # eye relative to the issue location, metres
CAMERA_DISTANCE = math.sqrt(sum(o * o for o in CAMERA_OFFSET))
# "key: ..." as from-issues writes it: on its own last line (may hold spaces), or one word when
# another tool joined the lines. Free text such as "Door key: missing in room 3" is not a key.
KEY_LINE = re.compile(r"(?:(?:\A|\n)\s*key: ([^\n]+?)|\n*key: (\S+))\s*\Z")


def issue_key(issue: dict, source: str) -> tuple[str | None, bool]:
    """(key, stable). ``data.key`` is stable across runs; ``source:id`` is not."""
    key = (issue.get("data") or {}).get("key")
    if key:
        return str(key), True
    if issue.get("id"):
        return f"{source}:{issue['id']}", False
    return None, False


def topic_guid(project: str, key: str | None) -> str:
    """Same project and key -> same topic GUID, so a re-export updates the topic."""
    if not key:
        return str(uuid.uuid4())
    namespace = uuid.uuid5(uuid.NAMESPACE_URL, f"bim-skills:project:{project}")
    return str(uuid.uuid5(namespace, key))


# --------------------------------------------------------------------------- writing
def markup_xml(
    issue: dict,
    index: int,
    author: str,
    models: list[str],
    topic_guid: str,
    viewpoint_guid: str,
    key: str | None = None,
) -> bytes:
    markup = ET.Element("Markup", {"xmlns:xsi": XSI})
    header = _sub(markup, "Header")
    for model in models:
        file_el = _sub(header, "File", isExternal="true")
        _sub(file_el, "Filename", Path(model).name)
    topic = _sub(
        markup,
        "Topic",
        Guid=topic_guid,
        TopicType=CATEGORY_TO_TYPE.get(issue.get("category") or "other", "Issue"),
        TopicStatus=STATUS_TO_BCF.get(issue.get("status", "open"), "Open"),
    )
    _sub(topic, "Title", (issue.get("title") or issue.get("id") or "Issue")[:255])
    _sub(topic, "Priority", SEVERITY_TO_PRIORITY.get(issue.get("severity", "minor"), "Normal"))
    _sub(topic, "Index", str(index))
    for label in [issue.get("category"), *issue.get("labels", [])]:
        if label:
            _sub(topic, "Labels", label)
    _sub(topic, "CreationDate", issue.get("created") or _now())
    _sub(topic, "CreationAuthor", author)
    if issue.get("assigned_to"):
        _sub(topic, "AssignedTo", issue["assigned_to"])
    description = issue.get("description") or ""
    if issue.get("id"):
        description = f"[{issue['id']}] {description}".strip()
    if key:  # lets to-issues recover the key, so a returned BCF matches the tracker
        description = f"{description}\n\nkey: {key}".strip()
    _sub(topic, "Description", description)
    # Comments carried in the issue (from to-issues, or added by a tracker) go back into BCF,
    # so a round trip keeps the discussion. Their GUIDs come from their content: stable.
    for comment in (issue.get("data") or {}).get("comments") or []:
        if not isinstance(comment, dict):
            continue
        text = comment.get("text") or comment.get("comment")
        if not text:
            continue
        date = comment.get("date") or _now()
        who = comment.get("author") or author
        seed = f"{topic_guid}:comment:{date}:{who}:{text}"
        comment_el = _sub(markup, "Comment", Guid=str(uuid.uuid5(uuid.NAMESPACE_URL, seed)))
        _sub(comment_el, "Date", date)
        _sub(comment_el, "Author", who)
        _sub(comment_el, "Comment", str(text))
    viewpoints = _sub(markup, "Viewpoints", Guid=viewpoint_guid)
    _sub(viewpoints, "Viewpoint", "viewpoint.bcfv")
    return _xml(markup)


def viewpoint_xml(issue: dict, viewpoint_guid: str) -> bytes:
    info = ET.Element("VisualizationInfo", {"Guid": viewpoint_guid, "xmlns:xsi": XSI})
    components = _sub(info, "Components")
    guids = [e["guid"] for e in issue.get("elements", []) if e.get("guid")]
    if guids:
        selection = _sub(components, "Selection")
        for guid in guids:
            _sub(selection, "Component", IfcGuid=guid)
    _sub(components, "Visibility", DefaultVisibility="true")
    location = issue.get("location")
    if location and len(location) == 3:
        # Look at the issue from 6.4 m away, from above and to the south-west.
        eye = [location[i] + CAMERA_OFFSET[i] for i in range(3)]
        direction = [-o / CAMERA_DISTANCE for o in CAMERA_OFFSET]
        camera = _sub(info, "PerspectiveCamera")
        for tag, vec in (
            ("CameraViewPoint", eye),
            ("CameraDirection", direction),
            ("CameraUpVector", (0, 0, 1)),
        ):
            node = _sub(camera, tag)
            for axis, val in zip("XYZ", vec, strict=True):
                _sub(node, axis, f"{val:.6f}")
        _sub(camera, "FieldOfView", "60")
    return _xml(info)


def validate_issues(issues: object, models: object) -> None:
    """Enforce the documented minimum: title, and well-formed optional fields."""
    if not isinstance(issues, list):
        raise ValueError("'issues' must be a list")
    if not isinstance(models, list) or not all(isinstance(m, str) for m in models):
        raise ValueError("'models' must be a list of file names")
    for n, issue in enumerate(issues, start=1):
        where = f"issue {n}"
        if not isinstance(issue, dict):
            raise ValueError(f"{where}: must be an object")
        title = issue.get("title")
        if not isinstance(title, str) or not title.strip():
            raise ValueError(f"{where}: needs a non-empty 'title'")
        label = f"{where} ({title[:40]!r})"
        ident = issue.get("id")
        if ident is not None and not isinstance(ident, str):
            raise ValueError(f"{label}: 'id' must be a string")
        data = issue.get("data")
        if data is not None and not isinstance(data, dict):
            raise ValueError(f"{label}: 'data' must be an object")
        for field in ("status", "severity", "category"):
            value = issue.get(field)
            if value is not None and not isinstance(value, str):
                raise ValueError(f"{label}: '{field}' must be a string")
        labels = issue.get("labels")
        if labels is not None and (
            not isinstance(labels, list) or not all(isinstance(x, str) for x in labels)
        ):
            raise ValueError(f"{label}: 'labels' must be a list of strings")
        elements = issue.get("elements")
        if elements is not None:
            if not isinstance(elements, list):
                raise ValueError(f"{label}: 'elements' must be a list")
            for element in elements:
                if not isinstance(element, dict):
                    raise ValueError(f"{label}: every element must be an object with a 'guid'")
                guid = element.get("guid")
                if not isinstance(guid, str) or not guid.strip():
                    raise ValueError(f"{label}: every element needs a non-empty 'guid'")
        location = issue.get("location")
        if location is not None and (
            not isinstance(location, (list, tuple))
            or len(location) != 3
            or not all(isinstance(v, (int, float)) and not isinstance(v, bool) for v in location)
        ):
            raise ValueError(f"{label}: 'location' must be [x, y, z] in metres")


def from_issues(document: dict, output: Path, author: str, project_code: str = "") -> int:
    if not isinstance(document, dict) or document.get("schema") != "bim-skills/issues@1":
        raise ValueError("input is not bim-skills/issues@1 JSON (see docs/conventions.md)")
    issues = document.get("issues", [])
    models = document.get("models", [])
    validate_issues(issues, models)
    source = str(document.get("source") or "bim-skills")
    keyed = [(issue, *issue_key(issue, source)) for issue in issues]
    keys = [k for _, k, _ in keyed if k]
    duplicates = sorted({k for k in keys if keys.count(k) > 1})
    if duplicates:
        # Equal keys map to the same topic GUID (folder), so one topic would silently replace the other.
        raise ValueError(f"duplicate issue key(s): {', '.join(map(str, duplicates))}")
    for issue in issues:
        label = issue.get("id") or issue.get("title") or "?"
        for field, mapping, fallback in (
            ("status", STATUS_TO_BCF, "Open"),
            ("severity", SEVERITY_TO_PRIORITY, "Normal"),
            ("category", CATEGORY_TO_TYPE, "Issue"),
        ):
            value = issue.get(field)
            if value is not None and value not in mapping:
                print(
                    f"warning: issue {label}: {field} {value!r} is not an issues@1 value; "
                    f"written as {fallback}",
                    file=sys.stderr,
                )
    unstable = [str(issue.get("id")) for issue, k, stable in keyed if k and not stable]
    if unstable:
        print(
            f"warning: {len(unstable)} issue(s) have no data.key (e.g. {unstable[0]}); their topic "
            "GUIDs come from source and id, which are renumbered every run, so a later round can "
            "overwrite an unrelated topic",
            file=sys.stderr,
        )
    unanchored = [str(issue.get("title") or "?") for issue, k, _ in keyed if not k]
    if unanchored:
        print(
            f"warning: {len(unanchored)} issue(s) have neither data.key nor id (e.g. "
            f"{unanchored[0]!r}); their topic GUIDs are random, so a later round cannot match them",
            file=sys.stderr,
        )
    output.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(output, "w", zipfile.ZIP_DEFLATED) as bcf:
        version = ET.Element("Version", {"VersionId": "2.1", "xmlns:xsi": XSI})
        _sub(version, "DetailedVersion", "2.1")
        bcf.writestr("bcf.version", _xml(version))
        project = ET.Element("ProjectExtension", {"xmlns:xsi": XSI})
        project_seed = f"bim-skills:project:{project_code}" if project_code else ";".join(models)
        project_el = _sub(project, "Project", ProjectId=str(uuid.uuid5(uuid.NAMESPACE_URL, project_seed)))
        _sub(project_el, "Name", project_code or document.get("source", "bim-skills"))
        _sub(project, "ExtensionSchema", "")
        bcf.writestr("project.bcfp", _xml(project))
        for index, (issue, key, stable) in enumerate(keyed, start=1):
            guid = topic_guid(project_code, key)
            viewpoint_guid = str(uuid.uuid5(uuid.NAMESPACE_URL, guid + ":vp"))
            markup = markup_xml(issue, index, author, models, guid, viewpoint_guid, key if stable else None)
            bcf.writestr(f"{guid}/markup.bcf", markup)
            bcf.writestr(f"{guid}/viewpoint.bcfv", viewpoint_xml(issue, viewpoint_guid))
    return len(issues)


# --------------------------------------------------------------------------- reading
def _local(tag: str) -> str:
    return tag.rsplit("}", 1)[-1]


def _find(parent: ET.Element | None, name: str) -> ET.Element | None:
    if parent is None:
        return None
    return next((child for child in parent if _local(child.tag) == name), None)


def _text(parent: ET.Element | None, name: str) -> str | None:
    node = _find(parent, name)
    return node.text if node is not None else None


def read_topics(path: Path) -> list[dict]:
    topics = []
    with zipfile.ZipFile(path) as bcf:
        names = bcf.namelist()
        for name in sorted(n for n in names if n.endswith("markup.bcf")):
            markup = ET.fromstring(bcf.read(name))
            topic = _find(markup, "Topic")
            if topic is None:
                continue
            folder = name.rsplit("/", 1)[0]
            labels = [
                c.text
                for c in topic.iter()
                if _local(c.tag) == "Label" or _local(c.tag) == "Labels"
                if c.text and c.text.strip()
            ]
            guids: list[str] = []
            location = None
            for vp_name in (n for n in names if n.startswith(folder + "/") and n.endswith(".bcfv")):
                viewpoint = ET.fromstring(bcf.read(vp_name))
                guids += [
                    c.get("IfcGuid")
                    for c in viewpoint.iter()
                    if _local(c.tag) == "Component" and c.get("IfcGuid")
                ]
                location = location or camera_target(viewpoint)
            comments = [
                {"author": _text(c, "Author"), "date": _text(c, "Date"), "text": _text(c, "Comment")}
                for c in markup.iter()
                if _local(c.tag) == "Comment" and _find(c, "Comment") is not None
            ]
            topics.append(
                {
                    "guid": topic.get("Guid"),
                    "type": topic.get("TopicType"),
                    "status": topic.get("TopicStatus"),
                    "title": _text(topic, "Title"),
                    "priority": _text(topic, "Priority"),
                    "index": _text(topic, "Index"),
                    "labels": labels,
                    "assigned_to": _text(topic, "AssignedTo"),
                    "created": _text(topic, "CreationDate"),
                    "author": _text(topic, "CreationAuthor"),
                    "description": _text(topic, "Description"),
                    "elements": sorted(set(guids)),
                    "location": location,
                    "comments": comments,
                }
            )
    topics.sort(key=lambda t: (int(t["index"]) if (t["index"] or "").isdigit() else 10**9, t["title"] or ""))
    return topics


def camera_target(viewpoint: ET.Element) -> list[float] | None:
    """The point a perspective camera looks at, CAMERA_DISTANCE ahead of the eye.

    Exact for viewpoints this tool wrote; for others it is only a point in front of the
    camera, which is still a useful location to zoom to.
    """
    camera = next((c for c in viewpoint.iter() if _local(c.tag) == "PerspectiveCamera"), None)
    if camera is None:
        return None
    try:
        eye = [float(_text(_find(camera, "CameraViewPoint"), a) or "") for a in "XYZ"]
        look = [float(_text(_find(camera, "CameraDirection"), a) or "") for a in "XYZ"]
    except ValueError:
        return None
    norm = math.sqrt(sum(v * v for v in look)) or 1.0
    return [round(e + CAMERA_DISTANCE * v / norm, 4) for e, v in zip(eye, look, strict=True)]


ID_PREFIX = re.compile(r"^\[([^\]]+)\]\s*")


def to_issues(topics: list[dict], source: Path) -> dict:
    status_back = {v.lower(): k for k, v in STATUS_TO_BCF.items()}
    priority_back = {v.lower(): k for k, v in SEVERITY_TO_PRIORITY.items()}
    issues = []
    for topic in topics:
        category = next((label for label in topic["labels"] if label in CATEGORY_TO_TYPE), None)
        description = topic["description"] or ""
        key_match = KEY_LINE.search(description)  # from-issues appends "key: <key>"
        if key_match:
            description = description[: key_match.start()]
        match = ID_PREFIX.match(description)  # from-issues stores the original id as "[ID] ..."
        data = {"bcf_guid": topic["guid"], "bcf_status": topic["status"], "comments": topic["comments"]}
        if key_match:
            data["key"] = key_match.group(1) or key_match.group(2)
        issues.append(
            {
                "id": match.group(1) if match else topic["guid"],
                "title": topic["title"],
                "description": description[match.end() :] if match else description,
                "category": category or ("clash" if (topic["type"] or "").lower() == "clash" else "other"),
                "severity": priority_back.get((topic["priority"] or "").lower(), "minor"),
                "status": status_back.get((topic["status"] or "").lower(), "open"),
                "location": topic.get("location"),
                "elements": [{"guid": g} for g in topic["elements"]],
                "labels": [label for label in topic["labels"] if label != category],
                "assigned_to": topic["assigned_to"],
                "data": data,
            }
        )
    return {
        "schema": "bim-skills/issues@1",
        "source": f"bcf:{source.name}",
        "generated": _now(),
        "models": [],
        "issues": issues,
    }


# --------------------------------------------------------------------------- validate
GUID = re.compile(r"^[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}$")
EXTENSION_FIELDS = {
    "TopicType": "TopicType",
    "TopicStatus": "TopicStatus",
    "Priority": "Priority",
    "TopicLabel": "Labels",
    "Labels": "Labels",
}


def read_extensions(path: Path) -> dict[str, set[str]]:
    """Allowed values from a BCF 2.1 extensions.xsd or a BCF 3.0 extensions.xml."""
    root = ET.fromstring(path.read_bytes())
    allowed: dict[str, set[str]] = {}
    if _local(root.tag) == "schema":  # 2.1: xs:simpleType name="TopicType" > xs:enumeration
        for simple in (e for e in root.iter() if _local(e.tag) == "simpleType"):
            field = EXTENSION_FIELDS.get(simple.get("name") or "")
            if field:
                allowed.setdefault(field, set()).update(
                    e.get("value") for e in simple.iter() if _local(e.tag) == "enumeration" and e.get("value")
                )
    else:  # 3.0: <Extensions><TopicTypes><TopicType>Issue</TopicType>...
        for group, field in (
            ("TopicTypes", "TopicType"),
            ("TopicStatuses", "TopicStatus"),
            ("Priorities", "Priority"),
            ("TopicLabels", "Labels"),
        ):
            node = _find(root, group)
            if node is not None:
                allowed[field] = {(c.text or "").strip() for c in node if (c.text or "").strip()}
    return allowed


def validate_bcf(path: Path, extensions: dict[str, set[str]] | None = None) -> list[str]:
    problems: list[str] = []
    with zipfile.ZipFile(path) as bcf:
        names = set(bcf.namelist())
        if "bcf.version" not in names:
            problems.append("bcf.version: missing (required in BCF 2.1 and 3.0)")
        else:
            version = ET.fromstring(bcf.read("bcf.version"))
            if (version.get("VersionId") or "") not in ("2.1", "3.0"):
                problems.append(f"bcf.version: VersionId {version.get('VersionId')!r} is not 2.1 or 3.0")
        markups = sorted(n for n in names if n.endswith("/markup.bcf"))
        if not markups:
            problems.append("no topic folder with a markup.bcf")
        for name in markups:
            folder = name.rsplit("/", 1)[0]
            where = f"{folder}/markup.bcf"
            markup = ET.fromstring(bcf.read(name))
            topic = _find(markup, "Topic")
            if topic is None:
                problems.append(f"{where}: no Topic")
                continue
            guid = topic.get("Guid") or ""
            if not GUID.match(guid):
                problems.append(f"{where}: Topic Guid {guid!r} is not a GUID")
            elif guid.lower() != folder.rsplit("/", 1)[-1].lower():
                problems.append(f"{where}: folder name differs from Topic Guid {guid}")
            for field in ("Title", "CreationDate", "CreationAuthor"):
                if not (_text(topic, field) or "").strip():
                    problems.append(f"{where}: Topic has no {field}")
            # BCF 3.0 holds comments and viewpoints under Topic; 2.1 under Markup
            holder = topic if _find(topic, "Comments") is not None else markup
            comments = [c for c in holder.iter() if _local(c.tag) == "Comment" and c.get("Guid")]
            for comment in comments:
                for field in ("Date", "Author", "Comment"):
                    if not (_text(comment, field) or "").strip():
                        problems.append(f"{where}: comment {comment.get('Guid')} has no {field}")
            for vp in (v for v in markup.iter() if _local(v.tag) in ("Viewpoints", "ViewPoint")):
                file_name = _text(vp, "Viewpoint")
                if file_name and f"{folder}/{file_name}" not in names:
                    problems.append(f"{where}: viewpoint file {file_name} is missing")
            if extensions:
                checks = [
                    ("TopicType", topic.get("TopicType")),
                    ("TopicStatus", topic.get("TopicStatus")),
                    ("Priority", _text(topic, "Priority")),
                ]
                checks += [("Labels", c.text) for c in topic.iter() if _local(c.tag) in ("Labels", "Label")]
                for field, value in checks:
                    if value and field in extensions and value not in extensions[field]:
                        problems.append(f"{where}: {field} {value!r} is not in the project's extensions")
    return problems


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = parser.add_subparsers(dest="command", required=True)
    p_from = sub.add_parser("from-issues", help="issues JSON -> BCF 2.1")
    p_from.add_argument("issues", type=Path)
    p_from.add_argument("-o", "--output", type=Path, required=True)
    p_from.add_argument(
        "--author", default="bim-skills", help="CreationAuthor (an e-mail address is customary)"
    )
    p_from.add_argument(
        "--project",
        default="",
        help="project code mixed into every topic GUID, so equal keys in two projects never collide",
    )
    p_list = sub.add_parser("list", help="list the topics of a BCF file")
    p_list.add_argument("bcf", type=Path)
    p_list.add_argument("--format", choices=["table", "json"], default="table")
    p_to = sub.add_parser("to-issues", help="BCF -> issues JSON")
    p_to.add_argument("bcf", type=Path)
    p_to.add_argument("-o", "--output", type=Path)
    p_val = sub.add_parser("validate", help="structural check of a BCF before sending (exit 1 on problems)")
    p_val.add_argument("bcf", type=Path)
    p_val.add_argument(
        "--extensions", type=Path, help="the receiving project's extensions.xsd (2.1) or extensions.xml (3.0)"
    )
    args = parser.parse_args(argv)
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")

    source = args.issues if args.command == "from-issues" else args.bcf
    if not source.is_file():
        print(f"error: {source} not found", file=sys.stderr)
        return 2
    try:
        if args.command == "from-issues":
            document = json.loads(read_text(source))
            count = from_issues(document, args.output, args.author, args.project)
            print(f"wrote {args.output}: {count} topic(s), BCF 2.1", file=sys.stderr)
            return 0
        if args.command == "validate":
            extensions = read_extensions(args.extensions) if args.extensions else None
            if args.extensions and not extensions:
                print(
                    f"warning: no TopicType/TopicStatus/Priority/Labels lists in {args.extensions}",
                    file=sys.stderr,
                )
            problems = validate_bcf(source, extensions)
            for problem in problems:
                print(problem)
            print(f"{len(problems)} problem(s) in {source.name}", file=sys.stderr)
            return 1 if problems else 0
        topics = read_topics(source)
    except (zipfile.BadZipFile, ET.ParseError, json.JSONDecodeError, KeyError, ValueError, OSError) as exc:
        print(f"error: cannot read {source}: {exc}", file=sys.stderr)
        return 2

    if args.command == "to-issues":
        text = json.dumps(to_issues(topics, source), indent=2)
        if args.output:
            args.output.parent.mkdir(parents=True, exist_ok=True)
            args.output.write_text(text + "\n", encoding="utf-8")
            print(f"wrote {args.output}: {len(topics)} issue(s)", file=sys.stderr)
        else:
            print(text)
        return 0
    if args.format == "json":
        print(json.dumps(topics, indent=2))
        return 0
    for topic in topics:
        print(
            f"{topic['index'] or '-':>4}  {topic['status'] or '':<12} {topic['priority'] or '':<9} "
            f"{topic['title']}  ({len(topic['elements'])} element(s), {len(topic['comments'])} comment(s))"
        )
    print(f"\n{len(topics)} topic(s)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
