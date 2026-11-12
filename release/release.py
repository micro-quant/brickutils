"""Releases this repo's libraries: the Python library, with its pyproject.toml, and the R library,
with its DESCRIPTION, at the repo's root or in its py/ and r/ folders, which always carry one
version, and the samples beside them, in dagboards/ and answers/.

    python release/release.py build [--out <dir>] [--since <ref>] [--python <exe>] [--unbumped]
    python release/release.py bump [--workspace <dir>] [--python <exe>] [--node <exe>]
    python release/release.py status [--workspace <dir>] [--python <exe>] [--node <exe>]
    python release/release.py check [--workspace <dir>] [--python <exe>] [--node <exe>]
    python release/release.py describe [--workspace <dir>] [--python <exe>]
    python release/release.py notes [<manifest.json>]

The versions are semver, X.Y.Z, and a release is the commit tagged vX.Y.Z, so that a major means a
brick's API changed.

build writes a release into <dir>, dist/ beside this script by default, which it empties first:
- the Python library's wheel, as the dagboard.ai app's build makes it: pip wheel --no-deps of its
  folder;
- the R library's source package, <Package>_<Version>.tar.gz, laid out as R CMD build lays it
  out, which tarfile writes with fixed times, owners, modes and order, so that the same files
  always give the same bytes and no R is needed;
- the samples, as they are: dagboards/, each a .dgb file, and their index.json, and answers/, the
  web answers recorded for them;
- source.zip, the repo as a source, which the dagboard.ai app pins by its SHA-256 and reads the
  libraries and samples from: the files of the libraries' folders and the samples' as the repo has
  them, in their layout, none hidden, as a zip whose entries are in order with the same time, so
  that the same files always give the same bytes;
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
is newer. A brick's API is its inputs and outputs, which the dagboard.ai workspace's API check,
the Pyodide host's build/release-api.ts, compares as the app's editor does, from bridge_core.library's
description of the library at the tag and now, or an R brick's roxygen tags. That runs only when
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
# Each language's folder and the file that makes a folder a library of it. A library is at the
# repo's root, or in its language's folder there: py/ for Python and r/ for R
LANGUAGES = {"py": "pyproject.toml", "r": "DESCRIPTION"}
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
    """The folders of the libraries at `root`, the Python one first and then the R one: the root
    itself, or its language's folder, that holds the file that makes it a library."""
    root = Path(root)
    return [folder for language, marker in LANGUAGES.items() for folder in (root, root / language) if (folder / marker).is_file()]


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
    """The library's name, distribution and version, from its pyproject.toml or its DESCRIPTION."""
    path = folder / ("DESCRIPTION" if is_r(folder) else "pyproject.toml")
    return (read_package if is_r(folder) else read_project)(path.read_text(), path)


def libraries_version(folders):
    """The version that every library carries, in its pyproject.toml or its DESCRIPTION, which must be one."""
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
    """Writes `version` as the library's version, in its pyproject.toml or its DESCRIPTION."""
    if is_r(folder):
        set_description_version(folder / "DESCRIPTION", version)
    else:
        set_version(folder / "pyproject.toml", version)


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
    prefix = prefix_of(repo, folder)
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
    if is_r(folder):
        return r_library(files_on_disk(folder, is_r_file), folder / "DESCRIPTION")
    return {**project_of(folder), "modules": modules_of(files_on_disk(folder))}


def library_at(repo, ref, folder):
    where = prefix_of(repo, folder)
    if is_r(folder):
        files = blobs_at(repo, ref, folder, is_r_file)
        return r_library(files, f"{ref}:{where}DESCRIPTION") if "DESCRIPTION" in files else None
    files = blobs_at(repo, ref, folder, lambda path: is_module(path) or path == "pyproject.toml")
    pyproject = files.pop("pyproject.toml", None)
    if pyproject is None:
        return None
    return {**read_project(pyproject.decode(), f"{ref}:{where}pyproject.toml"), "modules": modules_of(files)}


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


def build_wheel(python, folder, into):
    """Builds the library at `folder` into a wheel in `into`, as the dagboard.ai app's build does, and
    gives its path."""
    project = read_project((folder / "pyproject.toml").read_text(), folder / "pyproject.toml")
    with tempfile.TemporaryDirectory(dir=into) as tmp:
        command = [python, "-m", "pip", "wheel", "--no-deps", "--quiet", "--disable-pip-version-check", "-w", tmp, str(folder)]
        if subprocess.run(command).returncode != 0:
            raise ReleaseError(f"pip wheel failed for {folder}")
        built = [name for name in os.listdir(tmp) if name.endswith(".whl")]
        # A wheel's file name starts with its name, with _ for -, and its version
        prefix = f"{re.sub(r'[-_.]+', '_', project['distribution']).lower()}-{project['version']}-"
        if len(built) != 1 or not built[0].lower().startswith(prefix):
            raise ReleaseError(f"pip wheel made {', '.join(built) or 'no wheel'} for {project['distribution']} {project['version']}")
        return Path(shutil.move(os.path.join(tmp, built[0]), into / built[0]))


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


def source_files(repo, root, folders):
    """The files of the libraries' folders and the samples' at `root`, by their path from it,
    sorted, as the source archive holds them: those git tracks, and those it would add, but none
    hidden, such as .github/, none in __pycache__, and not this folder's, which a library at the root
    holds too but isn't the library's."""
    sources = [*folders, *(root / folder for folder in SAMPLE_FOLDERS if (root / folder).is_dir())]
    paths = sorted({prefix_of(repo, folder) or "." for folder in sources})
    exclude = [f":(exclude){prefix_of(repo, HERE)}"] if HERE.is_relative_to(root.resolve()) and HERE != root.resolve() else []
    listed = git(repo, "ls-files", "-z", "--cached", "--others", "--exclude-standard", "--", *paths, *exclude).decode().split("\0")
    base = prefix_of(repo, root)
    found = set()
    for path in filter(None, listed):
        relative = path[len(base):]
        parts = relative.split("/")
        if any(part.startswith(".") or part == "__pycache__" for part in parts) or not (root / relative).is_file():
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
    sources = [*folders, *(root / folder for folder in SAMPLE_FOLDERS)]
    paths = [prefix_of(repo, folder) or "." for folder in sources]
    exclude = [f":(exclude){prefix_of(repo, HERE)}"] if HERE.is_relative_to(root.resolve()) and HERE != root.resolve() else []
    return git_text(repo, "status", "--porcelain", "--", *paths, *exclude) != ""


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
        libraries_built.append({"name": project["name"], "distribution": project["distribution"], "wheel": wheel.name, "sha256": sha256(wheel)})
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


def bump(root=ROOT, api=None, describer=None):
    """Sets every library's version to the next release's (next_release), and gives it, or None when
    the version is already a release to tag, newer than every tag's, or no brick changed since the
    newest. Then, given `describer`, writes the Python libraries' descriptions with it
    (describe_libraries), so that they name the version the release will have. `api` is
    next_release's, ApiCheck() by default."""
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
    it: its pyproject.toml's [tool.bricks] browser-exclude, module paths in its package."""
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
    for name, (path, source) in modules_of(files_on_disk(folder)).items():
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
                        before = self.describe(venv, tree / os.path.relpath(folder, repo))
                        after = self.describe(venv, folder)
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
            command = [python, *LIBRARY_COMMAND, str(folder.resolve()), "--browser", "-o", str(out)]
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
        """The Python of the venv that describes the library at `folder`, made if need be."""
        requirements = folder / "requirements.txt"
        if not requirements.is_file():
            raise ReleaseError(f"{folder} has no requirements.txt to describe its bricks with")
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
        """The metadata of the bricks of the library at `folder`, by module path in its package."""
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
            following = bump(api=api, describer=describer)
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
