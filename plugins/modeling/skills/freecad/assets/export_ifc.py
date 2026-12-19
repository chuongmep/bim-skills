"""Export a FreeCAD BIM document to IFC without the GUI.

Copy this file, then run it with FreeCAD's command-line interpreter:

    FC_IN=house.FCStd FC_OUT=house.ifc freecadcmd export_ifc.py        (Linux, macOS)
    set "FC_IN=house.FCStd" & set "FC_OUT=house.ifc" & FreeCADCmd.exe export_ifc.py   (cmd)
    $env:FC_IN='house.FCStd'; $env:FC_OUT='house.ifc'; FreeCADCmd.exe export_ifc.py   (PowerShell)

Paths come from environment variables because freecadcmd treats extra arguments as files
to open. Uses ``importers.exportIFC`` of the BIM workbench (written for FreeCAD 1.0, call
checked against the 26.3 source). This repository tests it only with a stand-in for
FreeCAD, so try it on a copy first. IFC preferences (schema, base quantities) come from the
user's FreeCAD settings.

Exit codes: 0 exported, 1 export failed, 2 FC_IN or FC_OUT missing. An existing FC_OUT is
replaced only after a successful export.
"""

import os
import sys
import traceback


def export(source: str, target: str) -> int:
    import FreeCAD
    from importers import exportIFC

    doc = FreeCAD.openDocument(source)
    doc.recompute()
    # export the spatial structure (Site, else Building) so storeys and containment come through
    roots = [o for o in doc.Objects if getattr(o, "IfcType", "") == "Site"]
    roots = roots or [o for o in doc.Objects if getattr(o, "IfcType", "") == "Building"]
    roots = roots or doc.RootObjects
    # exportIFC.export() prints a message and returns when IfcOpenShell is missing or the
    # document has several sites, so the only proof of success is a new file.
    base, ext = os.path.splitext(target)
    partial = f"{base}.partial{ext}"
    if os.path.exists(partial):
        os.remove(partial)
    try:
        exportIFC.export(roots, partial)
        if not os.path.isfile(partial) or not os.path.getsize(partial):
            print(f"error: FreeCAD wrote no file for {target}; see its messages above", file=sys.stderr)
            return 1
        os.replace(partial, target)
    finally:
        if os.path.exists(partial):
            os.remove(partial)
    FreeCAD.closeDocument(doc.Name)
    print(f"exported {len(roots)} root object(s) to {target}")
    return 0


if not os.environ.get("FC_IN") or not os.environ.get("FC_OUT"):
    print("error: set FC_IN (.FCStd) and FC_OUT (.ifc)", file=sys.stderr)
    code = 2
else:
    try:
        code = export(os.environ["FC_IN"], os.environ["FC_OUT"])
    except Exception:
        traceback.print_exc()
        code = 1
# Always leave through sys.exit: freecadcmd only logs an uncaught exception, and opens its
# interactive prompt when the script simply ends.
sys.exit(code)
