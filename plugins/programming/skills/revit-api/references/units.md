# Units in the Revit API

## Internal units

| Quantity | Internal unit |
|---|---|
| Length | foot |
| Area | square foot |
| Volume | cubic foot |
| Angle | radian |
| Temperature | Kelvin |

The API reads and writes these values whatever the project units are. Convert only at
the boundary: user input, file import or export, and display.

```csharp
double feet = UnitUtils.ConvertToInternalUnits(3000, UnitTypeId.Millimeters);
double mm   = UnitUtils.ConvertFromInternalUnits(wallLength, UnitTypeId.Millimeters);
double m2   = UnitUtils.ConvertFromInternalUnits(area, UnitTypeId.SquareMeters);
double deg  = UnitUtils.ConvertFromInternalUnits(angle, UnitTypeId.Degrees);
```

Keep these conversions in one helper class, or use the Nice3point extensions
(`3000d.FromMillimeters()`, `length.ToMillimeters()`). Never spread `304.8` through the
code.

## Project units and formatting

`doc.GetUnits()` returns the project's display settings for each spec. Show values the
way the user configured them:

```csharp
Units units = doc.GetUnits();
string text = UnitFormatUtils.Format(units, SpecTypeId.Length, wallLength, false);

if (UnitFormatUtils.TryParse(units, SpecTypeId.Length, "3 000 mm", out double parsed))
{
    // parsed is in feet
}

FormatOptions fo = units.GetFormatOptions(SpecTypeId.Length);
ForgeTypeId displayUnit = fo.GetUnitTypeId();   // e.g. UnitTypeId.Millimeters
double accuracy = fo.Accuracy;                  // display rounding, not storage
```

Watch for these:

* `AsValueString()` and `UnitFormatUtils.Format` round to the display accuracy, so never
  parse those strings back for calculations.
* `Parameter.SetValueString("3000")` reads the string in **display units**, so the same
  code behaves differently in a metre project and a millimetre project. Use `Set(double)`
  with internal units instead.
* Decimal separators and digit grouping follow the project and the OS locale.
* Specs that are not lengths, such as slope, currency, electrical or HVAC quantities,
  have their own internal units. Read `Definition.GetDataType()` and convert with the
  matching `UnitTypeId`, not a length unit.

## ForgeTypeId migration (Revit 2021-2022)

| Old (removed) | Now |
|---|---|
| `DisplayUnitType.DUT_MILLIMETERS` | `UnitTypeId.Millimeters` |
| `UnitType.UT_Length` | `SpecTypeId.Length` |
| `ParameterType.Length` | `SpecTypeId.Length` (`Definition.GetDataType()`) |
| `BuiltInParameterGroup.PG_GEOMETRY` | `GroupTypeId.Geometry` |

Compare `ForgeTypeId` values with `==` or `.Equals`. Do not compare their `TypeId`
strings: those carry a version suffix.
