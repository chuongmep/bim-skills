// Example integration tests with Nice3point.TUnit.Revit (TUnit running inside Revit).
// Adapt the namespace and seed data. Lengths in the Revit API are in feet.

using System.Collections.Generic;
using System.Linq;
using Autodesk.Revit.DB;
using Nice3point.TUnit.Revit; // namespace of RevitApiTest: confirm against the package version you use

namespace MyAddin.Tests;

public sealed class WallTests : RevitApiTest
{
    private Document _document = null!;

    [Before(Test)]
    public void CreateDocument()
    {
        // A fresh, empty project per test keeps tests independent.
        _document = Application.NewProjectDocument(UnitSystem.Metric);
    }

    [After(Test)]
    public void CloseDocument()
    {
        _document.Close(false); // never save test documents
    }

    [Test]
    public async Task Create_XYZ_ValidDistance()
    {
        var point = new XYZ(3, 4, 5);

        await Assert.That(point.DistanceTo(XYZ.Zero)).IsEqualTo(7.07).Within(0.01);
    }

    [Test]
    public async Task Wall_Create_HasExpectedLength()
    {
        var lengthFeet = UnitUtils.ConvertToInternalUnits(5000, UnitTypeId.Millimeters);

        Wall wall;
        using (var transaction = new Transaction(_document, "Seed wall"))
        {
            transaction.Start();
            var level = Level.Create(_document, 0); // model changes always need a transaction
            var line = Line.CreateBound(XYZ.Zero, new XYZ(lengthFeet, 0, 0));
            wall = Wall.Create(_document, line, level.Id, false);
            transaction.Commit();
        }

        var length = wall.get_Parameter(BuiltInParameter.CURVE_ELEM_LENGTH).AsDouble();
        await Assert.That(UnitUtils.ConvertFromInternalUnits(length, UnitTypeId.Millimeters))
            .IsEqualTo(5000).Within(0.5);
    }

    [Test]
    public async Task Collector_FindsOnlyWalls()
    {
        using (var transaction = new Transaction(_document, "Seed wall and floor"))
        {
            transaction.Start();
            var level = Level.Create(_document, 0);
            var size = UnitUtils.ConvertToInternalUnits(4000, UnitTypeId.Millimeters);
            Wall.Create(_document, Line.CreateBound(XYZ.Zero, new XYZ(size, 0, 0)), level.Id, false);
            var corners = new[] { XYZ.Zero, new XYZ(size, 0, 0), new XYZ(size, size, 0), new XYZ(0, size, 0) };
            var outline = new CurveLoop();
            for (var i = 0; i < corners.Length; i++)
                outline.Append(Line.CreateBound(corners[i], corners[(i + 1) % corners.Length]));
            var floorType = new FilteredElementCollector(_document).OfClass(typeof(FloorType)).FirstElementId();
            Floor.Create(_document, new List<CurveLoop> { outline }, floorType, level.Id); // Revit 2022+
            transaction.Commit();
        }

        var walls = new FilteredElementCollector(_document)
            .OfCategory(BuiltInCategory.OST_Walls)
            .WhereElementIsNotElementType()
            .ToElements();

        await Assert.That(walls.Count).IsEqualTo(1);
        await Assert.That(walls.All(element => element is Wall)).IsTrue();
    }
}
