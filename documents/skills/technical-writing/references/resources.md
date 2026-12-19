# Resources

Read this when the documentation needs a site generator rather than Markdown files in the
repository. Check that a project is maintained and that its license suits the user
before depending on it.

| Tool | Use it when |
|---|---|
| [mkdocs/mkdocs](https://github.com/mkdocs/mkdocs) | A Markdown documentation site for any project, built in CI. Use 1.x and pin `mkdocs<2` (see below) |
| [dotnet/docfx](https://github.com/dotnet/docfx) | API reference pages generated from .NET code and XML comments, with Markdown articles |
| [errata-ai/vale](https://github.com/errata-ai/vale) | A prose linter with the team's style rules and word list |

MkDocs: the latest stable version is 1.6.1; 2.0 exists only as pre-releases. The Material for
MkDocs team reports that 2.0 has no plugin system, uses a new configuration format and does
not work with that theme. The team now develops [Zensical](https://github.com/zensical/zensical)
(0.1.x) as its successor. Check both projects' status before starting a new site. Last
verified: 2026-12-19 (PyPI; the statements about 2.0 come from the Material for MkDocs blog,
2026-02-18, not from the MkDocs project).
