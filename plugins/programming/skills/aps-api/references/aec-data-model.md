# AEC Data Model API (GraphQL)

Reads Revit models stored in Forma/ACC as granular data: elements, their properties and
relationships, without downloading or translating files.

## Basics

* Endpoint: `POST https://developer.api.autodesk.com/aec/graphql`, body
  `{"query": "...", "variables": {...}}`.
* Token: **3-legged or SSA** (user context). Plain 2-legged tokens are not documented as
  supported and fail in practice (unverified: the AEC Data Model FAQ does not say).
* Region header for non-US data (`US` default; `EMEA`, `AUS` and more as the endpoint page
  lists). Australian data fails without it.
* Data comes from Revit 2024 and later models published to a hub where the AEC Data Model
  is available; older files are not indexed.
* Rate limits are in points per query cost; ask only for the fields you need and page.

## Shape of a query

Hubs → projects → element groups (one per Revit model) → elements. Use introspection or the
APS GraphQL explorer to confirm field names, which change between releases.

```graphql
query Walls($elementGroupId: ID!, $cursor: String) {
  elementsByElementGroup(
    elementGroupId: $elementGroupId
    filter: {query: "property.name.category==Walls"}
    pagination: {cursor: $cursor, limit: 100}
  ) {
    pagination { cursor }
    results {
      id
      name
      properties(filter: {names: ["Length", "Area", "Fire Rating"]}) {
        results { name value definition { units { name } } }
      }
    }
  }
}
```

Run it with `aps.py graphql walls.graphql --var elementGroupId=... --token YOUR_APS_TOKEN`.
Repeat with the returned `cursor` until it is null.

## When to use what

| Need | Use |
|---|---|
| Element properties of Revit models in a hub, filtered server-side | AEC Data Model |
| Any file type, or properties of app-owned files | Model Derivative properties |
| Change the model | Design Automation for Revit (the AEC Data Model is read-only) |
