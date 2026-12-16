---
name: rhino-mcp
description: Connects Claude to a running Rhino (and Grasshopper) through an MCP server - choosing and installing a server (rhinomcp, McNeel RhinoAI, rhino-mcp, grasshopper-mcp), the safe working loop (read the document, change in small undoable steps, capture the viewport, save a copy) and common modelling tasks such as massing from a brief, layers and user text for BIM handover, and Grasshopper canvas edits. Use when the user wants Claude to model, edit or inspect in Rhino or Grasshopper directly, or asks how to set up a Rhino MCP server. Not for writing RhinoCommon code by hand (rhinocommon) or Grasshopper definition design (grasshopper).
---

# Rhino MCP

## Choose a server

| Server | What it is | Rhino | Licence | Notes |
|---|---|---|---|---|
| **rhinomcp** (`jingcheng-chen/rhinomcp`) | Python MCP server plus a C# Rhino plugin, linked over TCP `127.0.0.1:1999` | 8.20+ (Windows, Mac) | MIT | Most used. About 40 Rhino tools and 25 Grasshopper tools, including undo groups, a viewport capture, and running RhinoPython or C# code |
| **McNeel RhinoAI** (`mcneel/RhinoAI`) | Official McNeel AI and MCP integration | Rhino 9 branch (Rhino 8 support not stated) | MIT | Clients include Claude Desktop (a `.mcpb` connector) and Claude Code. Check its docs for your Rhino version |
| **rhino-mcp** (`tanishqbhattad/rhino-mcp`) | FastMCP server plus a Rhino 8 plugin on TCP 9544, with tool profiles of 21, 76 or 128 tools | 8, Windows | MIT | Architecture-focused tools; installed with `INSTALL.bat` |
| **grasshopper-mcp** (`alfredatnycu/grasshopper-mcp`) | A Grasshopper `.gha` plugin with a Python bridge | 7+ | MIT | Grasshopper only. No named tool list |

The default is **rhinomcp**. Switch to RhinoAI once your Rhino version supports it, since
McNeel maintains it. The details come from each project's README as of December 2026.
Re-check them before you install.

### Install rhinomcp

1. In Rhino, open *Tools > Package Manager*, search for `rhinomcp`, install it and
   restart Rhino.
2. Install `uv` and add the server to Claude Code:

   ```bash
   claude mcp add rhino -- uvx rhinomcp@latest
   ```

   For other clients, use the JSON config with `"command": "uvx", "args": ["rhinomcp@latest"]`.
3. In Rhino, type `mcpstart`. Use `mcpstop` to end the bridge. For several Rhino
   instances, give each one its own `RHINO_MCP_PORT`.

**Security:** the bridge is an unauthenticated TCP socket on loopback. Any local process
can send it commands, so start it only while you work. Code-execution tools run
arbitrary code inside Rhino: read the code before it runs.

## Working loop

1. **Read first.** Call `get_document_summary` / `get_context` to get the units,
   tolerance, layers and selection. Never assume millimetres.
2. **Plan the change** in a few steps and tell the user what each step creates.
3. **Make undoable changes.** Wrap a multi-step edit in `begin_undo_group` and
   `end_undo_group`, and check `get_last_change_result`.
4. **Look.** Call `capture_viewport` after a geometric change, and compare the result
   with the intent before you continue.
5. **Before a bulk edit or delete,** call `save_document_copy` and ask the user to
   confirm. Never delete layers or objects the user did not name.
6. **Hand over.** List the objects created (layer, name, count). Note anything that
   needs a manual check, such as open breps, naked edges or tiny edges.

Prefer the specific tools (`create_object`, `extrude_curve`, `boolean_union`) to running
code. Use the code tools only for loops and logic. The rules for that code are in the
`rhinocommon` skill.

## Common tasks

| Task | Approach |
|---|---|
| Massing from a brief | Make one closed extrusion per block on a `Massing::<Block>` layer. Store the use and the storey count as user text, and report the gross area per block |
| Prepare for Revit or IFC | Use a layer per category, user text `IfcClass`/`Level`/`Name` on each object, closed solids, and the right units. Check with `rhino_inspect.py --require-key IfcClass` from the `rhinocommon` skill |
| Facade study | Build the Grasshopper graph (`gh_build_graph`, `gh_set_parameter_value`, `gh_run_solution`), capture views for each option, and keep the options as named views |
| Clean-up | Find duplicates and bad objects with `analyze_objects`, report them, and delete only after the user confirms |

Sources: READMEs of jingcheng-chen/rhinomcp (PyPI 0.5.2), mcneel/RhinoAI,
tanishqbhattad/rhino-mcp and alfredatnycu/grasshopper-mcp, read December 2026.
