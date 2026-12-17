# Clash results to issues@1 JSON

Read this when exporting Clash Detective results from code to `bim-skills/issues@1`
(read by `clash-triage` and `bcf-workflow`).

`test` is a `ClashTest` you ran (see SKILL.md), `issues` a list you serialise with
Newtonsoft.Json. The `switch` expression needs `<LangVersion>8.0</LangVersion>` or later in
a .NET Framework 4.8 project (the default there is C# 7.3).

```csharp
double toMetres = UnitConversion.ScaleFactor(doc.Units, Units.Meters);
foreach (var result in test.Children.OfType<ClashResult>())   // also walk ClashResultGroup.Children
{
    var c = result.Center;
    issues.Add(new {
        id = result.Guid.ToString(), title = result.DisplayName, category = "clash",
        severity = result.Distance * toMetres < -0.05 ? "major" : "minor",   // first pass;
                                                                // clash-triage sets the final one
        status = result.Status switch {
            ClashResultStatus.Reviewed => "in-progress", ClashResultStatus.Approved => "closed",
            ClashResultStatus.Resolved => "resolved", _ => "open" },   // same map as navisworks-clash
        location = new[] { c.X * toMetres, c.Y * toMetres, c.Z * toMetres },
        data = new { key = ClashKey(test.DisplayName, result),
                     result_guid = result.Guid.ToString("N"),
                     distance_m = result.Distance * toMetres, test = test.DisplayName } });
}

// Stable key: hash of the test name and the two item GUIDs (order-independent).
// result.Guid alone changes when a test is reset or compacted.
static string ClashKey(string testName, ClashResult r)
{
    string Id(ModelItem i) => i != null && i.InstanceGuid != Guid.Empty ? i.InstanceGuid.ToString("N") : "";
    string a = Id(r.Item1), b = Id(r.Item2);
    if (a == "" || b == "") return r.Guid.ToString("N");   // no item GUID (some formats): fall back
    string text = testName + "|" + (string.CompareOrdinal(a, b) < 0 ? a + "|" + b : b + "|" + a);
    using (var sha = System.Security.Cryptography.SHA1.Create())   // .NET Framework 4.8: no SHA1.HashData
    {
        var hash = sha.ComputeHash(System.Text.Encoding.UTF8.GetBytes(text));
        return BitConverter.ToString(hash).Replace("-", "").Substring(0, 12).ToLowerInvariant();
    }
}
```

`Center` is in model coordinates, so `location` is world metres only if the models were
appended in shared coordinates. `Distance` is negative for penetrations.

