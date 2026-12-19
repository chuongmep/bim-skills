# Coordinates and geometry

## Coordinate systems

| System | What it is | In the API |
|---|---|---|
| Internal origin | Fixed origin of the model database; all API coordinates use it, in feet | `XYZ` values from `Location`, geometry, bounding boxes |
| Project base point | The project's reference point (often a grid intersection) | `BasePoint.GetProjectBasePoint(doc).Position` |
| Survey point | Link to the real-world (site) coordinate system | `BasePoint.GetSurveyPoint(doc).Position` |
| Shared coordinates | The active site location: offset and rotation to true north | `doc.ActiveProjectLocation.GetTotalTransform()` |

```csharp
Transform toShared = doc.ActiveProjectLocation.GetTotalTransform().Inverse;
XYZ shared = toShared.OfPoint(internalPoint);           // feet, shared coordinates
ProjectPosition pos = doc.ActiveProjectLocation.GetProjectPosition(XYZ.Zero);
double trueNorthAngle = pos.Angle;                      // radians, project north -> true north
```

Write the transform direction in a comment and test it on a model with a known survey
point. Getting the direction backwards is the most common bug here.

## Linked models

```csharp
foreach (RevitLinkInstance link in new FilteredElementCollector(doc).OfClass(typeof(RevitLinkInstance)))
{
    Document linkDoc = link.GetLinkDocument();          // null when the link is unloaded
    if (linkDoc == null) continue;
    Transform t = link.GetTotalTransform();             // link coordinates -> host coordinates
    // XYZ hostPoint = t.OfPoint(linkPoint);
}
```

Linked documents are read-only. Reference linked elements with `Reference.CreateLinkReference`.

## Geometry

```csharp
var options = new Options { DetailLevel = ViewDetailLevel.Fine, ComputeReferences = false };
foreach (GeometryObject obj in element.get_Geometry(options))
{
    if (obj is Solid solid && solid.Volume > 0) { /* model coordinates */ }
    else if (obj is GeometryInstance gi)
    {
        foreach (GeometryObject inner in gi.GetInstanceGeometry()) { /* already transformed */ }
    }
}
```

* Family instances usually return a `GeometryInstance`. `GetInstanceGeometry()` is in
  model coordinates. `GetSymbolGeometry()` is in family coordinates and needs
  `gi.Transform`.
* Skip empty solids (`Volume == 0`). Revit returns them often.
* `Options.View` returns geometry as shown in a view. Without a view you get model
  geometry at the chosen detail level.
* Compare points with `IsAlmostEqualTo`, and lengths against `app.ShortCurveTolerance`.
* Bounding boxes: `element.get_BoundingBox(null)` is the model box. Apply its `Transform`
  when it is not the identity.
