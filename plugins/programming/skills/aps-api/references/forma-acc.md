# Forma (ACC) and BIM 360 APIs

Autodesk Construction Cloud became **Autodesk Forma** in March 2026 (Docs → Forma Data
Management, Build → Forma Build, account admin → hub admin). URLs, ids and endpoints did
not change; documentation is being renamed from "ACC ... API" to "Forma ... API".

These APIs live under `https://developer.api.autodesk.com/construction/...` and use the
project and account ids **without** the `b.` prefix.

## Common calls

| Area | Call |
|---|---|
| Projects in a hub | `GET /construction/admin/v1/accounts/{accountId}/projects` (filters, paging) |
| Create a project | `POST /construction/admin/v1/accounts/{accountId}/projects` |
| Project members | `GET/POST /construction/admin/v1/projects/{projectId}/users` |
| Issues | `GET /construction/issues/v1/projects/{projectId}/issues?filter[status]=open&limit=100&offset=0` |
| Create an issue | `POST /construction/issues/v1/projects/{projectId}/issues` (needs an `issueSubtypeId`) |
| Issue types | `GET /construction/issues/v1/projects/{projectId}/issue-types?include=subtypes` |
| Issue custom attributes | `GET /construction/issues/v1/projects/{projectId}/issue-attribute-definitions` |
| Model Coordination | `/bim360/modelset/v3/containers/{containerId}/modelsets`, clash results under `/bim360/clash/v3/containers/{containerId}/...` |
| BIM 360 account admin | `/hq/v1/accounts/{accountId}/...` (several are 2-legged only) |

RFIs, submittals, forms, cost, assets, photos, sheets and data connector each have their own
reference section; check the version in the path there before coding.

## Webhooks

`POST /webhooks/v1/systems/{system}/events/{event}/hooks` with a callback URL and a scope,
for example system `data`, event `dm.version.added`, scope `{"folder": "<folder urn>"}`.
Other systems: `derivative` (`extraction.finished`), `adsk.c4r` (Revit cloud worksharing
publish), `autodesk.construction.issues`. Set a hook secret and verify the
`x-adsk-signature` HMAC on every callback; answer quickly (queue the work) or APS retries
and eventually disables the hook.

## Mapping to issues JSON

To bring Forma issues into the bim-skills issues JSON (for `qaqc-report` or `bcf-workflow`):
`id` = `displayId`, `title`, `description`, `status` (`open`, `pending`, `in_review`,
`closed` → `open`, `in-progress`, `in-progress`, `closed`), `assigned_to` = `assignedTo`,
location from `linkedDocuments[].details.position` when the issue is pinned to a model.

## Pitfalls

* 2-legged calls that write (create issue, add user) need an `x-user-id` header naming the
  acting user, where the endpoint supports it; otherwise use 3-legged or SSA.
* Paging is `limit`/`offset` here, not `page[limit]` and `links.next` as in Data Management.
* EMEA hubs: send the region header the endpoint documents; data is not visible from US.
