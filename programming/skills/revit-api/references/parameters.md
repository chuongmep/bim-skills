# Parameters in the Revit API

## Kinds of parameters

| Kind | Identity to use | Notes |
|---|---|---|
| Built-in | `BuiltInParameter.X` or `ParameterTypeId.X` | Same in every language and project |
| Shared | GUID from the shared parameter file | Same in every project that binds it; can be scheduled and tagged |
| Project (non-shared) | Name only | Breaks if renamed; two parameters can have the same name |
| Family | `FamilyParameter` via `doc.FamilyManager` (family documents only) | Becomes an instance or type parameter in the project |
| Global | `GlobalParametersManager` | Project-wide values, which can drive dimensions |

```csharp
var mark = element.get_Parameter(BuiltInParameter.ALL_MODEL_MARK);
var comments = element.GetParameter(ParameterTypeId.AllModelInstanceComments);   // Revit 2022+
var fire = element.get_Parameter(new Guid("00000000-0000-0000-0000-000000000000"));
// Name lookup: detect duplicates instead of silently taking the first match
var matches = element.GetParameters("Room Code");
if (matches.Count > 1) throw new InvalidOperationException("Duplicate parameter name 'Room Code'");
```

## Instance or type

```csharp
Parameter p = element.get_Parameter(bip)
              ?? doc.GetElement(element.GetTypeId())?.get_Parameter(bip);
```

* Instance and type parameters are bound per category with `InstanceBinding` or
  `TypeBinding`. Check `doc.ParameterBindings` when a parameter is missing.
* Writing a type parameter changes every instance of that type. If the user wants a
  change on one instance only, ask first: it may need a new type (`ElementType.Duplicate`).
* System families (walls, floors, ducts) keep many dimensions on the type, such as
  thickness and structure. Loadable families can have either.

## Reading and writing by StorageType

```csharp
switch (p.StorageType)
{
    case StorageType.Double:    double d = p.AsDouble(); break;        // internal units
    case StorageType.Integer:   int i = p.AsInteger(); break;          // Yes/No is 0/1, enums too
    case StorageType.String:    string s = p.AsString(); break;        // may be null
    case StorageType.ElementId: ElementId id = p.AsElementId(); break; // level, material, type...
    case StorageType.None: break;
}

if (p.IsReadOnly) return;   // calculated, formula-driven or reported: Set would throw
bool ok = p.Set(UnitUtils.ConvertToInternalUnits(3000, UnitTypeId.Millimeters));
if (!ok) { /* not set: report the element */ }
```

* `Set` throws `InvalidOperationException` on a read-only parameter, and `ArgumentException`
  for a double that is not finite; it returns `false` when the value was not set
  (`RevitAPI.xml` 2027). Check `IsReadOnly` first, then the returned `bool`.
* `AsString()` returns null for a parameter that is not a string. Use `AsValueString()`
  only to display a value.
* `HasValue` is false for a parameter that was never set. That is not the same as an
  empty string or 0.
* Parameters driven by a family formula, or reported parameters, are read-only.
* Enum-like integers (for example `WALL_KEY_REF_PARAM`, `FUNCTION_PARAM`) map to API enums.
  Cast them rather than comparing to magic numbers.

## Creating and binding shared parameters

1. `app.SharedParametersFilename = path;` then `app.OpenSharedParameterFile()`.
2. Get the group and the definition: `ExternalDefinition` (create it with
   `ExternalDefinitionCreationOptions(name, SpecTypeId.String.Text)` and a fixed `GUID`).
3. Build a `CategorySet`, then call `doc.ParameterBindings.Insert(definition, new InstanceBinding(cats), GroupTypeId.Data)`
   inside a transaction.
4. Restore the user's original shared parameter file path afterwards.

Keep the GUIDs in source control. A new GUID makes a different parameter, even if the
name is the same.
