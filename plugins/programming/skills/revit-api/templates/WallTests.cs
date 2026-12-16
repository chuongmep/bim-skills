// Example integration tests with Nice3point.TUnit.Revit (TUnit running inside Revit).
// Adapt the namespace and seed data. Lengths in the Revit API are in feet.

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
        var point = Application.Create.NewXYZ(3, 4, 5);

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
        var walls = new FilteredElementCollector(_document)
            .OfCategory(BuiltInCategory.OST_Walls)
            .WhereElementIsNotElementType()
            .ToElements();

        await Assert.That(walls.Count).IsEqualTo(0); // empty project
    }
}
