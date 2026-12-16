# Search sets and selection sets

## Search set vs selection set

| | Search set | Selection set |
|---|---|---|
| Stores | the search criteria | the selected item IDs |
| After model refresh | re-evaluates, picks up new elements | can miss new or re-created elements |
| Use for | clash test inputs, discipline filters | one-off groups for a meeting or a viewpoint |

Use search sets for every clash test input.

## Creating a search set

1. Home > Find Items.
2. Choose the search scope (a file, a layer or the whole model) in the left pane.
3. Add conditions: Category / Property / Condition / Value. Combine with OR rows for
   alternatives. Typical properties:
   * Revit models (NWC from Revit): `Element > Category = Ducts`, `Element > System Type`,
     `Item > Source File`.
   * IFC models: `IFC > Entity = IfcDuctSegment` (the property tab name can differ by
     importer; check the Properties window), `Item > Name`, `Item > GUID`.
4. Find All to test, then Sets > Save Search, name it.

## Naming convention

`<Discipline> - <Content>` with a number prefix so they sort in matrix order:

```
01 ARC - Walls
02 ARC - Doors and Windows
10 STR - Beams and Columns
11 STR - Slabs
20 HVAC - Ductwork
21 HVAC - Equipment
30 PLU - Domestic water
31 DRN - Gravity drainage
40 FP - Sprinklers
50 ELE - Containment
```

Keep the same names in the clash matrix, the Navisworks tests and the triage rules.

## Sharing

Sets > Export Search Sets writes an XML file. Store it in the project CDE next to the
exported clash tests, and import it into every coordination NWF so teams test the same
things.

## Useful patterns

* Exclude insulation: a second condition `Element > Family does not contain Insulation`.
* System split for pipes: `System Type contains Sanitary` vs `contains Domestic`.
* By level: add `Element > Level = Level 3` to make per-storey tests for very large models.
