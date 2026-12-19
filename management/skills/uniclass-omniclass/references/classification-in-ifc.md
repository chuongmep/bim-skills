# Classification in IFC

## Entities

```
IfcClassification                       (the system: Name "Uniclass" or "Uniclass 2015", Edition, Source, Location)
  ^ ReferencedSource
IfcClassificationReference              (one code: Identification "EF_25_10", Name "Walls")
  ^ RelatingClassification
IfcRelAssociatesClassification          (links the reference to objects)
  -> RelatedObjects: IfcWall, IfcWallType, IfcSpace ...
```

* IFC4 / IFC4.3: the code is `IfcClassificationReference.Identification`.
* IFC2X3: the code is `IfcClassificationReference.ItemReference`. `IfcClassification`
  needs `Source`, `Edition` and `Name`; `IfcRelAssociatesClassification` needs an
  `OwnerHistory` and can only point to a reference (or notation), so the classification
  itself cannot be linked to `IfcProject` as in IFC4. `ifcopenshell.api.classification`
  helpers do not fill these for you in IFC2X3.
* A reference can point to a parent reference (`ReferencedSource` = another
  `IfcClassificationReference`) to express the hierarchy; most tools write a flat list.
* Assign to the **type** (`IfcWallType`) when all occurrences share the code; occurrences
  inherit it. An occurrence-level reference overrides for that occurrence.

## Reading with IfcOpenShell

```python
import ifcopenshell, ifcopenshell.util.classification as uc

model = ifcopenshell.open("model.ifc")
for wall in model.by_type("IfcWall"):
    for ref in uc.get_references(wall):  # includes inherited type references
        system = uc.get_classification(ref)
        code = getattr(ref, "Identification", None) or getattr(ref, "ItemReference", None)
        print(wall.GlobalId, system.Name, code, ref.Name)
```

## Writing with IfcOpenShell

```python
import ifcopenshell.api.classification as cls

system = cls.add_classification(model, classification="Uniclass 2015")
ref = cls.add_reference(
    model, products=[wall_type], identification="EF_25_10", name="Walls", classification=system
)
cls.add_reference(model, products=[another_type], reference=ref)  # reuse the same code
model.write("model-classified.ifc")
```

`https://raw.githubusercontent.com/chuongmep/bim-skills/v0.10.2/plugins/management/skills/uniclass-omniclass/scripts/classify_ifc.py apply` does this from a mapping CSV.

## Authoring tools

| Tool | Where the code lives | IFC export |
|---|---|---|
| Revit | Type parameter `ClassificationCode` (more systems: `ClassificationCode(2)`, `(3)` ...), or `Assembly Code` / `OmniClass Number` | Value `Code:Title`, e.g. `Ss_25_10_32:Framed wall structure systems`; the exporter splits it into code and name. Set the system name, edition and source in IFC export setup > Property Sets > Classification Settings |
| Archicad | Classification Manager (load Uniclass/OmniClass XML) | Exported automatically per classification system |
| Bonsai (BlenderBIM) | Classification panel, loads the buildingSMART Data Dictionary or a library | Native IFC |
| Tekla | User-defined attributes mapped in IFC property set config | Via export settings |

Revit notes (OSArch wiki and NBS guidance, checked 2026-12-17; community documentation,
not Autodesk's): if the code itself contains a colon, the title part is required. Values
written by Autodesk's Classification Manager add-in use `[SystemName]Code:Title`. Two
parameters exported under the same system name end up as one system in the IFC, so give
each `ClassificationCode(n)` its own system.

## buildingSMART Data Dictionary (bSDD)

Uniclass and other systems are published on bSDD. Linking references to bSDD URIs
(`IfcClassificationReference.Location`) makes the code machine-resolvable; IDS files can
require a classification by system and value. The `location` column of the mapping CSV
writes the URI.
