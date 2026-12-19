# buildingSMART alignment rules (ALB, ALS) and the script

Summarised from github.com/buildingSMART/ifc-gherkin-rules, `features/rules/ALB` and
`features/rules/ALS`. Implementer agreement rules are errors on the validation service;
industry practice rules are warnings. Last verified: 2026-12-19; the rule set changes, so
check the repository before quoting a rule in a contract.

## Business logic (ALB)

| Rule | Kind | Requirement | Script finding |
|---|---|---|---|
| ALB003 | implementer agreement | An alignment nests only horizontal, vertical, cant layouts and referents | not checked |
| ALB004 | implementer agreement | Aggregated to IfcProject, directly or through a parent alignment | `not-in-project` |
| ALB005 | disabled | STATION/POSITION referents positioned to the alignment | - |
| ALB010 | industry practice | An alignment with a horizontal layout nests at least one IfcReferent | info `no-referents` |
| ALB012 | implementer agreement | Vertical RadiusOfCurvature empty unless CIRCULARARC/PARABOLICARC; PARABOLICARC: R = HorizontalLength / (EndGradient - StartGradient), absolute tolerance 1e-3 in the model's length unit (0.001 mm in a mm file) | `vertical-radius` above 1 mm, info `vertical-radius-service` between the two |
| ALB015 | implementer agreement | Every layout ends with a segment of length 0 | `no-zero-length-end` |
| ALB021 | implementer agreement | IfcSegmentedReferenceCurve needs a cant layout; IfcGradientCurve needs a vertical layout and no cant layout; an Axis IfcCompositeCurve means no vertical and no cant layout. Nothing else: no FootPrint, Axis or RepresentationType requirement | `representation-type` |
| ALB022 | implementer agreement | Representation and layout have the same number of segments | `segment-count` |
| ALB023 | implementer agreement | Each representation segment has the curve type of its layout segment | `segment-type` (horizontal, vertical) |
| ALB030 | implementer agreement | ObjectPlacement is IfcLocalPlacement | `placement` |
| ALB031 | implementer agreement | Layouts: H, H+V or H+V+C | `no-horizontal`, `layouts` |
| ALB032 | implementer agreement | Reusing a horizontal: parent holds H only, children V or V+C, one level deep | `layouts`, `alignment-depth` |

## Geometry (ALS)

| Rule | Kind | Requirement | Script finding |
|---|---|---|---|
| ALS005 | implementer agreement | On IfcAlignment: RepresentationIdentifier is Axis or FootPrint; FootPrint is Curve2D; an Axis Curve2D holds no IfcGradientCurve or IfcSegmentedReferenceCurve, an Axis Curve3D no IfcCompositeCurve | `representation-type` |
| ALS004, ALS006 to ALS012 | see the repository | Representations of layouts and segments | not checked |
| ALS015 | implementer agreement | The representation curve ends with a zero-length DISCONTINUOUS segment | `representation-end` |
| ALS016 | industry practice | Horizontal IfcCompositeCurve segments continuous in position and tangency | business logic only (`gap`, `tangency`) |
| ALS017 | industry practice | IfcGradientCurve segments continuous in position and gradient | business logic only (`vertical-continuity`) |

## Concept templates (not validation rules)

"Alignment Geometry" in the IFC 4.3 documentation: horizontal only = Axis Curve2D
(IfcCompositeCurve); with a vertical or cant layout = Axis Curve3D (IfcGradientCurve or
IfcSegmentedReferenceCurve) plus FootPrint Curve2D (IfcCompositeCurve). Script: info
`representation-template`, finding `no-axis`.

## Curve types per segment (as IfcOpenShell 0.8 maps them)

| Layout | Business logic | Representation ParentCurve |
|---|---|---|
| Horizontal | LINE / CIRCULARARC / CLOTHOID | IfcLine / IfcCircle / IfcClothoid |
| Horizontal | CUBIC / BLOSSCURVE | IfcPolynomialCurve / IfcThirdOrderPolynomialSpiral |
| Horizontal | HELMERTCURVE | two IfcSecondOrderPolynomialSpiral |
| Horizontal | COSINECURVE / SINECURVE / VIENNESEBEND | IfcCosineSpiral / IfcSineSpiral / IfcSeventhOrderPolynomialSpiral |
| Vertical | CONSTANTGRADIENT / PARABOLICARC / CIRCULARARC / CLOTHOID | IfcLine / IfcPolynomialCurve / IfcCircle / IfcClothoid |
