# pyRevit Agent Runtime (MCP)

Lets an MCP client (Claude Code, Codex, Cursor, VS Code, OpenCode) read and change a live
Revit model by sending short Python programs. Source: `docs/agent-runtime.md` at release
tag `v7.1.0.26319+1907` (pyRevit v7.1.0, 15 November 2026), checked against the develop
branch in December 2026, where the user docs moved to `docs/agents/` (get-started, tools,
cli, records) and commands marked 7.2.0+ appear (Last verified: 2026-12). Re-check tool
names and error codes against the docs of your release after each pyRevit update:
[docs.pyrevitlabs.io](https://docs.pyrevitlabs.io/).

The feature is **experimental and off by default**. The docs give no minimum pyRevit or
Revit version for the runtime as a whole, so check your installed version. It runs on
**Windows only** (named pipes, `%APPDATA%`, `pyrevit.exe`) and never starts in a Revit
running as administrator.

## Set up

```
pyrevit configs agent enable            # then reload pyRevit or restart Revit
pyrevit mcp install claude              # Claude Code, user scope
pyrevit mcp install claude --project    # writes .mcp.json in the current project
pyrevit agent status                    # with Revit open and a model loaded
pyrevit configs agent disable           # later requests fail with agent_disabled
```

* Run these commands with the `pyrevit.exe` of the clone you use.
* Other `pyrevit mcp install` targets: `codex` (user level only), `cursor`, `vscode`,
  `opencode`. Remove an entry with `pyrevit mcp uninstall <client>` or `--all`.
* Claude Desktop is not an install target, and the docs give no JSON for it.
* The same switches are in the Settings UI, under pyRevit > Settings > Agent Runtime (MCP).
* Approvals can take a while. Raise the client's tool timeout; in Claude Code that is the
  `MCP_TOOL_TIMEOUT` environment variable, in milliseconds.

### Settings

| Setting | Command | Default |
|---|---|---|
| Policy | `pyrevit configs agent policy readonly\|ask\|auto` | `ask` |
| Engine | `pyrevit configs agent engine ironpython\|cpython` | `ironpython` |
| Reckless mode | `pyrevit configs agent reckless enable\|disable` | off |
| User skills | `pyrevit configs agent skills enable` | off |

* `readonly` allows queries and dry runs only. It is **not a sandbox**.
* `ask` asks for each change: Revit selects and isolates the changed elements and shows a
  Keep/Discard prompt.
* `auto` commits without asking, as one Undo entry.
* Loosening the policy and turning on reckless mode both need confirmation inside Revit.
* Reckless mode turns off the timeout and transaction tracking, so a runaway script can
  hang Revit. Leave it off.

## How it connects

The MCP client starts `pyrevit mcp`, a stdio server. That server sends JSON-RPC 2.0 to
Revit over a per-user named pipe, `\\.\pipe\pyrevit-agent-<pid>`. No TCP port is opened.
Each running Revit writes a discovery file at `%APPDATA%\pyRevit\agent\instances\<pid>.json`.
When several Revit sessions are open, pass `revit` (a year, pid or clone) to the tool, or
start the server with `pyrevit mcp --revit=2026`. It is independent of the Routes server.

## MCP tools

| Tool | Changes the model | Use |
|---|---|---|
| `get_context` | no | Versions, policy, engines, open documents, active view, selection, levels. Call first |
| `inspect_elements` | no | Up to 50 ids: class, category, type, level, location, bbox, parameters |
| `lookup_revit_api` / `lookup_pyrevit_api` | no | Real signatures and import lines; use instead of guessing |
| `run_query` | never | Read-only script; always rolled back. Params `workspace`, `timeout_s`, `document` |
| `run_modify` | after approval | Changing script; `dry_run=true` previews the change set and rolls back |
| `list_automation` / `run_automation` | no | Pre-built operations run by id with JSON inputs, no Python |
| `show_elements` | no (UI only) | Select, zoom, isolate or reset by ids or categories |
| `capture_view` | no | PNG of a view or a 3D look (width 320 to 2400 px) |
| `navigate_revit_link` | no | Follows a `link` object returned by `inspect_elements` |
| `get_run` / `get_recording` | no | A recorded run by id; a session recording |
| `list_revit_instances`, `list_skills`, `get_skill` | no | Sessions; pyRevit's own agent guidance |

Read the exact input schemas from the client's tool list; the docs describe them only in
prose. Pass `document` (a title or path from `get_context`) to the run tools: if the active
document has changed, they return `document_changed` instead of running on the wrong one.

## Script contract

Injected names: `doc`, `uidoc`, `app`, `uiapp`, `DB`, `UI`, `inputs` (dict) and
`export_dir` (ends with a path separator). Return data by assigning `result`. An
`ElementId` is returned as an int, an `Element` as `{id, category, name, class}` and an
`XYZ` as `[x, y, z]`. Printed output is kept up to 64 KB.

```python
# run_query
walls = DB.FilteredElementCollector(doc).OfClass(DB.Wall).WhereElementIsNotElementType()
result = {"count": walls.GetElementCount()}
```

```python
# run_modify: the script opens and closes its own transaction
updated, failed = 0, []
t = DB.Transaction(doc, "Set comments")
t.Start()
for element_id in uidoc.Selection.GetElementIds():
    p = doc.GetElement(element_id).get_Parameter(DB.BuiltInParameter.ALL_MODEL_INSTANCE_COMMENTS)
    if p is None or p.IsReadOnly or not p.Set(inputs["text"]):
        failed.append(element_id.Value)        # Revit 2024+ only (64-bit id); 2023: IntegerValue
    else:
        updated += 1
t.Commit()
result = {"updated": updated, "failed": failed}
```

* Lengths are in internal feet. Use `ElementId.Value` on Revit 2024 and later.
* Language level depends on the engine. Read `get_context` > `scripting` instead of
  guessing:
  * IronPython 3.4.2: f-strings work. `:=`, `match`, `async` and `1_000` do not.
  * IronPython 2.7.12: Python 2.7 syntax only.
  * CPython 3.12: full syntax, but some pyrevitlib features are missing.

## What the guard does

Each run executes on Revit's main thread inside a `TransactionGroup` named
`Agent: <title>`. Revit handles one request at a time.

| Situation | Outcome |
|---|---|
| `run_query` changed the model | rolled back, `query_modified_model` |
| Transaction left open | run fails, `transaction_left_open`, all rolled back |
| Revit error-level failure, or a script exception | all rolled back (`revit_failure`) |
| Edit to another open document | `other_document_modified` |
| Save, sync, close, print, export outside `export_dir` | blocked, listed in `blocked` |
| Dialogs / warnings | dismissed / deleted, listed in `dialogs` / `failures` |
| Past the timeout (default 300 s, cap 3600 s) | stopped; a call stuck past that gives `run_hung` |

* `except` clauses are narrowed to `except Exception`, so a script cannot swallow its
  own timeout.
* Threads a script starts are not stopped and run outside the guard.
* In some workshared cases a rollback can report success while the model changed
  (`rollback_incomplete`). Check `get_run` after such runs.

Request outcomes:

* `not_sent` and `not_run` are safe to resend.
* `unknown` (for example `run_hung` or `internal_error`): look the request id up with
  `get_run` before sending it again.

## Recommended agent loop

1. `get_context`, then `inspect_elements` or `run_query` to find the real ids and values.
2. `lookup_revit_api` for every API call you are not sure of.
3. `run_modify` with `dry_run=true`. Show the user the change set (counts, sample ids).
4. `run_modify` for real. With policy `ask`, the user keeps or discards the change in Revit.
5. Verify with `run_query` or `capture_view`; `show_elements` to point the user at results.

## Security

* The trust boundary is the Windows account. Any process running as that user can submit
  scripts. Network logons such as SSH are refused; RDP works.
* No tokens are involved, and there is no sandbox. Rollback protects the model, not the
  file system or network. Connect only agents you trust.
* Element names, parameter values and results go to the model provider.
* Run records (scripts, requests, results, images) are stored in plain text under
  `%APPDATA%\pyRevit\agent\runs\` and kept at least 14 days. Weigh this for client data.

## CLI without an MCP client

```
pyrevit agent context [--revit=2026]
pyrevit agent inspect 123456 234567 [--no-parameters]
pyrevit agent run check.py --mode=query|dry_run|modify [--inputs={"text":"A"}] [--timeout=600]
pyrevit agent runs [--limit=20]
pyrevit agent show <run_id|req-id>
pyrevit agent capture [<view>] [--mode=export|viewport|screen] [--out=view.png]
pyrevit agent record start|stop|status            # session recorder, pyRevit 7.2.0+
```

## Custom guidance

* User skills: `%APPDATA%\pyRevit\agent\skills\<name>\SKILL.md`, with `name` and
  `description` front matter. Enable them with `pyrevit configs agent skills enable`.
  * A user skill with the same name as a shipped skill is ignored.
  * User skills cannot override the shipped safety instructions.
* pyRevit ships skills such as `revit-scripting`, `modeling`, `drawings`, `views`,
  `scheduling` and `family-editing`. Read them with `get_skill`.
* The docs describe no API for registering custom MCP tools. Instead, reusable library
  functions can be marked with `@automation.operation` and run with `run_automation`.
