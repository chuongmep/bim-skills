# Viewer

The APS Viewer (v7) is a JavaScript library that streams SVF2 derivatives into a web page.

## Minimal page

```html
<link rel="stylesheet" href="https://developer.api.autodesk.com/modelderivative/v2/viewers/7.*/style.min.css">
<script src="https://developer.api.autodesk.com/modelderivative/v2/viewers/7.*/viewer3D.min.js"></script>
<div id="viewer" style="position:absolute;inset:0"></div>
<script>
  const urn = "<base64url urn>";
  const options = {
    env: "AutodeskProduction2",
    api: "streamingV2",            // "streamingV2_EU" for EMEA data
    getAccessToken: async (done) => {
      const r = await fetch("/api/viewer-token");   // your server: viewables:read only
      const t = await r.json();
      done(t.access_token, t.expires_in);
    },
  };
  Autodesk.Viewing.Initializer(options, () => {
    const viewer = new Autodesk.Viewing.GuiViewer3D(document.getElementById("viewer"));
    viewer.start();
    Autodesk.Viewing.Document.load("urn:" + urn,
      (doc) => viewer.loadDocumentNode(doc, doc.getRoot().getDefaultGeometry()),
      (code, msg) => console.error("Load failed", code, msg));
  });
</script>
```

Pin a version (`7.100`, for example) in production instead of `7.*`.

## Rules

* The page gets its token from **your** endpoint, scoped `viewables:read`; never embed the
  client secret or a `data:*` token in the page.
* Wait for the manifest to reach `success` before loading.
* Properties in the viewer: `viewer.getProperties(dbId, ...)` or
  `viewer.model.getBulkProperties(dbIds, {propFilter: [...]}, ...)`; selection with
  `viewer.getSelection()`; isolate and color with `viewer.isolate(ids)` and
  `viewer.setThemingColor(id, new THREE.Vector4(r, g, b, 1))`.
* Map viewer objects to model elements with `externalId` (Revit UniqueId) from
  `viewer.model.getExternalIdMapping(...)`, not by dbId, which changes between versions.
* Built-in extensions: `Autodesk.DocumentBrowser` (sheets and views),
  `Autodesk.AEC.LevelsExtension`, `Autodesk.Measure`, `Autodesk.Section`,
  `Autodesk.DataVisualization` (sensor heat maps for digital twins).
* Several models in one scene: `viewer.loadDocumentNode(doc2, node, {keepCurrentModels: true, globalOffset: ...})`
  with the same global offset so they line up.
