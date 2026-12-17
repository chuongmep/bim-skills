"""Export a FreeCAD BIM document to IFC without the GUI.

Copy this file, then run it with FreeCAD's command-line interpreter:

    FC_IN=house.FCStd FC_OUT=house.ifc freecadcmd export_ifc.py        (Linux, macOS)
    set "FC_IN=house.FCStd" & set "FC_OUT=house.ifc" & FreeCADCmd.exe export_ifc.py   (cmd)
    $env:FC_IN='house.FCStd'; $env:FC_OUT='house.ifc'; FreeCADCmd.exe export_ifc.py   (PowerShell)

Paths come from environment variables because freecadcmd treats extra arguments as files
to open. Written for FreeCAD 1.0 (BIM workbench, module ``importers.exportIFC``); untested
on FreeCAD 1.1 and not run in this repository's tests, so try it on a copy first. IFC
preferences (schema, base quantities) come from the user's FreeCAD settings.
"""

import os

import FreeCAD
from importers import exportIFC

source, target = os.environ["FC_IN"], os.environ["FC_OUT"]
doc = FreeCAD.openDocument(source)
doc.recompute()
# export the spatial structure (Site, else Building) so storeys and containment come through
roots = [o for o in doc.Objects if getattr(o, "IfcType", "") == "Site"]
roots = roots or [o for o in doc.Objects if getattr(o, "IfcType", "") == "Building"]
exportIFC.export(roots or doc.RootObjects, target)
FreeCAD.closeDocument(doc.Name)
print(f"exported {len(roots or doc.RootObjects)} root object(s) to {target}")
