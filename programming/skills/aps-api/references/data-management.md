# Data Management API

Hubs, projects, folders, items and versions in Autodesk Forma (ACC), BIM 360, Fusion and
A360. JSON:API format: requests that send a body use `Content-Type: application/vnd.api+json`.

## Ids

| Object | Example | Notes |
|---|---|---|
| Hub | `b.1a2b...` | `b.` = Forma/ACC/BIM 360 account; `a.` = A360/Fusion personal hub |
| Project | `b.9f8e...` | Forma/ACC APIs (issues, admin) use the id **without** `b.` |
| Folder | `urn:adsk.wipprod:fs.folder:co.xxxx` | URL-encode in paths |
| Item (lineage) | `urn:adsk.wipprod:dm.lineage:xxxx` | Stable across versions |
| Version | `urn:adsk.wipprod:fs.file:vf.xxxx?version=3` | Base64url of this is the viewer/derivative URN |

## Browse

| Call | Returns |
|---|---|
| `GET /project/v1/hubs` | Hubs the token can see |
| `GET /project/v1/hubs/{hub_id}/projects` | Projects (paged) |
| `GET /project/v1/hubs/{hub_id}/projects/{project_id}/topFolders` | *Project Files*, *Plans*, ... (respects the user's permissions with 3LO) |
| `GET /data/v1/projects/{project_id}/folders/{folder_id}/contents` | Sub-folders and items; `filter[type]=items`, `page[limit]=200` |
| `GET /data/v1/projects/{project_id}/items/{item_id}` | Item with its tip version in `included` |
| `GET /data/v1/projects/{project_id}/items/{item_id}/versions` | Version history |
| `GET /data/v1/projects/{project_id}/folders/{folder_id}/search?filter[attributes.displayName]-contains=rvt` | Search a folder tree |

Follow `links.next.href` until it is absent. The derivative URN of a version is in
`relationships.derivatives.data.id` (already base64url).

## Upload a file into a project folder

1. **Storage location:** `POST /data/v1/projects/{project_id}/storage` with a body naming the
   file and the target folder. The response `data.id` is an object id like
   `urn:adsk.objects:os.object:wip.dm.prod/abc.rvt`: bucket `wip.dm.prod`, object key `abc.rvt`.
2. **Upload bytes** with the signed S3 flow (see [model-derivative.md](model-derivative.md#upload-signed-s3)):
   `GET /oss/v2/buckets/wip.dm.prod/objects/abc.rvt/signeds3upload`, `PUT` to the URL(s),
   then `POST` the same path with the `uploadKey` to complete.
3. **First version:** `POST /data/v1/projects/{project_id}/items` with the item (extension
   `items:autodesk.bim360:File` for Forma/ACC/BIM 360, `items:autodesk.core:File` for
   Fusion/A360) and its first version in `included` pointing at the storage id.
   **Later versions:** `POST /data/v1/projects/{project_id}/versions` with the item as
   relationship.
4. Forma/ACC translates the new version itself; poll its derivative manifest.

Uploads into a folder need `data:create` (and `data:write` for new versions), and the user
or service account needs upload permission on that folder.

## Download

Read the version's `relationships.storage.data.id`, split it into bucket and object key,
then `GET /oss/v2/buckets/{bucket}/objects/{key}/signeds3download` and fetch the returned URL.

## Pitfalls

* Revit cloud worksharing models: only **published** versions are visible as versions;
  the live central model is not downloadable through this API.
* Folder and item ids contain `:` and `?`: URL-encode them when building paths.
* With 2-legged tokens, folder permissions are not applied; show users only what they
  may see, or use 3-legged tokens.
