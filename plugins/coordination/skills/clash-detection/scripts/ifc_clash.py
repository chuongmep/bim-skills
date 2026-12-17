# /// script
# requires-python = ">=3.10"
# dependencies = ["ifcopenshell>=0.8.4,<0.9"]
# ///
"""Clash detection for one or more IFC models with IfcOpenShell.

Modes
-----
intersection  hard clashes: solids that overlap by more than ``--tolerance`` (m). Overlaps
              whose solids share coplanar faces (a wall standing in a slab edge) are
              missed by the intersection engine, so a collision pass adds them
              (``clash_type`` collision, depth estimated from the bounding-box
              overlap); ``--no-collision`` skips that pass
clearance     soft clashes: solids closer than ``--clearance`` (m) to each other; pairs
              whose solids overlap are reported as collision with distance 0
duplicates    elements of the same IFC class whose bounding boxes match within
              ``--dup-tolerance`` (m): copy/paste errors, double-loaded links

Selections
----------
``--a`` / ``--b`` take an IfcOpenShell selector query, e.g. ``"IfcBeam, IfcColumn"`` or
``'IfcWall, Name="WAL-EXT-200-01"'``. ``--a-models`` / ``--b-models`` restrict a set to
model files whose name matches a glob (``"*MEP*"``). Without ``--b`` the A set is
checked against itself.

``IfcSpace`` and ``IfcVirtualElement`` are excluded unless ``--include-spaces`` (config key
``include_spaces``) is given, for access and maintenance zones modelled as spaces.

Only elements that produce a triangulated shape are tested. Each test logs
``tested M of N selected element(s)`` and names the elements without a shape; the
issues output lists them per test under ``coverage``.

``--config tests.json`` runs several named tests (see assets/clash-matrix.json in the
clash-matrix skill and SKILL.md for the format).

Examples::

    uv run scripts/ifc_clash.py arch.ifc mep.ifc --a IfcBeam --b "IfcDuctSegment, IfcPipeSegment"
    uv run scripts/ifc_clash.py model.ifc --mode clearance --clearance 0.05 --a IfcDuctSegment --b IfcSlab
    uv run scripts/ifc_clash.py model.ifc --mode duplicates --format issues --output dup.json
    uv run scripts/ifc_clash.py *.ifc --config clash-matrix.json --format issues --output clashes.json

A class name that no loaded model's schema declares (typo) is an input error. When every
test is skipped because its sets are empty, the run warns and exits 1: nothing was checked.

Exit codes: 0 no clashes, 1 clashes found (or nothing could be checked), 2 usage or input error.
"""

from __future__ import annotations

import argparse
import datetime as dt
import fnmatch
import hashlib
import json
import multiprocessing
import re
import sys
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

MODES = ("intersection", "clearance", "duplicates")
CLASH_TYPES = {0: "protrusion", 1: "pierce", 2: "collision", 3: "clearance"}
# Elements that are never meaningful clash participants by default.
ALWAYS_EXCLUDED = ("IfcOpeningElement", "IfcVirtualElement", "IfcSpace", "IfcAnnotation", "IfcGrid")
# Zones: excluded unless a test asks for them (access / maintenance zones exported as spaces).
ZONE_CLASSES = ("IfcSpace", "IfcVirtualElement")
UNTESTED_LISTED = 50  # untested elements listed per test in the issues "coverage" block
DEFAULT_SEVERITY = {"intersection": "major", "clearance": "minor", "duplicates": "major"}


class UsageError(Exception):
    """Bad arguments, bad config or unreadable input."""


@dataclass
class Selection:
    query: str | None = None  # selector query; None = all IfcElement
    models: list[str] | None = None  # glob patterns on model file names; None = all


@dataclass
class ClashTest:
    name: str
    mode: str = "intersection"
    a: Selection = field(default_factory=Selection)
    b: Selection | None = None
    tolerance: float = 0.01
    clearance: float = 0.05
    dup_tolerance: float = 0.001
    severity: str | None = None
    labels: list[str] = field(default_factory=list)
    collision: bool = True  # intersection: add overlaps the intersection engine misses
    include_spaces: bool = False  # test IfcSpace / IfcVirtualElement zones too


@dataclass
class LoadedModel:
    path: Path
    ifc: Any  # ifcopenshell.file

    @property
    def name(self) -> str:
        return self.path.name


def _log(msg: str) -> None:
    print(msg, file=sys.stderr)


# --------------------------------------------------------------------------- selection
CLASS_TOKEN = re.compile(r"^!?\s*(Ifc[A-Za-z0-9_]+)$")


def check_classes(query: str | None, models: list[LoadedModel]) -> None:
    """Reject class names no loaded schema declares, so a typo is not a silent 'skipped'."""
    import ifcopenshell.ifcopenshell_wrapper as wrapper

    if not query:
        return
    schemas = {m.ifc.schema for m in models}
    for part in re.split(r"[,+]", query):
        match = CLASS_TOKEN.match(part.strip())
        if not match:
            continue
        known = False
        for schema in schemas:
            try:
                wrapper.schema_by_name(schema).declaration_by_name(match.group(1))
                known = True
            except Exception:  # RuntimeError / IndexError for unknown names, depending on version
                continue
        if not known:
            raise UsageError(f"unknown IFC class {match.group(1)!r} in {query!r} (typo?)")


def select(
    models: list[LoadedModel], sel: Selection, include_spaces: bool = False
) -> list[tuple[LoadedModel, Any]]:
    import ifcopenshell.util.selector

    excluded = tuple(c for c in ALWAYS_EXCLUDED if not (include_spaces and c in ZONE_CLASSES))
    check_classes(sel.query, models)
    out: list[tuple[LoadedModel, Any]] = []
    for m in models:
        if sel.models and not any(fnmatch.fnmatch(m.name.lower(), p.lower()) for p in sel.models):
            continue
        if sel.query:
            try:
                elements = ifcopenshell.util.selector.filter_elements(m.ifc, sel.query)
            except Exception as exc:  # selector raises various parser errors
                raise UsageError(f"invalid selector query {sel.query!r}: {exc}") from exc
        else:
            elements = m.ifc.by_type("IfcElement")
        for el in elements:
            if any(el.is_a(c) for c in excluded):
                continue
            if not getattr(el, "Representation", None):
                continue
            out.append((m, el))
    return out


# --------------------------------------------------------------------------- geometry
class GeometryIndex:
    """Triangulated geometry of selected elements: a clash tree plus world bounding boxes."""

    def __init__(self) -> None:
        import ifcopenshell.geom

        self.tree = ifcopenshell.geom.tree()
        self.bbox: dict[tuple[int, int], tuple[tuple[float, ...], tuple[float, ...], int]] = {}
        self._done: set[tuple[int, int]] = set()

    def add(self, model: LoadedModel, elements: list[Any]) -> None:
        import ifcopenshell.geom
        import ifcopenshell.util.shape

        todo = [e for e in elements if (id(model.ifc), e.id()) not in self._done]
        if not todo:
            return
        settings = ifcopenshell.geom.settings()
        threads = max(1, multiprocessing.cpu_count() - 1)
        iterator = ifcopenshell.geom.iterator(settings, model.ifc, threads, include=todo)
        if not iterator.initialize():
            _log(f"warning: no geometry could be generated for {len(todo)} element(s) in {model.name}")
            return
        while True:
            shape = iterator.get()
            self.tree.add_element(shape)
            matrix = ifcopenshell.util.shape.get_shape_matrix(shape)
            verts = ifcopenshell.util.shape.get_vertices(shape.geometry)
            if len(verts):
                world = verts @ matrix[:3, :3].T + matrix[:3, 3]
                lo, hi = world.min(axis=0), world.max(axis=0)
                self.bbox[(id(model.ifc), shape.id)] = (
                    tuple(float(x) for x in lo),
                    tuple(float(x) for x in hi),
                    int(len(verts)),
                )
            self._done.add((id(model.ifc), shape.id))
            if not iterator.next():
                break

    def tested(self, model: LoadedModel, el: Any) -> bool:
        """True when the element produced a triangulated shape (so the engine could test it)."""
        return (id(model.ifc), el.id()) in self.bbox


# --------------------------------------------------------------------------- results
def _element_ref(model: LoadedModel, el: Any) -> dict[str, Any]:
    return {
        "guid": getattr(el, "GlobalId", None),
        "ifc_class": el.is_a(),
        "name": getattr(el, "Name", None),
        "model": model.name,
        "step_id": el.id(),
    }


def _clash_key(test: str, refs: list[dict[str, Any]]) -> str:
    ids = sorted(f"{r['model']}:{r['guid']}" for r in refs)
    return hashlib.sha1("|".join([test, *ids]).encode()).hexdigest()[:12]


def _file_pointer(obj: Any):
    """The underlying IfcParse file pointer, with an IfcOpenShell 0.8/0.9-safe fallback."""
    file_pointer = getattr(obj, "file_pointer", None)
    if callable(file_pointer):
        try:
            return file_pointer()
        except Exception:
            pass
    wrapped = getattr(obj, "wrapped_data", None)
    if wrapped is not None:
        try:
            return wrapped.file_pointer()
        except Exception:
            pass
    return None


def _model_for(models: list[LoadedModel], by_pointer: dict, entity: Any) -> LoadedModel | None:
    """Resolve a clash-engine entity back to the loaded model it came from."""
    pointer = _file_pointer(entity)
    if pointer is not None and pointer in by_pointer:
        return by_pointer[pointer]
    file_obj = getattr(entity, "file", None)
    if file_obj is not None:
        for model in models:
            if model.ifc is file_obj:
                return model
    # Last resort: a step id that occurs in exactly one loaded model.
    try:
        step_id = entity.id()
    except Exception:
        return None
    matches = []
    for model in models:
        try:
            if model.ifc.by_id(step_id) is not None:
                matches.append(model)
        except Exception:
            continue
    return matches[0] if len(matches) == 1 else None


def _bbox_overlap(geo: GeometryIndex, ma: LoadedModel, ea: Any, mb: LoadedModel, eb: Any) -> float:
    """Smallest overlap of two world bounding boxes over x, y, z (m); <= 0 when they do not overlap."""
    ba, bb = geo.bbox.get((id(ma.ifc), ea.id())), geo.bbox.get((id(mb.ifc), eb.id()))
    if not ba or not bb:
        return 0.0
    return min(min(ba[1][i], bb[1][i]) - max(ba[0][i], bb[0][i]) for i in range(3))


def coverage(test: ClashTest, items: list[tuple[LoadedModel, Any]], geo: GeometryIndex) -> dict[str, Any]:
    """How many selected elements were actually tested; log the ones without a shape."""
    unique = {(m.name, el.id()): (m, el) for m, el in items}
    untested = [(m, el) for m, el in unique.values() if not geo.tested(m, el)]
    msg = f"[{test.name}] tested {len(unique) - len(untested)} of {len(unique)} selected element(s)"
    if untested:
        names = ", ".join(f"{el.is_a()} '{el.Name or el.GlobalId}'" for _, el in untested[:5])
        more = f" and {len(untested) - 5} more" if len(untested) > 5 else ""
        msg += (
            f"; warning: {len(untested)} produced no shape and were NOT checked "
            f"({names}{more}): 'no clash' is not proven for them (model-health-check H13)"
        )
    _log(msg)
    return {
        "test": test.name,
        "selected": len(unique),
        "tested": len(unique) - len(untested),
        "untested": [_element_ref(m, el) for m, el in untested[:UNTESTED_LISTED]],
    }


def run_test(
    test: ClashTest, models: list[LoadedModel], geo: GeometryIndex, report: list[dict[str, Any]] | None = None
) -> list[dict[str, Any]] | None:
    """Results of one test, or None when it was skipped (empty set).

    ``report`` collects the coverage of each test (selected vs tested elements).
    """
    set_a = select(models, test.a, test.include_spaces)
    set_b = select(models, test.b, test.include_spaces) if test.b else set_a
    self_check = test.b is None
    _log(f"[{test.name}] {test.mode}: A={len(set_a)} B={len(set_b)} element(s)")
    if not set_a or not set_b:
        empty = [s for s, items in (("A", set_a), ("B", set_b)) if not items]
        globs = [s for s, sel in (("A", test.a), ("B", test.b)) if sel and sel.models]
        reason = "model globs match no loaded file" if globs else "selection matches no element"
        _log(f"[{test.name}] skipped: set {'/'.join(empty)} is empty ({reason})")
        return None

    for m in models:
        geo.add(m, [e for mm, e in set_a + set_b if mm is m])
    cover = coverage(test, set_a + set_b, geo)
    if report is not None:
        report.append(cover)

    if test.mode == "duplicates":
        return _duplicates(test, set_a if self_check else set_a + set_b, geo)

    # Map wrapper file pointers back to our models so multi-model results resolve correctly.
    by_pointer = {}
    for m in models:
        pointer = _file_pointer(m.ifc)
        if pointer is not None:
            by_pointer[pointer] = m
    raw_a = [e for _, e in set_a]
    raw_b = [e for _, e in set_b]
    collisions: tuple = ()
    if test.mode == "intersection":
        clashes = geo.tree.clash_intersection_many(raw_a, raw_b, tolerance=test.tolerance, check_all=True)
        if test.collision:
            # Overlapping solids that share coplanar faces are not returned by the intersection
            # engine (a wall standing in a slab edge); the collision test finds them.
            collisions = geo.tree.clash_collision_many(raw_a, raw_b, allow_touching=False)
    elif test.mode == "clearance":
        clashes = geo.tree.clash_clearance_many(raw_a, raw_b, clearance=test.clearance, check_all=False)
        collisions = geo.tree.clash_collision_many(raw_a, raw_b, allow_touching=False)
    else:
        raise UsageError(f"unknown mode {test.mode!r}; choose from {', '.join(MODES)}")

    results: list[dict[str, Any]] = []
    seen: set[frozenset] = set()
    overlapping: dict[frozenset, tuple[Any, float]] = {}
    for c in collisions:
        ma, mb = _model_for(models, by_pointer, c.a), _model_for(models, by_pointer, c.b)
        if ma is None or mb is None:
            continue
        ea, eb = ma.ifc.by_id(c.a.id()), mb.ifc.by_id(c.b.id())
        pair = frozenset({(ma.name, ea.id()), (mb.name, eb.id())})
        if len(pair) == 2:
            overlapping.setdefault(pair, (c, _bbox_overlap(geo, ma, ea, mb, eb)))

    def emit(c: Any, clash_type: str, distance: float, extra: dict[str, Any] | None = None) -> None:
        ma, mb = _model_for(models, by_pointer, c.a), _model_for(models, by_pointer, c.b)
        if ma is None or mb is None:
            return
        ea, eb = ma.ifc.by_id(c.a.id()), mb.ifc.by_id(c.b.id())
        pair = frozenset({(ma.name, ea.id()), (mb.name, eb.id())})
        if len(pair) < 2 or pair in seen:
            return  # same element, or the B-vs-A repeat of a pair (self-check or overlapping sets)
        seen.add(pair)
        p1, p2 = [float(x) for x in c.p1], [float(x) for x in c.p2]
        refs = [_element_ref(ma, ea), _element_ref(mb, eb)]
        results.append(
            {
                "test": test.name,
                "mode": test.mode,
                "clash_type": clash_type,
                "distance": round(float(distance), 6),
                "p1": p1,
                "p2": p2,
                "location": [round((a + b) / 2, 4) for a, b in zip(p1, p2, strict=False)],
                "a": refs[0],
                "b": refs[1],
                "key": _clash_key(test.name, refs),
                "severity": test.severity or DEFAULT_SEVERITY[test.mode],
                "labels": list(test.labels),
                **(extra or {}),
            }
        )

    if test.mode == "clearance":
        # A clearance run measures overlapping solids as a positive gap; report them as overlaps.
        for c, _depth in overlapping.values():
            emit(c, "collision", 0.0)
    for c in clashes:
        emit(c, CLASH_TYPES.get(int(c.clash_type), str(c.clash_type)), float(c.distance))
    if test.mode == "intersection":
        for c, depth in overlapping.values():
            if depth > test.tolerance:
                emit(c, "collision", depth, {"distance_estimate": "bbox-overlap"})
    return results


def _duplicates(test: ClashTest, items: list[tuple[LoadedModel, Any]], geo: GeometryIndex) -> list[dict]:
    tol = test.dup_tolerance
    boxed = []
    for m, el in items:
        bb = geo.bbox.get((id(m.ifc), el.id()))
        if bb:
            boxed.append((bb[0][0], m, el, bb))
    boxed.sort(key=lambda t: t[0])
    results: list[dict[str, Any]] = []
    seen: set[frozenset] = set()
    for i, (x0, ma, ea, ba) in enumerate(boxed):
        for x1, mb, eb, bb in boxed[i + 1 :]:
            if x1 - x0 > tol:
                break
            if ea.is_a() != eb.is_a():
                continue
            if all(abs(p - q) <= tol for p, q in zip(ba[0] + ba[1], bb[0] + bb[1], strict=False)):
                pair = frozenset({(ma.name, ea.id()), (mb.name, eb.id())})
                if len(pair) < 2 or pair in seen:
                    continue
                seen.add(pair)
                refs = [_element_ref(ma, ea), _element_ref(mb, eb)]
                lo, hi = ba[0], ba[1]
                results.append(
                    {
                        "test": test.name,
                        "mode": "duplicates",
                        "clash_type": "duplicate",
                        "distance": 0.0,
                        "p1": list(lo),
                        "p2": list(hi),
                        "location": [round((a + b) / 2, 4) for a, b in zip(lo, hi, strict=False)],
                        "a": refs[0],
                        "b": refs[1],
                        "key": _clash_key(test.name, refs),
                        "severity": test.severity or DEFAULT_SEVERITY["duplicates"],
                        "labels": list(test.labels),
                        "vertex_counts": [ba[2], bb[2]],
                    }
                )
    return results


def _pair(r: dict[str, Any]) -> frozenset:
    return frozenset({(r["a"]["model"], r["a"]["step_id"]), (r["b"]["model"], r["b"]["step_id"])})


def drop_clearance_repeats(results: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Drop clearance results for pairs already reported as hard clashes in any test."""
    hard = {_pair(r) for r in results if r["mode"] == "intersection"}
    return [r for r in results if r["mode"] != "clearance" or _pair(r) not in hard]


def _label(ref: dict[str, Any]) -> str:
    return f"{ref['ifc_class']} {ref['name'] or ref['guid']}"


def to_issues(
    results: list[dict[str, Any]], models: list[LoadedModel], cover: list[dict[str, Any]] | None = None
) -> dict[str, Any]:
    issues = []
    for n, r in enumerate(results, start=1):
        a, b = r["a"], r["b"]
        category = "clash"
        if r["mode"] == "duplicates":
            # Same category as model-health-check H05, so qaqc-report counts duplicates in one cell.
            category = "geometry"
            description = f"Duplicate {a['ifc_class']}: identical bounding box (test '{r['test']}')"
        elif r["mode"] == "clearance" and r["clash_type"] == "collision":
            description = f"Solids overlap (found by clearance test '{r['test']}')"
        elif r["mode"] == "clearance":
            description = f"Clearance clash, distance {r['distance']:.3f} m (test '{r['test']}')"
        elif r.get("distance_estimate"):
            description = (
                f"Hard clash (collision, shared faces), overlap about {r['distance']:.3f} m"
                f" from bounding boxes (test '{r['test']}')"
            )
        else:
            description = (
                f"Hard clash ({r['clash_type']}), penetration {r['distance']:.3f} m (test '{r['test']}')"
            )
        issues.append(
            {
                "id": f"CL-{n:04d}",
                "title": f"{_label(a)} x {_label(b)}",
                "description": description,
                "category": category,
                "severity": r["severity"],
                "status": "open",
                "location": r["location"],
                "elements": [a, b],
                "labels": r["labels"],
                "assigned_to": None,
                "data": {
                    "test": r["test"],
                    "mode": r["mode"],
                    "clash_type": r["clash_type"],
                    "distance": r["distance"],
                    "p1": r["p1"],
                    "p2": r["p2"],
                    "key": r["key"],
                },
            }
        )
    return {
        "schema": "bim-skills/issues@1",
        "source": "coordination/clash-detection",
        "generated": dt.datetime.now(dt.timezone.utc)
        .replace(microsecond=0)
        .isoformat()
        .replace("+00:00", "Z"),
        "models": [m.name for m in models],
        # selected vs tested elements per test: an untested element is not proven clash-free
        "coverage": cover or [],
        "issues": issues,
    }


def to_table(results: list[dict[str, Any]]) -> str:
    if not results:
        return "No clashes found (see stderr for skipped tests)."
    head = ["#", "test", "type", "dist (m)", "A", "B", "location (m)"]
    rows = []
    for n, r in enumerate(results, 1):
        a, b = r["a"], r["b"]
        rows.append(
            [
                str(n),
                r["test"],
                r["clash_type"],
                f"{r['distance']:.3f}",
                f"{a['ifc_class']} {a['name'] or ''} [{a['model']}]",
                f"{b['ifc_class']} {b['name'] or ''} [{b['model']}]",
                "(" + ", ".join(f"{v:.2f}" for v in r["location"]) + ")",
            ]
        )
    widths = [max(len(x) for x in col) for col in zip(head, *rows, strict=False)]
    line = lambda cells: "  ".join(c.ljust(w) for c, w in zip(cells, widths, strict=False))  # noqa: E731
    summary: dict[str, int] = {}
    for r in results:
        summary[r["test"]] = summary.get(r["test"], 0) + 1
    out = [line(head), line(["-" * w for w in widths]), *[line(r) for r in rows], ""]
    out += [f"{count} clash(es) in test '{name}'" for name, count in summary.items()]
    return "\n".join(out)


# --------------------------------------------------------------------------- config
def _selection(raw: Any, where: str) -> Selection | None:
    if raw is None:
        return None
    if isinstance(raw, str):
        return Selection(query=raw)
    if not isinstance(raw, dict):
        raise UsageError(f"{where}: expected a selector string or an object with 'query'/'models'")
    models = raw.get("models")
    if isinstance(models, str):
        models = [models]
    return Selection(query=raw.get("query"), models=models)


def load_config(path: Path) -> list[ClashTest]:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise UsageError(f"cannot read config {path}: {exc}") from exc
    raw_tests = data.get("tests") if isinstance(data, dict) else None
    if not isinstance(raw_tests, list) or not raw_tests:
        raise UsageError(f"{path}: expected an object with a non-empty 'tests' list")
    defaults = data.get("defaults", {})
    tests = []
    for i, raw in enumerate(raw_tests):
        if raw.get("enabled", True) is False:
            continue
        merged = {**defaults, **raw}
        mode = merged.get("mode", "intersection")
        if mode not in MODES:
            raise UsageError(f"{path}: test #{i + 1} has unknown mode {mode!r}")
        tests.append(
            ClashTest(
                name=merged.get("name") or f"test-{i + 1}",
                mode=mode,
                a=_selection(merged.get("a"), f"test #{i + 1} 'a'") or Selection(),
                b=_selection(merged.get("b"), f"test #{i + 1} 'b'"),
                tolerance=float(merged.get("tolerance", 0.01)),
                clearance=float(merged.get("clearance", 0.05)),
                dup_tolerance=float(merged.get("dup_tolerance", 0.001)),
                severity=merged.get("severity"),
                labels=list(merged.get("labels", [])),
                collision=bool(merged.get("collision", True)),
                include_spaces=bool(merged.get("include_spaces", False)),
            )
        )
    return tests


# --------------------------------------------------------------------------- CLI
def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        description="Clash detection for IFC models (hard, clearance and duplicate checks).",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=__doc__.split("Examples::", 1)[1] if "Examples::" in __doc__ else None,
    )
    p.add_argument("models", nargs="+", type=Path, help="IFC file(s) to federate")
    p.add_argument("--config", type=Path, help="JSON file with named clash tests (overrides --a/--b/--mode)")
    p.add_argument("--mode", choices=MODES, default="intersection")
    p.add_argument("--a", help="selector query for set A (default: all IfcElement)")
    p.add_argument("--b", help="selector query for set B (default: A against itself)")
    p.add_argument("--a-models", nargs="*", help="glob(s) of model file names for set A")
    p.add_argument("--b-models", nargs="*", help="glob(s) of model file names for set B")
    p.add_argument(
        "--tolerance", type=float, default=0.01, help="intersection: min penetration in m (default 0.01)"
    )
    p.add_argument("--clearance", type=float, default=0.05, help="clearance: required gap in m")
    p.add_argument("--dup-tolerance", type=float, default=0.001, help="duplicates: bbox tolerance in m")
    p.add_argument(
        "--no-collision",
        action="store_true",
        help="intersection: skip the collision pass that finds overlaps sharing faces (faster)",
    )
    p.add_argument(
        "--include-spaces",
        action="store_true",
        help="also test IfcSpace and IfcVirtualElement (access or maintenance zones); excluded by default",
    )
    p.add_argument("--name", default=None, help="test name used in reports")
    p.add_argument(
        "--keep-overlaps",
        action="store_true",
        help="keep clearance results for pairs that are also hard clashes (dropped by default)",
    )
    p.add_argument("--format", choices=("table", "json", "issues"), default="table")
    p.add_argument("--output", type=Path, help="write the report to this file instead of stdout")
    return p


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    try:
        import ifcopenshell

        models: list[LoadedModel] = []
        for path in args.models:
            if not path.is_file():
                raise UsageError(f"model not found: {path}")
            try:
                models.append(LoadedModel(path, ifcopenshell.open(str(path))))
            except Exception as exc:
                raise UsageError(f"cannot open {path}: {exc}") from exc

        if args.config:
            tests = load_config(args.config)
        else:
            b = None
            if args.b or args.b_models:
                b = Selection(args.b, args.b_models)
            tests = [
                ClashTest(
                    name=args.name or args.mode,
                    mode=args.mode,
                    a=Selection(args.a, args.a_models),
                    b=b,
                    tolerance=args.tolerance,
                    clearance=args.clearance,
                    dup_tolerance=args.dup_tolerance,
                    collision=not args.no_collision,
                    include_spaces=args.include_spaces,
                )
            ]

        geo = GeometryIndex()
        results: list[dict[str, Any]] = []
        cover: list[dict[str, Any]] = []
        ran = 0
        for test in tests:
            found = run_test(test, models, geo, cover)
            if found is not None:
                ran += 1
                results.extend(found)
        if not args.keep_overlaps:
            results = drop_clearance_repeats(results)
    except UsageError as exc:
        _log(f"error: {exc}")
        return 2
    if not ran:
        _log(f"warning: all {len(tests)} test(s) skipped (empty sets): nothing was checked")

    if args.format == "table":
        text = to_table(results)
    elif args.format == "json":
        text = json.dumps(results, indent=2)
    else:
        text = json.dumps(to_issues(results, models, cover), indent=2)

    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(text + "\n", encoding="utf-8")
        _log(f"wrote {len(results)} result(s) to {args.output}")
    else:
        print(text)
    return 1 if results or not ran else 0


if __name__ == "__main__":
    sys.exit(main())
