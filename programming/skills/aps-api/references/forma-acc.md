# Forma (ACC) and BIM 360 APIs

Autodesk Construction Cloud became **Autodesk Forma** on 24 March 2026 (Docs → Forma Data
Management, Build → Forma Build, BIM Collaborate Pro → Forma Design Collaboration). Autodesk
says the API change is name-only: URLs, ids and endpoints did not change; documentation is
being renamed from "ACC ... API" to "Forma ... API". The API that used to be called the
"Forma API" (site design) is now the **Forma Site Design API**: when a user says "Forma
API", ask whether they mean the construction data (this file) or site design. Source: APS
blog "Get to know the new Autodesk Forma industry cloud"; last verified: 2026-12-17.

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
and eventually disables the hook. `aps.py webhooks list|create|delete|verify` covers these
calls (create sends `x-ads-region` outside the US).

## Mapping to issues JSON

To bring Forma issues into the bim-skills issues JSON (for `qaqc-report` or `bcf-workflow`):
`id` = `displayId`, `title`, `description`, and:

| Forma `status` | issues JSON `status` |
|---|---|
| `draft`, `open` | `open` |
| `pending`, `in_progress`, `in_review`, `in_dispute`, `not_approved` | `in-progress` |
| `completed` | `resolved` |
| `closed` | `closed` |
| anything else (Autodesk may add values) | `open`, and keep the raw value in `data.status` |

Keep the raw status in `data.status` in every case.

* `assignedTo` is an Autodesk **id** of a user, company or role, not a name;
  `assignedToType` says which. Put both in `data` (`data.assignedTo`, `data.assignedToType`)
  and set `assigned_to` only after resolving the id to a name (project users, companies or
  roles from the admin API); otherwise leave it `null`.
* `linkedDocuments[].details.position` is the pushpin position **in the viewable**
  (viewer/model space; `z` only for 3D views), with no unit or offset stated. The issues
  JSON `location` is world metres, so leave `location` `null` and keep the raw position in
  `data.pushpin`, unless you convert it: apply the model's units and the viewer's global
  offset (from the model metadata) and check one pin against a known point first.

Status values: ACC Issues v1 reference, "GET issues" (read December 2026).

## Pitfalls

* 2-legged calls that write (create issue, add user) need an `x-user-id` header naming the
  acting user, where the endpoint supports it; otherwise use 3-legged or SSA.
* Paging is `limit`/`offset` here, not `page[limit]` and `links.next` as in Data Management.
* Regions: Forma (ACC) APIs route automatically by region, so the US endpoint works for
  EMEA and AUS projects; an optional region header exists on some endpoints (APS blog,
  4 November 2024; `APAC` is replaced by `AUS`). Data Management, Model Derivative, OSS and
  Webhooks still need their region field or header (see `model-derivative.md`).
* Filter values are the raw statuses: `aps.py issues <project> --status in_progress`.
