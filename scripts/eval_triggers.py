# /// script
# requires-python = ">=3.10"
# dependencies = ["anthropic>=1", "pyyaml>=6.0"]
# ///
"""Measure how often Claude picks the right skill for the queries in evals/triggers/.

Each file ``evals/triggers/<skill>.json`` holds::

    {"skill": "ifc",
     "should_trigger": ["...", ...],                      # 8-12 queries
     "should_not_trigger": [{"query": "...", "better": "ifc-infrastructure"}, ...]}

For every query the script shows Claude the catalog of all skills (name + description, as an
agent sees it before loading a skill) and asks which one it would load, ``--runs`` times. A
positive query passes when the target is picked in at least half of the runs; a negative query
passes when it is picked in fewer than half. Follows agentskills.io "Evaluating skills".

    uv run scripts/eval_triggers.py --skill ifc --skill naming-convention
    uv run scripts/eval_triggers.py --dry-run          # count the calls, send nothing

Needs Claude API credentials (``ant auth login`` or ANTHROPIC_API_KEY). Every run is billed,
so CI does not run it. Exit codes: 0 all pass, 1 some query failed, 2 usage or input error.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
EVALS = ROOT / "evals" / "triggers"
NONE = "none"
SYSTEM = (
    "You are an AI agent with the skills listed below. Each skill is a folder of instructions"
    " you can load before answering. For the user's request, name the one skill you would load"
    f" first, or '{NONE}' if no skill fits. Judge from the names and descriptions only.\n\n"
)


def load_catalog() -> dict[str, str]:
    catalog: dict[str, str] = {}
    for skill_md in sorted(ROOT.glob("plugins/*/skills/*/SKILL.md")):
        text = skill_md.read_text(encoding="utf-8")
        meta = yaml.safe_load(text.split("---", 2)[1])
        catalog[meta["name"]] = meta["description"]
    return catalog


def load_evals(names: list[str]) -> list[dict]:
    files = [EVALS / f"{n}.json" for n in names] if names else sorted(EVALS.glob("*.json"))
    evals = []
    for path in files:
        if not path.is_file():
            raise FileNotFoundError(path)
        evals.append(json.loads(path.read_text(encoding="utf-8")))
    return evals


def ask(client, model: str, system: str, names: list[str], query: str) -> str:
    schema = {
        "type": "object",
        "properties": {"skill": {"type": "string", "enum": [*names, NONE]}},
        "required": ["skill"],
        "additionalProperties": False,
    }
    response = client.beta.messages.create(
        model=model,
        max_tokens=2048,
        betas=["server-side-fallback-2026-07-01"],
        fallbacks="default",
        system=[{"type": "text", "text": system, "cache_control": {"type": "ephemeral"}}],
        output_config={"effort": "low", "format": {"type": "json_schema", "schema": schema}},
        messages=[{"role": "user", "content": query}],
    )
    if response.stop_reason == "refusal":
        return "refused"
    text = next(b.text for b in response.content if b.type == "text")
    return json.loads(text)["skill"]


def main(argv: list[str] | None = None) -> int:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument("--skill", action="append", default=[], help="skill to test (repeat); default all")
    parser.add_argument("--runs", type=int, default=3, help="runs per query (default 3)")
    parser.add_argument("--model", default="claude-opus-5-5", help="model id (default claude-opus-5-5)")
    parser.add_argument("--format", choices=("table", "json"), default="table")
    parser.add_argument("--dry-run", action="store_true", help="count the calls, send nothing")
    args = parser.parse_args(argv)
    if args.runs < 1:
        print("error: --runs must be at least 1", file=sys.stderr)
        return 2
    catalog = load_catalog()
    try:
        evals = load_evals(args.skill)
    except (FileNotFoundError, json.JSONDecodeError) as exc:
        print(f"error: cannot read eval file: {exc}", file=sys.stderr)
        return 2
    unknown = [e.get("skill") for e in evals if e.get("skill") not in catalog]
    if unknown:
        print(f"error: unknown skill(s) in evals: {unknown}", file=sys.stderr)
        return 2
    queries = sum(len(e["should_trigger"]) + len(e["should_not_trigger"]) for e in evals)
    if args.dry_run:
        print(f"{len(evals)} skill(s), {queries} queries, {queries * args.runs} calls to {args.model}")
        return 0

    import anthropic

    client = anthropic.Anthropic()
    names = sorted(catalog)
    system = SYSTEM + "\n".join(f"- {n}: {catalog[n]}" for n in names)
    results, failed = [], 0
    for ev in evals:
        target = ev["skill"]
        cases = [(q, True, None) for q in ev["should_trigger"]]
        cases += [(c["query"], False, c.get("better")) for c in ev["should_not_trigger"]]
        for query, positive, better in cases:
            try:
                picks = [ask(client, args.model, system, names, query) for _ in range(args.runs)]
            except anthropic.APIError as exc:
                print(f"error: API call failed: {exc}", file=sys.stderr)
                return 2
            rate = picks.count(target) / len(picks)
            ok = rate >= 0.5 if positive else rate < 0.5
            failed += not ok
            results.append(
                {
                    "skill": target,
                    "query": query,
                    "expect": "trigger" if positive else "no-trigger",
                    "better": better,
                    "rate": round(rate, 2),
                    "picks": picks,
                    "pass": ok,
                }
            )
    if args.format == "json":
        print(
            json.dumps(
                {"model": args.model, "runs": args.runs, "failed": failed, "results": results},
                ensure_ascii=False,
                indent=2,
            )
        )
    else:
        for r in results:
            mark = "ok  " if r["pass"] else "FAIL"
            print(f"{mark} {r['skill']:<28} {r['expect']:<10} {r['rate']:.2f}  {r['query'][:70]}")
        print(f"{len(results) - failed}/{len(results)} queries pass", file=sys.stderr)
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
