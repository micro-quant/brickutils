# Releases

`release.py` cuts this repo's releases, and `.github/workflows/release.yml` runs it.
A release is what the dagboard.ai app and pip read of the repo's libraries: the Python library's wheel, the R library's source package and the samples, as the repo has each, with a manifest of what changed.
`micro-quant/brickutils` and `micro-quant/samples`, with the samples in `dagboards/` and `answers/`, release with the same script, and their copies of this folder are the same.

## The layouts

A repo is a workspace in one of the dagboard.ai app's two formats, and the script reads both:
- **Format 4**, which a repo is in when it has `settings.json`, `pyenv.json`, `renv.json` or `logicbricks/` at its root.
  `settings.json` names the libraries, `library.python` and `library.r`, and gives their version.
  The Python library's import package is `logicbricks/python/<library>/`, and the R library's package is `logicbricks/r/<library>/`.
  `pyenv.json` and `renv.json` declare what each needs of the app's managed environment: its release, Python's or R's version, and the packages the bricks import, with their floors.
  There's no `pyproject.toml`: `build` writes one to build the wheel, and the repo keeps none.
- **Format 3**: the Python library, with its `pyproject.toml`, and the R library, with its `DESCRIPTION`, at the repo's root or in its `py/` and `r/` folders.

A library's bricks have the same ids in both, since its package's folder has the library's name in both.
So a release made in one format lists the bricks changed since a release made in the other by where each library was then, found by its name, and a repo that only moves to format 4 changes no brick.

## The version

The libraries carry one version, semver, `X.Y.Z`, such as `1.4.3`: in format 4, in `settings.json` and the R library's `DESCRIPTION`, and in format 3, in the Python library's `pyproject.toml` and the R library's `DESCRIPTION`.
A release is the commit tagged `vX.Y.Z`.
Each repo has its own version and its own tags, so the app pins each repo's release by its tag.

The version moves with the bricks, by what changed since the newest tag:
- **major** when a brick was removed, or its API broke: an input or output removed or retyped, or a required input added;
- **minor** when a brick was added, or its API only grew: an optional input or an output added, a default changed, a slot moved;
- **patch** when only bricks' code changed;
- **none** when no brick changed, as when only the samples, data files, tests or docs did.

The first release, with no tag before it, is the libraries' version, or `1.0.0` when that's older.

A brick's id is `<library>/<module.path>`, such as `brickutils/cast.float_to_int`.
A Python brick changed when its module changed, or a module of its library that importing it runs: its packages' `__init__.py` and the modules it imports, theirs too.
An R brick is a file in its library's `inst/bricks/`, whose path with dots is its module path, such as `rexamples/ts.stl`.
It changed when its file changed, or the package code in `R/`, which the app attaches before any of its bricks runs, or the order its `DESCRIPTION`'s `Collate` gives it.

A brick's API is its inputs and outputs.
The dagboard.ai workspace's API check, the one the app's editor runs, compares them at the tag and now: a Python brick's from its metadata, as the workspace's `bridge_core.library` describes it, and an R brick's from its roxygen tags.
It runs only when bricks' code changed since a release, and needs a checkout of the workspace after `npm ci`, `--workspace`, and `node`.
The description runs in a venv of the Python library's `requirements.txt`, which `release.py` makes in `.build/` here and keeps while they're the same.
Without `--workspace`, a command that needs the check exits with status 3, as `describe` does (below), so the release workflow checks the workspace out only when it's needed.

## The bricks' descriptions

The commit a release tags holds, for each Python library, its bricks' description at `.dagboard/libraries/<library>.json`, from the repo's root.
The dagboard.ai app lists a release's bricks from it, since a browser can't import hundreds of bricks to describe them before it lists them.
An R library has none: the app reads its bricks' roxygen tags.
It's the file the app's build writes of a library: what `python -m bridge_core.library <folder> --browser` writes, the workspace's description of the library, written without its indents.
`release.py describe` writes the descriptions with the workspace's `bridge_core`, in the venv the API check uses, so it needs `--workspace` too.
`bump` writes them after the version, so that a bump's pull request carries them, given `--workspace`: without it, it writes none, and says so.
In format 4, a bump given `--workspace` also writes the workspace's managed environment's release, its `ENVIRONMENT_RELEASE`, as the release that `pyenv.json` and `renv.json` need, where they named an older one.
A description is current when it names the library and its version, and holds each brick a browser runs, with its code as it is now: the test the app makes of its own description of a library at a commit.
`status` says whether they are, as `described`, with no workspace, and the release workflow tags a version only once they are.
`describe` and `bump` refuse a description that isn't current, so the workflow never proposes one that it then wouldn't tag.
Git shows them as changed rather than line by line, and GitHub folds them as generated (`.gitattributes`).

## Cutting a release

The release workflow runs on each push to `aimain` that changes the libraries, the samples, their descriptions or this folder, and hourly:
- **When the version has no tag** and its bricks' descriptions are current, it tags the commit `vX.Y.Z`, so the tag's tree holds them, builds the release there and publishes it as a GitHub release, with its files and its notes, which list the bricks added, changed and removed.
  It publishes a tagged version that has no GitHub release yet the same way.
- **When the version has no tag and its descriptions aren't current,** as after a person set the version, or a brick changed after its bump merged, it proposes them in the bump's pull request, as below.
- **When the version is tagged and bricks changed since,** it opens a pull request from `ai-ul-t-release-bump` that sets the next version and writes the bricks' descriptions at it, made by `release.py bump`, or resets the open one onto `aimain`, so the changes merged while it's open go into the same release.
  The merge manager merges it like any agent's pull request, and the run after the merge releases it.
- **When a bump's pull request is no longer needed,** as after a person bumped the version, it closes it.

It makes the tag and the release with the workflow's own token, and the bump's branch, commit and pull request through the merge manager's GitHub App, so that the pull request's CI runs and its commit is signed.
It's off, and says why in each run, until the repo has:
- the app's ID in the variable `MERGE_APP_ID`, and its private key in the secret `MERGE_APP_PRIVATE_KEY`, with the app installed on this repo, with Contents and Pull requests write, and on the dagboard.ai workspace's repo, `dagboard`, beside it, with Contents read, for the API check and the descriptions;
- `on` or `dry-run` in the variable `RELEASE`.

With `dry-run`, a run builds the release, keeps its files as the run's artifact, writes its notes in the run's summary and logs what it would tag, publish and propose, but changes nothing.
A manual run is a dry run unless `RELEASE` is `on` and its `dry_run` input is off.
While the repo is refreshed from microQuant's monorepo, its versions and their releases are made there, so `RELEASE` stays off until the repo is its libraries' source of truth.

The commands work by hand too, from the repo root:

```bash
python release/release.py status [--workspace <dir>]   # the version, whether it's tagged, the bricks changed since, the next version, whether the descriptions are current
python release/release.py check [--workspace <dir>]    # whether a version not tagged yet follows what changed since the tag before it
python release/release.py bump [--workspace <dir>]     # set the libraries to the next version, and write their descriptions
python release/release.py describe [--workspace <dir>] # write the Python libraries' descriptions of their bricks
python release/release.py notes [<manifest.json>]      # a release's notes, in Markdown
```

`check` refuses a version that isn't tagged yet and is smaller than what changed since the newest tag older than it needs, so a minor or patch release removes no brick and changes no brick's API.
`status` runs it on a version that isn't tagged, so the workflow tags no version smaller than its changes need, and `bump` raises such a version to the one it needs.

## Building a release

```bash
python release/release.py build [--out <dir>] [--since <ref>] [--python <exe>] [--unbumped]
```

`build` writes into `<dir>`, `dist/` here by default, which it empties first:
- the Python library's wheel, `microquant-<library>` in format 4, built by `pip wheel --no-deps` with hatchling:
  in format 3 from the library's folder, and in format 4 from a copy of its package, its `README.md`, `LICENSE` and `NOTICE`, with a `pyproject.toml` the script writes from `settings.json`'s version and description, `pyenv.json`'s `python` and `requirements.in`'s packages;
- `requirements.txt`, the pins that the workers install the wheel with, which the wheel doesn't carry;
- the R library's source package, `<Package>_<Version>.tar.gz`, laid out as `R CMD build` lays it out: a folder named for the package, with the files `R CMD build` keeps, so none hidden or matched by its `.Rbuildignore`;
  Python's `tarfile` writes it with the same time, no owner, fixed modes and its files in order, and gzip with no name or time, so the same files always give the same bytes, and no R is needed;
  it leaves out the `Packaged` line `R CMD build` adds to the `DESCRIPTION`, which names when and by whom;
- the samples, as they are: `dagboards/`, each a `.dgb` file, with their `index.json`, and `answers/`, the web answers recorded for them;
- `source.zip`, the repo as a source, which the dagboard.ai app pins by its SHA-256 and reads the libraries and the samples from: in format 4 the whole workspace, and in format 3 the files of the libraries' folders and the samples' folders, in the repo's layout, those git tracks or would add, but none hidden, such as `.claude/` and `.github/`, none in `__pycache__`, none of this folder, and none of the agents' instructions, `AGENTS.md` and `CLAUDE.md`.
  Its entries are in order, each with the same time, so the same files always give the same bytes;
- `manifest.json`: the format, `library-release/1`, the version, the commit, whether the libraries or the samples had changes not committed (`dirty`), the previous release, each library's wheel, with its `requirements.txt` (`requirements`), or the R library's source package (`package`), with its SHA-256, each sample's file with its SHA-256 (`samples`), the source archive with its SHA-256 (`source`), and the bricks `added`, `changed` and `removed` since the previous release.

The GitHub release holds the wheel and its `requirements.txt`, the source package, `manifest.json`, the samples in `samples.zip`, and `source.zip`, as the repo has each.
The previous release is the newest tag in HEAD's history whose version is older than the libraries', or `<ref>` with `--since`.
With no tag, every brick is added.
A shallow clone may lack the tags, so `build` refuses one unless `--since` names the previous release.

## Rules

- **The version moves with the bricks.** When the bricks changed since the release tagged with the libraries' own version, `build` refuses and says how to bump it.
  `--unbumped` builds them under that version anyway, for a build that isn't a release.
- **Nothing here goes into the libraries.** The wheel holds only the library's package, without its tests, and the source package only the R library's folder.
- **The script needs only Python 3.11 or later, git, and pip,** which fetches hatchling to build the wheel.
  The API check, which only `status`, `check` and `bump` run, also needs the workspace, `node` and the Python library's requirements (above), and the descriptions, which `bump` and `describe` write, need the workspace and the requirements.

## Tests

From this folder, with pytest:

```bash
python -m pytest -m "not slow"
python -m pytest -m slow   # pip builds wheels, fetching hatchling
```
