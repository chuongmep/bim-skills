---
name: aps-api
description: "Programs Autodesk Platform Services (APS, formerly Forge): OAuth tokens (2-legged, 3-legged, Secure Service Accounts), Developer Hub and Free/Paid tier limits, Data Management and OSS uploads, Model Derivative (SVF2, manifest, properties), the Viewer, Forma (ACC) and BIM 360 APIs, the AEC Data Model GraphQL API, the Automation API (Design Automation) for Revit and AutoCAD, and webhooks. Includes aps.py, a dependency-free CLI for tokens, hubs, uploads, translations, properties, issues, work items and webhooks. Use when the user mentions APS, Forge, developer.api.autodesk.com, a URN, SVF2, the Viewer, Forma or ACC API, BIM 360 API, Design Automation or Automation API, or gets 401, 403, 429 or \"client credentials are invalid\" from Autodesk cloud APIs. Not for desktop Revit add-ins (see revit-api) or Navisworks plug-ins (see navisworks-api)."
license: MIT
compatibility: "Scripts need uv and Python 3.10+; dependencies install on first run. Needs an APS app (client ID and secret) and network access to Autodesk Platform Services."
---

# APS API

> **Directory build.** The scripts and code templates of this skill are not bundled here; the commands below run them from chuongmep/bim-skills at `v0.10.2`. Installing from GitHub (`/plugin marketplace add chuongmep/bim-skills`) keeps them in the plugin.

Autodesk Platform Services (APS) is the REST/GraphQL layer over Autodesk's cloud:
Autodesk Forma (Autodesk Construction Cloud until March 2026), BIM 360, Fusion and the
model translation service. This skill is the one home for APS rules. Open the reference
for the task:

| Task | Read |
|---|---|
| Tokens, scopes, 2LO vs 3LO vs SSA, hub provisioning, 401/403 | [references/auth.md](references/auth.md) |
| Hubs, projects, folders, items, versions, upload a file into a project | [references/data-management.md](references/data-management.md) |
| Buckets, upload, translate to SVF2, manifest, properties, regions | [references/model-derivative.md](references/model-derivative.md) |
| Show a model in a web page | [references/viewer.md](references/viewer.md) |
| Issues, RFIs, admin, model coordination, webhooks | [references/forma-acc.md](references/forma-acc.md) |
| Elements and parameters of Revit models as data (GraphQL) | [references/aec-data-model.md](references/aec-data-model.md) |
| Run Revit, AutoCAD, Inventor, 3ds Max in the cloud | [references/design-automation.md](references/design-automation.md) |

## Cost and access (check before any batch job)

Last verified: 2026-12-17 (APS blog "APS business model evolution" and "How to create a
Developer Hub and migrate your applications").

* **Free and Paid tiers since 8 December 2025.** *Rated* APIs are the Automation API
  (Design Automation), Model Derivative, Flow Graph Engine and Reality Capture; all other
  APIs are unrated. On Free, each rated API has a monthly cap, and above the cap that API
  is **suspended until the next month** unless you move to Paid. Paid is metered: Flex
  tokens (prepaid, used first) and/or pay-as-you-go. A batch of `translate --force` calls
  or Design Automation work items spends quota: count the jobs and check the cap in the
  APS portal first.
* **Every app must sit in a Developer Hub**, created by a team admin in
  manage.autodesk.com (*Products and Services > Hubs > APS developer hub*). An app outside
  a hub is archived: calls fail with HTTP 400 "Application must be assigned to a
  Developer Hub." or token calls with "The client credentials are invalid." Moving the
  app into a hub un-archives it.

## Quick start with aps.py

Create a Server-to-Server app inside your Developer Hub (aps.autodesk.com), then:

```bash
export APS_CLIENT_ID=... APS_CLIENT_SECRET=...      # PowerShell: $env:APS_CLIENT_ID="..."
uv run https://raw.githubusercontent.com/chuongmep/bim-skills/v0.10.2/plugins/programming/skills/aps-api/scripts/aps.py hubs                            # hubs the app is provisioned in
uv run https://raw.githubusercontent.com/chuongmep/bim-skills/v0.10.2/plugins/programming/skills/aps-api/scripts/aps.py projects b.<account-id>
uv run https://raw.githubusercontent.com/chuongmep/bim-skills/v0.10.2/plugins/programming/skills/aps-api/scripts/aps.py contents b.<project-id>         # top folders, then: contents b.<project-id> <folder-urn>
uv run https://raw.githubusercontent.com/chuongmep/bim-skills/v0.10.2/plugins/programming/skills/aps-api/scripts/aps.py upload model.rvt --bucket my-app-models   # prints the object id and its URN
uv run https://raw.githubusercontent.com/chuongmep/bim-skills/v0.10.2/plugins/programming/skills/aps-api/scripts/aps.py translate <urn> --wait          # SVF2, 2D and 3D views
uv run https://raw.githubusercontent.com/chuongmep/bim-skills/v0.10.2/plugins/programming/skills/aps-api/scripts/aps.py properties <urn> --format csv --output props.csv
uv run https://raw.githubusercontent.com/chuongmep/bim-skills/v0.10.2/plugins/programming/skills/aps-api/scripts/aps.py issues <project-id>             # Forma/ACC issues (no "b." prefix)
uv run https://raw.githubusercontent.com/chuongmep/bim-skills/v0.10.2/plugins/programming/skills/aps-api/scripts/aps.py graphql query.graphql --token "$APS_TOKEN"   # AEC Data Model, 3-legged
```

`--token` (or `APS_TOKEN`) uses a token you already have (for example a 3-legged one);
otherwise the script gets a 2-legged token with the scopes each command needs. Add
`--region EMEA` (or `AUS`, `CAN`, `DEU`, `IND`, `JPN`, `GBR`, case-insensitive) for data
stored outside the US; any other value stops with exit 2 before a call is made. Run
`--help` on a command for its options (bucket checks, `--force`, GraphQL variables).

Also in aps.py, run when needed:

```bash
uv run https://raw.githubusercontent.com/chuongmep/bim-skills/v0.10.2/plugins/programming/skills/aps-api/scripts/aps.py workitem <id> --wait --report   # Automation API run: status + log tail; exit 1 on failure
uv run https://raw.githubusercontent.com/chuongmep/bim-skills/v0.10.2/plugins/programming/skills/aps-api/scripts/aps.py webhooks list
uv run https://raw.githubusercontent.com/chuongmep/bim-skills/v0.10.2/plugins/programming/skills/aps-api/scripts/aps.py webhooks create --event dm.version.added --folder <folder-urn> --callback https://...
uv run https://raw.githubusercontent.com/chuongmep/bim-skills/v0.10.2/plugins/programming/skills/aps-api/scripts/aps.py webhooks verify body.json --secret "$APS_WEBHOOK_SECRET" --signature "sha1hash=..."
```

`webhooks verify` checks a saved callback offline: the `x-adsk-signature` header is
`sha1hash=` plus the HMAC-SHA1 of the **raw** body with your secret token (set once with
`POST /webhooks/v1/tokens`). Uploads into a project folder are plain REST calls, shown in
[references/data-management.md](references/data-management.md).

## Rules

* **Pick the token by whose data it is.** App-owned buckets: 2-legged. Files in Forma,
  ACC, BIM 360 or Fusion: 3-legged (user's permissions) or 2-legged after a hub admin
  adds the client id under *Custom Integrations*; Secure Service Accounts (SSA) when a
  server needs user context without a person signing in. AEC Data Model: 3-legged or
  SSA only.
* **Least scopes.** `data:read` to browse and read properties, `data:write`/`data:create`
  to upload, `bucket:create`/`bucket:read` for OSS, `viewables:read` for a viewer token,
  `code:all` for Design Automation. Never send a token with write scopes to a browser.
* **Secrets stay on the server.** The client secret never goes into front-end code,
  notebooks you share, logs or git. Viewer pages get a short-lived `viewables:read` token
  from your own endpoint.
* **Ids differ per API.** Data Management uses `b.<guid>` for hub and project ids; the
  Forma/ACC APIs (issues, admin, cost) use the bare `<guid>`. Strip or add `b.` at the
  boundary.
* **URNs are base64url without padding** of the object id or version id
  (`urn:adsk.objects:os.object:bucket/key`, `urn:adsk.wipprod:fs.file:vf...?version=3`).
  `aps.py urn <id>` converts.
* **Everything long-running is asynchronous.** Translation, Design Automation work items
  and large uploads: start, then poll (`manifest`, work item status) with backoff, or use
  webhooks. Never assume success from the 200/201 of the start call.
* **Handle 429.** Wait the `Retry-After` seconds, then retry with exponential backoff;
  cache data that rarely changes (hubs, projects, folder trees); use the largest page
  size and follow `links.next`.
* **Region is part of the address.** Data outside the US stays there: create the bucket
  with `x-ads-region`, send the Model Derivative `region` header on the job *and* on every
  manifest, metadata and properties call, and keep storage and translation in the same
  region.
* **Prefer the official SDKs in apps** (`@aps_sdk/*` for Node.js, `Autodesk.*` NuGet
  packages for .NET; Python has no official SDK, use `requests`/`httpx` or `aps.py` as a
  pattern). They handle paging, retries and token refresh.

* **Property values are display strings.** Model Derivative `properties` returns values
  such as `"3000 mm"` or `"9.84 ft"` in the source model's units, and `aps.py properties`
  writes them as they come. Parse the number and the unit, and convert to SI before any
  sum or comparison.

## Limits

* No access to the live central model of a Revit cloud-workshared project: APIs see
  published versions only (Data Management, Model Derivative, AEC Data Model).
* SVF2 derivatives stream to the Viewer and cannot be downloaded; use SVF or OBJ/STL/IFC
  outputs when you need files.
* The AEC Data Model is read-only and indexes only Revit 2024+ models published to an
  enabled hub; changes go through the Automation API.
* The Automation API has no UI, desktop fonts, printers or add-ins, and each work item
  has a processing time limit; one model per work item.
* Rated APIs stop for the rest of the month when a Free-tier cap is reached (Cost and
  access). Endpoints, scopes and region support change often: check each endpoint's
  reference page before relying on the details here.
* aps.py covers reading, OSS upload, translation, issues (read), GraphQL, work item
  status and webhooks; it does not create AppBundles or Activities, write issues, or page
  `properties:query` for very large models (use `--forceget` or the SDK).

## Pitfalls

| Symptom | Cause |
|---|---|
| 401 | Expired token (1 hour), wrong `Basic` header, or a v1 endpoint (`/authentication/v1` is gone) |
| "client credentials are invalid" with the right id and secret, or 400 "must be assigned to a Developer Hub" | App archived because it is not in a Developer Hub (Cost and access) |
| A rated API (Model Derivative, Automation) stops working mid-month | Free-tier cap reached: suspended until next month, or move to Paid |
| 403 on Forma/ACC/BIM 360 data | Client id not added under *Custom Integrations*, user not on the project, or missing scope |
| 403 on ACC admin endpoints with 3LO | Some `/hq/v1` endpoints are 2-legged only unless Autodesk enables 3LO for your client id |
| 404 project | `b.` prefix missing (Data Management) or present (Forma/ACC APIs) |
| Translation `failed` on Revit | Unsupported or cloud-workshared source, linked files not uploaded as references, or a corrupt upload (complete the signed S3 upload) |
| Viewer shows nothing | Token lacks `viewables:read`, wrong region, or manifest not `success` yet |
| Upload stuck at 0 bytes | Uploaded to the signed URL but never called *complete upload* |

More per API in the Pitfalls of [references/data-management.md](references/data-management.md),
[references/forma-acc.md](references/forma-acc.md) and
[references/design-automation.md](references/design-automation.md).

## Verify

1. `aps.py hubs` lists the expected hub: auth, Developer Hub membership and provisioning
   work.
2. After an upload, `aps.py manifest <urn> --wait` reaches `success`, and `properties`
   returns objects with the parameters you expect.
3. Write calls (issues, uploads, Design Automation) are tried in a test project first.

Sources (read December 2026): aps.autodesk.com documentation (OAuth v2, Data Management,
Model Derivative job POST `region` header, Viewer, ACC issues, AEC Data Model, Design
Automation, SSA); the ACC to Forma rename (24 March 2026) is announced on the APS blog
("Get to know the new Autodesk Forma industry cloud"). APS changes often: check the
reference page of each endpoint before relying on details here.

## Resources

Libraries, SDKs, samples and tools: [references/resources.md](references/resources.md).
