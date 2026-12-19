---
name: workstation-standards
description: "Defines hardware and OS baselines for BIM, CAD, rendering and visualisation workstations - CPU single-thread vs multi-core needs, RAM, GPU (certified drivers, VRAM for rendering), storage, monitors, standard Windows 11 image and configuration (Windows 10 end of support and ESU), VDI and cloud workstations (when they fit, latency, GPU-backed VMs), peripherals, and the refresh cycle. Gives selection criteria, not product picks or prices. Use when the user specifies new workstations, sets user tiers, builds a standard image, evaluates VDI or cloud workstations, or plans hardware refresh. Not for troubleshooting a single machine (it-support) or deploying software (software-deployment)."
license: MIT
---

# Workstation standards

No fixed models or prices: hardware changes every few months. Use the criteria below and **check the software vendor's current system requirements and certified hardware lists**.

## 1. Workload profile

| Workload | Bottleneck | Priority |
|---|---|---|
| BIM authoring (Revit, Archicad, Tekla), most CAD | Mostly **single-thread** CPU speed; RAM for large models | High clock CPU, ample RAM |
| Rendering (CPU renderers), point clouds, analysis, clash runs | **Multi-core** CPU, RAM | Core count, RAM |
| GPU rendering, real-time viz, VR | **GPU** and **VRAM** | Card on the renderer's supported list, VRAM above scene size |
| Office, review, viewers | Little | Standard business laptop |

## 2. User tiers

| Tier | Users | Criteria |
|---|---|---|
| Light | Review, admin, site viewers | Vendor minimum + headroom; integrated or entry GPU if certified |
| Standard BIM | Most modellers | High single-thread CPU; RAM sized to largest typical model x several open apps; certified pro or vendor-listed GPU |
| Heavy | Large federated models, point clouds, computational design | More RAM, more cores, fast NVMe scratch |
| Visualisation | Rendering, real-time | High-VRAM GPU on the renderer's list; strong cooling; consider render nodes instead |

Size RAM from measurement: peak memory on your largest projects with typical apps open, plus margin. Starting rule for Revit: about 20 times the size of the largest model the user opens (central file size, linked models included), plus the operating system and other applications; a 1 GB model needs about 20 GB for Revit alone, so 64 GB for heavy users (Last verified: 2026-12-17, https://www.autodesk.com/support/technical/article/Revit-How-to-calculate-required-RAM-specific-to-a-project-size). Check with Task Manager peaks on a pilot machine before buying.

Copy [assets/tier-matrix.md](assets/tier-matrix.md) to record the firm's tiers with measured numbers.

## 3. Components checklist

- [ ] CPU: single-thread benchmark for authoring, core count for rendering
- [ ] RAM: sized from measured peaks; upgrade path
- [ ] GPU: on the vendor certification list for the product versions you run; enough VRAM
- [ ] Storage: NVMe SSD for OS, apps, local model copies and cache; no project data stored only locally
- [ ] Network: wired gigabit or better in the office for central models
- [ ] Monitors: two screens or one large high-resolution; colour-calibrated for viz users; check scaling support of older apps
- [ ] Warranty and on-site support terms; spare units for swaps
- [ ] CPU architecture x64: Windows on Arm laptops (Snapdragon and similar) are not a fit for BIM authoring; Revit 2027 lists no Arm configuration and most other authoring tools run only under emulation, if at all (check each vendor's requirements)

## 4. Standard image and configuration

* Windows 11 only, on a release the software vendors support (check each vendor's system
  requirements; current BIM releases may not support Windows 10 at all). Keep machines on
  a release still in servicing: for Enterprise and Education, 24H2 ends 2027-10-12, 25H2
  ends 2028-10-10, 26H2 (September 2026) ends 2029-10-09, 23H2 ended 2026-11-10. Home and
  Pro get 24 months instead of 36: 24H2 has ended, 25H2 ends 2027-10-12, 26H2 2028-10-10.
  26H1 ships only on new devices and is not an upgrade target (Last verified: 2026-12-19,
  https://learn.microsoft.com/windows/release-health/windows11-release-information). Windows 10
  reached end of support on 2025-10-14; keep a Windows 10 machine only under paid
  Extended Security Updates (commercial ESU runs at most three years, to October 2028,
  and each year costs more) with a written retirement date in the asset register.
* One Windows image per hardware family: OS edition and build approved by the software vendors, drivers from the OEM/certified list, power plan for performance, BIOS settings documented.
* Update BIOS and firmware as part of the image and the patch cycle: CPU microcode fixes (for example the 2024 instability fixes for some desktop CPU generations) stop crashes that look like software faults.
* Managed by Intune/SCCM (`software-deployment`); local admin removed; BitLocker on; EDR installed (`backup-security`).
* Antivirus exclusions only as the software vendor documents and security approves.
* Record each build in [assets/build-sheet.csv](assets/build-sheet.csv): tier, model, CPU, RAM, GPU, driver, BIOS, image version, date.

## 5. VDI and cloud workstations

| Fits when | Poor fit when |
|---|---|
| Remote or global teams on the same models | Users far from the data centre or cloud region (high latency) |
| Data must stay in one location (client security) | Heavy GPU rendering all day, unless sized for it |
| Short-term staff and partners | Weak or unstable home internet |
| Fast onboarding and offboarding | Peripherals (3D mice, pen tablets) poorly supported by the protocol |

* Platform examples, not recommendations: Azure Virtual Desktop or Windows 365, Citrix,
  Omnissa Horizon (formerly VMware Horizon), Amazon WorkSpaces or AWS GPU instances.
* Use **GPU-backed VMs** for BIM and CAD, sized like a physical tier; check the software vendor's support statement for virtualised use and the licence terms for virtual machines.
* Put the VMs next to the data (same region as file servers or CDE cache).
* Pilot with real projects: measure latency, frame rate, model open and sync times; set a latency target with users. vGPU profiles that split one card between many users suit viewers and light modelling, not heavy modellers: size those with a full or large GPU share.
* Remote display protocol must support high resolution, multi-monitor and GPU encoding.

## 6. Peripherals

3D mouse for modellers, pen tablets for sketch-based design, docking stations for laptop users, headsets and webcams for coordination meetings, VR headsets only for teams that use them. Keep a standard list so drivers are in the image.

## 7. Refresh cycle

* Typical cycle per tier (e.g. shorter for heavy and viz, longer for light); cascade heavy machines to lighter users when still within warranty.
* Review each year against the new software versions' requirements and helpdesk data (performance tickets per model).
* Retire with secure data wiping and asset register update.

## Pitfalls

* **Core count for authoring.** Revit, Archicad and most CAD are mostly single-thread;
  buy clock speed for modellers and cores for rendering and point clouds.
* **GPU off the certification list.** Uncertified cards cause display faults that look
  like software bugs.
* **A Windows release out of servicing.** The image is approved once and forgotten; check
  the release dates in section 4 at each refresh.

## Limits

* No product picks or prices: benchmarks and prices change every generation.
* Certification lists are per product version and driver; a card certified for one
  year's release may not be for the next.
* The 20x RAM rule is Autodesk's estimate for Revit; other products scale differently,
  so measure.
* The skill does not size render farms or server hardware.
