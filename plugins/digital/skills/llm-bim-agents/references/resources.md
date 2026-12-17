# Resources

A short list on purpose. Many Revit and CAD MCP servers appeared in 2026; most are young,
single-maintainer projects. Pick one only if it passes the criteria below, and re-check
before each upgrade.

## Selection criteria

1. Licence: an OSI licence file in the repo (no licence means no right to use); for a
   vendor server, the vendor's terms for your subscription.
2. Read-only mode, or write tools that can be switched off.
3. Edits are undoable host transactions, with a dry-run or rollback option.
4. Supports the host versions you run (for example Revit 2025-2027) and the MCP revision
   your client speaks (2026-07-28 is stateless; see SKILL.md section 2).
5. Activity: releases or commits in the last six months; issues answered.
6. Tool list fixed in code and reviewable (see `ai-security` for MCP server approval).

## SDKs

| Repository | Use |
|---|---|
| [modelcontextprotocol/csharp-sdk](https://github.com/modelcontextprotocol/csharp-sdk) | Official C# MCP SDK for Revit/AutoCAD add-in servers |
| [PrefectHQ/fastmcp](https://github.com/PrefectHQ/fastmcp) | Pythonic framework for building MCP servers (IFC and file-based servers); Apache-2.0 |
| [modelcontextprotocol/servers](https://github.com/modelcontextprotocol/servers) | Reference server implementations to copy patterns from |

## Revit servers to evaluate

Licences and activity checked 2026-12-17 (GitHub API); re-check before each upgrade.

| Server | Use | Note |
|---|---|---|
| Autodesk Revit Public MCP Server ([setup](https://help.autodesk.com/cloudhelp/ENU/ADSKMCP-RevitMcp/files/ADSKMCP_RevitMcp_setting_up_revit_mcp_server_html.html)) | Official, Revit 2027 add-on; Read-Tools, Write-Tools and Experimental-Tools servers over local STDIO | Tech Preview; Autodesk terms, not open source; evaluate first on Revit 2027 |
| pyRevit Agent Runtime (`pyrevit mcp`) | Query and approved-change tools in a live model through pyRevit | See `pyrevit`; no sandbox |
| [sharafutdinovdi/revit-model-mcp](https://github.com/sharafutdinovdi/revit-model-mcp) | Revit 2022-2027 server with undo and read-only mode | MIT; created 2026, single maintainer |
| [Sam-AEC/aec-model-bridge](https://github.com/Sam-AEC/aec-model-bridge) | Revit server and add-in for QA and controlled changes | GPL-3.0: a modified add-in you distribute outside the firm must ship its source under GPL; created 2026 |

Not listed on purpose: `GraphBIM/RevitMCPGraphQL` has no licence file (GitHub reports
no licence, 2026-12-17), so there is no right to use or modify it until the owner adds
one (criterion 1).

Curated lists such as awesome lists change weekly; search them when you need more, and
apply the same criteria.
