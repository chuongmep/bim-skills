---
name: my-skill-name
description: "One sentence on what the skill does, naming the concrete inputs and outputs (file types, tools, standards). Use when the user asks to ..., mentions ..., or needs ... (list the words people actually type)."
license: MIT
---

# Skill title

One or two sentences: the job this skill does and the result the user gets.

## Workflow

1. Gather inputs: what to ask the user for if it is missing.
2. Run the script / follow the procedure:

   ```bash
   uv run scripts/my_script.py INPUT --format table
   ```

3. Check the result: how to tell it worked.
4. Report: what to tell the user, in what form.

## Decision rules

| Situation | Do this |
|---|---|
| ... | ... |

## Pitfalls

* The mistakes people (and agents) actually make, and how to avoid them.

## Limits

* What the skill and its scripts cannot do or check, and what needs a human or another tool.

## References

* [references/details.md](references/details.md): long tables and background, loaded only when needed.
* Primary sources (standard clause numbers, official documentation links).
