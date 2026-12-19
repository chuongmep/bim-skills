# Transactions and failures in the Revit API

Every change to a Revit document happens inside an open `Transaction`. Reading needs no
transaction. A change made with no transaction open throws
`Autodesk.Revit.Exceptions.ModificationOutsideTransactionException`.

## Command transaction mode

```csharp
[Transaction(TransactionMode.Manual)]    // the add-in opens its own transactions
public class PlaceTags : IExternalCommand { ... }

[Transaction(TransactionMode.ReadOnly)]  // reports and exports: no changes allowed
public class CountDoors : IExternalCommand { ... }
```

`Manual` is the normal choice. `ReadOnly` documents that a command never writes. Any
attempt to start a transaction from a `ReadOnly` command throws. The old `Automatic`
mode is obsolete; do not use it.

## Transaction

```csharp
using (var t = new Transaction(doc, "Renumber doors"))   // the name appears in Undo
{
    t.Start();
    foreach (var door in doors)
        door.get_Parameter(BuiltInParameter.ALL_MODEL_MARK).Set(NextMark());

    TransactionStatus status = t.Commit();
    if (status != TransactionStatus.Committed)
    {
        // Rolled back: an error could not be resolved, or a user cancelled a dialog.
    }
}
```

* Give every transaction a short, specific name. `Start()` throws without one, and users
  see the name in the Undo list.
* Wrap the transaction in `using`. If an exception leaves it open, `Dispose` rolls it
  back instead of leaving the document half changed.
* Check the `TransactionStatus` that `Commit()` returns. Do not assume success.
* Only one `Transaction` can be open on a document at a time. `doc.IsModifiable` is true
  while one is open. A helper that callers may run inside their own transaction must
  check this flag and must not start a second transaction.
* Keep transactions short, and do slow work (collectors, calculations, file I/O) before
  `Start()`. Revit is blocked while the transaction is open, and so is the user.
* Rolling back everything at the end of a run is a safe way to try code on a real model:
  `t.RollBack()` instead of `t.Commit()`.

## Grouping and partial rollback

| Need | Use |
|---|---|
| Several transactions that the user undoes as one step | `TransactionGroup`, ending with `Assimilate()` |
| Several transactions that keep separate Undo entries but can be cancelled together | `TransactionGroup`, ending with `Commit()` or `RollBack()` |
| Try one step inside a transaction and undo only that step if it fails | `SubTransaction` |

```csharp
using (var group = new TransactionGroup(doc, "Create sheets"))
{
    group.Start();
    foreach (var spec in specs)
    {
        using var t = new Transaction(doc, $"Sheet {spec.Number}");
        t.Start();
        CreateSheet(doc, spec);
        if (t.Commit() != TransactionStatus.Committed)
        {
            group.RollBack();   // undo the sheets made so far
            return Result.Failed;
        }
    }
    group.Assimilate();         // one Undo entry named "Create sheets"
}
```

```csharp
using var sub = new SubTransaction(doc);   // only inside an open Transaction; no name
sub.Start();
if (!TryJoin(doc, a, b)) sub.RollBack(); else sub.Commit();
```

## Regenerate

Revit updates geometry, locations and bounding boxes lazily. After you move, create or
resize elements, call `doc.Regenerate()` before you read their geometry in the same
transaction. `Commit()` regenerates on its own. Call `Regenerate` only where a read
depends on it, because each call costs time on large models.

## Failures (warnings and errors)

During `Commit()`, Revit collects failures:

* **Warnings** (`FailureSeverity.Warning`), such as "Highlighted walls overlap". They
  open a dialog unless the code handles them.
* **Errors** (`FailureSeverity.Error`). The transaction rolls back unless a resolution is
  applied.

In batch tools, handle failures in code so no dialog stops the run.

```csharp
class HandleKnownFailures : IFailuresPreprocessor
{
    // Only the warnings this tool expects; every other warning still reaches the user.
    static bool IsExpected(FailureDefinitionId id) =>
        id.Guid == BuiltInFailures.OverlapFailures.WallsOverlap.Guid;

    public FailureProcessingResult PreprocessFailures(FailuresAccessor accessor)
    {
        var resolved = false;
        foreach (FailureMessageAccessor f in accessor.GetFailureMessages())
        {
            if (f.GetSeverity() == FailureSeverity.Warning)
            {
                if (IsExpected(f.GetFailureDefinitionId()))
                    accessor.DeleteWarning(f);   // log f.GetDescriptionText() first
            }
            else if (f.HasResolutions())
            {
                accessor.ResolveFailure(f);      // default resolution; report it
                resolved = true;                 // keep going: handle every failure first
            }
            else
            {
                return FailureProcessingResult.ProceedWithRollBack;
            }
        }
        // After resolutions Revit regenerates and calls the preprocessor again.
        return resolved ? FailureProcessingResult.ProceedWithCommit : FailureProcessingResult.Continue;
    }
}

var options = t.GetFailureHandlingOptions();
options.SetFailuresPreprocessor(new HandleKnownFailures());
options.SetClearAfterRollback(true);   // no error dialog after a rollback
t.SetFailureHandlingOptions(options);
```

* Delete only the warnings you expect, matched by `f.GetFailureDefinitionId()` against
  `BuiltInFailures.*`. Deleting every warning hides real model problems. Log what you
  delete.
* A resolution changes the model, for example by deleting or unjoining elements. Apply
  it only when that is acceptable, and report it.
* For handling across a whole session (every transaction, including the user's own),
  subscribe to `Application.FailuresProcessing`. Use this sparingly, since it affects
  all work in Revit.

## Threading and API context

The Revit API works only on Revit's main thread, while Revit is calling your code: a
command `Execute`, an event handler, an `IExternalEventHandler.Execute`, or an updater.
Starting a transaction from anywhere else (a modeless window's button handler, a
`Task`, a timer) fails with "Starting a transaction from an external application running
outside of API context is not allowed".

```csharp
public class RenameHandler : IExternalEventHandler
{
    public string NewName { get; set; } = "";
    public void Execute(UIApplication app)
    {
        var doc = app.ActiveUIDocument.Document;
        using var t = new Transaction(doc, "Rename view");
        t.Start();
        doc.ActiveView.Name = NewName;
        t.Commit();
    }
    public string GetName() => "Rename view";
}

// Create once, in API context (OnStartup or a command), then raise from the window:
var handler = new RenameHandler();
var renameEvent = ExternalEvent.Create(handler);
// in the button click:
handler.NewName = textBox.Text;
renameEvent.Raise();   // Revit calls Execute when it is idle
```

Rules inside events and updaters:

* `DocumentChanged` handlers must not change the document. Record what changed and act
  later through an `ExternalEvent`.
* An `IUpdater.Execute` already runs inside the triggering transaction. Change the model
  directly, and never start a transaction there.
* `Idling` handlers can start transactions, but keep them short and unregister the
  handler when it has nothing left to do.

## Common errors

| Message or exception | Cause | Fix |
|---|---|---|
| `ModificationOutsideTransactionException` | A change was made with no transaction open | Wrap the change in a `Transaction` |
| "Cannot modify the document ... read-only external command" | A `TransactionMode.ReadOnly` command tried to change the model | Use `Manual` mode |
| "Starting a transaction ... outside of API context is not allowed" | Code ran from a modeless window, a background thread or a timer | Go through `ExternalEvent` |
| `InvalidOperationException` on `Start()` | A transaction is already open, the transaction has no name, or the document is read-only (`doc.IsReadOnly`, for example in `DocumentChanged`) | Check `doc.IsModifiable` and `doc.IsReadOnly`, and reuse the caller's transaction |
| Commit returns `RolledBack` with no dialog | An error with no resolution, or a preprocessor returned `ProceedWithRollBack` | Log the failure messages in the preprocessor |
| Element is invalid after Undo or after a rollback | The element was deleted or never committed | Check `element.IsValidObject` before you use a stored element |

Other hosts wrap the same rules: Dynamo uses `TransactionManager.Instance.EnsureInTransaction(doc)`
(see the `dynamo` skill), and pyRevit uses `with revit.Transaction("name"):` (see the
`pyrevit` skill).
