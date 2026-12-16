# Install bim-skills into the skills folder of one or more AI coding agents (Windows).
#
#   irm https://github.com/<owner>/bim-skills/releases/latest/download/install.ps1 | iex
#   & ([scriptblock]::Create((irm https://github.com/<owner>/bim-skills/releases/latest/download/install.ps1))) -Agent codex -Plugin data,coordination
#   .\install.ps1 -Agent all            # from a clone: installs the skills of this checkout
#
# Get-Help .\install.ps1 is not supported; the parameters below are the documentation.
param(
    # claude | codex | gemini | copilot | cursor | opencode | agents | all. Default: agents found on this machine, else claude.
    [string[]]$Agent = @(),
    # Only skills of these plugins: modeling design planning coordination data programming documents. Default: all.
    [string[]]$Plugin = @(),
    # Install into the current folder (.claude\skills, ...) instead of the user profile.
    [switch]$Project,
    # Release tag, e.g. v0.2.0.
    [string]$Version = "latest",
    # Install from a local clone or extracted bundle instead of downloading.
    [string]$Source = "",
    # GitHub repository owner/name to download from.
    [string]$Repo = $(if ($env:BIM_SKILLS_REPO) { $env:BIM_SKILLS_REPO } else { "__REPO__" }),
    # Print target folders and skills, change nothing.
    [switch]$List,
    # Remove the bim-skills skills from the target folders.
    [switch]$Uninstall
)

$ErrorActionPreference = "Stop"
$ProgressPreference = "SilentlyContinue"

function Get-TargetDir([string]$name) {
    $base = if ($Project) { (Get-Location).Path } else { $HOME }
    switch ($name) {
        "claude"   { Join-Path $base ".claude\skills" }
        "codex"    { Join-Path $base ".agents\skills" }
        "agents"   { Join-Path $base ".agents\skills" }
        "gemini"   { Join-Path $base ".gemini\skills" }
        "copilot"  { if ($Project) { Join-Path $base ".github\skills" } else { Join-Path $base ".copilot\skills" } }
        "cursor"   { Join-Path $base ".cursor\skills" }
        "opencode" { if ($Project) { Join-Path $base ".opencode\skills" } else { Join-Path $HOME ".config\opencode\skills" } }
        default    { throw "unknown agent '$name' (claude, codex, gemini, copilot, cursor, opencode, agents, all)" }
    }
}

$allAgents = @("claude", "codex", "gemini", "copilot", "cursor", "opencode")
$agents = @($Agent | ForEach-Object { $_ -split "," } | Where-Object { $_ })
if ($agents.Count -eq 0) {
    $probe = [ordered]@{
        claude = ".claude"; codex = ".codex"; gemini = ".gemini"; copilot = ".copilot"
        cursor = ".cursor"; opencode = ".config\opencode"
    }
    $agents = @($probe.Keys | Where-Object { Test-Path (Join-Path $HOME $probe[$_]) })
    if ($agents.Count -eq 0) { $agents = @("claude") }
} elseif ($agents -contains "all") {
    $agents = $allAgents
}
$plugins = @($Plugin | ForEach-Object { $_ -split "," } | Where-Object { $_ })

# Locate the skills: -Source, the clone this script sits in, or a downloaded bundle.
$tmp = $null
try {
    if (-not $Source -and $PSScriptRoot -and (Test-Path (Join-Path $PSScriptRoot "plugins"))) {
        $Source = $PSScriptRoot
    }
    if (-not $Source) {
        if ($Repo -eq "__REPO__") { throw "no repository known; pass -Repo owner/name or -Source DIR" }
        $url = if ($Version -eq "latest") {
            "https://github.com/$Repo/releases/latest/download/bim-skills.zip"
        } else {
            "https://github.com/$Repo/releases/download/$Version/bim-skills.zip"
        }
        $tmp = Join-Path ([IO.Path]::GetTempPath()) ("bim-skills-" + [guid]::NewGuid())
        New-Item -ItemType Directory -Path $tmp | Out-Null
        Write-Host "Downloading $url"
        [Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12
        Invoke-WebRequest -Uri $url -OutFile (Join-Path $tmp "bim-skills.zip") -UseBasicParsing
        Expand-Archive -Path (Join-Path $tmp "bim-skills.zip") -DestinationPath $tmp -Force
        $Source = $tmp
    }
    if (-not (Test-Path (Join-Path $Source "plugins"))) { throw "$Source has no plugins folder" }

    $skills = @(Get-ChildItem -Path (Join-Path $Source "plugins\*\skills\*\SKILL.md") |
        ForEach-Object { $_.Directory } |
        Where-Object { $plugins.Count -eq 0 -or $plugins -contains $_.Parent.Parent.Name })
    if ($skills.Count -eq 0) { throw "no skills matched" }

    foreach ($name in $agents) {
        $dest = Get-TargetDir $name
        if ($List) {
            Write-Host "$name -> $dest"
            $skills | ForEach-Object { Write-Host "  $($_.Name)" }
            continue
        }
        if ($Uninstall) {
            foreach ($s in $skills) {
                $target = Join-Path $dest $s.Name
                if (Test-Path $target) { Remove-Item -Recurse -Force $target }
            }
            Write-Host "Removed $($skills.Count) skills from $dest ($name)"
            continue
        }
        New-Item -ItemType Directory -Force -Path $dest | Out-Null
        foreach ($s in $skills) {
            $target = Join-Path $dest $s.Name
            if (Test-Path $target) { Remove-Item -Recurse -Force $target }
            Copy-Item -Recurse -Path $s.FullName -Destination $target
        }
        Write-Host "Installed $($skills.Count) skills into $dest ($name)"
    }

    if (-not $List -and -not $Uninstall) {
        Write-Host ""
        Write-Host "Done. Restart your agent so it picks up the skills."
        if (-not (Get-Command uv -ErrorAction SilentlyContinue)) {
            Write-Host 'Tip: scripts run with uv: powershell -ExecutionPolicy ByPass -c "irm https://astral.sh/uv/install.ps1 | iex"'
        }
    }
} finally {
    if ($tmp -and (Test-Path $tmp)) { Remove-Item -Recurse -Force $tmp }
}
