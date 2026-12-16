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

Examples::

    uv run scripts/bcf_tool.py from-issues clashes.json -o clashes.bcf --author "coordinator@example.com"
    uv run scripts/bcf_tool.py list clashes.bcf
    uv run scripts/bcf_tool.py to-issues returned.bcf -o returned.json

Exit codes: 0 success, 2 bad input (missing or unreadable file, duplicate issue ids).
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


def _guid(issue_id: str | None) -> str:
    """Stable topic GUID per issue id: re-exporting the same issues updates topics, not duplicates."""
    return str(uuid.uuid5(uuid.NAMESPACE_URL, f"bim-skills:{issue_id}")) if issue_id else str(uuid.uuid4())


# --------------------------------------------------------------------------- writing
def markup_xml(
    issue: dict, index: int, author: str, models: list[str], topic_guid: str, viewpoint_guid: str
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
        TopicType=CATEGORY_TO_TYPE.get(issue.get("category", "other"), "Issue"),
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
    _sub(topic, "Description", description)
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
        # Look at the issue from 6 m away, from above and to the south-west.
        offset = (-4.0, -4.0, 3.0)
        eye = [location[i] + offset[i] for i in range(3)]
        norm = math.sqrt(sum(o * o for o in offset))
        direction = [-o / norm for o in offset]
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


def from_issues(document: dict, output: Path, author: str) -> int:
    issues = document.get("issues", [])
    models = document.get("models", [])
    ids = [str(issue["id"]) for issue in issues if issue.get("id")]
    duplicates = sorted({i for i in ids if ids.count(i) > 1})
    if duplicates:
        # Equal ids map to the same topic GUID (folder), so one topic would silently replace the other.
        raise ValueError(f"duplicate issue id(s): {', '.join(map(str, duplicates))}")
    with zipfile.ZipFile(output, "w", zipfile.ZIP_DEFLATED) as bcf:
        version = ET.Element("Version", {"VersionId": "2.1", "xmlns:xsi": XSI})
        _sub(version, "DetailedVersion", "2.1")
        bcf.writestr("bcf.version", _xml(version))
        project = ET.Element("ProjectExtension", {"xmlns:xsi": XSI})
        project_el = _sub(project, "Project", ProjectId=str(uuid.uuid5(uuid.NAMESPACE_URL, ";".join(models))))
        _sub(project_el, "Name", document.get("source", "bim-skills"))
        _sub(project, "ExtensionSchema", "")
        bcf.writestr("project.bcfp", _xml(project))
        for index, issue in enumerate(issues, start=1):
            topic_guid = _guid(issue.get("id"))
            viewpoint_guid = str(uuid.uuid5(uuid.NAMESPACE_URL, topic_guid + ":vp"))
            markup = markup_xml(issue, index, author, models, topic_guid, viewpoint_guid)
            bcf.writestr(f"{topic_guid}/markup.bcf", markup)
            bcf.writestr(f"{topic_guid}/viewpoint.bcfv", viewpoint_xml(issue, viewpoint_guid))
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
            for vp_name in (n for n in names if n.startswith(folder + "/") and n.endswith(".bcfv")):
                viewpoint = ET.fromstring(bcf.read(vp_name))
                guids += [
                    c.get("IfcGuid")
                    for c in viewpoint.iter()
                    if _local(c.tag) == "Component" and c.get("IfcGuid")
                ]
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
                    "comments": comments,
                }
            )
    topics.sort(key=lambda t: (int(t["index"]) if (t["index"] or "").isdigit() else 10**9, t["title"] or ""))
    return topics


ID_PREFIX = re.compile(r"^\[([^\]]+)\]\s*")


def to_issues(topics: list[dict], source: Path) -> dict:
    status_back = {v.lower(): k for k, v in STATUS_TO_BCF.items()}
    priority_back = {v.lower(): k for k, v in SEVERITY_TO_PRIORITY.items()}
    issues = []
    for topic in topics:
        category = next((label for label in topic["labels"] if label in CATEGORY_TO_TYPE), None)
        description = topic["description"] or ""
        match = ID_PREFIX.match(description)  # from-issues stores the original id as "[ID] ..."
        issues.append(
            {
                "id": match.group(1) if match else topic["guid"],
                "title": topic["title"],
                "description": description[match.end() :] if match else description,
                "category": category or ("clash" if (topic["type"] or "").lower() == "clash" else "other"),
                "severity": priority_back.get((topic["priority"] or "").lower(), "minor"),
                "status": status_back.get((topic["status"] or "").lower(), "open"),
                "elements": [{"guid": g} for g in topic["elements"]],
                "labels": [label for label in topic["labels"] if label != category],
                "assigned_to": topic["assigned_to"],
                "data": {
                    "bcf_guid": topic["guid"],
                    "bcf_status": topic["status"],
                    "comments": topic["comments"],
                },
            }
        )
    return {
        "schema": "bim-skills/issues@1",
        "source": f"bcf:{source.name}",
        "generated": _now(),
        "models": [],
        "issues": issues,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = parser.add_subparsers(dest="command", required=True)
    p_from = sub.add_parser("from-issues", help="issues JSON -> BCF 2.1")
    p_from.add_argument("issues", type=Path)
    p_from.add_argument("-o", "--output", type=Path, required=True)
    p_from.add_argument(
        "--author", default="bim-skills", help="CreationAuthor (an e-mail address is customary)"
    )
    p_list = sub.add_parser("list", help="list the topics of a BCF file")
    p_list.add_argument("bcf", type=Path)
    p_list.add_argument("--format", choices=["table", "json"], default="table")
    p_to = sub.add_parser("to-issues", help="BCF -> issues JSON")
    p_to.add_argument("bcf", type=Path)
    p_to.add_argument("-o", "--output", type=Path)
    args = parser.parse_args(argv)

    source = args.issues if args.command == "from-issues" else args.bcf
    if not source.is_file():
        print(f"error: {source} not found", file=sys.stderr)
        return 2
    try:
        if args.command == "from-issues":
            count = from_issues(json.loads(source.read_text(encoding="utf-8")), args.output, args.author)
            print(f"wrote {args.output}: {count} topic(s), BCF 2.1", file=sys.stderr)
            return 0
        topics = read_topics(source)
    except (zipfile.BadZipFile, ET.ParseError, json.JSONDecodeError, KeyError, ValueError) as exc:
        print(f"error: cannot read {source}: {exc}", file=sys.stderr)
        return 2

    if args.command == "to-issues":
        text = json.dumps(to_issues(topics, source), indent=2)
        if args.output:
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
