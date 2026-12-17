# Installation

Every skill is a self-contained folder (`SKILL.md` plus optional `scripts/`,
`references/`, `assets/`) in the open [Agent Skills](https://agentskills.io) format,
so the same folders work in Claude, Codex, Gemini CLI, GitHub Copilot, Cursor and
OpenCode. Only the folder each tool reads differs.

## 1. `npx skills add` (any tool, needs Node.js)

The [`skills` CLI](https://github.com/vercel-labs/skills) reads the skills straight from
GitHub (it finds them through `.claude-plugin/marketplace.json`) and copies them into each
agent's folder. Nothing to download by hand.

```bash
npx skills add chuongmep/bim-skills                       # choose skills and agents from a list
npx skills add chuongmep/bim-skills --list                # list the skills, install nothing
npx skills add chuongmep/bim-skills --skill ifc --skill clash-detection -a claude-code -g
npx skills add chuongmep/bim-skills#v0.2.0 --skill ifc    # a specific release
```

| Option | Meaning |
|---|---|
| `--skill NAME` (repeat) | Only these skills (`'*'` for all) |
| `-a NAME` (repeat) | Only these agents, e.g. `claude-code`, `codex`, `cursor`, `gemini-cli`, `github-copilot`, `opencode` |
| `-g` | Install for your user (home folder) instead of the current project |
| `-y` | No prompts (scripts and CI) |
| `--copy` | Copy files instead of linking them from `.agents/skills` |

Update with `npx skills update -g` (or `-p` for project skills), remove with `npx skills remove NAME`. The CLI installs
skills only: for the Claude Code commands and agents use the plugin marketplace (below).

## 2. One-line installer (any tool, no Node.js)

```bash
# macOS / Linux
curl -fsSL https://github.com/chuongmep/bim-skills/releases/latest/download/install.sh | bash
```

```powershell
# Windows (PowerShell 5.1 or 7)
irm https://github.com/chuongmep/bim-skills/releases/latest/download/install.ps1 | iex
```

Without options it installs every skill for each agent it finds in your home folder
(`~/.claude`, `~/.codex`, `~/.gemini`, `~/.copilot`, `~/.cursor`, `~/.config/opencode`),
or for Claude Code if none is found. Re-run it to update; existing bim-skills folders
are replaced, other skills are left alone.

| `install.sh` | `install.ps1` | Meaning |
|---|---|---|
| `--agent NAME` (repeat) | `-Agent a,b` | `claude`, `codex`, `gemini`, `copilot`, `cursor`, `opencode`, `agents` (generic `~/.agents/skills`) or `all` |
| `--plugin NAME` (repeat) | `-Plugin a,b` | Only these plugins: `modeling`, `design`, `planning`, `management`, `coordination`, `data`, `analysis`, `construction`, `operations`, `civil`, `programming`, `infrastructure`, `digital`, `documents`, `hr`, `marketing` |
| `--project` | `-Project` | Install into the current folder instead of your home folder, to commit with a project |
| `--version v0.2.0` | `-Version v0.2.0` | A specific release instead of the latest |
| `--source DIR` | `-Source DIR` | Install from a clone or an extracted `bim-skills.zip` (offline) |
| `--list` | `-List` | Show target folders and skills, change nothing |
| `--uninstall` | `-Uninstall` | Remove the bim-skills skills again |

Passing options through a pipe:

```bash
curl -fsSL https://github.com/chuongmep/bim-skills/releases/latest/download/install.sh | bash -s -- --agent codex --plugin data
```

```powershell
& ([scriptblock]::Create((irm https://github.com/chuongmep/bim-skills/releases/latest/download/install.ps1))) -Agent codex -Plugin data
```

From a clone, run `./install.sh` or `.\install.ps1` directly: it installs the skills of
that checkout, which is handy while editing them.

## 3. Per tool

### Claude Code

Plugins are the native route: they add commands (`/coordination:qaqc-check`) and agents
(`bim-auditor`) on top of the skills, and update with the marketplace.

```text
/plugin marketplace add chuongmep/bim-skills
/plugin install modeling@chuongmep-aec-skills
/plugin install design@chuongmep-aec-skills
/plugin install planning@chuongmep-aec-skills
/plugin install management@chuongmep-aec-skills
/plugin install coordination@chuongmep-aec-skills
/plugin install data@chuongmep-aec-skills
/plugin install programming@chuongmep-aec-skills
/plugin install analysis@chuongmep-aec-skills
/plugin install construction@chuongmep-aec-skills
/plugin install operations@chuongmep-aec-skills
/plugin install civil@chuongmep-aec-skills
/plugin install infrastructure@chuongmep-aec-skills
/plugin install digital@chuongmep-aec-skills
/plugin install documents@chuongmep-aec-skills
/plugin install hr@chuongmep-aec-skills
/plugin install marketing@chuongmep-aec-skills
```

Update later with `/plugin marketplace update chuongmep-aec-skills`, which refreshes the catalog,
then `/plugin update data@chuongmep-aec-skills` for each installed plugin, and restart Claude Code.
From a local clone:
`/plugin marketplace add ./path/to/bim-skills`. Commands are namespaced by plugin, e.g.
`/data:ifc-summary model.ifc`, `/coordination:clash-run arch.ifc mep.ifc`, `/management:bep`.

Skills only (no commands or agents): installer with `--agent claude`, which writes to
`~/.claude/skills/` (or `.claude/skills/` with `--project`). Check with `/skills`.
Use one route or the other, not both, so a skill is not loaded twice.

### Claude.ai and Claude Desktop

1. Download the `<skill>.zip` files you want from the repository's
   [Releases](https://github.com/chuongmep/bim-skills/releases/latest) page (or build them with `uv run scripts/package_skills.py`,
   output in `dist/skills/`).
2. *Settings > Capabilities*: turn on **Code execution and file creation** (called
   *Create and edit files* in the newer Settings layout). On Team/Enterprise an owner must
   enable skills under *Organization settings > Plugins & skills*.
3. Upload one zip per skill:
   - *Customize > Skills* (claude.ai/customize/skills): **+** > **Create skill** > **Upload a skill**, or
   - in the newer sidebar, *Plugins* > **Add** > **Upload plugin**.

   Then switch the skill on in your skills list.
4. In the hosted sandbox network access may be limited: if `ifcopenshell` is not
   available there, use the skills for guidance and run the scripts locally.

### OpenAI Codex (CLI, IDE extension, app)

```bash
curl -fsSL https://github.com/chuongmep/bim-skills/releases/latest/download/install.sh | bash -s -- --agent codex
```

Codex reads `~/.agents/skills/` (user) and `.agents/skills/` from the working folder up
to the repository root (project). Restart Codex, then type `/skills` or `$` to see them.
Older Codex builds read `~/.codex/skills/` instead: if the skills do not show up, copy
them there or upgrade Codex.

### Gemini CLI

```bash
curl -fsSL https://github.com/chuongmep/bim-skills/releases/latest/download/install.sh | bash -s -- --agent gemini
```

Gemini CLI reads `~/.gemini/skills/` (user) and `.gemini/skills/` (project); it also
reads `~/.agents/skills/`, so a Codex install is picked up too. In a session run
`/skills reload` and `/skills list`. On versions where Agent Skills are still
experimental, enable them in `/settings` first. Gemini asks before it activates a skill.

From a clone you can also let Gemini manage the links: `gemini skills link ./plugins/data/skills`.

### GitHub Copilot (Copilot CLI, VS Code agent mode, cloud agent)

```bash
curl -fsSL https://github.com/chuongmep/bim-skills/releases/latest/download/install.sh | bash -s -- --agent copilot
```

Personal skills go to `~/.copilot/skills/`; for a repository use `--project`, which
writes `.github/skills/` (commit it so the cloud agent sees it too). Copilot also reads
`~/.claude/skills/` and `.claude/skills/`, so a Claude install works as well.

### Cursor

```bash
curl -fsSL https://github.com/chuongmep/bim-skills/releases/latest/download/install.sh | bash -s -- --agent cursor
```

Cursor reads `~/.cursor/skills/` and `.cursor/skills/`, and also the Claude and Codex
folders, so one install often covers both.

### OpenCode

```bash
curl -fsSL https://github.com/chuongmep/bim-skills/releases/latest/download/install.sh | bash -s -- --agent opencode
```

Global skills go to `~/.config/opencode/skills/`, project skills to `.opencode/skills/`.

### Other tools

Any tool that reads the Agent Skills format: use `--agent agents` (writes
`~/.agents/skills/`), or copy skill folders by hand. Copy the skill folder itself
(`plugins/data/skills/ifc/`), not the whole plugin, into the tool's skills folder.

Tools change these folders from time to time; if a skill does not appear, check the
tool's own documentation and use `--source` with a manual copy.

## 4. How releases are built

Pushing a tag `vX.Y.Z` that matches `metadata.version` in
`.claude-plugin/marketplace.json` (or running the *Release* workflow by hand) validates
and tests the repository, then publishes to GitHub Releases:

* `install.sh`, `install.ps1` with the repository name filled in;
* `bim-skills.tar.gz`, `bim-skills.zip` holding every skill;
* one `<skill>.zip` per skill for Claude.ai; `SHA256SUMS.txt`.

It then installs from the published release on Linux, macOS and Windows to prove the
one-line commands work. CI runs both installers on every push as well.

## 5. Scanning this repository before use

`prompt-injection-scan --repo` on a fresh clone reports these expected findings; allow-list
them after reading them:

* `plugins/infrastructure/skills/prompt-injection-scan/` and `tests/test_security.py`: the
  scanner's own rules and attack samples;
* the `curl ... | bash` installer lines in `README.md` and this file (major).

Anything else is worth a look before you install.

## Running the scripts

Install [uv](https://docs.astral.sh/uv/getting-started/installation/):

```powershell
# Windows
powershell -ExecutionPolicy ByPass -c "irm https://astral.sh/uv/install.ps1 | iex"
```

```bash
# macOS / Linux
curl -LsSf https://astral.sh/uv/install.sh | sh
```

Then `uv run path/to/script.py --help`. The first run downloads the script's
dependencies into a cache (about 60 MB for IfcOpenShell); later runs start instantly.

Without uv: Python 3.10+ and

```bash
pip install "ifcopenshell>=0.8.4,<0.9" "ifctester>=0.8.4,<0.9" openpyxl pyyaml
```

## Optional MCP servers

Some skills mention MCP servers that give Claude live access to tools. They are
optional; every skill works without them.

| Server | Used by | What it adds |
|---|---|---|
| [ifcnext](https://github.com/chuongmep/ifc-next): `claude mcp add ifcnext -- ifcnext mcp --root ./models` | ifc, clash-detection, ids-validation | Fast query, clash and IDS on IFC without running scripts |
| [IFClite](https://github.com/LTplus-AG/ifc-lite): `ifc-lite mcp model.ifc` | ifc, clash-detection, ids-validation | Query, clash, IDS, diff and a web viewer |
| A Revit MCP server | programming (planned `revit-mcp` skill) | Read and modify the open Revit model |
| [rhinomcp](https://github.com/jingcheng-chen/rhinomcp): `claude mcp add rhino -- uvx rhinomcp@latest` (Rhino 8.20+, then `mcpstart` in Rhino) | programming (rhino-api) | Model and edit in Rhino and Grasshopper |

## 6. Claude plugin directory

The directory (claude.ai/directory/manage) takes scripts only from Verified organizations.
On every release tag, `.github/workflows/directory.yml` runs `scripts/build_directory.py`
and pushes the branch `directory`: one folder per plugin, without code files, where each
`uv run scripts/...` command points at the script on GitHub pinned to the tag. Submit a
plugin with **Repository** `chuongmep/bim-skills`, **Branch or tag** `directory` and
**Plugin path** the plugin name (for example `modeling`). Each plugin has a square
`.claude-plugin/icon.png` (redraw with `uv run scripts/make_icons.py`), and
`validate_repo.py` checks the directory's icon, README, file size and file count rules.
