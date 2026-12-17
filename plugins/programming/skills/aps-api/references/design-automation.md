# Design Automation

Runs your add-in on Autodesk's servers with a headless engine: Revit, AutoCAD, Inventor,
3ds Max. APS now names it the **Automation API** in pricing and new docs (Revit
Automation, AutoCAD Automation); the endpoints keep the `/da/...` paths. Token: 2-legged
with `code:all`.

**Cost:** a rated API since 8 December 2025. On the Free tier it has a monthly cap and is
suspended until the next month once the cap is used; on Paid it is metered by processing
time (Flex tokens or pay-as-you-go). Failed and timed-out work items still consume time.
See "Cost and access" in [SKILL.md](../SKILL.md); last verified: 2026-12-17.

**Engines change under you.** On 21 September 2026 APS moved the Revit 2026 engine to
Revit 2026.5 on .NET 10 and does not keep the older build. Most AppBundles kept working;
those that hit a .NET 10 breaking change (or a third-party library that does) must be
rebuilt and re-uploaded. Test AppBundles against the matching desktop update (here Revit
2026.5) with the local debugging tool before each announced engine upgrade (APS blog
"Revit Automation engine upgrading to Revit 2026.5 and .NET 10", last verified:
2026-12-17).

Base URL in the tutorials: `https://developer.api.autodesk.com/da/us-east/v3`. Regional
hosts are listed in the Design Automation regionalization guide; with the same nickname
and names in every region, the fully qualified ids stay the same.

## Pieces

| Piece | What it is | Call |
|---|---|---|
| Nickname | Readable owner name for your app (max 20 chars, `A-Za-z0-9_`) | `PATCH /forgeapps/me` `{"nickname": "..."}`, once, before anything else |
| AppBundle | Zip of your add-in (`.bundle` folder with `PackageContents.xml`) | `POST /appbundles` → upload the zip with the returned form → `POST /appbundles/{id}/aliases` |
| Activity | Engine version, command line, parameters, which AppBundles | `POST /activities` → `POST /activities/{id}/aliases` |
| WorkItem | One run with real input and output URLs | `POST /workitems`, then `GET /workitems/{id}` |

Ids are `nickname.Name+alias`, for example `myco.ExportSchedules+prod`. List engines with
`GET /engines` (for example `Autodesk.Revit+2026`).

## Revit specifics

* The add-in implements `IExternalDBApplication` and handles
  `DesignAutomationBridge.DesignAutomationReadyEvent`; no UI, no `UIApplication`.
* Command line: `$(engine.path)\\revitcoreconsole.exe /i "$(args[inputFile].path)" /al "$(appbundles[ExportSchedules].path)"`.
* Inputs and outputs are URLs: signed OSS URLs, or Forma/ACC URLs with an
  `Authorization: Bearer <3-legged token>` header in the argument. Revit cloud models are
  opened by passing an `adsk3LeggedToken` argument.
* Set the result argument's `verb` to `put` and give a writable URL (signed S3 upload).

## Run and check

1. Test the add-in locally with `revitcoreconsole`-style automation or a desktop harness first.
2. Submit the work item; poll status: `pending`, `inprogress`, `success`, or a failure such
   as `failedInstructions`, `failedDownload`, `failedUpload`, `failedLimitProcessingTime`.
3. Read `reportUrl` for every run, including successful ones: it holds the engine log.
   `aps.py workitem <id> --wait --report` polls the status and prints the log tail (exit 1
   on a failed or cancelled run). The report URL is pre-signed: fetch it without the APS
   token.
4. Use `onComplete` callbacks instead of tight polling for batch runs.

## Pitfalls

* Version every change: upload a new AppBundle version and move the alias; never reuse an
  alias for an untested build.
* Work items have processing time limits; split large batches into one model per work item.
* Fonts, printers and add-ins of a desktop install are not there; bundle what you need.
