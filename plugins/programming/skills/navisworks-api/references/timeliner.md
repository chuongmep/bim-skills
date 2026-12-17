# TimeLiner API

Read this when code reads TimeLiner tasks or attaches model items to them.

`doc.GetTimeliner()` (reference `Autodesk.Navisworks.Timeliner.dll`) gives the
`DocumentTimeliner`. `Tasks` holds `TimelinerTask` items with `DisplayName`,
`PlannedStartDate`, `PlannedEndDate`, `ActualStartDate`, `SimulationTaskTypeName` and
`Selection` (the attached model items) and child tasks. Edit through the document, never
on the copy you read: build a task with `Selection.CopyFrom(items)` and add it with
`TaskAddCopy(parent, task)`, or change one with `TaskEdit(...)`. Attach by search set, as
for clash tests, so the link survives model updates. Schedules from Project or P6 come in
through the TimeLiner data sources in the UI; 4D planning practice: `4d-scheduling`.

Test task edits on a copy of the NWF first.
