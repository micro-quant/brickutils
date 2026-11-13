"""Releases this repo's libraries, which always carry one version, and the samples beside them, in
dagboards/ and answers/. The repo is a workspace in one of the dagboard.ai app's two formats:
- format 4: settings.json names the libraries and gives their version, pyenv.json and renv.json
  declare what they need of the app's managed environment, the Python library's import package is
  logicbricks/python/<library>/, and the R library's package logicbricks/r/<library>/, with its
  DESCRIPTION, which carries the version too;
- format 3: the Python library, with its pyproject.toml, and the R library, with its DESCRIPTION,
  at the repo's root or in its py/ and r/ folders.
A library's bricks have the same ids in both, so a release lists the bricks changed since one made
in the other format by where each library was then.

    python release/release.py build [--out <dir>] [--since <ref>] [--python <exe>] [--unbumped]
    python release/release.py bump [--workspace <dir>] [--python <exe>] [--node <exe>]
    python release/release.py status [--workspace <dir>] [--python <exe>] [--node <exe>]
    python release/release.py check [--workspace <dir>] [--python <exe>] [--node <exe>]
    python release/release.py describe [--workspace <dir>] [--python <exe>]
    python release/release.py notes [<manifest.json>]

The versions are semver, X.Y.Z, and a release is the commit tagged vX.Y.Z, so that a major means a
brick's API changed.

build writes a release into <dir>, dist/ beside this script by default, which it empties first:
- the Python library's wheel, pip wheel --no-deps of its folder in format 3, and in format 4, of a
  copy of its package with a pyproject.toml that this script writes, for hatchling, so the repo
  keeps none: microquant-<library>, with settings.json's version and description, pyenv.json's
  Python and requirements.in's packages;
- requirements.txt, the pins the workers install the Python library's wheel with;
- the R library's source package, <Package>_<Version>.tar.gz, laid out as R CMD build lays it
  out, which tarfile writes with fixed times, owners, modes and order, so that the same files
  always give the same bytes and no R is needed;
- the samples, as they are: dagboards/, each a .dgb file, and their index.json, and answers/, the
  web answers recorded for them;
- source.zip, the repo as a source, which the dagboard.ai app pins by its SHA-256 and reads the
  libraries and samples from: in format 4 the workspace, and in format 3 the files of the
  libraries' folders and the samples', in the repo's layout, none hidden, such as .claude/ and
  .github/, and none of the agents' instructions, AGENTS.md and CLAUDE.md, as a zip whose entries
  are in order with the same time, so that the same files always give the same bytes;
- manifest.json: the version, the commit, the previous release, each library's wheel or source
  package with its SHA-256, each sample's file with its SHA-256, the source archive with its
  SHA-256, and the bricks added, changed and removed since the previous release, by brick id,
  <library>/<module.path>, from the diff.

The previous release is the newest release tag in HEAD's history whose version is older than the
libraries', or <ref> with --since. A brick changed when its module, or a module of its library that
it imports, changed; data files and tests change no brick. An R brick, a file in its library's
inst/bricks/, changed when its file did, or the package code in R/ that the app attaches before it
runs. When the bricks changed since the release tagged with the libraries' own version, build
refuses and says how to bump it, unless --unbumped, which builds them under that version anyway.

bump sets every library's version to the release after the newest tag, by what changed since it:
the next major when a brick was removed or its API broke; the next minor when one was added or its
API only grew; the next patch when only bricks' code changed; and none when no brick changed, as
when only samples or data did. The first, with no tag, is 1.0.0 or the libraries' version, whichever
is newer. In format 4, a bump given --workspace also raises the managed environment's release that
pyenv.json and renv.json need to the workspace's ENVIRONMENT_RELEASE. A brick's API is its inputs
and outputs, which the dagboard.ai workspace's API check, the Pyodide host's build/release-api.ts,
compares as the app's editor does, from bridge_core.library's description of the library at the
tag, from where it was there, and now, or an R brick's roxygen tags. That runs only when
bricks' code changed since a release, and needs --workspace, a checkout of the dagboard.ai workspace
after npm ci, and node, --node; the description runs in a venv of each Python library's
requirements that --python makes in .build/ here. Without --workspace, a command that needs the
check exits with status 3, so that a caller fetches the workspace only when it's needed. With
--workspace, bump then writes the libraries' descriptions, as describe does, so that the commit a
release tags holds the descriptions of its own bricks; without it, it writes none, says so, and
status says they aren't current.

describe writes, for each Python library, its bricks' description at the repo's root, in
.dagboard/libraries/<library>.json: the file the dagboard.ai app lists a release's bricks from,
without importing any of them in the browser. It's what python -m bridge_core.library <folder>
--browser writes, the command the app's build describes a library with, run with the bridge_core of
--workspace in the venv the API check uses, without indents, as the app's build keeps it. An R
library needs none: the app reads its bricks' roxygen tags.

status prints, as JSON, what a release needs next: the libraries' version and its tag, whether the
tag exists, and if it does, the bricks changed since it and the version a bump gives, and whether
the descriptions are current (described). An untagged version is a release to tag and publish, once
check passes and its descriptions are current; a tagged one with changed bricks needs a bump. A
description is current when it names the library and its version and holds the bricks a browser
runs, each with its code as it is now, the test the app makes of its own description of a library
at a commit. That needs no workspace.

check refuses an untagged version smaller than what changed since the newest tag older than it
needs, as bump would choose it: so a minor or patch release removes no brick and changes no brick's
API, and only a major may. bump raises such a version to the one it needs.

notes prints a release's notes, in Markdown, from its manifest.json, dist/'s by default: the bricks
added, changed and removed since the previous release, the wheels and source packages, and the
samples.

It needs Python 3.11 or later and git, and pip to build the wheel, which fetches hatchling.
"""
import argparse
import ast
import gzip
import hashlib
import io
import json
import os
import re
import shutil
import subprocess
import sys
import tarfile
import tempfile
import tomllib
import zipfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
# The repo's root, which holds this folder and the libraries
ROOT = HERE.parent
# Workspace format 3: each language's folder and the file that makes a folder a library of it. A
# library is at the repo's root, or in its language's folder there: py/ for Python and r/ for R
LANGUAGES = {"py": "pyproject.toml", "r": "DESCRIPTION"}
# Workspace format 4, the dagboard.ai app's layout of a workspace, which a repo is in when it has
# any of these at its root. settings.json names the libraries and gives their version, pyenv.json
# and renv.json declare what each needs of the app's managed environment, and each library's code
# is in logicbricks/: the Python library's import package in logicbricks/python/<library>/, and the
# R library's package in logicbricks/r/<library>/. A library's bricks have the same ids in both
# formats, since its package's folder has the library's name in both.
SETTINGS = "settings.json"
PYENV = "pyenv.json"
RENV = "renv.json"
LOGICBRICKS = "logicbricks"
PYTHON_BRICKS = f"{LOGICBRICKS}/python"
R_BRICKS = f"{LOGICBRICKS}/r"
WORKSPACE_FORMAT = 4
# The Python library's name when settings.json names none, as the app reads it
DEFAULT_PYTHON_LIBRARY = "workspace"
# Format 4 names no distribution: a Python library's wheel is microquant-<library>
DISTRIBUTION_PREFIX = "microquant-"
# The licence the libraries' repos carry, in their LICENSE, which a format-4 library's wheel names
WHEEL_LICENSE = "Apache-2.0"
# The files at a format-4 repo's root that its wheel carries, where the repo has them
WHEEL_README = "README.md"
WHEEL_LICENSE_FILES = ("LICENSE", "NOTICE")
# The agents' instructions, which no release carries, wherever they are: hidden files, such as
# .claude/ and .github/, are left out too
AGENT_FILES = ("AGENTS.md", "CLAUDE.md")
# The time an R source package gives each of its files, 1980-01-01, as a wheel's zip does,
# so that its bytes don't depend on when the files were written
R_PACKAGE_TIME = 315532800
# The samples' folders at the root: dagboards/, each a .dgb file, with their index.json, and
# answers/, the web answers recorded for them. The release carries their .dgb and .json files.
SAMPLE_FOLDERS = ("dagboards", "answers")

# A release's tag: vX.Y.Z
TAG_PREFIX = "v"
MANIFEST = "manifest.json"
# The archive of the repo as a source, which the dagboard.ai app pins and reads its libraries and
# samples from
SOURCE_ARCHIVE = "source.zip"
# The time of each of its entries, the earliest a zip can hold, so that the same files always give
# the same bytes
SOURCE_TIME = (1980, 1, 1, 0, 0, 0)
FORMAT = "library-release/1"
# The Python library's pins, which the workers install its wheel with, and which a release carries
REQUIREMENTS = "requirements.txt"

# A version as PEP 440 normalizes it, which is how a wheel's file name writes it: X.Y.Z
SEMVER_VERSION = re.compile(r"^(0|[1-9]\d*)\.(0|[1-9]\d*)\.(0|[1-9]\d*)$")
# The first release a bump gives when there's none
FIRST_RELEASE = (1, 0, 0)

# What a release changed, which decides its version: MAJOR, MINOR or PATCH
MAJOR, MINOR, PATCH = "major", "minor", "patch"
# How a brick's API changed, as release-api.ts says
BREAKING, COMPATIBLE, SAME = "breaking", "compatible", "same"

# The dagboard.ai workspace's API check, and bridge_core and its *_pb2 modules, which describe a
# library's bricks, by their paths in a checkout of it
RELEASE_API = Path("singleuser", "workers", "pyodide-host", "build", "release-api.ts")
# Where the workspace names its managed environment's release, ENVIRONMENT_RELEASE, which bump
# writes as the release that a format-4 library's pyenv.json and renv.json need
ENVIRONMENT_PLAN = Path("singleuser", "workers", "pyodide-host", "build", "plan.ts")
# A managed environment's release, such as py-2026.10 or py-2026.10.2
ENVIRONMENT_RELEASE = re.compile(r"^py-(\d{4})\.(0[1-9]|1[0-2])(?:\.([1-9]\d{0,5}))?$")
BRIDGE_CORE = Path("common", "workers", "py")
BRIDGE_CORE_PATH = (BRIDGE_CORE, Path("common", "contracts", "shared", "py"))
# Describes the bricks of the library in the folder argv[1] with bridge_core.library, as {<module path>:
# <metadata>}, the metadata with its unpopulated fields, as the app's model reads them, whose
# converters release-api.ts runs. protobuf's JSON, which bridge_core.library writes, leaves out a
# field at its default, such as a Dict's MAP container, which they need.
DESCRIBE = """
import json, sys
from google.protobuf import json_format
import faasd_pb2
from bridge_core import library

def served(metadata):
    message = json_format.ParseDict(metadata, faasd_pb2.FunctionMetadata())
    return json_format.MessageToDict(message, always_print_fields_with_no_presence=True)

bricks = library.describe(sys.argv[1])["bricks"]
json.dump({brick["path"]: served(brick["info"].get("metadata", {})) for brick in bricks}, sys.stdout)
"""
# The venvs that describe the libraries, kept while their requirements are the same
VENVS = HERE / ".build"
# Where the repo keeps each Python library's description, <library>.json, from its root: the file the
# dagboard.ai app lists the library's bricks from at a commit, before it imports any of them
LIBRARY_FILES = Path(".dagboard", "libraries")
# The command that writes a library's description, as the app's build runs it, with the library's
# folder, --browser and -o <file> after it
LIBRARY_COMMAND = ("-m", "bridge_core.library")

# A brick's module defines handle, as bridge_core's importer finds it
ENTRYPOINT = re.compile(r"^def\s+handle\(.*\).*\:", re.MULTILINE | re.DOTALL)

# The exit status of a command that needs the API check, run without --workspace
NEEDS_WORKSPACE = 3


class ReleaseError(Exception):
    pass


class NeedsWorkspace(ReleaseError):
    """The API check is needed, and no workspace was given to run it in."""


def parse_version(text):
    """A version as (X, Y, Z), or None when it isn't X.Y.Z."""
    match = SEMVER_VERSION.match(text)
    return tuple(int(part) for part in match.groups()) if match else None


def format_version(version):
    return "%d.%d.%d" % version


def tag_of(version):
    """A release's tag: vX.Y.Z."""
    return TAG_PREFIX + format_version(version)


def tag_version(tag):
    """The version a release tag names, or None when it isn't one."""
    version = parse_version(tag[len(TAG_PREFIX):]) if tag.startswith(TAG_PREFIX) else None
    return version if version and tag == tag_of(version) else None


def git(repo, *args, data=None):
    result = subprocess.run(["git", "-C", str(repo), *args], input=data, capture_output=True)
    if result.returncode != 0:
        raise ReleaseError(f"git {' '.join(args)} failed: {result.stderr.decode(errors='replace').strip()}")
    return result.stdout


def git_text(repo, *args):
    return git(repo, *args).decode().strip()


def refuse_shallow(repo, hint="git fetch --unshallow --tags"):
    if git_text(repo, "rev-parse", "--is-shallow-repository") == "true":
        raise ReleaseError(f"This clone is shallow, so it may lack the release tags: {hint}")


# The libraries


def library_folders(root=ROOT):
    """The folders of the libraries at `root`, the Python one first and then the R one. In format 4,
    logicbricks/python, which holds the Python library's package, and logicbricks/r/<library>, the
    R library's package, each where settings.json's library is there. In format 3, the root itself,
    or its language's folder, that holds the file that makes it a library."""
    root = Path(root)
    if is_format4(root):
        names = library_names(read_settings(root))
        python = [root / PYTHON_BRICKS] if (root / PYTHON_BRICKS / names["python"] / "__init__.py").is_file() else []
        r = [root / R_BRICKS / names["r"]] if "r" in names and (root / R_BRICKS / names["r"] / "DESCRIPTION").is_file() else []
        return python + r
    return [folder for language, marker in LANGUAGES.items() for folder in (root, root / language) if (folder / marker).is_file()]


# Workspace format 4


def is_format4_listing(names):
    """Whether a repo's root, by the names at its top, is a workspace in format 4: it has
    settings.json, pyenv.json, renv.json or logicbricks/, which only format 4 has."""
    return any(name in (SETTINGS, PYENV, RENV, LOGICBRICKS) for name in names)


def is_format4(root):
    """Whether the repo at `root` is a workspace in format 4 (is_format4_listing)."""
    root = Path(root)
    return root.is_dir() and is_format4_listing(os.listdir(root))


def workspace_of(folder):
    """The format-4 workspace whose library is at `folder`, logicbricks/python or
    logicbricks/r/<library> in it, or None when `folder` isn't one."""
    folder = Path(folder)
    if folder.name == "python" and folder.parent.name == LOGICBRICKS:
        return folder.parent.parent
    if folder.parent.name == "r" and folder.parent.parent.name == LOGICBRICKS:
        return folder.parent.parent.parent
    return None


def read_format_file(text, where):
    """One of format 4's JSON files, as the object it holds, refusing one that isn't an object or is
    of another format than 4."""
    try:
        value = json.loads(text)
    except ValueError as err:
        raise ReleaseError(f"{where} isn't JSON: {err}") from None
    if not isinstance(value, dict) or value.get("format") != WORKSPACE_FORMAT:
        raise ReleaseError(f"{where} isn't a file of workspace format {WORKSPACE_FORMAT}: it needs \"format\": {WORKSPACE_FORMAT}")
    return value


def read_settings(root):
    """The settings.json of the format-4 workspace at `root`, or {} when it has none."""
    path = Path(root) / SETTINGS
    return read_format_file(path.read_text(), path) if path.is_file() else {}


def read_pyenv(root):
    """The pyenv.json of the format-4 workspace at `root`, or {} when it has none."""
    path = Path(root) / PYENV
    return read_format_file(path.read_text(), path) if path.is_file() else {}


def library_names(settings):
    """A format-4 workspace's libraries' names, by language, as the app reads them from its
    settings.json: `python` is library.python, or `workspace`, and `r` is library.r, or else the
    Python library's name when that's letters and digits alone, as an R package's name is."""
    library = settings.get("library") or {}
    python = library.get("python", DEFAULT_PYTHON_LIBRARY)
    r = library.get("r", python if re.fullmatch(r"[A-Za-z][A-Za-z0-9]*", python) else None)
    return {"python": python, **({"r": r} if r else {})}


def read_workspace_project(text, where):
    """The name, distribution and version of a format-4 workspace's Python library, from its
    settings.json's text: its distribution is its name, as the app and bridge_core name it, since
    format 4 names none."""
    settings = read_format_file(text, where)
    name = library_names(settings)["python"]
    if not isinstance(settings.get("version"), str):
        raise ReleaseError(f"{where} has no version")
    return {"name": name, "distribution": name, "version": settings["version"]}


def describe_folder(folder):
    """The folder that bridge_core.library describes the Python library at `folder` from, which
    holds its requirements.txt too: the format-4 workspace, or the format-3 library's own folder."""
    return workspace_of(folder) or Path(folder)


def wheel_distribution(folder):
    """The distribution of the wheel of the Python library at `folder`: in format 4,
    microquant-<library>, and in format 3, its pyproject.toml's [project] name."""
    project = project_of(folder)
    return DISTRIBUTION_PREFIX + project["name"] if workspace_of(folder) else project["distribution"]


def package_modules(modules, package):
    """The modules of `modules`, by module name, that are the package `package`'s: the only ones a
    format-4 library's folder, logicbricks/python, holds as the library, which may hold others."""
    return {name: module for name, module in modules.items() if name == package or name.startswith(package + ".")}


def set_json_value(path, key, value):
    """Writes `value`, a string, as the top-level `key` of the JSON object at `path`, changing
    nothing else of its text where it has the key, and adding it at the end where it doesn't."""
    text = Path(path).read_text()
    current = json.loads(text)
    if key in current:
        pattern = rf'^([ \t]*\{{?[ \t]*"{re.escape(key)}"[ \t]*:[ \t]*)"[^"\n]*"'
        changed, count = re.subn(pattern, lambda match: match.group(1) + json.dumps(value), text, count=1, flags=re.MULTILINE)
        if count == 1 and json.loads(changed) == {**current, key: value}:
            Path(path).write_text(changed)
            return
    Path(path).write_text(json.dumps({**current, key: value}, indent=2, ensure_ascii=False) + "\n")


def release_key(name):
    """A managed environment's release, such as py-2026.10.2, as a key that sorts releases by age,
    or None when it isn't one."""
    match = ENVIRONMENT_RELEASE.match(name or "")
    return match and (int(match.group(1)), int(match.group(2)), int(match.group(3) or 0))


def set_environment_release(root, name):
    """Writes the managed environment's release `name` as the release that the format-4 workspace
    at `root` needs, in its pyenv.json and its renv.json, where it has each and that's newer than
    the one it names, and gives the files it changed."""
    changed = []
    for file in (PYENV, RENV):
        path = Path(root) / file
        if path.is_file():
            current = read_format_file(path.read_text(), path).get("release")
            if release_key(current) is None or release_key(current) < release_key(name):
                set_json_value(path, "release", name)
                changed.append(path)
    return changed


def is_r(folder):
    """Whether the library at `folder` is an R package, with its DESCRIPTION."""
    return (Path(folder) / "DESCRIPTION").is_file()


def python_folders(folders):
    """The Python libraries among `folders`, which have a wheel."""
    return [folder for folder in folders if not is_r(folder)]


def r_folders(folders):
    """The R libraries among `folders`, which have a source package."""
    return [folder for folder in folders if is_r(folder)]


def read_project(text, where):
    """pyproject.toml's [project] name and version, and its [tool.bricks] name."""
    pyproject = tomllib.loads(text)
    project = pyproject.get("project", {})
    name = pyproject.get("tool", {}).get("bricks", {}).get("name")
    for key, value in (("[project] name", project.get("name")), ("[project] version", project.get("version")), ("[tool.bricks] name", name)):
        if not isinstance(value, str):
            raise ReleaseError(f"{where} has no {key}")
    return {"name": name, "distribution": project["name"], "version": project["version"]}


def read_description(text):
    """An R package's DESCRIPTION's fields, with their continuation lines joined, as the R bridge
    reads them."""
    fields = {}
    last = None
    for line in text.splitlines():
        field = re.match(r"^([A-Za-z0-9/@._-]+):\s*(.*)$", line)
        if field:
            last = field.group(1)
            fields[last] = field.group(2).strip()
        elif last is not None and re.match(r"^\s+\S", line):
            fields[last] += " " + line.strip()
    return fields


def read_package(text, where):
    """A DESCRIPTION's Package, which names the library and its bricks, and its Version."""
    fields = read_description(text)
    for key in ("Package", "Version"):
        if not fields.get(key):
            raise ReleaseError(f"{where} has no {key}")
    return {"name": fields["Package"], "distribution": fields["Package"], "version": fields["Version"]}


def project_of(folder):
    """The library's name, distribution and version, from its DESCRIPTION, or for a Python library,
    its workspace's settings.json in format 4 and its pyproject.toml in format 3."""
    folder = Path(folder)
    if is_r(folder):
        path = folder / "DESCRIPTION"
        return read_package(path.read_text(), path)
    workspace = workspace_of(folder)
    if workspace:
        return read_workspace_project((workspace / SETTINGS).read_text(), workspace / SETTINGS)
    return read_project((folder / "pyproject.toml").read_text(), folder / "pyproject.toml")


def libraries_version(folders):
    """The version that every library carries, which must be one: a Python library's in settings.json
    in format 4, or its pyproject.toml in format 3, and an R library's in its DESCRIPTION."""
    versions = {project_of(folder)["name"]: project_of(folder)["version"] for folder in folders}
    if not versions:
        raise ReleaseError("There is no library to release")
    found = sorted(set(versions.values()))
    if len(found) > 1:
        listed = ", ".join(f"{name} {version}" for name, version in sorted(versions.items()))
        raise ReleaseError(f"The libraries carry different versions ({listed}): give them one with release.py bump")
    version = parse_version(found[0])
    if version is None:
        raise ReleaseError(f"The libraries' version is {found[0]}, not X.Y.Z: give them one with release.py bump")
    return version


def set_version(path, version):
    """Writes `version` as the [project] version of the pyproject.toml at `path`, changing nothing else."""
    text = Path(path).read_text()
    table = re.search(r"^\[project\][ \t]*(#.*)?$", text, re.MULTILINE)
    if table is None:
        raise ReleaseError(f"{path} has no [project] table")
    end = re.search(r"^\[", text[table.end():], re.MULTILINE)
    body_end = table.end() + (end.start() if end else len(text) - table.end())
    body, count = re.subn(r'^(version[ \t]*=[ \t]*)"[^"\n]*"', rf'\g<1>"{version}"', text[table.end():body_end], count=1, flags=re.MULTILINE)
    if count != 1:
        raise ReleaseError(f"{path}'s [project] table has no version")
    Path(path).write_text(text[: table.end()] + body + text[body_end:])


def set_description_version(path, version):
    """Writes `version` as the Version of the DESCRIPTION at `path`, changing nothing else."""
    text = Path(path).read_text()
    text, count = re.subn(r"^(Version:[ \t]*)\S[^\n]*$", rf"\g<1>{version}", text, count=1, flags=re.MULTILINE)
    if count != 1:
        raise ReleaseError(f"{path} has no Version")
    Path(path).write_text(text)


def set_library_version(folder, version):
    """Writes `version` as the library's version: in its DESCRIPTION, for an R library, and in its
    workspace's settings.json in format 4, or its pyproject.toml in format 3."""
    folder = Path(folder)
    workspace = workspace_of(folder)
    if is_r(folder):
        set_description_version(folder / "DESCRIPTION", version)
    elif not workspace:
        set_version(folder / "pyproject.toml", version)
    if workspace:
        set_json_value(workspace / SETTINGS, "version", version)


# A library's modules, at a commit or as its folder holds them now


def module_name(path):
    """The module that a .py file is, by its path in the library's folder, such as stats.fit's
    examples/stats/fit.py, and a package's __init__.py, examples/stats/__init__.py, is examples.stats."""
    parts = path[: -len(".py")].split("/")
    return ".".join(parts[:-1] if parts[-1] == "__init__" else parts)


def modules_of(files):
    """The modules among a library's files, {path: bytes} by their path in its folder, by module
    name, with their path and source: each .py file in a package, a folder with an __init__.py in a
    package or at the top. So a build/ copy of the package, which has no __init__.py, holds none,
    and nor does this folder."""
    packages = {path.rpartition("/")[0] for path in files if path.endswith("/__init__.py")}

    def in_package(folder):
        parts = folder.split("/")
        return folder != "" and all("/".join(parts[:i]) in packages for i in range(1, len(parts) + 1))

    return {module_name(path): (path, source) for path, source in files.items() if path.endswith(".py") and in_package(path.rpartition("/")[0])}


def is_brick(path, source):
    """Whether the module at `path` is a brick, as bridge_core's importer lists them: its code defines
    handle, and its name starts with no _ and isn't a test's."""
    stem = path.rpartition("/")[2][: -len(".py")]
    lower = stem.lower()
    if stem.startswith("_") or lower.startswith("test_") or lower.endswith("_test"):
        return False
    return ENTRYPOINT.search(source.decode("utf-8", errors="replace")) is not None


def is_module(path):
    return path.endswith(".py")


def is_r_file(path):
    """Whether the file at `path` in an R library's folder is one the app reads: its DESCRIPTION,
    its package code in R/, or a brick in inst/bricks/."""
    return path == "DESCRIPTION" or (path.startswith(("R/", "inst/bricks/")) and path.endswith(".R"))


def files_on_disk(folder, wanted=is_module):
    """The files in a library's folder now that `wanted` takes, by their path in the folder,
    {path: bytes}, outside hidden folders and __pycache__: its .py files by default."""
    found = {}
    for root, dirs, names in os.walk(folder):
        dirs[:] = sorted(d for d in dirs if not d.startswith(".") and d != "__pycache__")
        for name in names:
            path = Path(root, name)
            relative = path.relative_to(folder).as_posix()
            if wanted(relative):
                found[relative] = path.read_bytes()
    return found


def prefix_of(repo, folder):
    """The path of `folder` from the root of `repo`, as git names what it holds: "" for the root
    itself, and otherwise ending in /."""
    relative = Path(os.path.relpath(folder, repo)).as_posix()
    return "" if relative == "." else relative + "/"


def blobs_at(repo, ref, folder, wanted):
    """The files of a library's folder at `ref` that `wanted` takes, by their path in the folder, {path: bytes}."""
    return blobs_under(repo, ref, prefix_of(repo, folder), wanted)


def blobs_under(repo, ref, prefix, wanted):
    """The files under `prefix`, a folder's path from the repo's root ending in /, or "" for the
    root, at `ref`, that `wanted` takes, by their path from it, {path: bytes}."""
    listing = git(repo, "ls-tree", "-r", "-z", ref, "--", *([prefix] if prefix else [])).decode().split("\0")
    blobs = []
    for entry in filter(None, listing):
        meta, path = entry.split("\t", 1)
        _, kind, sha = meta.split()
        if kind == "blob" and path.startswith(prefix) and wanted(path[len(prefix):]):
            blobs.append((path[len(prefix):], sha))
    if not blobs:
        return {}
    out = git(repo, "cat-file", "--batch", data="".join(f"{sha}\n" for _, sha in blobs).encode())
    contents = {}
    at = 0
    for path, _sha in blobs:
        header_end = out.index(b"\n", at)
        size = int(out[at:header_end].split()[2])
        contents[path] = out[header_end + 1 : header_end + 1 + size]
        at = header_end + 1 + size + 1
    return contents


def imported(name, path, source, modules):
    """The modules of `modules` that the module `name` imports by name, absolutely or relatively."""
    try:
        tree = ast.parse(source, path)
    except SyntaxError:
        return set()
    package = name if path.endswith("/__init__.py") else name.rpartition(".")[0]
    names = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            names.update(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom):
            if node.level:
                parts = package.split(".")
                base = parts[: len(parts) - (node.level - 1)]
                prefix = ".".join(base + ([node.module] if node.module else []))
            else:
                prefix = node.module or ""
            names.add(prefix)
            names.update(f"{prefix}.{alias.name}" for alias in node.names)
    # Importing a.b.c imports a and a.b too
    found = set()
    for full in names:
        parts = full.split(".")
        found.update(".".join(parts[:i]) for i in range(1, len(parts) + 1) if ".".join(parts[:i]) in modules)
    return found


def closure(name, modules, imports=None):
    """`name` and the modules of its library that importing it runs: its packages, what it imports,
    and theirs. `imports` keeps what each module imports, {name: modules}, for the next call."""
    imports = {} if imports is None else imports
    seen = set()
    todo = [name]
    while todo:
        current = todo.pop()
        if current in seen or current not in modules:
            continue
        seen.add(current)
        parts = current.split(".")
        todo.extend(".".join(parts[:i]) for i in range(1, len(parts)))
        if current not in imports:
            path, source = modules[current]
            imports[current] = imported(current, path, source, modules)
        todo.extend(imports[current])
    return seen


def brick_ids(library, modules):
    """The bricks among a library's modules, {brick id: module name}: <library>/<module.path>, the
    module's path in its package."""
    return {f"{library}/{name.partition('.')[2]}": name for name, (path, source) in modules.items() if is_brick(path, source)}


def r_library(files, where):
    """An R library from its files, {path: bytes} by their path in its folder, as the app reads it:
    its DESCRIPTION's name and version, the package code in R/, [(path, bytes)] in the order its
    Collate field gives, or else by path, and its bricks, {module path: bytes}, each file in
    inst/bricks/ by its path there with dots, such as ts.stl."""
    description = files["DESCRIPTION"].decode()
    collate = read_description(description).get("Collate")
    names = [name.strip("'\"") for name in collate.split()] if collate else sorted(path[len("R/"):] for path in files if path.startswith("R/"))
    bricks = {path[len("inst/bricks/"):-len(".R")].replace("/", "."): source for path, source in files.items() if path.startswith("inst/bricks/")}
    return {**read_package(description, where), "language": "r", "sources": [(f"R/{name}", files.get(f"R/{name}")) for name in names], "bricks": bricks}


def changed_r_bricks(old, new):
    """changed_bricks of an R library, each as r_library gives it: a brick changed when its file did,
    or the package code in R/ that the app attaches before it runs."""
    before = {f"{old['name']}/{path}": source for path, source in old["bricks"].items()} if old else {}
    after = {f"{new['name']}/{path}": source for path, source in new["bricks"].items()} if new else {}
    package = bool(old and new and old["sources"] != new["sources"])
    changed = [brick for brick, source in after.items() if brick in before and (package or before[brick] != source)]
    return {"added": sorted(after.keys() - before.keys()), "changed": sorted(changed), "removed": sorted(before.keys() - after.keys())}


def changed_bricks(old, new):
    """The bricks added, changed and removed from `old` to `new`, each a library as
    {"name": its [tool.bricks] name, "modules": modules_of(...)}, or an R library as r_library gives
    it, or None for a library that isn't there: {"added": [...], "changed": [...], "removed": [...]},
    by brick id, sorted."""
    if (old or new or {}).get("language") == "r":
        return changed_r_bricks(old, new)
    before = brick_ids(old["name"], old["modules"]) if old else {}
    after = brick_ids(new["name"], new["modules"]) if new else {}
    old_modules = old["modules"] if old else {}
    new_modules = new["modules"] if new else {}
    differ = {name for name in old_modules.keys() | new_modules.keys() if old_modules.get(name, (None, None))[1] != new_modules.get(name, (None, None))[1]}
    imports = {}
    changed = [brick for brick, name in after.items() if brick in before and differ and closure(name, new_modules, imports) & differ]
    return {"added": sorted(after.keys() - before.keys()), "changed": sorted(changed), "removed": sorted(before.keys() - after.keys())}


def library_now(folder):
    """The library at `folder` as its files are now: an R library as r_library gives it, and a
    Python library as {"name", "distribution", "version", "modules"}, its modules by module name."""
    folder = Path(folder)
    if is_r(folder):
        return r_library(files_on_disk(folder, is_r_file), folder / "DESCRIPTION")
    project = project_of(folder)
    modules = modules_of(files_on_disk(folder))
    return {**project, "modules": package_modules(modules, project["name"]) if workspace_of(folder) else modules}


def blob_at(repo, ref, path):
    """The bytes of the file at `path`, from the repo's root, at `ref`, or None when there's none."""
    result = subprocess.run(["git", "-C", str(repo), "cat-file", "blob", f"{ref}:{path}"], capture_output=True)
    return result.stdout if result.returncode == 0 else None


def libraries_at(repo, ref, root):
    """The libraries of the repo at `ref` whose root is `root`'s path, in the format the repo has
    there, each {"language": "py" or "r", "name", "format": 3 or 4, "prefix", "describe", "settings"}:
    the path of its folder from the repo's root (library_folders), the path of the folder that
    bridge_core.library describes a Python library from (describe_folder), each ending in / or ""
    for the root, and, in format 4, the text of settings.json, or None."""
    base = prefix_of(repo, root)
    listing = git(repo, "ls-tree", "--name-only", "-z", ref, "--", *([base] if base else [])).decode().split("\0")
    names = [path[len(base):] for path in filter(None, listing)]
    found = []
    if is_format4_listing(names):
        text = blob_at(repo, ref, f"{base}{SETTINGS}")
        settings = read_format_file(text.decode(), f"{ref}:{base}{SETTINGS}") if text is not None else {}
        named = library_names(settings)
        found.append({"language": "py", "name": named["python"], "format": 4, "prefix": f"{base}{PYTHON_BRICKS}/", "describe": base, "settings": text})
        if "r" in named:
            prefix = f"{base}{R_BRICKS}/{named['r']}/"
            found.append({"language": "r", "name": named["r"], "format": 4, "prefix": prefix, "describe": prefix, "settings": text})
        return found
    for language, marker in LANGUAGES.items():
        for prefix in (base, f"{base}{language}/"):
            text = blob_at(repo, ref, prefix + marker)
            if text is not None:
                read = read_package if language == "r" else read_project
                name = read(text.decode(), f"{ref}:{prefix}{marker}")["name"]
                found.append({"language": language, "name": name, "format": 3, "prefix": prefix, "describe": prefix, "settings": None})
    return found


def locate_at(repo, ref, folder):
    """Where the library at `folder` was at `ref`, as libraries_at gives it, whichever format the
    repo had there: the library of its language with its name, or else the one in its folder, or
    None when there was none. A format-3 library's folder is the root or in it, and a format-4
    library's root is its workspace."""
    folder = Path(folder)
    language = "r" if is_r(folder) else "py"
    workspace = workspace_of(folder)
    roots = [workspace] if workspace else [folder, folder.parent] if folder.name in LANGUAGES else [folder]
    name = project_of(folder)["name"]
    candidates = [found for root in roots for found in libraries_at(repo, ref, root) if found["language"] == language]
    return (next((found for found in candidates if found["name"] == name), None)
            or next((found for found in candidates if found["prefix"] == prefix_of(repo, folder)), None))


def library_at(repo, ref, folder):
    """The library at `folder` as it was at `ref`, as library_now gives it, wherever it was there
    (locate_at), or None when it wasn't there."""
    found = locate_at(repo, ref, folder)
    if found is None:
        return None
    prefix = found["prefix"]
    if found["language"] == "r":
        files = blobs_under(repo, ref, prefix, is_r_file)
        return r_library(files, f"{ref}:{prefix}DESCRIPTION") if "DESCRIPTION" in files else None
    if found["format"] == WORKSPACE_FORMAT:
        settings = read_format_file(found["settings"].decode(), f"{ref}:{found['describe']}{SETTINGS}") if found["settings"] else {}
        name = found["name"]
        modules = package_modules(modules_of(blobs_under(repo, ref, prefix, is_module)), name)
        return {"name": name, "distribution": name, "version": settings.get("version"), "modules": modules} if modules else None
    files = blobs_under(repo, ref, prefix, lambda path: is_module(path) or path == "pyproject.toml")
    pyproject = files.pop("pyproject.toml", None)
    if pyproject is None:
        return None
    return {**read_project(pyproject.decode(), f"{ref}:{prefix}pyproject.toml"), "modules": modules_of(files)}


def bricks_between(repo, old, new, folders):
    """The bricks added, changed and removed from the commit `old`, or nothing when it's None, to the
    commit `new`, or the folders as they are now when it's None, in all the libraries."""
    total = {"added": [], "changed": [], "removed": []}
    for folder in folders:
        before = library_at(repo, old, folder) if old else None
        after = library_at(repo, new, folder) if new else library_now(folder)
        for key, bricks in changed_bricks(before, after).items():
            total[key] += bricks
    return {key: sorted(bricks) for key, bricks in total.items()}


def bricks_since(repo, ref, folders):
    """The bricks added, changed and removed since `ref`, or since nothing when it's None, in all the libraries."""
    return bricks_between(repo, ref, None, folders)


# The releases


def release_tags(repo):
    """The release tags in HEAD's history, newest version first, as {"tag", "version", "commit"}."""
    lines = git_text(repo, "for-each-ref", "--format=%(refname:short) %(objectname) %(*objectname)", f"refs/tags/{TAG_PREFIX}*").splitlines()
    tags = []
    for line in lines:
        tag, target, *peeled = line.split()
        version = tag_version(tag)
        commit = peeled[0] if peeled else target
        if version is None:
            continue
        if subprocess.run(["git", "-C", str(repo), "merge-base", "--is-ancestor", commit, "HEAD"], capture_output=True).returncode == 0:
            tags.append({"tag": tag, "version": version, "commit": commit})
    return sorted(tags, key=lambda tag: tag["version"], reverse=True)


def next_version(newest, kind):
    """The release after `newest`, the newest release's version, for a change of `kind`: MAJOR, MINOR
    or PATCH, and FIRST_RELEASE when there's none."""
    if newest is None:
        return FIRST_RELEASE
    major, minor, patch = newest
    return {MAJOR: (major + 1, 0, 0), MINOR: (major, minor + 1, 0), PATCH: (major, minor, patch + 1)}[kind]


def release_kind(changes, api):
    """The change a release makes, from `changes`, the bricks added, changed and removed since the
    previous one: MAJOR when a brick was removed or its API broke, MINOR when one was added or its
    API only grew, PATCH when only bricks' code changed, and None when no brick changed. `api` gives
    the changed bricks' API changes, {brick: BREAKING, COMPATIBLE or SAME}, and is called only when
    they decide it."""
    if changes["removed"]:
        return MAJOR
    apis = api(changes["changed"]) if changes["changed"] else {}
    if BREAKING in apis.values():
        return MAJOR
    if changes["added"] or COMPATIBLE in apis.values():
        return MINOR
    return PATCH if changes["changed"] else None


def release_needs(repo, folders, tags, api):
    """What the release after the newest of `tags` needs, by what changed since it, or None when no
    brick did: {"kind", "version", "bricks"}, its kind, MAJOR, MINOR or PATCH, the version it gives,
    and the bricks that decide that kind: those removed or whose API broke for a major, added or
    whose API grew for a minor, and changed for a patch. `api(repo, ref, folders, bricks)` gives the
    API changes of `bricks` since `ref`, as ApiCheck does, which the first release doesn't need: it
    is FIRST_RELEASE."""
    newest = tags[0] if tags else None
    changes = bricks_since(repo, newest["commit"] if newest else None, folders)
    apis = {}

    def api_changes(bricks):
        if newest:
            apis.update(api(repo, newest["commit"], folders, bricks))
        return apis

    kind = release_kind(changes, api_changes)
    if kind is None:
        return None
    changed = {BREAKING: [], COMPATIBLE: []}
    for brick, change in apis.items():
        changed.get(change, []).append(brick)
    bricks = {MAJOR: changes["removed"] + changed[BREAKING], MINOR: changes["added"] + changed[COMPATIBLE], PATCH: changes["changed"]}[kind]
    return {"kind": kind, "version": next_version(newest and newest["version"], kind), "bricks": sorted(bricks)}


def next_release(repo, folders, tags, api):
    """The version after the newest of `tags`, by what changed since it (release_needs), or None when
    no brick did."""
    needs = release_needs(repo, folders, tags, api)
    return needs and needs["version"]


BUMP_HINT = "run release.py bump, and commit it"


def newer_tag(tags, version):
    """Refuses a tag newer than the libraries' version."""
    newer = [tag for tag in tags if tag["version"] > version]
    if newer:
        raise ReleaseError(f"{newer[0]['tag']} is newer than the libraries' version, {format_version(version)}: {BUMP_HINT}")


def previous_release(repo, folders, version, unbumped):
    """The release to list the bricks' changes since, as {"tag", "version", "commit"}, or None for the
    first, and those changes. Refuses when the bricks changed since the release tagged with the
    libraries' version, unless `unbumped`."""
    refuse_shallow(repo, "git fetch --unshallow --tags, or give --since")
    tags = release_tags(repo)
    newer_tag(tags, version)
    same = [tag for tag in tags if tag["version"] == version]
    older = [tag for tag in tags if tag["version"] < version]
    if same:
        changes = bricks_since(repo, same[0]["commit"], folders)
        if any(changes.values()):
            if not unbumped:
                listed = ", ".join(sorted(sum(changes.values(), [])))
                raise ReleaseError(
                    f"The bricks changed since {same[0]['tag']} ({listed}), but the libraries still carry {format_version(version)}: {BUMP_HINT}"
                )
            return same[0], changes
    previous = older[0] if older else None
    return previous, bricks_since(repo, previous["commit"] if previous else None, folders)


def requirement_lines(path):
    """The requirements a requirements file lists, as written, without its comments and blank lines."""
    lines = (line.split(" #")[0].strip() for line in Path(path).read_text().splitlines() if not line.lstrip().startswith("#"))
    return [line for line in lines if line]


def toml_string(value):
    """`value` as a TOML basic string, which JSON's escapes are."""
    return json.dumps(value, ensure_ascii=False)


def toml_list(values):
    return "[" + ", ".join(toml_string(value) for value in values) + "]"


def wheel_project(folder):
    """The pyproject.toml that builds the wheel of the format-4 Python library at `folder`,
    logicbricks/python in its workspace, with hatchling: the distribution microquant-<library>, at
    settings.json's version, with its description, the README, the licence and its files, where the
    repo has them, pyenv.json's python, and requirements.in's packages, whose floors the workers'
    requirements.txt meets. The wheel holds the library's package, without its tests."""
    workspace = workspace_of(folder)
    settings, pyenv = read_settings(workspace), read_pyenv(workspace)
    project = project_of(folder)
    package = f"{PYTHON_BRICKS}/{project['name']}"
    requirements = workspace / "requirements.in"
    lines = [
        "# Written by release/release.py to build the library's wheel, and not kept",
        "[build-system]",
        'requires = ["hatchling>=1.27"]',
        'build-backend = "hatchling.build"',
        "",
        "[project]",
        f"name = {toml_string(DISTRIBUTION_PREFIX + project['name'])}",
        f"version = {toml_string(project['version'])}",
    ]
    if isinstance(settings.get("description"), str):
        lines.append(f"description = {toml_string(settings['description'])}")
    if (workspace / WHEEL_README).is_file():
        lines.append(f"readme = {toml_string(WHEEL_README)}")
    licenses = [name for name in WHEEL_LICENSE_FILES if (workspace / name).is_file()]
    if licenses:
        lines += [f"license = {toml_string(WHEEL_LICENSE)}", f"license-files = {toml_list(licenses)}"]
    if isinstance(pyenv.get("python"), str):
        lines.append(f"requires-python = {toml_string(pyenv['python'])}")
    lines += [
        f"dependencies = {toml_list(requirement_lines(requirements) if requirements.is_file() else [])}",
        "",
        "[tool.hatch.build.targets.wheel]",
        f"packages = {toml_list([package])}",
        f'exclude = {toml_list(["*_test.py", f"{package}/tests"])}',
    ]
    return "\n".join(lines) + "\n"


def wheel_files(folder):
    """The files that the wheel of the format-4 Python library at `folder` is built from, by their
    path from its workspace: its package's files that git tracks, or would add, but none in
    __pycache__, and the README and licence files at the root, as wheel_project names them."""
    workspace = workspace_of(folder)
    repo = Path(git_text(workspace, "rev-parse", "--show-toplevel"))
    package = workspace / PYTHON_BRICKS / project_of(folder)["name"]
    base = prefix_of(repo, workspace)
    listed = git(repo, "ls-files", "-z", "--cached", "--others", "--exclude-standard", "--", prefix_of(repo, package)).decode().split("\0")
    files = {path[len(base):] for path in filter(None, listed) if "__pycache__" not in path.split("/") and (repo / path).is_file()}
    files.update(name for name in (WHEEL_README, *WHEEL_LICENSE_FILES) if (workspace / name).is_file())
    return sorted(files)


def build_wheel(python, folder, into):
    """Builds the Python library at `folder` into a wheel in `into`, and gives its path. In format 4,
    which has no pyproject.toml, from a copy of the files the wheel holds beside the pyproject.toml
    that wheel_project writes, so the repo's checkout keeps none; in format 3, from its folder."""
    folder = Path(folder)
    project = {**project_of(folder), "distribution": wheel_distribution(folder)}
    with tempfile.TemporaryDirectory(dir=into) as tmp:
        source = folder
        workspace = workspace_of(folder)
        if workspace:
            source = Path(tmp) / "project"
            for path in wheel_files(folder):
                (source / path).parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(workspace / path, source / path)
            (source / "pyproject.toml").write_text(wheel_project(folder))
        wheels = Path(tmp) / "wheels"
        command = [python, "-m", "pip", "wheel", "--no-deps", "--quiet", "--disable-pip-version-check", "-w", str(wheels), str(source)]
        if subprocess.run(command).returncode != 0:
            raise ReleaseError(f"pip wheel failed for {folder}")
        built = [name for name in os.listdir(wheels) if name.endswith(".whl")] if wheels.is_dir() else []
        # A wheel's file name starts with its name, with _ for -, and its version
        prefix = f"{re.sub(r'[-_.]+', '_', project['distribution']).lower()}-{project['version']}-"
        if len(built) != 1 or not built[0].lower().startswith(prefix):
            raise ReleaseError(f"pip wheel made {', '.join(built) or 'no wheel'} for {project['distribution']} {project['version']}")
        return Path(shutil.move(wheels / built[0], Path(into) / built[0]))


def r_package_files(folder):
    """The files of the R library at `folder` that its source package holds, by their paths in it,
    sorted: those R CMD build keeps, so none hidden, nor any that its .Rbuildignore's patterns,
    Perl regular expressions that ignore case, match, or whose folder they match."""
    ignore = folder / ".Rbuildignore"
    patterns = [re.compile(line, re.IGNORECASE) for line in ignore.read_text().splitlines() if line.strip()] if ignore.is_file() else []

    def kept(relative):
        # A folder's pattern leaves out what it holds too
        parts = relative.split("/")
        paths = ["/".join(parts[:i]) for i in range(1, len(parts) + 1)]
        return not any(part.startswith(".") for part in parts) and not any(p.search(path) for p in patterns for path in paths)

    return sorted(path.relative_to(folder).as_posix() for path in folder.rglob("*") if path.is_file() and kept(path.relative_to(folder).as_posix()))


def build_r_package(folder, into):
    """Builds the R library at `folder` into its source package in `into`, <Package>_<Version>.tar.gz,
    laid out as R CMD build lays it out, in a folder named for the package, and gives its path. Its
    entries are in order, each folder before what it holds, each with the same time, no owner, and
    mode 0755 or 0644, and gzip writes no name or time, so the same files always give the same bytes.
    R CMD build's Packaged line, which names when and by whom, is left out for that too."""
    package = project_of(folder)
    name = package["name"]
    files = r_package_files(folder)
    folders = sorted({"/".join(path.split("/")[:i]) for path in files for i in range(1, path.count("/") + 1)})
    buffer = io.BytesIO()
    with tarfile.open(fileobj=buffer, mode="w", format=tarfile.USTAR_FORMAT) as tar:
        def add(path, data=None):
            info = tarfile.TarInfo(f"{name}/{path}" if path else name)
            info.mtime = R_PACKAGE_TIME
            info.uid = info.gid = 0
            info.uname = info.gname = ""
            if data is None:
                info.type = tarfile.DIRTYPE
                info.mode = 0o755
                tar.addfile(info)
            else:
                info.mode = 0o755 if os.access(folder / path, os.X_OK) else 0o644
                info.size = len(data)
                tar.addfile(info, io.BytesIO(data))
        add("")
        for path in sorted([*folders, *files]):
            add(path, None if path in folders else (folder / path).read_bytes())
    path = Path(into) / f"{name}_{package['version']}.tar.gz"
    with open(path, "wb") as out, gzip.GzipFile(filename="", mode="wb", compresslevel=9, fileobj=out, mtime=0) as gz:
        gz.write(buffer.getvalue())
    return path


def sha256(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def sample_files(root):
    """The samples' files at `root`, by their path from it, sorted: the .dgb and .json files in its
    SAMPLE_FOLDERS."""
    return sorted(
        f"{folder}/{path.name}"
        for folder in SAMPLE_FOLDERS if (root / folder).is_dir()
        for path in (root / folder).iterdir() if path.is_file() and path.suffix in (".dgb", ".json")
    )


def source_pathspecs(repo, root, folders):
    """git's pathspecs of the files that make the source at `root`: in format 4, the whole
    workspace, and in format 3, the libraries' folders and the samples'; and not this folder's,
    which isn't the libraries'."""
    root = Path(root)
    if is_format4(root):
        sources = [root]
    else:
        sources = [*folders, *(root / folder for folder in SAMPLE_FOLDERS)]
    paths = sorted({prefix_of(repo, folder) or "." for folder in sources})
    exclude = [f":(exclude){prefix_of(repo, HERE)}"] if HERE.is_relative_to(root.resolve()) and HERE != root.resolve() else []
    return [*paths, *exclude]


def source_files(repo, root, folders):
    """The files of the source at `root` (source_pathspecs), by their path from it, sorted, as the
    source archive holds them: those git tracks, and those it would add, but none hidden, such as
    .claude/ and .github/, none in __pycache__, and none of the agents' instructions, AGENTS.md and
    CLAUDE.md. In format 4 that's the repo as a workspace, which the app reads: its settings.json,
    pyenv.json, logicbricks/ and the rest, with its requirements and its licence."""
    root = Path(root)
    listed = git(repo, "ls-files", "-z", "--cached", "--others", "--exclude-standard", "--", *source_pathspecs(repo, root, folders)).decode().split("\0")
    base = prefix_of(repo, root)
    found = set()
    for path in filter(None, listed):
        relative = path[len(base):]
        parts = relative.split("/")
        if any(part.startswith(".") or part == "__pycache__" for part in parts) or parts[-1] in AGENT_FILES or not (root / relative).is_file():
            continue
        found.add(relative)
    return sorted(found)


def build_source_archive(repo, root, folders, into):
    """Builds the repo's source archive, SOURCE_ARCHIVE, in `into`, and gives its path: the files of
    source_files, at their paths from `root`, in order, each with the same time and a mode of 0755
    or 0644, so the same files always give the same bytes. The dagboard.ai app pins it by its SHA-256
    and reads the libraries from their folders in it, and the samples from its dagboards/."""
    path = Path(into) / SOURCE_ARCHIVE
    with zipfile.ZipFile(path, "w") as archive:
        for relative in source_files(repo, root, folders):
            info = zipfile.ZipInfo(relative, date_time=SOURCE_TIME)
            info.create_system = 3
            info.external_attr = (0o100755 if os.access(root / relative, os.X_OK) else 0o100644) << 16
            info.compress_type = zipfile.ZIP_DEFLATED
            archive.writestr(info, (root / relative).read_bytes(), compresslevel=6)
    return path


def is_dirty(repo, root, folders):
    """Whether the libraries or the samples at `root` have changes not committed. A library at the
    root holds this folder too, which isn't the library's."""
    return git_text(repo, "status", "--porcelain", "--", *source_pathspecs(repo, root, folders)) != ""


def build(out, since=None, python=sys.executable, unbumped=False, root=ROOT):
    """Builds the release into `out`, and gives its manifest."""
    root = Path(root)
    folders = library_folders(root)
    version = libraries_version(folders)
    repo = Path(git_text(root, "rev-parse", "--show-toplevel"))
    if since:
        commit = git_text(repo, "rev-parse", "--verify", f"{since}^{{commit}}")
        then = library_at(repo, commit, folders[0])
        previous = {"tag": since, "version": then["version"] if then else None, "commit": commit}
        changes = bricks_since(repo, commit, folders)
    else:
        previous, changes = previous_release(repo, folders, version, unbumped)
        if previous:
            previous = {**previous, "version": format_version(previous["version"])}

    out = Path(out)
    if out.exists() and any(out.iterdir()) and not (out / MANIFEST).exists():
        raise ReleaseError(f"{out} holds files but no {MANIFEST}: give an empty folder, or one this script wrote")
    shutil.rmtree(out, ignore_errors=True)
    out.mkdir(parents=True)
    libraries_built = []
    for folder in python_folders(folders):
        project = project_of(folder)
        wheel = build_wheel(python, folder, out)
        built = {"name": project["name"], "distribution": wheel_distribution(folder), "wheel": wheel.name, "sha256": sha256(wheel)}
        # The pins the workers install the wheel with, which it doesn't carry
        requirements = describe_folder(folder) / REQUIREMENTS
        if requirements.is_file():
            shutil.copyfile(requirements, out / REQUIREMENTS)
            built["requirements"] = {"file": REQUIREMENTS, "sha256": sha256(out / REQUIREMENTS)}
        libraries_built.append(built)
    for folder in r_folders(folders):
        package = build_r_package(folder, out)
        project = project_of(folder)
        libraries_built.append({"name": project["name"], "distribution": project["distribution"], "package": package.name, "sha256": sha256(package)})
    samples = []
    for path in sample_files(root):
        (out / path).parent.mkdir(exist_ok=True)
        shutil.copyfile(root / path, out / path)
        samples.append({"path": path, "sha256": sha256(out / path)})
    source = build_source_archive(repo, root, folders, out)

    manifest = {
        "format": FORMAT,
        "version": format_version(version),
        "commit": git_text(repo, "rev-parse", "HEAD"),
        "dirty": is_dirty(repo, root, folders),
        "previous": previous,
        "libraries": libraries_built,
        "samples": samples,
        "source": {"archive": source.name, "sha256": sha256(source)},
        "bricks": changes,
    }
    (out / MANIFEST).write_text(json.dumps(manifest, indent=2) + "\n")
    return manifest


def bump(root=ROOT, api=None, describer=None, environment=None):
    """Sets every library's version to the next release's (next_release), and gives it, or None when
    the version is already a release to tag, newer than every tag's, or no brick changed since the
    newest. With a version to set and `environment`, the managed environment's release that the
    workspace's app runs, a format-4 repo's pyenv.json and renv.json then need that release, where
    they named an older one (set_environment_release). Then, given `describer`, writes the Python
    libraries' descriptions with it (describe_libraries), so that they name the version the release
    will have. `api` is next_release's, ApiCheck() by default."""
    folders = library_folders(root)
    try:
        version = libraries_version(folders)
    except ReleaseError:
        version = None  # different or unreadable versions: the next one gives them one
    repo = Path(git_text(root, "rev-parse", "--show-toplevel"))
    refuse_shallow(repo)
    tags = release_tags(repo)
    newest = tags[0]["version"] if tags else None
    if version and (newest is None or version > newest):
        # A release to tag, which a bump raises only to what changed since the newest tag (check)
        needs = release_needs(repo, folders, tags, api or ApiCheck())
        following = needs["version"] if needs and version < needs["version"] else None
    else:
        following = next_release(repo, folders, tags, api or ApiCheck())
    if following:
        for folder in folders:
            set_library_version(folder, format_version(following))
        if environment and is_format4(root):
            set_environment_release(root, environment)
    if describer:
        describe_libraries(root, describer)
    return following and format_version(following)


def status(root=ROOT, api=None):
    """What a release needs next: {"version", "tag", "tagged", "changed", "next", "described"}.
    tagged says whether the version's tag is in HEAD's history; when it is, changed lists the bricks
    changed since it, and next is the version a bump gives, or None when none changed. described
    says whether every Python library's description is current (stale_descriptions), so that a
    release tagged now holds its bricks' descriptions. Refuses a shallow clone, which may lack the
    tags, and a tag newer than the version. `api` is next_release's, ApiCheck() by default."""
    folders = library_folders(root)
    version = libraries_version(folders)
    repo = Path(git_text(root, "rev-parse", "--show-toplevel"))
    refuse_shallow(repo)
    tags = release_tags(repo)
    newer_tag(tags, version)
    same = [tag for tag in tags if tag["version"] == version]
    if not same:
        # A release to tag only once its version follows what changed
        check(root, api)
    changed = sorted(set(sum(bricks_since(repo, same[0]["commit"], folders).values(), []))) if same else []
    following = next_release(repo, folders, tags, api or ApiCheck()) if changed else None
    return {
        "version": format_version(version),
        "tag": tag_of(version),
        "tagged": bool(same),
        "changed": changed,
        "next": following and format_version(following),
        "described": not stale_descriptions(root),
    }


def check(root=ROOT, api=None):
    """Whether the libraries' version follows what changed since the release before it: a version
    that isn't tagged yet must be at least the release that release_needs gives after the newest tag
    older than it, so that a minor or patch release changes no released brick's API and removes no
    brick. Gives {"version", "tag", "tagged", "previous", "needs"}: the previous release's tag and
    the version it needs, None for a tagged version, which was checked when it was tagged, or when no
    brick changed. Refuses a version smaller than it needs, saying which bricks need it, a shallow
    clone, which may lack the tags, and a tag newer than the version. `api` is release_needs',
    ApiCheck() by default."""
    folders = library_folders(root)
    version = libraries_version(folders)
    repo = Path(git_text(root, "rev-parse", "--show-toplevel"))
    refuse_shallow(repo)
    tags = release_tags(repo)
    newer_tag(tags, version)
    result = {"version": format_version(version), "tag": tag_of(version), "tagged": False, "previous": None, "needs": None}
    if any(tag["version"] == version for tag in tags):
        return {**result, "tagged": True}
    older = [tag for tag in tags if tag["version"] < version]
    previous = older[0] if older else None
    needs = release_needs(repo, folders, older, api or ApiCheck())
    result = {**result, "previous": previous and previous["tag"], "needs": needs and format_version(needs["version"])}
    if needs and version < needs["version"]:
        if previous:
            one = len(needs["bricks"]) == 1
            what = {
                MAJOR: "was removed or broke its API" if one else "were removed or broke their API",
                MINOR: "was added or grew its API" if one else "were added or grew their API",
                PATCH: "changed",
            }[needs["kind"]]
            why = f"{', '.join(needs['bricks'])} {what} since {previous['tag']}, which needs a {needs['kind']} release"
        else:
            why = f"this is the first release, which is {format_version(FIRST_RELEASE)}"
        raise ReleaseError(f"The libraries carry {format_version(version)}, but {why}, {format_version(needs['version'])} or later: {BUMP_HINT}")
    return result


# The bricks' descriptions, which the dagboard.ai app lists a release's bricks from


def library_file_path(root, name):
    """Where the repo at `root` keeps the description of its library `name`."""
    return Path(root) / LIBRARY_FILES / f"{name}.json"


def browser_exclude(folder):
    """The modules of the Python library at `folder` that a browser can't run, each with what's under
    it, by module path in its package: pyenv.json's browserExclude in format 4, and its
    pyproject.toml's [tool.bricks] browser-exclude in format 3."""
    workspace = workspace_of(folder)
    if workspace:
        return read_pyenv(workspace).get("browserExclude", [])
    pyproject = tomllib.loads((Path(folder) / "pyproject.toml").read_text())
    return pyproject.get("tool", {}).get("bricks", {}).get("browser-exclude", [])


def code_text(text):
    """A module's code as bridge_core keeps it in a description, read as text, and as the app
    compares it: its line ends as \\n."""
    return re.sub(r"\r\n?", "\n", text)


def browser_bricks(folder):
    """The bricks that the description of the Python library at `folder` holds, {module path in its
    package: code}: each brick but those of the modules browser-exclude names, and what's under them,
    which bridge_core.library --browser leaves out."""
    excluded = browser_exclude(folder)
    bricks = {}
    for name, (path, source) in library_now(folder)["modules"].items():
        module = name.partition(".")[2]
        if is_brick(path, source) and not any(module == prefix or module.startswith(prefix + ".") for prefix in excluded):
            bricks[module] = code_text(source.decode("utf-8", errors="replace"))
    return bricks


def parse_library_file(text):
    """The description `text` holds, or None when it isn't a library's file: a JSON object with a
    name, a version and a list of bricks, each with its path and its info."""
    try:
        file = json.loads(text)
    except ValueError:
        return None
    if not isinstance(file, dict) or not isinstance(file.get("bricks"), list):
        return None
    if not all(isinstance(brick, dict) and isinstance(brick.get("path"), str) and isinstance(brick.get("info"), dict) for brick in file["bricks"]):
        return None
    return file


def read_library_file(path):
    """The description at `path`, or None when there's none or it isn't a library's file."""
    try:
        return parse_library_file(Path(path).read_text(encoding="utf-8"))
    except OSError:
        return None


def is_current(file, folder):
    """Whether `file`, a description, is current for the Python library at `folder`: it names the
    library, its distribution and its version, and holds the bricks of browser_bricks, each with
    its code. That's the test the app makes of its own description of a library at a commit, brick
    by brick, by code. It doesn't see a change outside a brick's own module that changes its
    metadata, such as in a module it imports, so bump describes the libraries anew each time."""
    project = project_of(folder)
    if file is None or [file.get(key) for key in ("name", "distribution", "version")] != [project[key] for key in ("name", "distribution", "version")]:
        return False
    described = {}
    for brick in file["bricks"]:
        code = brick["info"].get("code")
        described[brick["path"]] = code_text(code) if isinstance(code, str) else None
    return described == browser_bricks(folder)


def stale_descriptions(root=ROOT):
    """The Python libraries at `root` whose description isn't current (is_current), by name, sorted:
    those with none too."""
    root = Path(root)
    stale = []
    for folder in python_folders(library_folders(root)):
        name = project_of(folder)["name"]
        if not is_current(read_library_file(library_file_path(root, name)), folder):
            stale.append(name)
    return sorted(stale)


def compact_json(file):
    """A description as the app's build writes it into its assets, without indents, which saves two
    thirds of a large library's file for the browser that reads it: one line of JSON and a newline,
    its keys in bridge_core's order, sorted. Only a number may be written otherwise than the app's
    build writes it, such as 1.0 where JavaScript writes 1, which reads as the same value."""
    return json.dumps(file, separators=(",", ":"), ensure_ascii=False, allow_nan=False) + "\n"


def describe_libraries(root=ROOT, describer=None):
    """Writes the description of each Python library at `root` in LIBRARY_FILES, as `describer`
    gives it, the text of bridge_core.library's file for the library's folder, ApiCheck().library_file
    by default, without its indents (compact_json), and gives their paths. Refuses, before writing
    it, a description that isn't current (is_current), such as one of other bricks than this script
    finds: the release workflow tags a version only once its descriptions are current, so it would
    otherwise describe it again and again."""
    describer = describer or ApiCheck().library_file
    root = Path(root)
    written = []
    for folder in python_folders(library_folders(root)):
        project = project_of(folder)
        text = describer(folder)
        file = parse_library_file(text)
        if not is_current(file, folder):
            found = sorted(browser_bricks(folder))
            listed = sorted(brick["path"] for brick in file["bricks"]) if file else None
            why = (f"it lists {', '.join(listed) or 'no brick'}, where this script finds {', '.join(found) or 'none'}" if file and listed != found
                   else f"it isn't a file of {project['name']} {project['version']} whose bricks have their code as it is now")
            raise ReleaseError(f"bridge_core.library's description of {folder} isn't current: {why}")
        path = library_file_path(root, project["name"])
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(compact_json(file), encoding="utf-8")
        written.append(path)
    return written


class ApiCheck:
    """The API changes of bricks since a release (next_release's `api`), by the dagboard.ai
    workspace's API check, from `workspace`, a checkout of it after npm ci: each Python library that
    has some is described by bridge_core.library at the release, in a worktree, and now, and
    release-api.ts compares each brick's metadata as the app's editor does. The description runs in
    a venv of the library's requirements now, with bridge_core's protobuf, which `python` makes in
    `venvs` and keeps while they're the same; `node` runs release-api.ts. An R brick goes to
    release-api.ts as its code at the release and now, whose roxygen tags it reads as the app's
    build does, so an R library needs no venv or worktree. Without `workspace`, it refuses with
    NeedsWorkspace. library_file describes a library with the workspace's bridge_core, in the same
    venv, for describe_libraries."""

    def __init__(self, python=sys.executable, node="node", venvs=VENVS, workspace=None):
        self.python, self.node, self.venvs = python, node, Path(venvs)
        self.workspace = Path(workspace).resolve() if workspace else None

    def __call__(self, repo, ref, folders, bricks):
        if not bricks:
            return {}
        self.require_workspace(f"The API check of {', '.join(sorted(bricks))}", (RELEASE_API, *BRIDGE_CORE_PATH))
        names = {project_of(folder)["name"]: folder for folder in folders}
        wanted = {}
        for brick in bricks:
            library, _, path = brick.partition("/")
            wanted.setdefault(library, []).append(path)
        apis = {}
        for library, paths in sorted(wanted.items()):
            if is_r(names[library]):
                before, after = library_at(repo, ref, names[library]), library_now(names[library])
                for path in paths:
                    if before and path in before["bricks"]:
                        code = after["bricks"].get(path)
                        apis[f"{library}/{path}"] = {"language": "r", "before": before["bricks"][path].decode(), "after": code and code.decode()}
        python = sorted(library for library in wanted if not is_r(names[library]))
        if python:
            with tempfile.TemporaryDirectory(prefix="release-api-") as scratch:
                tree = Path(scratch) / "tree"
                git(repo, "worktree", "add", "--detach", str(tree), ref)
                try:
                    for library in python:
                        folder = names[library]
                        venv = self.venv(folder)
                        # Where the library was at the release, whichever format the repo had there
                        then = locate_at(repo, ref, folder)
                        before = self.describe(venv, tree / then["describe"]) if then else {}
                        after = self.describe(venv, describe_folder(folder))
                        for path in wanted[library]:
                            if path in before:
                                apis[f"{library}/{path}"] = {"before": before[path], "after": after.get(path)}
                finally:
                    git(repo, "worktree", "remove", "--force", str(tree))
        # A brick bridge_core didn't list at the release, or an R brick that wasn't there, changes no API
        changes = {brick: SAME for brick in bricks}
        if apis:
            release_api = self.workspace / RELEASE_API
            command = [self.node, "--experimental-strip-types", "--disable-warning=ExperimentalWarning", str(release_api)]
            try:
                result = subprocess.run(command, input=json.dumps(apis), capture_output=True, text=True, cwd=self.workspace)
            except OSError as err:
                result = subprocess.CompletedProcess(command, 1, "", str(err))
            if result.returncode != 0:
                raise ReleaseError(f"{release_api.name} failed, which needs node and the workspace's packages (npm ci): {result.stderr.strip()}")
            changes.update(json.loads(result.stdout))
        return changes

    def require_workspace(self, what, paths):
        """Refuses with NeedsWorkspace when there's no workspace, saying that `what` needs it, and when
        the workspace lacks any of `paths`."""
        if self.workspace is None:
            raise NeedsWorkspace(f"{what} needs the dagboard.ai workspace: give --workspace, a checkout of it after npm ci")
        missing = [str(path) for path in paths if not (self.workspace / path).exists()]
        if missing:
            raise ReleaseError(f"{self.workspace} isn't a checkout of the dagboard.ai workspace: it has no {', '.join(missing)}")

    def library_file(self, folder):
        """The description of the Python library at `folder`, as the app's build writes it: the text
        that python -m bridge_core.library <folder> --browser writes, with the workspace's
        bridge_core, in the library's venv, from a folder of its own, so that nothing beside the
        library is importable from where it runs."""
        folder = Path(folder)
        self.require_workspace(f"Describing the bricks of {project_of(folder)['name']}", BRIDGE_CORE_PATH)
        python = self.venv(folder)
        with tempfile.TemporaryDirectory(prefix="release-describe-") as scratch:
            out = Path(scratch) / "library.json"
            command = [python, *LIBRARY_COMMAND, str(describe_folder(folder).resolve()), "--browser", "-o", str(out)]
            result = subprocess.run(command, capture_output=True, text=True, env=self.env(), cwd=scratch)
            if result.returncode != 0 or not out.is_file():
                raise ReleaseError(f"bridge_core.library couldn't describe {folder}: {result.stderr.strip()}")
            return out.read_text(encoding="utf-8")

    def env(self):
        """The environment bridge_core runs in: the workspace's bridge_core and *_pb2 modules on
        PYTHONPATH, no bytecode written into the library, and UTC, as the bricks run in."""
        path = [str(self.workspace / part) for part in BRIDGE_CORE_PATH]
        return {**os.environ, "PYTHONPATH": os.pathsep.join(filter(None, [*path, os.environ.get("PYTHONPATH")])), "PYTHONDONTWRITEBYTECODE": "1", "TZ": "UTC"}

    def venv(self, folder):
        """The Python of the venv that describes the library at `folder`, made if need be, with the
        requirements.txt of the folder bridge_core.library describes it from (describe_folder)."""
        requirements = describe_folder(folder) / REQUIREMENTS
        if not requirements.is_file():
            raise ReleaseError(f"{describe_folder(folder)} has no requirements.txt to describe its bricks with")
        dependencies = tomllib.loads((self.workspace / BRIDGE_CORE / "pyproject.toml").read_text())["project"]["dependencies"]
        protobuf = [requirement for requirement in dependencies if re.match(r"protobuf\b", requirement)]
        version = subprocess.run([self.python, "-VV"], capture_output=True, check=True).stdout
        stamp = hashlib.sha256(version + requirements.read_bytes() + "\n".join(protobuf).encode()).hexdigest()
        venv = self.venvs / f"venv-{project_of(folder)['name']}"
        executable = venv / "bin" / "python"
        if not (venv / "stamp").is_file() or (venv / "stamp").read_text() != stamp:
            shutil.rmtree(venv, ignore_errors=True)
            for command in ([self.python, "-m", "venv", str(venv)],
                            [str(executable), "-m", "pip", "install", "--quiet", "--disable-pip-version-check", "-r", str(requirements), *protobuf]):
                if subprocess.run(command).returncode != 0:
                    raise ReleaseError(f"{' '.join(command)} failed")
            (venv / "stamp").write_text(stamp)
        return str(executable)

    def environment_release(self):
        """The managed environment's release that the workspace's app runs, its ENVIRONMENT_RELEASE,
        such as py-2026.11, which bump writes as the one a format-4 library needs."""
        self.require_workspace("The managed environment's release", (ENVIRONMENT_PLAN,))
        match = re.search(r"\bENVIRONMENT_RELEASE\s*=\s*'([^']*)'", (self.workspace / ENVIRONMENT_PLAN).read_text())
        if not match or release_key(match.group(1)) is None:
            raise ReleaseError(f"{self.workspace / ENVIRONMENT_PLAN} names no ENVIRONMENT_RELEASE such as py-2026.10")
        return match.group(1)

    def describe(self, python, folder):
        """The metadata of the bricks of the library that bridge_core.library describes from `folder`,
        by module path in its package."""
        result = subprocess.run([python, "-c", DESCRIBE, str(folder)], capture_output=True, text=True, env=self.env())
        if result.returncode != 0:
            raise ReleaseError(f"bridge_core.library couldn't describe {folder}: {result.stderr.strip()}")
        return json.loads(result.stdout)


def notes(manifest):
    """A release's notes, in Markdown, from its manifest."""
    bricks = manifest["bricks"]
    previous = manifest["previous"]
    counts = f"{len(bricks['added'])} bricks added, {len(bricks['changed'])} changed and {len(bricks['removed'])} removed"
    since = f"Since {previous['version'] or previous['tag']}" if previous else "The first release"
    lines = [
        f"{' and '.join(lib['name'] for lib in manifest['libraries'])} {manifest['version']}, at {manifest['commit'][:12]}.",
        "",
        f"{since}: {counts}.",
    ]
    for key, title in (("added", "Added"), ("changed", "Changed"), ("removed", "Removed")):
        if bricks[key]:
            lines += ["", f"### {title}", "", *(f"- `{brick}`" for brick in bricks[key])]
    wheels = [lib for lib in manifest["libraries"] if "wheel" in lib]
    if wheels:
        lines += ["", "### Wheels", "", "| Wheel | SHA-256 |", "|---|---|", *(f"| `{lib['wheel']}` | `{lib['sha256']}` |" for lib in wheels)]
    packages = [lib for lib in manifest["libraries"] if "package" in lib]
    if packages:
        lines += ["", "### R source packages", "", "| Package | SHA-256 |", "|---|---|", *(f"| `{lib['package']}` | `{lib['sha256']}` |" for lib in packages)]
    samples = sum(sample["path"].endswith(".dgb") for sample in manifest.get("samples", []))
    if samples:
        lines += ["", f"{samples} sample dagboard{'' if samples == 1 else 's'}, whose files `manifest.json` lists with their SHA-256."]
    source = manifest.get("source")
    if source:
        lines += ["", f"The source archive, `{source['archive']}`, which the dagboard.ai app pins: SHA-256 `{source['sha256']}`."]
    return "\n".join(lines) + "\n"


def main(argv=None):
    parser = argparse.ArgumentParser(prog="release.py", description=__doc__.split("\n\n")[0])
    commands = parser.add_subparsers(dest="command", required=True)
    build_parser = commands.add_parser("build", help="build a release: the wheel, the R source package, the samples and manifest.json")
    build_parser.add_argument("--out", default=str(HERE / "dist"), help="the folder to write, emptied first (default: dist/ here)")
    build_parser.add_argument("--since", help="the release to list the bricks' changes since, instead of the newest older tag")
    build_parser.add_argument("--python", default=sys.executable, help="the Python whose pip builds the wheel (default: this one)")
    build_parser.add_argument("--unbumped", action="store_true", help="build even when the bricks changed since the release of the libraries' version")
    bump_parser = commands.add_parser("bump", help="set the libraries to the next release's version")
    status_parser = commands.add_parser("status", help="print, as JSON, the version, whether it's tagged, and the bricks changed since its tag")
    check_parser = commands.add_parser("check", help="check that a version not tagged yet follows what changed since the release before it")
    describe_parser = commands.add_parser("describe", help="write each Python library's description of its bricks, .dagboard/libraries/<library>.json")
    for command in (bump_parser, status_parser, check_parser, describe_parser):
        command.add_argument("--workspace", help="a checkout of the dagboard.ai workspace, after npm ci, whose API check compares the bricks' APIs and whose bridge_core describes them")
        command.add_argument("--python", default=sys.executable, help="the Python that makes the venvs which describe the libraries (default: this one)")
    for command in (bump_parser, status_parser, check_parser):
        command.add_argument("--node", default="node", help="the node that runs the API check (default: node)")
    notes_parser = commands.add_parser("notes", help="print a release's notes, in Markdown, from its manifest")
    notes_parser.add_argument("manifest", nargs="?", default=str(HERE / "dist" / MANIFEST), help="the release's manifest.json (default: dist/'s)")
    args = parser.parse_args(argv)
    api = ApiCheck(args.python, getattr(args, "node", "node"), workspace=args.workspace) if args.command in ("bump", "status", "check", "describe") else None
    try:
        if args.command == "build":
            manifest = build(args.out, args.since, args.python, args.unbumped)
            bricks = manifest["bricks"]
            since = f"since {manifest['previous']['tag']}" if manifest["previous"] else "in the first release"
            samples = sum(sample["path"].endswith(".dgb") for sample in manifest["samples"])
            print(
                f"{args.out}: {manifest['version']}, {', '.join(lib.get('wheel') or lib['package'] for lib in manifest['libraries'])}, {samples} sample{'' if samples == 1 else 's'}; "
                f"{since}, {len(bricks['added'])} bricks added, {len(bricks['changed'])} changed and {len(bricks['removed'])} removed"
            )
        elif args.command == "status":
            print(json.dumps(status(api=api), indent=2))
        elif args.command == "check":
            print(json.dumps(check(api=api), indent=2))
        elif args.command == "notes":
            print(notes(json.loads(Path(args.manifest).read_text())), end="")
        elif args.command == "describe":
            for path in describe_libraries(describer=api.library_file):
                print(f"Wrote {path.relative_to(ROOT)}")
        else:
            # Without the workspace, bump writes no description, and status says so (described)
            describer = api.library_file if api.workspace else None
            environment = api.environment_release() if api.workspace and is_format4(ROOT) else None
            following = bump(api=api, describer=describer, environment=environment)
            if following:
                described = "with their bricks' descriptions" if describer else "without their bricks' descriptions, which need --workspace"
                print(f"The libraries carry {following} now, {described}: commit them")
            else:
                described = "Their bricks' descriptions are written: commit them if they changed" if describer else "Their bricks' descriptions need --workspace"
                print(f"No bump: the libraries' version is a release to tag, or no brick changed since the newest. {described}")
    except NeedsWorkspace as err:
        print(f"release.py: {err}", file=sys.stderr)
        sys.exit(NEEDS_WORKSPACE)
    except ReleaseError as err:
        sys.exit(f"release.py: {err}")


if __name__ == "__main__":
    main()
