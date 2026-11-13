"""Releases this repo's libraries, kept in the dagboard.ai workspace format 4: the Python library,
whose import package is logicbricks/python/<library>/, and the R library, an R package in
logicbricks/r/<library>/, as the repo has each, which settings.json names (library.python and
library.r) and whose one version is settings.json's, and the samples beside them, in dagboards/ and
answers/, where the repo has them.

    python release/release.py build [--out <dir>] [--since <ref>] [--python <exe>] [--unbumped]
    python release/release.py bump [--workspace <dir>] [--python <exe>] [--node <exe>]
    python release/release.py status [--workspace <dir>] [--python <exe>] [--node <exe>]
    python release/release.py check [--workspace <dir>] [--python <exe>] [--node <exe>]
    python release/release.py describe [--workspace <dir>] [--python <exe>]
    python release/release.py notes [<manifest.json>]

The versions are semver, X.Y.Z, and a release is the commit tagged vX.Y.Z, so that a major means a
brick's API changed. settings.json's version is the libraries', and the R library's DESCRIPTION
carries it too.

build writes a release into <dir>, dist/ beside this script by default, which it empties first:
- the Python library's wheel, microquant-<library>, which hatchling builds from a pyproject.toml
  that build writes for it alone, outside the repo: the package, without its tests, with
  requirements.in's packages as its dependencies, pyenv.json's python as its Python, and
  settings.json's version and description, beside requirements.txt, the pins CPython installs,
  where the repo has them;
- the R library's source package, <Package>_<Version>.tar.gz, laid out as R CMD build lays it
  out, which tarfile writes with fixed times, owners, modes and order, so that the same files
  always give the same bytes and no R is needed;
- the samples, as they are: dagboards/, each a .dgb file, and their index.json, and answers/, the
  web answers recorded for them;
- source.zip, the repo as a source, which the dagboard.ai app pins by its SHA-256 and reads the
  libraries and samples from: the repo's files in format 4, as git has them, none hidden, without
  its agents' files or this folder, as a zip whose entries are in order with the same time, so
  that the same files always give the same bytes;
- manifest.json: the version, the commit, the previous release, each library's wheel or source
  package with its SHA-256, the Python library's requirements.txt with its SHA-256, each sample's
  file with its SHA-256, the source archive with its SHA-256, and the bricks added, changed and
  removed since the previous release, by brick id, <library>/<module.path>, from the diff.

The previous release is the newest release tag in HEAD's history whose version is older than the
libraries', or <ref> with --since. A release before format 4 kept its libraries in format 3, the
Python library's pyproject.toml and package at the repo's root or in py/, and the R library at the
root or in r/: this script reads them there at such a commit, so a brick has the same id in both. A
brick changed when its module, or a module of its library that it imports, changed; data files and
tests change no brick. An R brick, a file in its library's inst/bricks/, changed when its file did,
or the package code in R/ that the app attaches before it runs. When the bricks changed since the
release tagged with the libraries' own version, build refuses and says how to bump it, unless
--unbumped, which builds them under that version anyway.

bump sets the libraries' version to the release after the newest tag, by what changed since it:
the next major when a brick was removed or its API broke; the next minor when one was added or its
API only grew; the next patch when only bricks' code changed; and none when no brick changed, as
when only samples or data did. The first, with no tag, is 1.0.0 or the libraries' version, whichever
is newer. A brick's API is its inputs and outputs, which the dagboard.ai workspace's API check,
the Pyodide host's build/release-api.ts, compares as the app's editor does, from bridge_core.library's
description of the library at the tag and now, or an R brick's roxygen tags. That runs only when
bricks' code changed since a release, and needs --workspace, a checkout of the dagboard.ai workspace
after npm ci, and node, --node; the description runs in a venv of the Python library's
requirements that --python makes in .build/ here. Without --workspace, a command that needs the
check exits with status 3, so that a caller fetches the workspace only when it's needed. With
--workspace, a bump that sets a version also raises pyenv.json's and renv.json's release, the
oldest environment release the bricks run on, to the workspace's ENVIRONMENT_RELEASE, the one the
check ran on, and bump then writes the libraries' descriptions, as describe does, so that the
commit a release tags holds the descriptions of its own bricks; without it, it writes none, says
so, and status says they aren't current.

describe writes, for the Python library, its bricks' description at the repo's root, in
.dagboard/libraries/<library>.json: the file the dagboard.ai app lists a release's bricks from,
without importing any of them in the browser. It's what python -m bridge_core.library <workspace>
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
# The repo's root, the workspace, which holds this folder and the libraries
ROOT = HERE.parent

# The workspace format this script reads the repo in: its files, each with "format": 4
WORKSPACE_FORMAT = 4
# Its settings, with the libraries' names, library.python and library.r, and their version
SETTINGS = "settings.json"
# What the Python library needs of the environment: its release, Python and packages, and the
# modules a browser can't run (browserExclude)
PYENV = "pyenv.json"
# What the R library needs of the environment
RENV = "renv.json"
# The libraries' folders: the Python library's import package is logicbricks/python/<library>/,
# and the R library is an R package in logicbricks/r/<library>/
PYTHON_LIBRARIES = Path("logicbricks", "python")
R_LIBRARIES = Path("logicbricks", "r")
# The Python library's name when settings.json names none
DEFAULT_PYTHON_LIBRARY = "workspace"
# An R package's name, which an R library's is: letters and digits
R_LIBRARY_NAME = re.compile(r"[A-Za-z][A-Za-z0-9]*\Z")
# Before format 4, a commit kept its libraries in format 3: each in its language's folder, py/ or
# r/, or at the repo's root, which held the file that made it a library of that language
FORMAT3_LANGUAGES = {"python": ("py/", "pyproject.toml"), "r": ("r/", "DESCRIPTION")}

# The Python library's wheel: the distribution microquant-<library>, built by hatchling, with
# requirements.in's packages as its dependencies, and its licence and the files that say so
DISTRIBUTION_PREFIX = "microquant-"
BUILD_SYSTEM = "hatchling>=1.27"
LICENSE = "Apache-2.0"
LICENSE_FILES = ("LICENSE", "NOTICE")
# The packages the Python library's bricks import, with their floors, and their pins, which CPython
# installs and the release publishes beside the wheel
REQUIREMENTS_IN = "requirements.in"
REQUIREMENTS = "requirements.txt"
# What the wheel leaves out of the package: its tests, and its README, which is the wheel's own
WHEEL_EXCLUDE = ("{package}/tests", "*_test.py", "{package}/README.md")
# The repo's files a source archive leaves out: those of its agents, beside its hidden ones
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
# The file that names the workspace's environment release, ENVIRONMENT_RELEASE, such as py-2026.11
ENVIRONMENT_PLAN = Path("singleuser", "workers", "pyodide-host", "build", "plan.ts")
# An environment release's name: py-<year>.<month>, or py-<year>.<month>.<n>
ENVIRONMENT_RELEASE = re.compile(r"^py-(\d{4})\.(0[1-9]|1[0-2])(?:\.([1-9]\d{0,5}))?$")
BRIDGE_CORE = Path("common", "workers", "py")
BRIDGE_CORE_PATH = (BRIDGE_CORE, Path("common", "contracts", "shared", "py"))
# Describes the bricks of the library of the workspace argv[1] with bridge_core.library, as {<module path>:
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
# The command that writes a library's description, as the app's build runs it, with the
# workspace's folder, --browser and -o <file> after it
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


# The workspace and its libraries


def read_json(path, text=None):
    """One of the workspace's JSON files, as the object it holds: the file at `path`, or `text`.
    Refuses one that isn't a JSON object, or whose format isn't format 4, as the app does."""
    try:
        value = json.loads(Path(path).read_text() if text is None else text)
    except (OSError, ValueError) as err:
        raise ReleaseError(f"{path} isn't a JSON file: {err}")
    if not isinstance(value, dict):
        raise ReleaseError(f"{path} must hold a JSON object")
    format = value.get("format")
    if isinstance(format, int) and not isinstance(format, bool) and format > WORKSPACE_FORMAT:
        raise ReleaseError(f"{path} was made by a newer dagboard.ai: it has format {format}, and this reads up to {WORKSPACE_FORMAT}")
    if format != WORKSPACE_FORMAT:
        raise ReleaseError(f"{path} has no \"format\": {WORKSPACE_FORMAT}")
    return value


def read_settings(root=ROOT):
    """The workspace's settings.json, which a library repo must have."""
    path = Path(root) / SETTINGS
    if not path.is_file():
        raise ReleaseError(f"{root} has no {SETTINGS}: the libraries are released from a workspace in format {WORKSPACE_FORMAT}")
    return read_json(path)


def read_environment(root, name):
    """pyenv.json or renv.json, `name`, or {} when the workspace has none."""
    path = Path(root) / name
    return read_json(path) if path.is_file() else {}


def library_names(settings):
    """The workspace's libraries' names, by language, as the app reads them: `python` is
    settings.json's library.python, or `workspace`; `r` is library.r, or else the Python library's
    name when that's letters and digits alone, which an R package's must be, or None."""
    library = settings.get("library") or {}
    python = library.get("python", DEFAULT_PYTHON_LIBRARY)
    return {"python": python, "r": library.get("r", python if R_LIBRARY_NAME.match(python) else None)}


def library_folders(root=ROOT):
    """The folders of the libraries at `root`, the Python one first and then the R one: the Python
    library's import package, logicbricks/python/<library>/, where it has an __init__.py, and the R
    library's package, logicbricks/r/<library>/, where it has a DESCRIPTION, each named after
    settings.json's name for it. Other folders there aren't the libraries', and are left alone."""
    root = Path(root)
    names = library_names(read_settings(root))
    python = root / PYTHON_LIBRARIES / names["python"]
    r = root / R_LIBRARIES / names["r"] if names["r"] else None
    return [*([python] if (python / "__init__.py").is_file() else []), *([r] if r and (r / "DESCRIPTION").is_file() else [])]


def workspace_of(folder):
    """The workspace, the repo's root, that holds the library at `folder`, logicbricks/<language>/<library>/."""
    return Path(folder).parents[2]


def is_r(folder):
    """Whether the library at `folder` is the R library, in logicbricks/r/."""
    return Path(folder).parent.name == R_LIBRARIES.name and Path(folder).parent.parent.name == R_LIBRARIES.parent.name


def python_folders(folders):
    """The Python libraries among `folders`, which have a wheel."""
    return [folder for folder in folders if not is_r(folder)]


def r_folders(folders):
    """The R libraries among `folders`, which have a source package."""
    return [folder for folder in folders if is_r(folder)]


def distribution_of(name):
    """The Python library `name`'s distribution, which its wheel is: microquant-<library>."""
    return DISTRIBUTION_PREFIX + re.sub(r"[-_.]+", "-", name).lower()


def workspace_version(settings, where):
    """settings.json's version, the libraries'."""
    if not isinstance(settings.get("version"), str):
        raise ReleaseError(f"{where} has no version")
    return settings["version"]


def read_project(text, where):
    """A format-3 pyproject.toml's [project] name and version, and its [tool.bricks] name."""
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
    """The library's name, distribution and version: the Python library's from its folder's name
    and settings.json's version, and the R library's from its DESCRIPTION."""
    folder = Path(folder)
    if is_r(folder):
        path = folder / "DESCRIPTION"
        return read_package(path.read_text(), path)
    root = workspace_of(folder)
    return {"name": folder.name, "distribution": distribution_of(folder.name), "version": workspace_version(read_settings(root), root / SETTINGS)}


def libraries_version(folders, root=None):
    """The version that the libraries carry, settings.json's, which the R library's DESCRIPTION
    must carry too."""
    if not folders:
        raise ReleaseError("There is no library to release")
    root = Path(root) if root else workspace_of(folders[0])
    versions = {SETTINGS: workspace_version(read_settings(root), root / SETTINGS)}
    versions.update({f"{project_of(folder)['name']}'s DESCRIPTION": project_of(folder)["version"] for folder in r_folders(folders)})
    found = sorted(set(versions.values()))
    if len(found) > 1:
        listed = ", ".join(f"{name} {version}" for name, version in sorted(versions.items()))
        raise ReleaseError(f"The libraries carry different versions ({listed}): give them one with release.py bump")
    version = parse_version(found[0])
    if version is None:
        raise ReleaseError(f"The libraries' version is {found[0]}, not X.Y.Z: give them one with release.py bump")
    return version


def set_json_value(path, key, value):
    """Writes `value`, a string, as the top-level `key` of the workspace's JSON file at `path`,
    changing nothing else of its text where it has the key, so that its layout stays as people wrote
    it, and adding the key at the end, indented by two, where it doesn't."""
    text = Path(path).read_text()
    current = read_json(path, text)
    wanted = {**current, key: value}
    if key in current:
        # The key's string value where it's the top-level key's, not a nested key's of the same name
        pattern = re.compile(rf'("{re.escape(key)}"\s*:\s*)"(?:[^"\\\n]|\\.)*"')
        for match in pattern.finditer(text):
            changed = text[:match.start()] + match.group(1) + json.dumps(value, ensure_ascii=False) + text[match.end():]
            if json.loads(changed) == wanted:
                Path(path).write_text(changed)
                return
    Path(path).write_text(json.dumps(wanted, indent=2, ensure_ascii=False) + "\n")


def set_description_version(path, version):
    """Writes `version` as the Version of the DESCRIPTION at `path`, changing nothing else."""
    text = Path(path).read_text()
    text, count = re.subn(r"^(Version:[ \t]*)\S[^\n]*$", rf"\g<1>{version}", text, count=1, flags=re.MULTILINE)
    if count != 1:
        raise ReleaseError(f"{path} has no Version")
    Path(path).write_text(text)


def set_libraries_version(root, version):
    """Writes `version` as the libraries' version: settings.json's, and the R library's DESCRIPTION's."""
    root = Path(root)
    folders = library_folders(root)
    set_json_value(root / SETTINGS, "version", version)
    for folder in r_folders(folders):
        set_description_version(folder / "DESCRIPTION", version)


def environment_release(name):
    """An environment release's name as a tuple to compare, (year, month, n), or None when it isn't one."""
    match = ENVIRONMENT_RELEASE.match(name) if isinstance(name, str) else None
    return match and (int(match.group(1)), int(match.group(2)), int(match.group(3) or 0))


def raise_release(root, release):
    """Raises pyenv.json's and renv.json's release, where the workspace has each, to `release`, an
    environment release such as py-2026.11: the oldest the bricks run on is at least the one they
    were checked on. A file whose release is newer keeps it. Gives the files it changed."""
    if environment_release(release) is None:
        raise ReleaseError(f"{release} isn't an environment release's name")
    changed = []
    for name in (PYENV, RENV):
        path = Path(root) / name
        if not path.is_file():
            continue
        current = environment_release(read_json(path).get("release"))
        if current is None or current < environment_release(release):
            set_json_value(path, "release", release)
            changed.append(path)
    return changed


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


def files_on_disk(folder, wanted=is_module, prefix=""):
    """The files in a library's folder now that `wanted` takes, by their path in the folder after
    `prefix`, {path: bytes}, outside hidden folders and __pycache__: its .py files by default."""
    found = {}
    for root, dirs, names in os.walk(folder):
        dirs[:] = sorted(d for d in dirs if not d.startswith(".") and d != "__pycache__")
        for name in names:
            path = Path(root, name)
            relative = path.relative_to(folder).as_posix()
            if wanted(relative):
                found[prefix + relative] = path.read_bytes()
    return found


def python_files(folder):
    """The modules' files of the Python library whose package is at `folder`, by their path from
    the package's parent, as Python imports them from there: examples/stats/ols.py is examples.stats.ols."""
    return files_on_disk(folder, is_module, f"{Path(folder).name}/")


def prefix_of(repo, folder):
    """The path of `folder` from the root of `repo`, as git names what it holds: "" for the root
    itself, and otherwise ending in /."""
    relative = Path(os.path.relpath(folder, repo)).as_posix()
    return "" if relative == "." else relative + "/"


def blobs_at(repo, ref, prefix, wanted):
    """The files under `prefix`, a path from the root of `repo` that ends in / or is "", at `ref`
    that `wanted` takes, by their path after `prefix`, {path: bytes}."""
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


def file_at(repo, ref, path):
    """The file at `path`, from the root of `repo`, at `ref`, as bytes, or None when it has none."""
    result = subprocess.run(["git", "-C", str(repo), "cat-file", "blob", f"{ref}:{path}"], capture_output=True)
    return result.stdout if result.returncode == 0 else None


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
    """The library at `folder` as it is now: the R library as r_library gives it, and the Python
    library's name, distribution and version, with its modules."""
    if is_r(folder):
        return r_library(files_on_disk(folder, is_r_file), folder / "DESCRIPTION")
    return {**project_of(folder), "modules": modules_of(python_files(folder))}


def settings_at(repo, ref, base):
    """The settings.json of the workspace at `base`, its path from the root of `repo`, at `ref`,
    or None when the commit kept it in format 3, with no settings.json and nothing in
    logicbricks/."""
    text = file_at(repo, ref, f"{base}{SETTINGS}")
    if text is not None:
        return read_json(f"{ref}:{base}{SETTINGS}", text.decode())
    if git_text(repo, "ls-tree", "--name-only", ref, "--", f"{base}{PYTHON_LIBRARIES.parent.as_posix()}"):
        return {}
    return None


def library_at(repo, ref, folder):
    """The library of the language of the one at `folder` at the commit `ref`, as library_now gives
    it, or None when the commit has none. The Python library's has "describe" too: the folder, from
    the root of `repo`, that bridge_core.library describes it from. At a commit in format 4, the
    libraries are those settings.json names, in logicbricks/; at one in format 3, a Python library
    is a pyproject.toml with a [tool.bricks] table and its package, and an R library a DESCRIPTION
    and its package, each at the repo's root or in its language's folder, py/ or r/."""
    base = prefix_of(repo, workspace_of(folder))
    language = "r" if is_r(folder) else "python"
    settings = settings_at(repo, ref, base)
    if settings is not None:
        name = library_names(settings)[language]
        if name is None:
            return None
        if language == "r":
            where = f"{base}{R_LIBRARIES.as_posix()}/{name}/"
            files = blobs_at(repo, ref, where, is_r_file)
            return r_library(files, f"{ref}:{where}DESCRIPTION") if "DESCRIPTION" in files else None
        where = f"{base}{PYTHON_LIBRARIES.as_posix()}/"
        files = blobs_at(repo, ref, f"{where}{name}/", is_module)
        if "__init__.py" not in files:
            return None
        version = workspace_version(settings, f"{ref}:{base}{SETTINGS}")
        modules = modules_of({f"{name}/{path}": source for path, source in files.items()})
        return {"name": name, "distribution": distribution_of(name), "version": version, "modules": modules, "describe": base}
    folder_name, marker = FORMAT3_LANGUAGES[language]
    for where in (base, f"{base}{folder_name}"):
        text = file_at(repo, ref, f"{where}{marker}")
        if text is None:
            continue
        if language == "r":
            return r_library(blobs_at(repo, ref, where, is_r_file), f"{ref}:{where}DESCRIPTION")
        if not re.search(r"^\[tool\.bricks\]", text.decode(), re.MULTILINE):
            continue
        files = blobs_at(repo, ref, where, is_module)
        return {**read_project(text.decode(), f"{ref}:{where}{marker}"), "modules": modules_of(files), "describe": where}
    return None


def version_at(repo, ref, root):
    """The libraries' version at the commit `ref`: settings.json's in format 4, and in format 3 the
    Python library's, or else the R library's."""
    base = prefix_of(repo, root)
    settings = settings_at(repo, ref, base)
    if settings is not None:
        return settings.get("version")
    for language in ("python", "r"):
        folder_name, marker = FORMAT3_LANGUAGES[language]
        for where in (base, f"{base}{folder_name}"):
            text = file_at(repo, ref, f"{where}{marker}")
            if text is None:
                continue
            if language == "r":
                return read_package(text.decode(), f"{ref}:{where}{marker}")["version"]
            if re.search(r"^\[tool\.bricks\]", text.decode(), re.MULTILINE):
                return read_project(text.decode(), f"{ref}:{where}{marker}")["version"]
    return None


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


def requirements_in(root):
    """The requirements of requirements.in at `root`, each as its line has it without its comment,
    in their order: what the Python library's wheel depends on. As pip reads the file, a comment is
    a line that starts with #, or a # after whitespace, so a # inside a requirement, such as a URL's
    fragment, stays."""
    path = Path(root) / REQUIREMENTS_IN
    if not path.is_file():
        raise ReleaseError(f"{root} has no {REQUIREMENTS_IN} to give the wheel its dependencies")
    lines = (re.sub(r"(^|\s)#.*", "", line).strip() for line in path.read_text().splitlines())
    return [line for line in lines if line]


def toml_string(text):
    """`text` as a TOML basic string, which JSON's strings are."""
    return json.dumps(text, ensure_ascii=False)


def toml_list(items):
    return "[" + ", ".join(toml_string(item) for item in items) + "]"


def wheel_pyproject(root, folder, readme, licenses):
    """The pyproject.toml that builds the wheel of the Python library at `folder`, which the repo
    doesn't keep: format 4 says what it needs in settings.json and pyenv.json, and requirements.in
    has its packages with their floors. The distribution is microquant-<library>, with
    settings.json's version and description, pyenv.json's python, requirements.in's dependencies,
    and the package without its tests and its README, which is the wheel's own, `readme`, beside
    `licenses`, the licence's files, where there are some."""
    root = Path(root)
    settings = read_settings(root)
    pyenv = read_environment(root, PYENV)
    project = project_of(folder)
    package = Path(folder).name
    lines = [
        "[build-system]",
        f"requires = {toml_list([BUILD_SYSTEM])}",
        'build-backend = "hatchling.build"',
        "",
        "[project]",
        f"name = {toml_string(project['distribution'])}",
        f"version = {toml_string(project['version'])}",
        *([f"description = {toml_string(settings['description'])}"] if isinstance(settings.get("description"), str) else []),
        *([f"readme = {toml_string(readme)}"] if readme else []),
        f"license = {toml_string(LICENSE)}",
        *([f"license-files = {toml_list(licenses)}"] if licenses else []),
        *([f"requires-python = {toml_string(pyenv['python'])}"] if isinstance(pyenv.get("python"), str) else []),
        f"dependencies = {toml_list(requirements_in(root))}",
        "",
        "[tool.hatch.build.targets.wheel]",
        f"packages = {toml_list([package])}",
        f"exclude = {toml_list([pattern.format(package=package) for pattern in WHEEL_EXCLUDE])}",
    ]
    return "\n".join(lines) + "\n"


def build_wheel(python, folder, into):
    """Builds the Python library at `folder` into a wheel in `into`, and gives its path. pip builds
    it with hatchling from a folder of its own, made beside it, that holds the package's files as
    the source archive has them, its README, the library's README.md, or else the repo's, the
    licence's files, and the pyproject.toml that wheel_pyproject writes, so nothing is written into
    the repo."""
    folder = Path(folder)
    root = workspace_of(folder)
    repo = Path(git_text(root, "rev-parse", "--show-toplevel"))
    project = project_of(folder)
    package = folder.name
    with tempfile.TemporaryDirectory(dir=into) as tmp:
        stage = Path(tmp, "stage")
        for relative in source_files(repo, root, f"{prefix_of(root, folder)}"):
            target = stage / package / relative[len(prefix_of(root, folder)):]
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(root / relative, target)
        own = folder / "README.md"
        readme = own if own.is_file() else root / "README.md"
        if readme.is_file():
            shutil.copyfile(readme, stage / "README.md")
        licenses = [name for name in LICENSE_FILES if (root / name).is_file()]
        for name in licenses:
            shutil.copyfile(root / name, stage / name)
        (stage / "pyproject.toml").write_text(wheel_pyproject(root, folder, "README.md" if readme.is_file() else None, licenses))
        wheels = Path(tmp, "wheels")
        command = [python, "-m", "pip", "wheel", "--no-deps", "--quiet", "--disable-pip-version-check", "-w", str(wheels), str(stage)]
        if subprocess.run(command).returncode != 0:
            raise ReleaseError(f"pip wheel failed for {folder}")
        built = [name for name in os.listdir(wheels) if name.endswith(".whl")]
        # A wheel's file name starts with its name, with _ for -, and its version
        prefix = f"{re.sub(r'[-_.]+', '_', project['distribution']).lower()}-{project['version']}-"
        if len(built) != 1 or not built[0].lower().startswith(prefix):
            raise ReleaseError(f"pip wheel made {', '.join(built) or 'no wheel'} for {project['distribution']} {project['version']}")
        return Path(shutil.move(os.path.join(wheels, built[0]), Path(into) / built[0]))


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


def in_source(relative, root):
    """Whether the file at `relative`, its path from the workspace's `root`, is one of the repo as
    a source: none hidden, such as .github/ or .claude/, none in __pycache__, none of its agents'
    files, AGENTS.md and CLAUDE.md, wherever they are, and none of this folder, which releases the
    repo."""
    parts = relative.split("/")
    if any(part.startswith(".") or part == "__pycache__" for part in parts) or parts[-1] in AGENT_FILES:
        return False
    here = prefix_of(root, HERE) if HERE.is_relative_to(Path(root).resolve()) and HERE != Path(root).resolve() else None
    return not (here and relative.startswith(here))


def source_files(repo, root, under=""):
    """The files of the workspace at `root`, or of its folder `under`, a path from it that ends in
    /, by their path from `root`, sorted, as the source archive holds them: those git tracks, and
    those it would add, that in_source takes."""
    base = prefix_of(repo, root)
    path = f"{base}{under}" or "."
    listed = git(repo, "ls-files", "-z", "--cached", "--others", "--exclude-standard", "--", path).decode().split("\0")
    found = set()
    for listed_path in filter(None, listed):
        relative = listed_path[len(base):]
        if in_source(relative, root) and (Path(root) / relative).is_file():
            found.add(relative)
    return sorted(found)


def build_source_archive(repo, root, into):
    """Builds the repo's source archive, SOURCE_ARCHIVE, in `into`, and gives its path: the files of
    source_files, at their paths from `root`, in order, each with the same time and a mode of 0755
    or 0644, so the same files always give the same bytes. The dagboard.ai app pins it by its SHA-256
    and reads it as a workspace in format 4: the libraries from logicbricks/, and the samples from
    its dagboards/."""
    path = Path(into) / SOURCE_ARCHIVE
    with zipfile.ZipFile(path, "w") as archive:
        for relative in source_files(repo, root):
            info = zipfile.ZipInfo(relative, date_time=SOURCE_TIME)
            info.create_system = 3
            info.external_attr = (0o100755 if os.access(root / relative, os.X_OK) else 0o100644) << 16
            info.compress_type = zipfile.ZIP_DEFLATED
            archive.writestr(info, (root / relative).read_bytes(), compresslevel=6)
    return path


def is_dirty(repo, root):
    """Whether the files of the repo as a source (in_source) at `root` have changes not committed."""
    base = prefix_of(repo, root)
    status = git(repo, "status", "--porcelain", "-z", "--untracked-files=all", "--", f"{base}" or ".").decode().split("\0")
    entries = iter(filter(None, status))
    for entry in entries:
        code, path = entry[:2], entry[3:]
        if "R" in code or "C" in code:
            # A rename's source follows it
            next(entries, None)
        if path.startswith(base) and in_source(path[len(base):], root):
            return True
    return False


def build(out, since=None, python=sys.executable, unbumped=False, root=ROOT):
    """Builds the release into `out`, and gives its manifest."""
    root = Path(root)
    folders = library_folders(root)
    version = libraries_version(folders)
    repo = Path(git_text(root, "rev-parse", "--show-toplevel"))
    if since:
        commit = git_text(repo, "rev-parse", "--verify", f"{since}^{{commit}}")
        previous = {"tag": since, "version": version_at(repo, commit, root), "commit": commit}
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
        built = {"name": project["name"], "distribution": project["distribution"], "wheel": wheel.name, "sha256": sha256(wheel)}
        # The pins CPython installs the wheel with, beside it, where the repo has them: the wheel
        # carries only requirements.in's floors
        if (root / REQUIREMENTS).is_file():
            requirements = Path(shutil.copyfile(root / REQUIREMENTS, out / REQUIREMENTS))
            built["requirements"] = {"path": requirements.name, "sha256": sha256(requirements)}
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
    source = build_source_archive(repo, root, out)

    manifest = {
        "format": FORMAT,
        "version": format_version(version),
        "commit": git_text(repo, "rev-parse", "HEAD"),
        "dirty": is_dirty(repo, root),
        "previous": previous,
        "libraries": libraries_built,
        "samples": samples,
        "source": {"archive": source.name, "sha256": sha256(source)},
        "bricks": changes,
    }
    (out / MANIFEST).write_text(json.dumps(manifest, indent=2) + "\n")
    return manifest


def bump(root=ROOT, api=None, describer=None, release=None):
    """Sets the libraries' version to the next release's (next_release), and gives it, or None when
    the version is already a release to tag, newer than every tag's, or no brick changed since the
    newest. A bump that sets a version raises pyenv.json's and renv.json's release to `release`,
    the environment release the bricks were checked on, where it's given (raise_release). Then,
    given `describer`, writes the Python library's description with it (describe_libraries), so
    that it names the version the release will have. `api` is next_release's, ApiCheck() by
    default."""
    folders = library_folders(root)
    try:
        version = libraries_version(folders, root)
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
        set_libraries_version(root, format_version(following))
        if release:
            raise_release(root, release)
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
    it: pyenv.json's browserExclude, module paths in its package."""
    return read_environment(workspace_of(folder), PYENV).get("browserExclude", [])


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
    for name, (path, source) in modules_of(python_files(folder)).items():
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
    library, its distribution, which in format 4 is the library's name, as bridge_core.library
    writes it, and its version, and holds the bricks of browser_bricks, each with its code. That's
    the test the app makes of its own description of a library at a commit, brick by brick, by code.
    It doesn't see a change outside a brick's own module that changes its metadata, such as in a
    module it imports, so bump describes the libraries anew each time."""
    project = project_of(folder)
    if file is None or [file.get(key) for key in ("name", "distribution", "version")] != [project["name"], project["name"], project["version"]]:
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
    has some is described by bridge_core.library at the release, in a worktree, in the format the
    release kept it in, and now, and
    release-api.ts compares each brick's metadata as the app's editor does. The description runs in
    a venv of the library's requirements now, with bridge_core's protobuf, which `python` makes in
    `venvs` and keeps while they're the same; `node` runs release-api.ts. An R brick goes to
    release-api.ts as its code at the release and now, whose roxygen tags it reads as the app's
    build does, so an R library needs no venv or worktree. Without `workspace`, it refuses with
    NeedsWorkspace. library_file describes a library with the workspace's bridge_core, in the same
    venv, for describe_libraries, and environment_release names the workspace's environment
    release, for bump."""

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
                        then = library_at(repo, ref, folder)
                        if then is None:
                            continue
                        venv = self.venv(folder)
                        before = self.describe(venv, tree / then["describe"])
                        after = self.describe(venv, workspace_of(folder))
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

    def environment_release(self):
        """The workspace's environment release, its ENVIRONMENT_RELEASE, such as py-2026.11."""
        self.require_workspace("The environment release", (ENVIRONMENT_PLAN,))
        found = re.search(r"""^\s*(?:export\s+)?const\s+ENVIRONMENT_RELEASE\s*=\s*['"]([^'"]+)['"]""", (self.workspace / ENVIRONMENT_PLAN).read_text(), re.MULTILINE)
        if not found or environment_release(found.group(1)) is None:
            raise ReleaseError(f"{self.workspace / ENVIRONMENT_PLAN} names no ENVIRONMENT_RELEASE")
        return found.group(1)

    def library_file(self, folder):
        """The description of the Python library at `folder`, as the app's build writes it: the text
        that python -m bridge_core.library <workspace> --browser writes, with the workspace's
        bridge_core, in the library's venv, from a folder of its own, so that nothing beside the
        library is importable from where it runs."""
        folder = Path(folder)
        self.require_workspace(f"Describing the bricks of {project_of(folder)['name']}", BRIDGE_CORE_PATH)
        python = self.venv(folder)
        with tempfile.TemporaryDirectory(prefix="release-describe-") as scratch:
            out = Path(scratch) / "library.json"
            command = [python, *LIBRARY_COMMAND, str(workspace_of(folder.resolve())), "--browser", "-o", str(out)]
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
        workspace's requirements.txt."""
        requirements = workspace_of(folder) / REQUIREMENTS
        if not requirements.is_file():
            raise ReleaseError(f"{workspace_of(folder)} has no {REQUIREMENTS} to describe its bricks with")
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

    def describe(self, python, folder):
        """The metadata of the bricks of the library that bridge_core.library describes from
        `folder`, a workspace's, by module path in its package."""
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
        pins = [lib["requirements"] for lib in wheels if "requirements" in lib]
        for pin in pins:
            lines += ["", f"The pins CPython installs {'it' if len(wheels) == 1 else 'them'} with: `{pin['path']}`, SHA-256 `{pin['sha256']}`."]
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
    build_parser = commands.add_parser("build", help="build a release: the wheel and its requirements.txt, the R source package, the samples and manifest.json")
    build_parser.add_argument("--out", default=str(HERE / "dist"), help="the folder to write, emptied first (default: dist/ here)")
    build_parser.add_argument("--since", help="the release to list the bricks' changes since, instead of the newest older tag")
    build_parser.add_argument("--python", default=sys.executable, help="the Python whose pip builds the wheel (default: this one)")
    build_parser.add_argument("--unbumped", action="store_true", help="build even when the bricks changed since the release of the libraries' version")
    bump_parser = commands.add_parser("bump", help="set the libraries to the next release's version")
    status_parser = commands.add_parser("status", help="print, as JSON, the version, whether it's tagged, and the bricks changed since its tag")
    check_parser = commands.add_parser("check", help="check that a version not tagged yet follows what changed since the release before it")
    describe_parser = commands.add_parser("describe", help="write the Python library's description of its bricks, .dagboard/libraries/<library>.json")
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
            # Without the workspace, bump writes no description, and status says so (described), and
            # leaves the environment release as it is
            describer = api.library_file if api.workspace else None
            following = bump(api=api, describer=describer, release=api.environment_release() if api.workspace else None)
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
