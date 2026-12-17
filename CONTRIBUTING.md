# Contributing to bim-skills

Thanks for helping. The bar is "a BIM manager would trust this on a live project", so
accuracy beats volume: one correct, tested skill is worth more than five plausible ones.

## Set up

```bash
git clone https://github.com/chuongmep/bim-skills && cd bim-skills
uv sync --group dev                    # Python env with ifcopenshell, ifctester, pytest, ruff
uv run scripts/validate_repo.py        # structure checks
uv run --group dev pytest              # tests
```

## Add a skill

1. Pick the plugin (see [docs/catalog.md](docs/catalog.md)). New plugins need an entry in
   `.claude-plugin/marketplace.json`, a `plugins/<name>/.claude-plugin/plugin.json` and a README.
2. Copy [templates/skill-template](templates/skill-template/) to
   `plugins/<plugin>/skills/<skill-name>/` and fill it in. Follow
   [docs/conventions.md](docs/conventions.md).
   Optional folders are `scripts/`, `references/` and `assets/`; name every file in them
   from `SKILL.md`. Frontmatter needs `license: MIT`, a double-quoted `description`, and
   `compatibility` when the skill needs scripts or a host application.
3. Scripts: PEP 723 header, `main(argv)`, read-only by default, SI units, exit codes 0/1/2.
   Keep the skill folder self-contained (no imports from other skills).
4. Tests: add `tests/test_<plugin>.py` cases using the `sample_ifc` fixture. If your
   check needs a defect the sample model does not have, extend
   `examples/build_sample_model.py` and update the other tests if counts change.
5. Run the validator, ruff and pytest (CI also runs the Agent Skills reference validator,
   `skills-ref validate`, on every skill folder). Bump the plugin version in **both**
   `plugin.json` and the marketplace entry, and add a line to `CHANGELOG.md`.

## Writing good skills

* The `description` decides whether the skill is ever used. Say what it does, then
  "Use when ..." with the words people actually type (file types, product names, acronyms).
* Write instructions, not essays: decision rules, commands, pitfalls, how to verify.
* Check every fact about a standard, API or menu against a primary source and put the
  link in the PR. Mark anything you could not verify as unverified in the skill.
* Never paste copyrighted text from ISO, BS, NBS or vendor manuals. Summarise in your own
  words and cite the clause.
* Never commit client models, names or data. Test files must be synthetic or openly licensed.

## Commit and PR

* One topic per PR. Use the PR checklist.
* Commit messages: imperative mood, e.g. `coordination: add door-swing clearance check`.
* By contributing you agree your contribution is licensed under the MIT License.

## Code of conduct

Be respectful and constructive. We follow the
[Contributor Covenant 2.1](https://www.contributor-covenant.org/version/2/1/code_of_conduct/).
Report unacceptable behaviour to the maintainers through a private GitHub security advisory
or by e-mail to the address on the maintainers' profile.
