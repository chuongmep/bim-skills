# Resources

A short list on purpose. Many Revit and CAD MCP servers appeared in 2026; most are young,
single-maintainer projects. Pick one only if it passes the criteria below, and re-check
before each upgrade.

## Selection criteria

1. Licence: an OSI licence file in the repo (no licence means no right to use).
2. Read-only mode, or write tools that can be switched off.
3. Edits are undoable host transactions, with a dry-run or rollback option.
4. Supports the host versions you run (for example Revit 2025-2027).
5. Activity: releases or commits in the last six months; issues answered.
6. Tool list fixed in code and reviewable (see `ai-security` for MCP server approval).

## SDKs

| Repository | Use |
|---|---|
| [modelcontextprotocol/csharp-sdk](https://github.com/modelcontextprotocol/csharp-sdk) | Official C# MCP SDK for Revit/AutoCAD add-in servers |
| [PrefectHQ/fastmcp](https://github.com/PrefectHQ/fastmcp) | Pythonic framework for building MCP servers (IFC and file-based servers) |
| [modelcontextprotocol/servers](https://github.com/modelcontextprotocol/servers) | Reference server implementations to copy patterns from |

## Revit servers to evaluate

| Repository | Use | Note |
|---|---|---|
| [GraphBIM/RevitMCPGraphQL](https://github.com/GraphBIM/RevitMCPGraphQL) | Revit 2024-2027 server with a GraphQL query layer: read and edit the open model, export schedules, run C# scripts; `uvx revit-mcp-graphql` | Check the read-only options |
| [sharafutdinovdi/revit-model-mcp](https://github.com/sharafutdinovdi/revit-model-mcp) | Revit 2022-2027 server with undo and read-only mode | Created 2026; check activity |
| [Sam-AEC/aec-model-bridge](https://github.com/Sam-AEC/aec-model-bridge) | Revit server and add-in for QA and controlled changes | Created 2026; check activity |

Curated lists such as awesome lists change weekly; search them when you need more, and
apply the same criteria.
