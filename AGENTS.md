# Working in brickutils

Instructions for AI agents (Claude Code and others).
Humans: start with [README.md](README.md).

## The repo

- `brickutils` is the library of standard bricks that every microQuant environment has: Python package `brickutils`, distribution `microquant-brickutils`.
- A brick is a plain Python function that a dagboard runs as one of its nodes, in a worker on CPython or in the browser on Pyodide.
- The dagboard.ai app loads this library as one of its default sources.
- Until its cut-over, this repo is refreshed from microQuant's monorepo, which stays its source of truth: a change made here would be overwritten, so it's made there.

## Hard rules

1. **Branches.**
   Never commit to or push `main` or `aimain`.
   Work on a branch named `ai-ul-<type><issue>-<slug>`, created from `origin/aimain`, and open a pull request into `aimain`.
   - type is `f` (feature), `b` (bug) or `t` (task or tooling), followed by the issue's number when there is one.
   - Regex: `^ai-ul-(f|b|t)[0-9]*(-[a-z0-9]+)+$`
2. **Git safety.**
   Push only to `origin`, and never force-push.
   Once your pull request is merged, delete its branch.
   A person merges pull requests here until a merge manager runs.
3. **Agent files.**
   Don't edit `AGENTS.md`, `CLAUDE.md` or `.github/`: a person changes them.
4. **No documents in the repo** but a `README.md`: proposals, plans and notes go in issues.
5. **Secrets.**
   Never copy a secret value anywhere, and if you find one, report where it is, not what it is.
   The repo's GitHub Actions secrets are kept in a secret manager, as one dotenv file per repository, and people set them in GitHub from there.
   Agents never read, print or copy those files or their values.

## Bricks

- **Names stay.**
  Dagboards store a brick by its package and module path, its input names and its output type.
  Don't rename the package, a module or an input: to rename a brick, add the new one and keep the old.
- **Each brick** has a docstring, `input_fixtures` and a test, and stays light on dependencies.
- **Packaging.**
  `pyproject.toml` makes a pure-Python distribution, built by hatchling, for pip in CPython and micropip in Pyodide.
  Its dependencies are `requirements.in`'s packages, and `pyproject_test.py` checks that the two lists match.
  Its `[tool.bricks]` table's `browser-exclude` lists the modules a browser can't run.
- **Comments, the README and tests' names** read on their own, for someone who has never seen the issues: they say what the code does and why, and cite no issue, pull request, date, decision or person.

## Verifying changes

From the repo root:

```bash
python3 -m venv .venv && . .venv/bin/activate && pip install -r requirements.txt pytest
python -m pytest -m "not slow"
pip wheel --no-deps -w "$(mktemp -d)" .
```

Report what you ran, and what you couldn't run.
