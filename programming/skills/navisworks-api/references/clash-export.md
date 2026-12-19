# Clash results to issues@1 JSON

Read this when exporting Clash Detective results from code to `bim-skills/issues@1`
(read by `clash-triage` and `bcf-workflow`).

`test` is a `ClashTest` you ran (see SKILL.md), `issues` a list you serialise with
Newtonsoft.Json. The `switch` expression needs `<LangVersion>8.0</LangVersion>` or later in
a .NET Framework 4.8 project (the default there is C# 7.3).

```csharp
double toMetres = UnitConversion.ScaleFactor(doc.Units, Units.Meters);
// Clashes between the same two objects (several leaf solids) share a key: one issue, deepest first.
foreach (var pair in Results(test).GroupBy(r => ClashKey(test.DisplayName, r)))
{
    var result = pair.OrderBy(r => r.Distance).First();
    var c = result.Center;
    issues.Add(new {
        id = result.Guid.ToString(), title = result.DisplayName, category = "clash",
        severity = result.Distance * toMetres < -0.05 ? "major" : "minor",   // first pass;
                                                                // clash-triage sets the final one
        status = result.Status switch {
            ClashResultStatus.Reviewed => "in-progress", ClashResultStatus.Approved => "closed",
            ClashResultStatus.Resolved => "resolved", _ => "open" },   // same map as navisworks-clash
        location = new[] { c.X * toMetres, c.Y * toMetres, c.Z * toMetres },
        data = new { key = pair.Key, clash_count = pair.Count(),
                     result_guid = result.Guid.ToString("N"),
                     distance_m = result.Distance * toMetres, test = test.DisplayName } });
}

// Every result, also inside (nested) groups.
static IEnumerable<ClashResult> Results(GroupItem parent) =>
    parent.Children.SelectMany(c => c is GroupItem g ? Results(g)
        : c is ClashResult r ? new[] { r } : Enumerable.Empty<ClashResult>());

// Stable key: hash of the test name and the two object GUIDs (order-independent).
// result.Guid alone changes when a test is reset or compacted.
static string ClashKey(string testName, ClashResult r)
{
    string Id(ModelItem i)   // nearest GUID from the object upwards, below the layer and file nodes
    {
        for (; i != null && !i.IsLayer && !i.HasModel; i = i.Parent)
            if (i.InstanceGuid != Guid.Empty) return i.InstanceGuid.ToString("N");
        return "";
    }
    // Item1/Item2 are the leaf geometry, which may have no GUID: start at the composite object
    string a = Id(r.CompositeItem1 ?? r.Item1), b = Id(r.CompositeItem2 ?? r.Item2);
    if (a == "" || b == "" || a == b) return r.Guid.ToString("N");   // no usable GUIDs: fall back
    string text = testName + "|" + (string.CompareOrdinal(a, b) < 0 ? a + "|" + b : b + "|" + a);
    using (var sha = System.Security.Cryptography.SHA1.Create())   // .NET Framework 4.8: no SHA1.HashData
    {
        var hash = sha.ComputeHash(System.Text.Encoding.UTF8.GetBytes(text));
        return BitConverter.ToString(hash).Replace("-", "").Substring(0, 12).ToLowerInvariant();
    }
}
```

Member names checked in the Navisworks 2026 API help (last verified: 2026-12-19); not run on a
model, so which nodes carry a GUID per source format is unverified. Count the fallback keys on
your own model: those clashes get a new key after a test reset.

`Center` is in model coordinates, so `location` is world metres only if the models were
appended in shared coordinates. `Distance` is negative for penetrations.

