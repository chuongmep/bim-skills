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

A copyable GitHub Actions workflow (matrix Revit 2024-2027, unit tests, artefacts, release on `v*` tags signed with Microsoft Artifact Signing behind an approval gate) is in [assets/build-addin.yml](assets/build-addin.yml). The tag `v1.2.3` is stamped as `1.2.3`: MSBuild rejects a leading `v`. Revit 2025 and 2026 are moving to .NET 10 in a mid-life update (Autodesk preview, 2026); .NET 8 add-ins are expected to keep working, but run the tests on the updated build (Last verified: 2026-12, https://aps.autodesk.com/blog/call-preview-testing-revit-20262025-migration-net-10).

Host APIs (Revit, AutoCAD) are not installed on hosted runners. Autodesk does not publish the Revit API on NuGet; the common route is community reference-only packages (for example `Nice3point.Revit.Api.*`, compile-time references, not redistributable Autodesk binaries: check their licence). Otherwise use a **self-hosted runner** on a build machine with the host product licensed for that use (check the vendor's terms). Integration tests that open the host app run on that machine only.

## 4. Versioning and changelog

* Semantic versioning: MAJOR breaking (settings, file formats, dropped host version), MINOR features, PATCH fixes.
* Single source of truth for the version (tag or one props file); the pipeline stamps assemblies, installer and manifest.
* `CHANGELOG.md` with sections Added / Changed / Fixed per release, written for users, generated or checked in CI.

## 5. Secrets

| Secret | Store | Notes |
|---|---|---|
| Code-signing certificate | Cloud HSM / key vault or a managed signing service (e.g. Microsoft Artifact Signing, formerly Trusted Signing); never in the repo | Restrict to the release job and environment. Since 2026-03-01 public code-signing certificates (OV and EV) are valid for at most 460 days (CA/Browser Forum ballot CSC-31): renew yearly, put the date in the `license-management` renewal calendar, update the HSM or signing service before expiry. Timestamp signatures so they stay valid after the certificate expires |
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

* **Leading `v` in the version.** MSBuild rejects `v1.2.3`; strip it when stamping from
  the tag.
* **Host APIs on hosted runners.** Revit and AutoCAD are not installed there; compile
  against reference-only packages and run integration tests on a self-hosted runner.
* **Unsigned or untimestamped releases.** Timestamp every signature, and renew the
  certificate yearly: public code-signing certificates last at most 460 days.
* **Unpinned actions.** Pin third-party actions and tasks to a full commit SHA or a
  reviewed version.
* **Fixes only on the release branch.** Fix on `main` first, then cherry-pick, or the
  next release regresses.
* **Models, client data or secrets in Git.** Once pushed they stay in history; use a
  test-data share, LFS and the secret store.

## Resources

Libraries, SDKs, samples and tools: [references/resources.md](references/resources.md).
