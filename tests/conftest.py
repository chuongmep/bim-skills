"""Shared pytest fixtures.

Skill scripts are standalone files (PEP 723), not an installed package, so tests load
them by path with :func:`load_script` and call their ``main(argv)`` function.
"""

from __future__ import annotations

import importlib.util
import sys
from pathlib import Path
from types import ModuleType

import pytest

ROOT = Path(__file__).resolve().parents[1]
PLUGINS = ROOT / "plugins"


def load_script(relative_path: str) -> ModuleType:
    """Import a script such as ``plugins/data/skills/ifc/scripts/ifc_query.py``."""
    path = ROOT / relative_path
    name = "bimskills_" + "_".join(path.with_suffix("").parts[-4:]).replace("-", "_")
    spec = importlib.util.spec_from_file_location(name, path)
    assert spec and spec.loader, f"cannot load {path}"
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


@pytest.fixture(scope="session")
def sample_ifc(tmp_path_factory: pytest.TempPathFactory) -> Path:
    """A fresh copy of the sample model (see examples/build_sample_model.py)."""
    builder = load_script("examples/build_sample_model.py")
    return builder.build(tmp_path_factory.mktemp("models") / "sample-model.ifc")


@pytest.fixture(scope="session")
def sample_ifc_mm(tmp_path_factory: pytest.TempPathFactory) -> Path:
    """A Revit-like model in millimetres with Qto sets (see build_mm in the sample builder)."""
    builder = load_script("examples/build_sample_model.py")
    return builder.build_mm(tmp_path_factory.mktemp("models-mm") / "sample-model-mm.ifc")


@pytest.fixture()
def sample_ifc_copy(sample_ifc: Path, tmp_path: Path) -> Path:
    """A per-test writable copy of the sample model."""
    target = tmp_path / "sample-model.ifc"
    target.write_bytes(sample_ifc.read_bytes())
    return target


@pytest.fixture()
def ifc2x3_model(tmp_path: Path) -> Path:
    """A minimal IFC2X3 model: project, storey and one badly named wall."""
    import ifcopenshell
    import ifcopenshell.guid

    model = ifcopenshell.file(schema="IFC2X3")
    new = ifcopenshell.guid.new
    metre = model.createIfcSIUnit(None, "LENGTHUNIT", None, "METRE")
    project = model.createIfcProject(new(), Name="P", UnitsInContext=model.createIfcUnitAssignment([metre]))
    storey = model.createIfcBuildingStorey(new(), Name="Level 1")
    model.createIfcRelAggregates(new(), RelatingObject=project, RelatedObjects=[storey])
    wall = model.createIfcWall(new(), Name="bad name")
    model.createIfcRelContainedInSpatialStructure(new(), RelatedElements=[wall], RelatingStructure=storey)
    path = tmp_path / "ifc2x3.ifc"
    model.write(str(path))
    return path
