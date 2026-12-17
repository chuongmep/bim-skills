# modeling

Model authoring across tools: Revit (modelling, families, documentation, model health), AutoCAD, Civil 3D, 3ds Max, SketchUp, Archicad, Tekla Structures, Bonsai, Blender, FreeCAD, FormIt, MicroStation/OpenRoads, Allplan, Vectorworks and BricsCAD BIM, plus shared coordinates and CAD/BIM exchange, with DXF, LandXML, Revit warnings, type catalogue, LAS/LAZ, drawing-issue and LOIN matrix check scripts (most can write issues@1).

| Skill | What it does | Script |
|---|---|---|
| [3dsmax](skills/3dsmax/SKILL.md) | Prepares architectural visualisation scenes in Autodesk 3ds Max | – |
| [allplan](skills/allplan/SKILL.md) | Models and documents in Nemetschek Allplan | – |
| [archicad](skills/archicad/SKILL.md) | Models and documents in Graphisoft Archicad to a BIM standard | – |
| [autocad](skills/autocad/SKILL.md) | Produces and cleans AutoCAD drawings to a CAD standard | `dxf_audit.py` |
| [blender](skills/blender/SKILL.md) | Uses Blender for AEC visualisation and general modelling outside the BIM add-on | – |
| [bonsai-blenderbim](skills/bonsai-blenderbim/SKILL.md) | Guides native IFC authoring and editing in Bonsai (formerly BlenderBIM, the IfcOpenShell add-on for Blender) | – |
| [bricscad-bim](skills/bricscad-bim/SKILL.md) | Models buildings in BricsCAD BIM in a DWG-native workflow | – |
| [cad-interop](skills/cad-interop/SKILL.md) | Exchanges geometry and drawings between CAD and BIM tools without losing quality | – |
| [civil3d](skills/civil3d/SKILL.md) | Models civil and site works in Autodesk Civil 3D | `landxml_summary.py` |
| [formit](skills/formit/SKILL.md) | Models early-stage massing in Autodesk FormIt (maintenance mode; Forma is the successor) | – |
| [freecad](skills/freecad/SKILL.md) | Models buildings in FreeCAD with the BIM workbench (formerly Arch) | – |
| [microstation-openroads](skills/microstation-openroads/SKILL.md) | Works in the Bentley design stack | – |
| [revit-documentation](skills/revit-documentation/SKILL.md) | Produces drawing sets from Revit consistently | `issue_set_check.py` |
| [revit-families](skills/revit-families/SKILL.md) | Builds and reviews Revit loadable families that flex, schedule and stay light | `catalog_check.py` |
| [revit-model-health](skills/revit-model-health/SKILL.md) | Audits and cleans Revit models | `warnings_summary.py` |
| [revit-modeling](skills/revit-modeling/SKILL.md) | Sets up and models Revit projects correctly | – |
| [shared-coordinates](skills/shared-coordinates/SKILL.md) | Sets up and checks one coordinate system across all models and tools | – |
| [sketchup](skills/sketchup/SKILL.md) | Models cleanly in SketchUp for design, presentation and handover | – |
| [tekla-structures](skills/tekla-structures/SKILL.md) | Models steel and concrete structures in Tekla Structures for detailing and fabrication | – |
| [vectorworks](skills/vectorworks/SKILL.md) | Models and documents in Vectorworks Architect and Landmark to a BIM standard | – |
| [point-cloud-processing](skills/point-cloud-processing/SKILL.md) | Registration, georeferencing, cleaning and formats of point clouds | `pointcloud_summary.py` |
| [scan-to-bim](skills/scan-to-bim/SKILL.md) | Modelling existing conditions from point clouds, with deviation checks | – |
| [lod-loin-guide](skills/lod-loin-guide/SKILL.md) | LOD 100-500 and ISO 7817-1 Level of Information Need matrices | `loin_matrix_check.py` |
| [template-setup](skills/template-setup/SKILL.md) | Revit project template content, standards and upgrades | – |

Install: `/plugin install modeling@bim-skills`.
