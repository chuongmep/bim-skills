---
name: devops-ci-cd
description: "Sets up source control and CI/CD for an AEC firm's in-house code - Git branching and pull request reviews, GitHub Actions and Azure DevOps pipelines for add-ins, scripts and skill repos (build, test, code signing, release), semantic versioning and changelogs, secrets management, environments with approvals, and artefact retention. Use when the user creates or fixes a pipeline, chooses a branching model, automates releases of a Revit/AutoCAD add-in or script library, or stores signing certificates and API keys. Not for writing the add-in or its installer (revit-api and the other API skills) or rolling it out to workstations (software-deployment)."
license: MIT
---

# DevOps and CI/CD for AEC code

## 1. Repository and branching

| Team | Model | Rules |
|---|---|---|
| 1-5 developers, frequent releases | Trunk-based: short feature branches into `main` | `main` always releasable; tag to release |
| Several supported versions (e.g. per Revit year) | `main` plus `release/x.y` branches | Fixes go to `main` first, then cherry-pick |
| Scripts and skill repos | Trunk-based | Validation runs on every pull request |

* Protect `main`: pull request required, at least one review, CI green, no force push.
* One repo per product (add-in, script library, skill pack); keep `.gitignore` for `bin/`, `obj/`, `.vs/`, local configs and sample models.
* No models, client data or secrets in Git. Large test files go to Git LFS or a test-data share.

## 2. Pull request review checklist

* Builds for every supported host version; tests pass.
* Changes to transactions, file writes or deletes reviewed by a second person.
* No hard-coded paths, user names, server names or keys.
* Changelog entry and version bump where needed.

## 3. Pipeline stages

| Stage | Trigger | Does |
|---|---|---|
| Validate | Every push / PR | Restore, build all target versions (matrix), lint, unit tests, repo validators |
| Package | Merge to `main` | Build installer or bundle (see `revit-api` deployment reference), attach build number |
| Sign | Release tag | Sign DLLs and installer with the code-signing certificate, timestamped |
| Release | Tag `vX.Y.Z` | Create release with notes and artefacts; publish to the internal share or feed |
| Deploy | Manual approval | Hand over to `software-deployment` (pilot ring first) |

Copy [assets/build-addin.yml](assets/build-addin.yml) when setting up a GitHub pipeline: matrix Revit 2024-2027, unit tests, artefacts, build provenance, and release on `v*` tags signed with Microsoft Artifact Signing behind an approval gate. Copy [assets/azure-pipelines.yml](assets/azure-pipelines.yml) for the same build on Azure DevOps.

* **Version stamp.** The tag `v1.2.3` is stamped as `1.2.3` (MSBuild rejects a leading `v`); other builds get `0.0.0-ci.<run number>`, so two PR artefacts never share a version.
* **.NET runtime per Revit year.** Revit 2026.5 (released August 2026) and Revit 2027 run on .NET 10; the 2025 line moves in Revit 2025.5, planned for September 2026 but not confirmed as released on Autodesk's pages on 2026-12-19: check Help > About on a deployed machine. Autodesk changed only the runtime, not the API. AutoCAD, Civil 3D and Advance Steel 2026.1.2, Inventor 2026.4 and Vault 2026.4 moved to .NET 10 in the same wave, so their add-ins need the same test. .NET 8 reached end of support on 2026-11-10. Keep building 2025/2026 add-ins for `net8.0-windows` only while some users are on a pre-.5 update, and always test them on the .5 build; once every machine is on .5, target `net10.0-windows`. Last verified: 2026-12-19 (https://blog.autodesk.io/autodesk-desktop-products-2025-2026-net-10-updates/, https://help.autodesk.com/cloudhelp/2027/ENU/Revit-WhatsNew/files/GUID-8D7A4715-EAF8-4BD1-BE78-061F900D0BCE.htm).

Host APIs (Revit, AutoCAD) are not installed on hosted runners. Autodesk does not publish the Revit API on NuGet; the common route is community reference-only packages (for example `Nice3point.Revit.Api.*`, compile-time references, not redistributable Autodesk binaries: check their licence). Otherwise use a **self-hosted runner** on a build machine with the host product licensed for that use (check the vendor's terms). Integration tests that open the host app run on that machine only.

Never attach a self-hosted runner that holds Revit licences, network shares or signing access to a **public** repository: a pull request from a fork can run its own code on it. Use it only for private repositories, or require approval for fork workflows and keep it out of `pull_request` jobs.

For released add-ins, publish a build provenance attestation (the asset does this with `actions/attest-build-provenance`) and, when clients ask in security questionnaires, a software bill of materials (SBOM, for example from `anchore/sbom-action`). Signing also matters for users: Revit shows a security prompt for add-ins from a publisher it does not trust, and a signed add-in from a trusted publisher loads without it.

## 4. Versioning and changelog

* Semantic versioning: MAJOR breaking (settings, file formats, dropped host version), MINOR features, PATCH fixes.
* Single source of truth for the version (tag or one props file); the pipeline stamps assemblies, installer and manifest.
* `CHANGELOG.md` with sections Added / Changed / Fixed per release, written for users, generated or checked in CI.

## 5. Secrets

| Secret | Store | Notes |
|---|---|---|
| Code-signing certificate | Cloud HSM / key vault or a managed signing service (e.g. Microsoft Artifact Signing, formerly Trusted Signing); never in the repo | Restrict to the release job and environment. Since 2026-03-01 public code-signing certificates (OV and EV) are valid for at most 460 days (CA/Browser Forum ballot CSC-31): renew yearly, put the date in the `license-management` renewal calendar, update the HSM or signing service before expiry. Timestamp signatures so they stay valid after the certificate expires |
| Artifact Signing | Azure account, identity validation, certificate profile | Public Trust certificates only for organisations in listed countries (US, Canada, EU, UK, Australia, New Zealand, Japan, South Korea, Singapore, Switzerland, Norway, Israel) and individual developers in the US or Canada; needs a paid Azure subscription and 1-30 business days of identity validation. Its certificates live about three days, so an untimestamped signature fails within days: the timestamp is mandatory. Outside those countries use an OV certificate in a cloud HSM, or a Private Trust certificate, which has no country restriction but is trusted only on machines the firm manages and has set to trust it. Last verified: 2026-12-19 (https://learn.microsoft.com/azure/artifact-signing/quickstart, https://learn.microsoft.com/azure/artifact-signing/faq) |
| API keys (APS, CDE, vendor) | GitHub encrypted secrets / Azure DevOps variable groups linked to Key Vault | Separate keys per environment |
| Cloud access | OIDC federation instead of long-lived keys where supported | Least-privilege role per pipeline |

Rotate on staff leaving and at a fixed interval; enable secret scanning and push protection; mask secrets in logs.

## 6. Environments and approvals

* Environments `test`, `pilot`, `production`; production requires a named approver and runs only from protected tags.
* Branch and tag protection plus required reviewers on workflow files (`.github/workflows`, `azure-pipelines.yml`).
* Pin third-party actions/tasks to a full commit SHA or a reviewed version.

## 7. Artefact retention

| Artefact | Keep |
|---|---|
| PR and branch builds | Short (days to weeks) |
| Released installers and symbols (PDB) | For the life of the product plus support period |
| Build logs | As the firm's audit policy requires |

Store released artefacts outside the CI system as well (release share or package feed), so a pipeline platform change does not lose them.

## Pitfalls

* **Fixes only on the release branch.** Fix on `main` first, then cherry-pick, or the
  next release regresses.
* **Publishing the test project.** A `**/bin/<config>/**` artefact glob also picks up the
  test assemblies; point it at the add-in's output or `dotnet publish` folder.
* **Workflow files are code.** A pull request that edits `.github/workflows` can exfiltrate
  secrets on the next run; require a code-owner review on those paths.

## Limits

* CI proves that the code compiles and that unit tests pass. Hosted runners cannot run
  Revit or AutoCAD, so behaviour inside the host is tested on a licensed self-hosted machine
  or by hand.
* The workflow assets are templates checked for structure, not run against your project:
  paths, configuration names and the signing endpoint are placeholders.
* Code signing proves who published a file, not that it is safe; SmartScreen reputation
  still builds up per file over time.
* Action versions and the Artifact Signing country list change: check them when you copy
  the asset.

## Resources

Test a GitHub workflow locally with [nektos/act](https://github.com/nektos/act) (no Windows
runners, so only the Linux steps run).
