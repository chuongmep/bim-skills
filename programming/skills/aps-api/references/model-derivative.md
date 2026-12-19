# OSS and Model Derivative

Object Storage Service (OSS) holds app-owned files; Model Derivative translates them (and
files in Forma/ACC) into viewables (SVF2), other formats and property data.

## Buckets

`POST /oss/v2/buckets` with `{"bucketKey": "...", "policyKey": "transient|temporary|persistent"}`
and header `x-ads-region: US` (or `EMEA`, `AUS`, ... as the OSS docs list).

* Bucket keys are **globally unique** across all APS apps: 3-128 characters of
  `a-z 0-9 _ - .`. Prefix with your client id or company to avoid clashes.
* Policies: `transient` 24 hours, `temporary` 30 days, `persistent` until deleted.

## Upload (signed S3)

1. `GET /oss/v2/buckets/{bucket}/objects/{key}/signeds3upload?parts=N&minutesExpiration=60`
   returns `uploadKey` and `urls` (one per part). One request hands out at most 25 URLs:
   for more parts ask again with `firstPart=26&parts=...&uploadKey=...` (same upload key),
   and check you got one URL per part before completing. `aps.py upload` does this.
2. `PUT` each part to its URL, no `Authorization` header. Parts are at least 5 MB except
   the last; ask for more URLs (`firstPart`) if they expire.
3. `POST /oss/v2/buckets/{bucket}/objects/{key}/signeds3upload` with `{"uploadKey": "..."}`.
   **Required even for one part**; without it the object does not exist.

The response `objectId` (`urn:adsk.objects:os.object:{bucket}/{key}`) is what you encode
into the URN. Download: `GET .../signeds3download`, then fetch the URL.

## URN

`urn = base64url(objectId or versionId)` with `=` padding removed. Most Model Derivative
paths take this URN.

## Translate

```http
POST /modelderivative/v2/designdata/job
x-ads-force: true            (only to translate again)

{
  "input":  {"urn": "<urn>"},
  "output": {"formats": [{"type": "svf2", "views": ["2d", "3d"]}]}
}
```

* Zip with references (Revit links, Navisworks appended files, assemblies): upload the zip
  and set `"compressedUrn": true, "rootFilename": "main.rvt"`.
* Data outside the US: send header `region: EMEA` (or `AUS`, `CAN`, `DEU`, `IND`, `JPN`,
  `GBR`; `US` is the default) on the job and on every manifest, metadata and properties call
  for that URN. The body `output.destination.region` attribute is deprecated in favour of
  the header. The older EMEA route `/modelderivative/v2/regions/eu/designdata/...` still
  appears in samples; do not mix it with the header for one URN. Keep storage in the same
  region. Source: Model Derivative "POST job" reference (read December 2026).
* Other outputs: `ifc` (from Revit, with an export setting name), `obj`, `stl`, `step`,
  `iges`, `dwg`, `thumbnail`. Check the supported translations table for each input type.
* Files in Forma/ACC are translated on upload; read their manifest instead of starting a job.

## Poll the manifest

`GET /modelderivative/v2/designdata/{urn}/manifest`: `status` is `pending`, `inprogress`,
`success`, `failed` or `timeout`; `progress` is a percentage string. Poll every 5-30 seconds
with backoff, or subscribe to the `extraction.finished` webhook. Read `messages` in each
derivative for warnings (missing links, unsupported elements).

SVF2 derivatives are for streaming to the Viewer only; they cannot be downloaded.

## Metadata and properties

| Call | Returns |
|---|---|
| `GET .../{urn}/metadata` | Model views (viewables) with their `guid`; pick `role: 3d` |
| `GET .../{urn}/metadata/{guid}` | Object tree (`objectid`, name, children) |
| `GET .../{urn}/metadata/{guid}/properties` | Properties of every object, grouped by category |
| `POST .../{urn}/metadata/{guid}/properties:query` | Filtered, paged properties (by object ids, fields) |
| `GET .../{urn}/thumbnail` | PNG thumbnail |
| `DELETE .../{urn}/manifest` | Remove all derivatives |

The first properties call on a large model can return **202** while the data is prepared:
wait and retry. Responses above about 20 MB need `forceget=true` or the query endpoint.
`objectid` here is the viewer's dbId; the Revit `externalId` is the element's UniqueId.
