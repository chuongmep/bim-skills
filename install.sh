#!/usr/bin/env bash
# Install bim-skills into the skills folder of one or more AI coding agents.
#
#   curl -fsSL https://github.com/<owner>/bim-skills/releases/latest/download/install.sh | bash
#   curl -fsSL .../install.sh | bash -s -- --agent codex --plugin data --plugin coordination
#   ./install.sh --agent all            # from a clone: installs the skills of this checkout
#
# Run with --help for every option.
set -euo pipefail

REPO="${BIM_SKILLS_REPO:-__REPO__}"   # the release workflow stamps owner/name here
VERSION="latest"
SCOPE="user"
SOURCE=""
UNINSTALL=0
LIST=0
AGENTS=()
PLUGINS=()

usage() {
  cat <<'EOF'
Usage: install.sh [options]

  -a, --agent NAME    claude | codex | gemini | copilot | cursor | opencode | agents | all
                      (repeatable; default: every agent found on this machine, else claude)
  -p, --plugin NAME   only skills of this plugin (repeatable): modeling design planning
                      coordination data programming documents (default: all)
      --project       install into the current folder (.claude/skills, ...) instead of $HOME
  -v, --version TAG   release tag, e.g. v0.2.0 (default: latest)
      --source DIR    install from a local clone or extracted bundle instead of downloading
      --repo O/N      GitHub repository to download from (default: the one this came from)
      --list          print target folders and skills, change nothing
      --uninstall     remove the bim-skills skills from the target folders
  -h, --help          this help
EOF
}

while [ $# -gt 0 ]; do
  case "$1" in
    -a|--agent) AGENTS+=("$2"); shift 2 ;;
    -p|--plugin) PLUGINS+=("$2"); shift 2 ;;
    --project) SCOPE="project"; shift ;;
    -v|--version) VERSION="$2"; shift 2 ;;
    --source) SOURCE="$2"; shift 2 ;;
    --repo) REPO="$2"; shift 2 ;;
    --list) LIST=1; shift ;;
    --uninstall) UNINSTALL=1; shift ;;
    -h|--help) usage; exit 0 ;;
    *) echo "error: unknown option $1 (see --help)" >&2; exit 2 ;;
  esac
done

# Skills folder for each agent, user scope then project scope.
target_dir() {
  local agent="$1" base
  if [ "$SCOPE" = "project" ]; then base="$PWD"; else base="$HOME"; fi
  case "$agent" in
    claude)   echo "$base/.claude/skills" ;;
    codex|agents) echo "$base/.agents/skills" ;;
    gemini)   echo "$base/.gemini/skills" ;;
    copilot)  if [ "$SCOPE" = "project" ]; then echo "$base/.github/skills"; else echo "$base/.copilot/skills"; fi ;;
    cursor)   echo "$base/.cursor/skills" ;;
    opencode) if [ "$SCOPE" = "project" ]; then echo "$base/.opencode/skills"; else echo "${XDG_CONFIG_HOME:-$HOME/.config}/opencode/skills"; fi ;;
    *) echo "error: unknown agent '$agent' (see --help)" >&2; exit 2 ;;
  esac
}

ALL_AGENTS=(claude codex gemini copilot cursor opencode)
if [ ${#AGENTS[@]} -eq 0 ]; then
  [ -d "$HOME/.claude" ] && AGENTS+=(claude)
  [ -d "$HOME/.codex" ] && AGENTS+=(codex)
  [ -d "$HOME/.gemini" ] && AGENTS+=(gemini)
  [ -d "$HOME/.copilot" ] && AGENTS+=(copilot)
  [ -d "$HOME/.cursor" ] && AGENTS+=(cursor)
  [ -d "${XDG_CONFIG_HOME:-$HOME/.config}/opencode" ] && AGENTS+=(opencode)
  [ ${#AGENTS[@]} -eq 0 ] && AGENTS=(claude)
elif [[ " ${AGENTS[*]} " == *" all "* ]]; then
  AGENTS=("${ALL_AGENTS[@]}")
fi

# Locate the skills: --source, the clone this script sits in, or a downloaded bundle.
TMP=""
cleanup() { [ -n "$TMP" ] && rm -rf "$TMP"; }
trap cleanup EXIT
SCRIPT_DIR=""
if [ -f "${BASH_SOURCE[0]:-}" ]; then   # empty when piped from curl
  SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
fi
if [ -z "$SOURCE" ] && [ -n "$SCRIPT_DIR" ] && [ -d "$SCRIPT_DIR/plugins" ]; then
  SOURCE="$SCRIPT_DIR"
fi
if [ -z "$SOURCE" ]; then
  if [ "$REPO" = "__REPO__" ]; then
    echo "error: no repository known; pass --repo owner/name or --source DIR" >&2; exit 2
  fi
  if [ "$VERSION" = "latest" ]; then
    URL="https://github.com/$REPO/releases/latest/download/bim-skills.tar.gz"
  else
    URL="https://github.com/$REPO/releases/download/$VERSION/bim-skills.tar.gz"
  fi
  TMP="$(mktemp -d)"
  echo "Downloading $URL"
  curl -fsSL "$URL" -o "$TMP/bim-skills.tar.gz"
  tar -xzf "$TMP/bim-skills.tar.gz" -C "$TMP"
  SOURCE="$TMP"
fi
[ -d "$SOURCE/plugins" ] || { echo "error: $SOURCE has no plugins/ folder" >&2; exit 2; }

SKILLS=()
for skill_md in "$SOURCE"/plugins/*/skills/*/SKILL.md; do
  [ -f "$skill_md" ] || continue
  skill_dir="$(dirname "$skill_md")"
  plugin="$(basename "$(dirname "$(dirname "$skill_dir")")")"
  if [ ${#PLUGINS[@]} -gt 0 ] && [[ " ${PLUGINS[*]} " != *" $plugin "* ]]; then continue; fi
  SKILLS+=("$skill_dir")
done
[ ${#SKILLS[@]} -gt 0 ] || { echo "error: no skills matched" >&2; exit 2; }

for agent in "${AGENTS[@]}"; do
  dest="$(target_dir "$agent")"
  if [ $LIST -eq 1 ]; then
    echo "$agent -> $dest"; for s in "${SKILLS[@]}"; do echo "  $(basename "$s")"; done; continue
  fi
  if [ $UNINSTALL -eq 1 ]; then
    for s in "${SKILLS[@]}"; do rm -rf "${dest:?}/$(basename "$s")"; done
    echo "Removed ${#SKILLS[@]} skills from $dest ($agent)"; continue
  fi
  mkdir -p "$dest"
  for s in "${SKILLS[@]}"; do
    name="$(basename "$s")"
    rm -rf "${dest:?}/$name"
    cp -R "$s" "$dest/$name"
  done
  echo "Installed ${#SKILLS[@]} skills into $dest ($agent)"
done

if [ $LIST -eq 0 ] && [ $UNINSTALL -eq 0 ]; then
  echo
  echo "Done. Restart your agent so it picks up the skills."
  command -v uv >/dev/null 2>&1 || echo "Tip: scripts run with uv: curl -LsSf https://astral.sh/uv/install.sh | sh"
fi
