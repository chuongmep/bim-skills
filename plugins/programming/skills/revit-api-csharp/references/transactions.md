# Transactions, failures and threading

## Transaction types

```csharp
using (var group = new TransactionGroup(doc, "Renumber rooms"))      // one Undo entry
{
    group.Start();
    using (var t = new Transaction(doc, "Clear numbers"))
    {
        t.Start();
        // ...
        if (t.Commit() != TransactionStatus.Committed) { group.RollBack(); return; }
    }
    using (var t = new Transaction(doc, "Write numbers"))
    {
        t.Start();
        using (var sub = new SubTransaction(doc))                        // partial rollback
        {
            sub.Start();
            // try something; sub.RollBack() if it does not fit
            sub.Commit();
        }
        t.Commit();
    }
    group.Assimilate();
}
```

* Name transactions after what the user sees in Undo.
* `doc.IsModifiable` is true while a transaction is open. Code that a caller may already
  run inside a transaction must not start a new one.
* With `[Transaction(TransactionMode.ReadOnly)]` a command cannot start transactions.
* Do not hold a transaction open while a modal dialog waits for the user.

## Regenerate

After a change, geometry, bounding boxes, locations and joined elements are stale until
the document regenerates. Commit regenerates. Inside one transaction, call
`doc.Regenerate()` before you read values that depend on the change. It costs time, so
call it once after a batch, not once per element.

## Failures (warnings and errors)

```csharp
class SwallowWarnings : IFailuresPreprocessor
{
    public FailureProcessingResult PreprocessFailures(FailuresAccessor fa)
    {
        foreach (var f in fa.GetFailureMessages())
            if (f.GetSeverity() == FailureSeverity.Warning)
                fa.DeleteWarning(f);              // only for warnings you expect and accept
        return FailureProcessingResult.Continue;
    }
}

var options = t.GetFailureHandlingOptions();
options.SetFailuresPreprocessor(new SwallowWarnings());
options.SetClearAfterRollback(true);
t.SetFailureHandlingOptions(options);
```

* Delete only the warnings you expect, and log the rest. Hiding every warning hides
  model problems.
* Errors make `Commit` return `RolledBack`. Check the status and report it.
* Batch tools and tests must never show a dialog. Unhandled failures show dialogs and
  block the run.

## Threading and modeless UI

The Revit API runs only on Revit's main thread, inside an API context (a command, an
event handler or an external event). From a modeless WPF window, a timer or `async`
code, raise an `ExternalEvent`:

```csharp
class RenameHandler : IExternalEventHandler
{
    public string NewName { get; set; }
    public void Execute(UIApplication app)
    {
        var doc = app.ActiveUIDocument.Document;
        using var t = new Transaction(doc, "Rename");
        t.Start(); /* ... */ t.Commit();
    }
    public string GetName() => "Rename handler";
}
// once, in a valid API context:
var handler = new RenameHandler();
var ev = ExternalEvent.Create(handler);
// from the window:
handler.NewName = "A-101"; ev.Raise();
```

The Nice3point Toolkit wraps this pattern (`ActionEventHandler`, `AsyncEventHandler`).
See the `revit-addin-scaffold` skill.

## Worksharing

* `doc.IsWorkshared` tells you whether the model is workshared.
  `WorksharingUtils.GetCheckoutStatus(doc, id)` returns `OwnedByOtherUser` for an element
  you cannot edit.
* `WorksharingUtils.CheckoutElements(doc, ids)` borrows elements before a batch edit.
  Report any element it could not check out.
* Never call synchronize-with-central from an add-in without the user's explicit action.
