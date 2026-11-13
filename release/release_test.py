"""release.py's tests: the bricks that a release lists as added, changed and removed since the
previous one, the check that the version moved, bump and the release it chooses, status, the notes,
and an R library's bricks, version and source package, and the repo's source archive, in both of a repo's layouts, the library at
its root or in py/ and r/, and the descriptions of the Python libraries' bricks, on git repositories
made for each test, with stand-ins for pip, for the API check and for bridge_core.library; and,
marked slow, a release that pip builds the wheel of, and, given a checkout of the dagboard.ai
workspace in DAGBOARD_WORKSPACE, bridge_core's description of this repo's libraries."""
import ast
import gzip
import hashlib
import json
import os
import subprocess
import sys
import tarfile
import tomllib
import zipfile
from pathlib import Path

import pytest

import release

GIT = ["git", "-c", "user.name=Test", "-c", "user.email=test@example.com", "-c", "commit.gpgsign=false", "-c", "tag.gpgsign=false"]

PYPROJECT = """[build-system]
requires = ["hatchling>=1.27"]
build-backend = "hatchling.build"

[project]
name = "test-alpha"
version = "{version}"
requires-python = ">=3.11"

[tool.hatch.build.targets.wheel]
packages = ["alpha"]

[tool.bricks]
name = "alpha"
"""

DESCRIPTION = """Package: gamma
Title: Test Bricks in R
Version: {version}
Description: Bricks in R
    for the tests.
Imports: stats
"""


def brick(body="return x", imports=""):
    return f"{imports}\n\ndef handle(x):\n    {body}\n"


def r_brick(body="x", params="x"):
    return f"#' A brick\n#' @param x numeric The values\n#' @return numeric\nhandle <- function({params}) {{\n  {body}\n}}\n"


class Repo:
    """A git repository with a Python library, alpha, with bricks and a helper: at its root, or in
    py/, with a sample beside it, with its index and its answers."""

    def __init__(self, root, version="1.0.0", at_root=False):
        self.root = root
        self.py = "" if at_root else "py/"
        root.mkdir(parents=True)
        self.git("init", "-q")
        self.write(f"{self.py}pyproject.toml", PYPROJECT.format(version=version))
        self.write(f"{self.py}README.md", "# alpha\n")
        self.write(f"{self.py}alpha/__init__.py", "")
        self.write(f"{self.py}alpha/stats/__init__.py", "")
        self.write(f"{self.py}alpha/stats/mean.py", brick("return sum(x) / len(x)"))
        self.write(f"{self.py}alpha/stats/total.py", brick("return sum(x)"))
        self.write(f"{self.py}alpha/utils/__init__.py", "")
        self.write(f"{self.py}alpha/utils/frames.py", "def tidy(x):\n    return list(x)\n")
        self.write(f"{self.py}alpha/tidy.py", brick("return frames.tidy(x)", "from alpha.utils import frames"))
        self.write(f"{self.py}alpha/data/prices.csv", "date,price\n2026-10-01,1\n")
        if not at_root:
            self.write("dagboards/Mean.dgb", '{"format": "dgb/1", "title": "Mean"}\n')
            self.write("dagboards/index.json", '{"samples": [{"id": "Mean", "file": "mean"}]}\n')
            self.write("dagboards/README.md", "# Samples\n")
            self.write("answers/mean.json", "{}\n")
        self.commit()

    def git(self, *args):
        return subprocess.run([*GIT, "-C", str(self.root), *args], check=True, capture_output=True, text=True).stdout.strip()

    def write(self, path, text):
        (self.root / path).parent.mkdir(parents=True, exist_ok=True)
        (self.root / path).write_text(text)

    def remove(self, path):
        (self.root / path).unlink()

    def commit(self, message="Change"):
        self.git("add", "-A")
        self.git("commit", "-q", "--allow-empty", "-m", message)
        return self.git("rev-parse", "HEAD")

    def tag(self, version, annotated=False):
        self.git("tag", *(["-a", "-m", version] if annotated else []), release.tag_of(release.parse_version(version)))
        return self.git("rev-parse", "HEAD")

    def set_version(self, version):
        for folder in release.library_folders(self.root):
            release.set_library_version(folder, version)

    def add_r(self):
        """An R library in r/, gamma, at the libraries' version, with package code and two bricks."""
        self.write("r/DESCRIPTION", DESCRIPTION.format(version=version(self)))
        self.write("r/NAMESPACE", "export(scale_by)\n")
        self.write("r/R/scale.R", "scale_by <- function(x, k) x * k\n")
        self.write("r/inst/bricks/mean.R", r_brick("mean(x)"))
        self.write("r/inst/bricks/ts/scaled.R", r_brick("scale_by(x, 2)"))
        self.write("r/tests/testthat/test-mean.R", "test_that('mean', expect_equal(1, 1))\n")
        return self.commit("R")


def fake_wheel(python, folder, into):
    """pip's stand-in: a wheel named as pip names it, holding the pyproject.toml it's built with,
    which release.py writes for a library in format 4."""
    project = release.project_of(folder)
    pyproject = release.wheel_project(folder) if release.workspace_of(folder) else (folder / "pyproject.toml").read_text()
    path = into / f"{release.wheel_distribution(folder).replace('-', '_')}-{project['version']}-py3-none-any.whl"
    with zipfile.ZipFile(path, "w") as z:
        z.writestr("pyproject.toml", pyproject)
    return path


class FakeApi:
    """The API check's stand-in: each brick's change, as `changes` gives it, else same."""

    def __init__(self, changes=None):
        self.changes = changes or {}
        self.asked = []

    def __call__(self, repo, ref, folders, bricks):
        self.asked.append((ref, sorted(bricks)))
        return {brick: self.changes.get(brick, "same") for brick in bricks}


def fake_library_file(folder):
    """bridge_core.library's stand-in: the description of the library at `folder`, as python -m
    bridge_core.library <folder> --browser writes it: its name, package, distribution and version,
    and each brick a browser runs, a module of its package that defines handle, with its metadata
    and its code, read as text, keys sorted. In format 4, `folder` is logicbricks/python, and the
    distribution is the library's name, as bridge_core gives it."""
    workspace = release.workspace_of(folder)
    if workspace:
        settings = json.loads((workspace / "settings.json").read_text())
        excluded = json.loads((workspace / "pyenv.json").read_text()).get("browserExclude", [])
        name = settings["library"]["python"]
        pyproject = {"tool": {"bricks": {"name": name}}, "project": {"name": name, "version": settings["version"]}}
    else:
        pyproject = tomllib.loads((folder / "pyproject.toml").read_text())
        excluded = pyproject["tool"]["bricks"].get("browser-exclude", [])
    bricks = []
    for path in sorted((folder / "alpha").rglob("*.py")):
        module = path.relative_to(folder / "alpha").with_suffix("").as_posix().replace("/", ".")
        with open(path) as file:
            code = file.read()
        if "\ndef handle(" in f"\n{code}" and not path.name.startswith("_") and not any(module == p or module.startswith(p + ".") for p in excluded):
            bricks.append({"path": module, "info": {"code": code, "metadata": {"name": module.rpartition(".")[2]}}})
    library = {"name": pyproject["tool"]["bricks"]["name"], "package": "alpha", "distribution": pyproject["project"]["name"],
               "version": pyproject["project"]["version"], "bricks": bricks}
    return json.dumps(library, sort_keys=True, indent=2, ensure_ascii=False) + "\n"


class FakeDescriber:
    """ApiCheck.library_file's stand-in: fake_library_file, and the folders it described."""

    def __init__(self):
        self.described = []

    def __call__(self, folder):
        self.described.append(Path(folder))
        return fake_library_file(Path(folder))


@pytest.fixture
def repo(tmp_path, monkeypatch):
    monkeypatch.setattr(release, "build_wheel", fake_wheel)
    return Repo(tmp_path / "repo")


@pytest.fixture
def at_root(tmp_path, monkeypatch):
    monkeypatch.setattr(release, "build_wheel", fake_wheel)
    return Repo(tmp_path / "at-root", at_root=True)


def build(repo, tmp_path, **kwargs):
    return release.build(tmp_path / "out", root=repo.root, **kwargs)


def bricks(repo, tmp_path, **kwargs):
    return build(repo, tmp_path, **kwargs)["bricks"]


def bump(repo, api=None, describer=None):
    return release.bump(repo.root, api=api or FakeApi(), describer=describer or FakeDescriber())


def status(repo, api=None):
    return release.status(repo.root, api or FakeApi())


def check(repo, api=None):
    return release.check(repo.root, api or FakeApi())


def version(repo):
    return release.format_version(release.libraries_version(release.library_folders(repo.root)))


def released(repo, at="1.0.0"):
    """The libraries released as `at`."""
    repo.set_version(at)
    repo.commit()
    return repo.tag(at)


# The libraries


def test_the_libraries_are_at_the_root_or_in_py_and_r(repo, at_root):
    assert release.library_folders(at_root.root) == [at_root.root]
    assert release.library_folders(repo.root) == [repo.root / "py"]
    repo.add_r()
    assert release.library_folders(repo.root) == [repo.root / "py", repo.root / "r"]
    assert [release.project_of(folder)["name"] for folder in release.library_folders(repo.root)] == ["alpha", "gamma"]


# The bricks a release lists


@pytest.mark.parametrize("layout", ["repo", "at_root"])
def test_the_first_release_adds_every_brick(layout, request, tmp_path):
    repo = request.getfixturevalue(layout)
    assert bricks(repo, tmp_path) == {"added": ["alpha/stats.mean", "alpha/stats.total", "alpha/tidy"], "changed": [], "removed": []}


@pytest.mark.parametrize("layout", ["repo", "at_root"])
def test_a_changed_brick(layout, request, tmp_path):
    repo = request.getfixturevalue(layout)
    repo.tag("1.0.0")
    repo.set_version("1.0.1")
    repo.write(f"{repo.py}alpha/stats/mean.py", brick("return sum(x) / max(len(x), 1)"))
    repo.commit()
    assert bricks(repo, tmp_path) == {"added": [], "changed": ["alpha/stats.mean"], "removed": []}


def test_a_new_and_a_removed_brick(repo, tmp_path):
    repo.tag("1.0.0")
    repo.set_version("2.0.0")
    repo.write("py/alpha/parse.py", brick("return float(x)"))
    repo.remove("py/alpha/stats/total.py")
    repo.commit()
    assert bricks(repo, tmp_path) == {"added": ["alpha/parse"], "changed": [], "removed": ["alpha/stats.total"]}


def test_a_data_file_only_changes_no_brick_and_needs_no_new_version(repo, tmp_path):
    repo.tag("1.0.0")
    repo.write("py/alpha/data/prices.csv", "date,price\n2026-10-01,2\n")
    repo.commit()
    # So it builds release 1.0.0 again, the first
    manifest = build(repo, tmp_path)
    assert (manifest["version"], manifest["previous"], len(manifest["bricks"]["added"])) == ("1.0.0", None, 3)


def test_a_changed_helper_changes_the_bricks_that_import_it(repo, tmp_path):
    repo.write("py/alpha/stats/rank.py", brick("return order(x)", "from ..utils.frames import tidy as order"))
    repo.commit()
    repo.tag("1.0.0")
    repo.set_version("1.0.1")
    repo.write("py/alpha/utils/frames.py", "def tidy(x):\n    return sorted(x)\n")
    repo.commit()
    # tidy imports it by name, rank relatively; the stats bricks don't
    assert bricks(repo, tmp_path)["changed"] == ["alpha/stats.rank", "alpha/tidy"]


def test_a_changed_package_changes_the_bricks_in_it(repo, tmp_path):
    repo.tag("1.0.0")
    repo.set_version("1.0.1")
    repo.write("py/alpha/stats/__init__.py", "SCALE = 2\n")
    repo.commit()
    assert bricks(repo, tmp_path)["changed"] == ["alpha/stats.mean", "alpha/stats.total"]


def test_tests_private_modules_and_build_copies_are_no_bricks(at_root, tmp_path):
    for path in ("alpha/stats/test_mean.py", "alpha/stats/mean_test.py", "alpha/stats/_private.py", "build/lib/alpha/copy.py", "alpha/notes/sketch.py"):
        at_root.write(path, brick())
    at_root.write("build/lib/alpha/__init__.py", "")
    # Nor is this script's folder, at the root beside the library, a package of it
    at_root.write("release/release.py", brick())
    at_root.commit()
    assert bricks(at_root, tmp_path)["added"] == ["alpha/stats.mean", "alpha/stats.total", "alpha/tidy"]


def test_uncommitted_changes_count(repo, tmp_path):
    repo.tag("1.0.0")
    repo.set_version("1.1.0")
    repo.write("py/alpha/new.py", brick())
    manifest = build(repo, tmp_path)
    assert manifest["bricks"]["added"] == ["alpha/new"]
    assert manifest["dirty"] is True


def test_an_uncommitted_sample_counts(repo, tmp_path):
    repo.write("dagboards/Mean.dgb", '{"format": "dgb/1", "title": "Mean", "tags": ["sample"]}\n')
    manifest = build(repo, tmp_path)
    assert (tmp_path / "out" / "dagboards" / "Mean.dgb").read_text() == (repo.root / "dagboards" / "Mean.dgb").read_text()
    assert manifest["dirty"] is True


def test_a_library_at_the_root_is_dirty_by_its_own_files(at_root, tmp_path):
    at_root.write("notes.txt", "mine\n")
    assert build(at_root, tmp_path)["dirty"] is True


# The manifest


def test_the_manifest(repo, tmp_path):
    tagged = repo.tag("1.0.0", annotated=True)
    repo.set_version("1.0.1")
    repo.write("py/alpha/stats/mean.py", brick("return 0"))
    head = repo.commit()
    manifest = build(repo, tmp_path)
    out = tmp_path / "out"
    assert json.loads((out / "manifest.json").read_text()) == manifest
    wheel = "test_alpha-1.0.1-py3-none-any.whl"
    assert sorted(path.name for path in out.iterdir()) == ["answers", "dagboards", "manifest.json", "source.zip", wheel]
    samples = ["answers/mean.json", "dagboards/Mean.dgb", "dagboards/index.json"]
    for path in samples:
        assert (out / path).read_bytes() == (repo.root / path).read_bytes()
    assert manifest == {
        "format": "library-release/1",
        "version": "1.0.1",
        "commit": head,
        "dirty": False,
        "previous": {"tag": "v1.0.0", "version": "1.0.0", "commit": tagged},
        "libraries": [{"name": "alpha", "distribution": "test-alpha", "wheel": wheel, "sha256": hashlib.sha256((out / wheel).read_bytes()).hexdigest()}],
        "samples": [{"path": path, "sha256": hashlib.sha256((out / path).read_bytes()).hexdigest()} for path in samples],
        "source": {"archive": "source.zip", "sha256": hashlib.sha256((out / "source.zip").read_bytes()).hexdigest()},
        "bricks": {"added": [], "changed": ["alpha/stats.mean"], "removed": []},
    }


def test_a_library_at_the_root_has_no_samples(at_root, tmp_path):
    manifest = build(at_root, tmp_path)
    assert (manifest["samples"], manifest["dirty"]) == ([], False)
    assert sorted(path.name for path in (tmp_path / "out").iterdir()) == ["manifest.json", "source.zip", "test_alpha-1.0.0-py3-none-any.whl"]


# The source archive


def source_archive(tmp_path):
    """The source archive's entries, {path: bytes}, in its order."""
    with zipfile.ZipFile(tmp_path / "out" / "source.zip") as archive:
        return {info.filename: archive.read(info) for info in archive.infolist()}


def test_the_source_archive_holds_the_libraries_and_the_samples_in_the_repo_s_layout(repo, tmp_path):
    repo.add_r()
    build(repo, tmp_path)
    files = source_archive(tmp_path)
    assert list(files) == sorted(files)
    assert list(files) == [
        "answers/mean.json", "dagboards/Mean.dgb", "dagboards/README.md", "dagboards/index.json",
        "py/README.md", "py/alpha/__init__.py", "py/alpha/data/prices.csv", "py/alpha/stats/__init__.py", "py/alpha/stats/mean.py",
        "py/alpha/stats/total.py", "py/alpha/tidy.py", "py/alpha/utils/__init__.py", "py/alpha/utils/frames.py", "py/pyproject.toml",
        "r/DESCRIPTION", "r/NAMESPACE", "r/R/scale.R", "r/inst/bricks/mean.R", "r/inst/bricks/ts/scaled.R", "r/tests/testthat/test-mean.R",
    ]
    assert all(content == (repo.root / path).read_bytes() for path, content in files.items())


def test_the_source_archive_of_a_library_at_the_root(at_root, tmp_path):
    build(at_root, tmp_path)
    assert "pyproject.toml" in source_archive(tmp_path) and "alpha/stats/mean.py" in source_archive(tmp_path)


def test_the_source_archive_leaves_out_hidden_ignored_and_cached_files(repo, tmp_path):
    repo.write(".gitignore", "*.log\n")
    repo.write("py/.github/workflows/ci.yml", "on: push\n")
    repo.write("py/alpha/run.log", "ignored\n")
    repo.write("py/alpha/__pycache__/mean.cpython-312.pyc", "cached\n")
    repo.write("notes.txt", "outside the libraries and the samples\n")
    repo.commit()
    repo.write("py/alpha/draft.py", brick())
    repo.remove("py/alpha/tidy.py")
    build(repo, tmp_path)
    files = source_archive(tmp_path)
    assert "py/alpha/draft.py" in files
    assert not [path for path in files if path.startswith(".") or "/." in path or "__pycache__" in path or path.endswith(".log")]
    assert "notes.txt" not in files and "py/alpha/tidy.py" not in files


def test_the_source_archive_leaves_out_the_release_folder_at_the_root(at_root, tmp_path, monkeypatch):
    at_root.write("release/release.py", "")
    at_root.commit()
    monkeypatch.setattr(release, "HERE", at_root.root / "release")
    build(at_root, tmp_path)
    assert not [path for path in source_archive(tmp_path) if path.startswith("release/")]


def test_the_same_files_give_the_same_source_archive(repo, tmp_path):
    first = build(repo, tmp_path / "first")
    os.utime(repo.root / "py" / "alpha" / "tidy.py", (0, 0))
    second = build(repo, tmp_path / "second")
    assert first["source"] == second["source"]
    with zipfile.ZipFile(tmp_path / "first" / "out" / "source.zip") as archive:
        assert {info.date_time for info in archive.infolist()} == {(1980, 1, 1, 0, 0, 0)}


def test_a_folder_with_other_files_is_refused(repo, tmp_path):
    (tmp_path / "out").mkdir()
    (tmp_path / "out" / "notes.txt").write_text("mine")
    with pytest.raises(release.ReleaseError, match="holds files but no manifest.json"):
        build(repo, tmp_path)
    # A folder this script wrote is emptied first
    (tmp_path / "out" / "notes.txt").unlink()
    build(repo, tmp_path)
    (tmp_path / "out" / "old.whl").write_text("")
    build(repo, tmp_path)
    assert not (tmp_path / "out" / "old.whl").exists()


def test_since_names_the_previous_release(repo, tmp_path):
    first = repo.git("rev-parse", "HEAD")
    repo.write("py/alpha/parse.py", brick())
    repo.commit()
    manifest = build(repo, tmp_path, since=first)
    assert manifest["previous"] == {"tag": first, "version": "1.0.0", "commit": first}
    assert manifest["bricks"]["added"] == ["alpha/parse"]


# The version


def test_bricks_changed_under_the_tagged_version_are_refused_with_how_to_bump(repo, tmp_path):
    repo.tag("1.0.0")
    repo.write("py/alpha/stats/mean.py", brick("return 0"))
    repo.commit()
    with pytest.raises(release.ReleaseError) as err:
        build(repo, tmp_path)
    assert str(err.value) == "The bricks changed since v1.0.0 (alpha/stats.mean), but the libraries still carry 1.0.0: run release.py bump, and commit it"
    # --unbumped builds them anyway, and lists them since the tag
    manifest = build(repo, tmp_path, unbumped=True)
    assert (manifest["version"], manifest["previous"]["tag"], manifest["bricks"]["changed"]) == ("1.0.0", "v1.0.0", ["alpha/stats.mean"])


def test_the_tagged_release_lists_its_bricks_since_the_one_before(repo, tmp_path):
    repo.tag("1.0.0")
    repo.set_version("1.1.0")
    repo.write("py/alpha/parse.py", brick())
    repo.commit()
    repo.tag("1.1.0")
    manifest = build(repo, tmp_path)
    assert (manifest["previous"]["tag"], manifest["bricks"]["added"]) == ("v1.0.0", ["alpha/parse"])


def test_a_tag_newer_than_the_version_is_refused(repo, tmp_path):
    repo.tag("1.1.0")
    with pytest.raises(release.ReleaseError, match=r"v1\.1\.0 is newer than the libraries' version, 1\.0\.0: run release.py bump"):
        build(repo, tmp_path)
    with pytest.raises(release.ReleaseError, match=r"v1\.1\.0 is newer"):
        status(repo)


def test_tags_outside_the_history_are_not_releases(repo, tmp_path):
    repo.git("switch", "-q", "-c", "side")
    repo.write("py/alpha/side.py", brick())
    repo.commit()
    repo.tag("0.9.0")
    repo.git("switch", "-q", "-")
    assert build(repo, tmp_path)["previous"] is None


@pytest.mark.parametrize("text", ["1.0", "v1.0.0", "01.0.0", "1.0.0-rc1", "1.0.0.0", ""])
def test_the_libraries_carry_a_semver_version(repo, tmp_path, text):
    release.set_version(repo.root / "py/pyproject.toml", text)
    with pytest.raises(release.ReleaseError, match=rf"The libraries' version is {text}, not X.Y.Z"):
        build(repo, tmp_path)


def test_versions_and_their_tags():
    for text, parsed in (("1.0.0", (1, 0, 0)), ("0.10.2", (0, 10, 2)), ("2026.10.1", (2026, 10, 1))):
        assert release.parse_version(text) == parsed
        assert release.format_version(parsed) == text
        assert release.tag_of(parsed) == f"v{text}"
        assert release.tag_version(f"v{text}") == parsed
    for tag in ("1.0.0", "vv1.0.0", "v1.0", "library/v1.0.0", "v01.0.0"):
        assert release.tag_version(tag) is None, tag
    # Ordered as numbers, not as text
    assert sorted(map(release.parse_version, ["1.10.0", "1.2.0", "0.1.0"])) == [(0, 1, 0), (1, 2, 0), (1, 10, 0)]


def test_tags_newest_first(repo):
    for number, at in enumerate(("1.0.0", "1.2.0", "1.10.0")):
        repo.write("py/alpha/tidy.py", brick(f"return [x] * {number}"))
        repo.commit()
        repo.tag(at)
    assert [tag["tag"] for tag in release.release_tags(repo.root)] == ["v1.10.0", "v1.2.0", "v1.0.0"]


# The release a bump chooses


@pytest.mark.parametrize(
    "changes, apis, kind",
    [
        ({"added": [], "changed": [], "removed": ["a/x"]}, None, release.MAJOR),
        ({"added": ["a/y"], "changed": ["a/x"], "removed": []}, {"a/x": "breaking"}, release.MAJOR),
        ({"added": [], "changed": ["a/x", "a/z"], "removed": []}, {"a/x": "same", "a/z": "compatible"}, release.MINOR),
        ({"added": ["a/y"], "changed": [], "removed": []}, None, release.MINOR),
        ({"added": [], "changed": ["a/x"], "removed": []}, {"a/x": "same"}, release.PATCH),
        ({"added": [], "changed": [], "removed": []}, None, None),
    ],
)
def test_the_change_a_release_makes(changes, apis, kind):
    asked = []

    def api(bricks):
        asked.append(bricks)
        return apis

    assert release.release_kind(changes, api) == kind
    # The API check runs only when the changed bricks decide it
    assert asked == ([changes["changed"]] if apis else [])


def test_the_next_version():
    assert release.next_version((1, 2, 3), release.MAJOR) == (2, 0, 0)
    assert release.next_version((1, 2, 3), release.MINOR) == (1, 3, 0)
    assert release.next_version((1, 2, 3), release.PATCH) == (1, 2, 4)
    for kind in (release.MAJOR, release.MINOR, release.PATCH):
        assert release.next_version(None, kind) == release.FIRST_RELEASE


def test_with_no_tag_the_libraries_version_is_the_first_release(repo):
    # Newer than 1.0.0: the release to tag
    repo.set_version("1.4.3")
    repo.commit()
    assert bump(repo) is None
    # bump wrote the descriptions
    assert status(repo) == {"version": "1.4.3", "tag": "v1.4.3", "tagged": False, "changed": [], "next": None, "described": True}
    # Older: raised to 1.0.0
    repo.set_version("0.1.0")
    repo.commit()
    with pytest.raises(release.ReleaseError, match=r"this is the first release, which is 1\.0\.0, 1\.0\.0 or later: run release.py bump"):
        check(repo)
    assert bump(repo) == "1.0.0"


@pytest.mark.parametrize(
    "change, apis, following, asked",
    [
        (lambda repo: repo.remove(f"{repo.py}alpha/stats/total.py"), {}, "2.0.0", False),
        (lambda repo: repo.write(f"{repo.py}alpha/stats/mean.py", brick("return 0")), {"alpha/stats.mean": "breaking"}, "2.0.0", True),
        (lambda repo: repo.write(f"{repo.py}alpha/stats/mean.py", brick("return 0")), {"alpha/stats.mean": "compatible"}, "1.3.0", True),
        (lambda repo: repo.write(f"{repo.py}alpha/parse.py", brick()), {}, "1.3.0", False),
        (lambda repo: repo.write(f"{repo.py}alpha/stats/mean.py", brick("return 0")), {}, "1.2.4", True),
        (lambda repo: repo.write(f"{repo.py}README.md", "# alpha, the library\n"), {}, None, False),
        (lambda repo: repo.write(f"{repo.py}alpha/data/prices.csv", "date,price\n2026-10-02,2\n"), {}, None, False),
    ],
    ids=["removed", "api-broke", "api-grew", "added", "code-only", "readme-only", "data-only"],
)
@pytest.mark.parametrize("layout", ["repo", "at_root"])
def test_the_bump_after_a_release(layout, request, change, apis, following, asked):
    repo = request.getfixturevalue(layout)
    tagged = released(repo, "1.2.3")
    change(repo)
    repo.commit()
    api = FakeApi(apis)
    assert bump(repo, api) == following
    assert version(repo) == (following or "1.2.3")
    # The API check runs on the changed bricks, since the tag, only when they decide the release
    assert api.asked == ([(tagged, ["alpha/stats.mean"])] if asked else [])


def test_bump_leaves_a_release_to_tag_alone(repo):
    released(repo, "1.2.3")
    repo.set_version("1.3.0")
    repo.write("py/alpha/parse.py", brick())
    repo.commit()
    assert bump(repo) is None
    assert version(repo) == "1.3.0"


def test_bump_raises_a_version_smaller_than_it_needs(repo):
    released(repo)
    repo.write("py/alpha/parse.py", brick())
    repo.set_version("1.0.1")
    repo.commit()
    assert bump(repo) == "1.1.0"
    assert check(repo)["needs"] == "1.1.0"


# What a release needs next


def test_a_tagged_version_needs_a_bump_once_its_bricks_change(repo):
    released(repo)
    assert status(repo) == {"version": "1.0.0", "tag": "v1.0.0", "tagged": True, "changed": [], "next": None, "described": False}
    repo.write("dagboards/Mean.dgb", '{"format": "dgb/1", "title": "Means"}\n')
    repo.commit()
    assert status(repo)["changed"] == []
    repo.write("py/alpha/utils/frames.py", "def tidy(x):\n    return sorted(x)\n")
    repo.write("py/alpha/parse.py", brick())
    repo.commit()
    assert status(repo) == {"version": "1.0.0", "tag": "v1.0.0", "tagged": True, "changed": ["alpha/parse", "alpha/tidy"], "next": "1.1.0", "described": False}
    assert status(repo, FakeApi({"alpha/tidy": "breaking"}))["next"] == "2.0.0"
    # Once bumped, the new version is the release to publish
    repo.set_version("1.1.0")
    repo.commit()
    assert status(repo) == {"version": "1.1.0", "tag": "v1.1.0", "tagged": False, "changed": [], "next": None, "described": False}


def test_status_refuses_to_publish_a_version_smaller_than_it_needs(repo):
    released(repo)
    repo.remove("py/alpha/stats/total.py")
    repo.set_version("1.0.1")
    repo.commit()
    with pytest.raises(release.ReleaseError, match=r"alpha/stats\.total was removed or broke its API since v1\.0\.0, which needs a major release, 2\.0\.0 or later"):
        status(repo)


def test_the_commands_refuse_a_shallow_clone(repo, tmp_path):
    repo.write("py/alpha/parse.py", brick())
    repo.commit()
    clone = tmp_path / "clone"
    subprocess.run(["git", "clone", "-q", "--depth", "1", f"file://{repo.root}", str(clone)], check=True)
    for command in (release.check, release.status, release.bump):
        with pytest.raises(release.ReleaseError, match="This clone is shallow"):
            command(clone, FakeApi())
    with pytest.raises(release.ReleaseError, match="This clone is shallow"):
        release.build(tmp_path / "out", root=clone)


# The release check


@pytest.fixture
def signatures(tmp_path, monkeypatch):
    """The API check with stand-ins that read each brick's inputs from its handle's parameters, for
    bridge_core.library, and compare them as release-api.ts does, for node: an input gone breaks
    the API, and one added grows it."""

    def describe(self, python, folder):
        modules = described_modules(folder)
        described = {}
        for name in release.brick_ids("alpha", modules).values():
            handle = next(node for node in ast.parse(modules[name][1]).body if isinstance(node, ast.FunctionDef) and node.name == "handle")
            described[name.partition(".")[2]] = {"inputs": [{"name": arg.arg} for arg in handle.args.args]}
        return described

    monkeypatch.setattr(release.ApiCheck, "venv", lambda self, folder: "python")
    monkeypatch.setattr(release.ApiCheck, "describe", describe)
    node = tmp_path / "node"
    node.write_text(f"#!{sys.executable}\nimport json, sys\n"
                    "names = lambda api: {slot['name'] for slot in (api or {}).get('inputs', [])}\n"
                    "def change(apis):\n"
                    "    before, after = names(apis['before']), names(apis['after'])\n"
                    "    return 'breaking' if apis['after'] is None or before - after else 'compatible' if after - before else 'same'\n"
                    "print(json.dumps({brick: change(apis) for brick, apis in json.load(sys.stdin).items()}))\n")
    node.chmod(0o755)
    return release.ApiCheck(node=str(node), workspace=workspace(tmp_path))


def described_modules(folder):
    """The modules that bridge_core.library describes from `folder`: a format-4 workspace's in its
    logicbricks/python, and a format-3 library's in its folder."""
    folder = Path(folder)
    return release.modules_of(release.files_on_disk(folder / "logicbricks" / "python" if (folder / "settings.json").is_file() else folder))


def workspace(tmp_path):
    """A stand-in for a checkout of the dagboard.ai workspace: the files the API check needs."""
    folder = tmp_path / "workspace"
    for path in (release.RELEASE_API, *release.BRIDGE_CORE_PATH):
        (folder / path).parent.mkdir(parents=True, exist_ok=True)
        (folder / path).touch() if path.suffix else (folder / path).mkdir(exist_ok=True)
    (folder / release.BRIDGE_CORE / "pyproject.toml").write_text('[project]\nname = "bridge-core"\ndependencies = ["protobuf>=5"]\n')
    return folder


@pytest.mark.parametrize("layout", ["repo", "at_root"])
def test_a_released_brick_s_input_renamed_needs_a_major(layout, request, signatures):
    repo = request.getfixturevalue(layout)
    released(repo)
    repo.write(f"{repo.py}alpha/stats/mean.py", "def handle(values):\n    return sum(values) / len(values)\n")
    for at in ("1.0.1", "1.1.0"):
        repo.set_version(at)
        repo.commit()
        with pytest.raises(release.ReleaseError, match=rf"The libraries carry {at}, but alpha/stats\.mean was removed or broke its API since v1\.0\.0, "
                                                       r"which needs a major release, 2\.0\.0 or later: run release.py bump"):
            check(repo, signatures)
    repo.set_version("2.0.0")
    repo.commit()
    assert check(repo, signatures) == {"version": "2.0.0", "tag": "v2.0.0", "tagged": False, "previous": "v1.0.0", "needs": "2.0.0"}


def test_a_released_brick_s_input_added_needs_a_minor(repo, signatures):
    released(repo)
    repo.write("py/alpha/stats/mean.py", "def handle(x, weights=None):\n    return sum(x) / len(x)\n")
    repo.set_version("1.0.1")
    repo.commit()
    with pytest.raises(release.ReleaseError, match=r"needs a minor release, 1\.1\.0 or later"):
        check(repo, signatures)


def test_a_version_with_no_brick_changed_needs_none(repo):
    released(repo)
    repo.write("py/alpha/data/prices.csv", "date,price\n2026-10-02,2\n")
    repo.set_version("1.0.1")
    repo.commit()
    assert check(repo) == {"version": "1.0.1", "tag": "v1.0.1", "tagged": False, "previous": "v1.0.0", "needs": None}


def test_a_tagged_version_was_checked_when_it_was_tagged(repo):
    released(repo)
    api = FakeApi({"alpha/stats.mean": "breaking"})
    repo.write("py/alpha/stats/mean.py", brick("return 0"))
    repo.commit()
    assert check(repo, api) == {"version": "1.0.0", "tag": "v1.0.0", "tagged": True, "previous": None, "needs": None}
    assert api.asked == []


# The API check


def test_the_api_check_compares_each_brick_at_the_release_and_now(at_root, tmp_path, monkeypatch):
    tagged = released(at_root)
    at_root.write("alpha/stats/mean.py", brick("return 0"))
    at_root.write("alpha/stats/median.py", brick())
    at_root.commit()
    described = []

    # bridge_core.library's stand-in: each brick's code as its metadata
    def describe(self, python, folder):
        described.append((python, Path(folder)))
        modules = described_modules(folder)
        return {name.partition(".")[2]: {"doc": modules[name][1].decode()} for name in release.brick_ids("alpha", modules).values()}

    monkeypatch.setattr(release.ApiCheck, "venv", lambda self, folder: f"python-{release.project_of(folder)['name']}")
    monkeypatch.setattr(release.ApiCheck, "describe", describe)
    # release-api.ts's stand-in, which says where it runs, and compares the bricks' metadata
    node = tmp_path / "node"
    node.write_text(f"#!{sys.executable}\nimport json, os, sys\nbricks = json.load(sys.stdin)\nassert os.path.isfile(sys.argv[-1])\n"
                    "print(json.dumps({brick: 'breaking' if apis['after'] != apis['before'] else 'same' for brick, apis in bricks.items()}))\n")
    node.chmod(0o755)
    api = release.ApiCheck(node=str(node), workspace=workspace(tmp_path))
    # median wasn't a brick at the release, so it changed no API
    assert api(at_root.root, tagged, release.library_folders(at_root.root), ["alpha/stats.mean", "alpha/stats.median", "alpha/tidy"]) == {
        "alpha/stats.mean": "breaking", "alpha/stats.median": "same", "alpha/tidy": "same",
    }
    # The library at the release, in a worktree, and now, at the root
    assert [python for python, _ in described] == ["python-alpha", "python-alpha"]
    assert described[1][1] == at_root.root
    # The worktree is gone
    assert len(at_root.git("worktree", "list").splitlines()) == 1


def test_the_api_check_needs_the_workspace(repo, tmp_path, monkeypatch):
    tagged = released(repo)
    folders = release.library_folders(repo.root)
    # None to check needs none
    assert release.ApiCheck()(repo.root, tagged, folders, []) == {}
    with pytest.raises(release.NeedsWorkspace, match=r"The API check of alpha/stats\.mean needs the dagboard\.ai workspace: give --workspace"):
        release.ApiCheck()(repo.root, tagged, folders, ["alpha/stats.mean"])
    with pytest.raises(release.ReleaseError, match="isn't a checkout of the dagboard.ai workspace"):
        release.ApiCheck(workspace=tmp_path)(repo.root, tagged, folders, ["alpha/stats.mean"])
    with pytest.raises(release.ReleaseError, match="has no requirements.txt to describe its bricks with"):
        release.ApiCheck(workspace=workspace(tmp_path)).venv(repo.root / "py")
    monkeypatch.setattr(release.ApiCheck, "venv", lambda self, folder: "python")
    monkeypatch.setattr(release.ApiCheck, "describe", lambda self, python, folder: {"stats.mean": {}})
    for node in (tmp_path / "missing", Path("/bin/false")):
        with pytest.raises(release.ReleaseError, match=r"release-api.ts failed, which needs node and the workspace's packages \(npm ci\)"):
            release.ApiCheck(node=str(node), workspace=workspace(tmp_path))(repo.root, tagged, folders, ["alpha/stats.mean"])


def test_a_command_that_needs_the_workspace_exits_with_3(repo):
    released(repo)
    repo.write("py/alpha/stats/mean.py", brick("return 0"))
    repo.commit()
    script = repo.root / "release" / "release.py"
    script.parent.mkdir()
    script.write_text(Path(release.__file__).read_text())
    result = subprocess.run([sys.executable, str(script), "status"], capture_output=True, text=True)
    assert (result.returncode, result.stdout) == (release.NEEDS_WORKSPACE, "")
    assert "needs the dagboard.ai workspace" in result.stderr
    # Once only bricks were added, it needs none
    repo.git("checkout", "-q", "HEAD~1", "--", "py/alpha/stats/mean.py")
    repo.write("py/alpha/parse.py", brick())
    repo.commit()
    result = subprocess.run([sys.executable, str(script), "status"], capture_output=True, text=True)
    assert result.returncode == 0, result.stderr
    assert json.loads(result.stdout)["next"] == "1.1.0"


# The bricks' descriptions


def description(repo, name="alpha"):
    path = release.library_file_path(repo.root, name)
    return json.loads(path.read_text()) if path.is_file() else None


@pytest.mark.parametrize("layout", ["repo", "at_root"])
def test_bump_writes_each_python_library_s_description_at_the_version_it_sets(layout, request):
    repo = request.getfixturevalue(layout)
    released(repo, "1.2.3")
    repo.write(f"{repo.py}alpha/parse.py", brick())
    repo.commit()
    assert status(repo)["described"] is False
    describer = FakeDescriber()
    assert bump(repo, describer=describer) == "1.3.0"
    assert describer.described == [release.library_folders(repo.root)[0]] == [repo.root / repo.py]
    # At the repo's root, whichever folder the library is in, as the app reads it
    path = repo.root / ".dagboard" / "libraries" / "alpha.json"
    text = path.read_text()
    assert json.loads(text) == json.loads(fake_library_file(release.library_folders(repo.root)[0]))
    # Without indents, keys in bridge_core's order, as the app's build writes its file of a library
    assert text == json.dumps(json.loads(fake_library_file(release.library_folders(repo.root)[0])), separators=(",", ":")) + "\n"
    assert (description(repo)["version"], [b["path"] for b in description(repo)["bricks"]]) == ("1.3.0", ["parse", "stats.mean", "stats.total", "tidy"])
    repo.commit()
    # The commit that the release tags holds them, current
    assert status(repo) == {"version": "1.3.0", "tag": "v1.3.0", "tagged": False, "changed": [], "next": None, "described": True}
    assert repo.git("ls-tree", "--name-only", "HEAD", ".dagboard/libraries/") == ".dagboard/libraries/alpha.json"


def test_bump_describes_the_libraries_when_no_version_moves(repo):
    # A version to tag whose descriptions are missing, as after a person set it
    released(repo)
    repo.set_version("1.1.0")
    repo.write("py/alpha/parse.py", brick())
    repo.commit()
    assert status(repo)["described"] is False
    assert bump(repo) is None
    assert version(repo) == "1.1.0"
    assert description(repo)["version"] == "1.1.0"
    assert release.stale_descriptions(repo.root) == []


def test_an_r_library_has_no_description(repo):
    repo.add_r()
    describer = FakeDescriber()
    assert release.describe_libraries(repo.root, describer) == [release.library_file_path(repo.root, "alpha")]
    assert describer.described == [repo.root / "py"]
    assert sorted(path.name for path in (repo.root / ".dagboard" / "libraries").iterdir()) == ["alpha.json"]


@pytest.mark.parametrize(
    "change, current",
    [
        (lambda repo: repo.write(f"{repo.py}alpha/stats/mean.py", brick("return 0")), False),
        (lambda repo: repo.write(f"{repo.py}alpha/parse.py", brick()), False),
        (lambda repo: repo.remove(f"{repo.py}alpha/stats/total.py"), False),
        (lambda repo: repo.set_version("1.0.1"), False),
        (lambda repo: repo.write(f"{repo.py}alpha/data/prices.csv", "date,price\n2026-10-02,2\n"), True),
        (lambda repo: repo.write(f"{repo.py}README.md", "# alpha, the library\n"), True),
        (lambda repo: (repo.root / f"{repo.py}alpha/stats/mean.py").write_bytes(brick("return sum(x) / len(x)").replace("\n", "\r\n").encode()), True),
    ],
    ids=["code", "added", "removed", "version", "data", "readme", "line-ends"],
)
def test_a_description_is_current_while_the_bricks_and_the_version_are_the_same(repo, change, current):
    release.describe_libraries(repo.root, FakeDescriber())
    assert release.stale_descriptions(repo.root) == []
    change(repo)
    assert release.stale_descriptions(repo.root) == ([] if current else ["alpha"])


def test_a_description_leaves_out_the_modules_a_browser_can_t_run(repo):
    pyproject = repo.root / "py" / "pyproject.toml"
    pyproject.write_text(pyproject.read_text() + 'browser-exclude = ["stats"]\n')
    release.describe_libraries(repo.root, FakeDescriber())
    assert [b["path"] for b in description(repo)["bricks"]] == ["tidy"]
    assert release.browser_bricks(repo.root / "py").keys() == {"tidy"}
    assert release.stale_descriptions(repo.root) == []
    pyproject.write_text(pyproject.read_text().replace('browser-exclude = ["stats"]\n', ""))
    assert release.stale_descriptions(repo.root) == ["alpha"]


def test_a_missing_or_unreadable_description_isn_t_current(repo):
    assert release.stale_descriptions(repo.root) == ["alpha"]
    for text in ("", "[]", '{"name": "alpha"}', '{"name": "alpha", "bricks": [{"path": "tidy"}]}'):
        repo.write(".dagboard/libraries/alpha.json", text)
        assert release.stale_descriptions(repo.root) == ["alpha"]


def test_a_description_that_isn_t_current_is_refused_and_not_written(repo):
    def other_bricks(folder):
        library = json.loads(fake_library_file(folder))
        return json.dumps({**library, "bricks": library["bricks"][:1]})

    with pytest.raises(release.ReleaseError, match=r"description of .*py isn't current: it lists stats\.mean, where this script finds stats\.mean, stats\.total, tidy"):
        release.describe_libraries(repo.root, other_bricks)
    with pytest.raises(release.ReleaseError, match=r"isn't current: it isn't a file of alpha 1\.0\.0 whose bricks have their code as it is now"):
        release.describe_libraries(repo.root, lambda folder: "bridge_core.library: no such module")
    assert not (repo.root / ".dagboard").exists()


def test_library_file_runs_bridge_core_library_as_the_app_s_build_does(repo, tmp_path, monkeypatch):
    # python's stand-in: writes what it was run with as the file -o names
    python = tmp_path / "python"
    python.write_text(f"#!{sys.executable}\nimport json, os, sys\n"
                      "out = sys.argv[sys.argv.index('-o') + 1]\n"
                      "json.dump({'argv': sys.argv[1:], 'cwd': os.getcwd(), 'path': os.environ['PYTHONPATH'], 'tz': os.environ['TZ']}, open(out, 'w'))\n")
    python.chmod(0o755)
    monkeypatch.setattr(release.ApiCheck, "venv", lambda self, folder: str(python))
    space = workspace(tmp_path)
    ran = json.loads(release.ApiCheck(workspace=space).library_file(repo.root / "py"))
    assert ran["argv"][:5] == ["-m", "bridge_core.library", str(repo.root / "py"), "--browser", "-o"]
    assert ran["path"].split(os.pathsep)[:2] == [str(space / path) for path in release.BRIDGE_CORE_PATH]
    assert ran["tz"] == "UTC"
    # Not from the repo, whose folders would be importable from there
    assert not Path(ran["cwd"]).is_relative_to(repo.root)
    monkeypatch.setattr(release.ApiCheck, "venv", lambda self, folder: "/bin/false")
    with pytest.raises(release.ReleaseError, match="bridge_core.library couldn't describe"):
        release.ApiCheck(workspace=space).library_file(repo.root / "py")
    with pytest.raises(release.NeedsWorkspace, match=r"Describing the bricks of alpha needs the dagboard\.ai workspace: give --workspace"):
        release.ApiCheck().library_file(repo.root / "py")
    with pytest.raises(release.ReleaseError, match="isn't a checkout of the dagboard.ai workspace"):
        release.ApiCheck(workspace=tmp_path / "repo").library_file(repo.root / "py")


def test_describe_needs_the_workspace_and_bump_describes_only_with_it(repo):
    # A version that bump raises to the first release, 1.0.0
    repo.set_version("0.1.0")
    repo.commit()
    script = repo.root / "release" / "release.py"
    script.parent.mkdir()
    script.write_text(Path(release.__file__).read_text())
    result = subprocess.run([sys.executable, str(script), "describe"], capture_output=True, text=True)
    assert (result.returncode, result.stdout) == (release.NEEDS_WORKSPACE, "")
    assert "Describing the bricks of alpha needs the dagboard.ai workspace" in result.stderr
    result = subprocess.run([sys.executable, str(script), "bump"], capture_output=True, text=True)
    assert result.returncode == 0, result.stderr
    assert result.stdout == "The libraries carry 1.0.0 now, without their bricks' descriptions, which need --workspace: commit them\n"
    # So the release waits for them
    assert not (repo.root / ".dagboard").exists()
    assert status(repo)["described"] is False


@pytest.mark.slow
def test_bridge_core_s_description_of_this_repo_s_libraries_is_current():
    space = os.environ.get("DAGBOARD_WORKSPACE")
    folders = release.python_folders(release.library_folders())
    if not space or not folders:
        pytest.skip("needs a checkout of the dagboard.ai workspace in DAGBOARD_WORKSPACE, and a Python library beside this folder")
    api = release.ApiCheck(workspace=space)
    for folder in folders:
        file = release.parse_library_file(api.library_file(folder))
        assert sorted(brick["path"] for brick in file["bricks"]) == sorted(release.browser_bricks(folder))
        assert release.is_current(file, folder)


# An R library


def since(repo, at):
    """The bricks changed since the release of `at`."""
    return release.bricks_since(repo.root, repo.git("rev-parse", release.tag_of(release.parse_version(at))), release.library_folders(repo.root))


def test_an_r_library_s_bricks_are_its_inst_bricks_files(repo, tmp_path):
    repo.add_r()
    assert bricks(repo, tmp_path)["added"] == ["alpha/stats.mean", "alpha/stats.total", "alpha/tidy", "gamma/mean", "gamma/ts.scaled"]


@pytest.mark.parametrize(
    "change, changes",
    [
        (lambda repo: repo.write("r/inst/bricks/mean.R", r_brick("mean(x, na.rm = TRUE)")), {"changed": ["gamma/mean"]}),
        (lambda repo: repo.write("r/R/scale.R", "scale_by <- function(x, k) k * x\n"), {"changed": ["gamma/mean", "gamma/ts.scaled"]}),
        (lambda repo: repo.write("r/R/more.R", "twice <- function(x) 2 * x\n"), {"changed": ["gamma/mean", "gamma/ts.scaled"]}),
        (lambda repo: repo.write("r/inst/bricks/stats/sd.R", r_brick("sd(x)")), {"added": ["gamma/stats.sd"]}),
        (lambda repo: repo.remove("r/inst/bricks/ts/scaled.R"), {"removed": ["gamma/ts.scaled"]}),
        (lambda repo: repo.write("r/tests/testthat/test-mean.R", "test_that('mean', expect_equal(2, 2))\n"), {}),
        (lambda repo: repo.write("r/NAMESPACE", "export(scale_by)\nexport(twice)\n"), {}),
    ],
    ids=["brick", "package-code", "package-file-added", "added", "removed", "tests", "namespace"],
)
def test_the_r_bricks_a_change_changes(repo, change, changes):
    repo.add_r()
    repo.tag("1.0.0")
    change(repo)
    repo.commit()
    assert since(repo, "1.0.0") == {"added": [], "changed": [], "removed": [], **changes}


def test_an_r_library_s_collate_order_changes_its_bricks(repo):
    repo.add_r()
    repo.write("r/R/more.R", "twice <- function(x) 2 * x\n")
    repo.commit()
    repo.tag("1.0.0")
    # The order R takes with no Collate field, by name
    repo.write("r/DESCRIPTION", DESCRIPTION.format(version="1.0.0") + "Collate:\n    'more.R'\n    scale.R\n")
    repo.commit()
    assert since(repo, "1.0.0")["changed"] == []
    repo.write("r/DESCRIPTION", DESCRIPTION.format(version="1.0.0") + "Collate: scale.R more.R\n")
    repo.commit()
    assert since(repo, "1.0.0")["changed"] == ["gamma/mean", "gamma/ts.scaled"]


def test_an_r_library_carries_the_libraries_version(repo):
    repo.add_r()
    release.set_description_version(repo.root / "r/DESCRIPTION", "0.1.0")
    with pytest.raises(release.ReleaseError, match=r"The libraries carry different versions \(alpha 1.0.0, gamma 0.1.0\)"):
        release.libraries_version(release.library_folders(repo.root))
    assert bump(repo) == "1.0.0"
    assert (repo.root / "r/DESCRIPTION").read_text() == DESCRIPTION.format(version="1.0.0")


def test_bump_moves_an_r_library_s_version_with_its_bricks(repo):
    repo.set_version("1.2.3")
    repo.add_r()
    tagged = repo.tag("1.2.3")
    repo.write("r/inst/bricks/mean.R", r_brick("mean(x, trim = 0.1)"))
    repo.commit()
    api = FakeApi()
    assert bump(repo, api) == "1.2.4"
    assert api.asked == [(tagged, ["gamma/mean"])]
    assert (repo.root / "r/DESCRIPTION").read_text() == DESCRIPTION.format(version="1.2.4")
    assert version(repo) == "1.2.4"


def test_the_release_lists_an_r_library_s_source_package(repo, tmp_path):
    repo.add_r()
    repo.tag("1.0.0")
    repo.set_version("1.0.1")
    repo.write("r/inst/bricks/mean.R", r_brick("mean(x, na.rm = TRUE)"))
    repo.commit()
    manifest = build(repo, tmp_path)
    out = tmp_path / "out"
    assert [library["name"] for library in manifest["libraries"]] == ["alpha", "gamma"]
    assert manifest["libraries"][1] == {
        "name": "gamma", "distribution": "gamma", "package": "gamma_1.0.1.tar.gz",
        "sha256": hashlib.sha256((out / "gamma_1.0.1.tar.gz").read_bytes()).hexdigest(),
    }
    assert manifest["bricks"]["changed"] == ["gamma/mean"]
    text = release.notes(manifest)
    assert "### R source packages\n\n| Package | SHA-256 |\n|---|---|\n" f"| `gamma_1.0.1.tar.gz` | `{manifest['libraries'][1]['sha256']}` |\n" in text
    assert "| `gamma_1.0.1.tar.gz`" not in text.split("### R source packages")[0]


def test_the_api_check_reads_r_bricks_from_their_code(repo, tmp_path, monkeypatch):
    tagged = repo.add_r()
    repo.write("r/inst/bricks/mean.R", r_brick("mean(x)", "x, trim"))
    repo.write("r/inst/bricks/median.R", r_brick("median(x)"))
    repo.remove("r/inst/bricks/ts/scaled.R")
    repo.commit()

    # An R library needs no venv, no bridge_core and no worktree
    def unused(*args):
        raise AssertionError("an R library needs no venv")

    monkeypatch.setattr(release.ApiCheck, "venv", unused)
    sent = tmp_path / "sent.json"
    node = tmp_path / "node"
    node.write_text(f"#!{sys.executable}\nimport json, sys\nbricks = json.load(sys.stdin)\nopen({str(sent)!r}, 'w').write(json.dumps(bricks))\n"
                    "print(json.dumps({brick: 'breaking' if apis['after'] != apis['before'] else 'same' for brick, apis in bricks.items()}))\n")
    node.chmod(0o755)
    api = release.ApiCheck(node=str(node), workspace=workspace(tmp_path))
    assert api(repo.root, tagged, release.library_folders(repo.root), ["gamma/mean", "gamma/median", "gamma/ts.scaled"]) == {
        "gamma/mean": "breaking", "gamma/median": "same", "gamma/ts.scaled": "breaking",
    }
    assert json.loads(sent.read_text()) == {
        "gamma/mean": {"language": "r", "before": r_brick("mean(x)"), "after": r_brick("mean(x)", "x, trim")},
        "gamma/ts.scaled": {"language": "r", "before": r_brick("scale_by(x, 2)"), "after": None},
    }
    assert len(repo.git("worktree", "list").splitlines()) == 1


def entries(path):
    """A source package's entries, as (name, type, mode, mtime, uid, gid, uname, gname)."""
    with tarfile.open(path) as tar:
        return [(m.name, m.type, m.mode, m.mtime, m.uid, m.gid, m.uname, m.gname) for m in tar.getmembers()]


def test_an_r_library_s_source_package_is_laid_out_as_r_cmd_build_lays_it_out(repo, tmp_path):
    repo.add_r()
    repo.write("r/.Rbuildignore", "^notes\\.txt$\n^dev$\n")
    repo.write("r/notes.txt", "mine\n")
    repo.write("r/dev/try.R", "1\n")
    repo.write("r/.hidden", "x\n")
    path = release.build_r_package(repo.root / "r", tmp_path)
    assert path == tmp_path / "gamma_1.0.0.tar.gz"
    folder, file = (tarfile.DIRTYPE, 0o755), (tarfile.REGTYPE, 0o644)
    assert [(name, kind, mode) for name, kind, mode, *_ in entries(path)] == [
        ("gamma", *folder),
        ("gamma/DESCRIPTION", *file),
        ("gamma/NAMESPACE", *file),
        ("gamma/R", *folder),
        ("gamma/R/scale.R", *file),
        ("gamma/inst", *folder),
        ("gamma/inst/bricks", *folder),
        ("gamma/inst/bricks/mean.R", *file),
        ("gamma/inst/bricks/ts", *folder),
        ("gamma/inst/bricks/ts/scaled.R", *file),
        ("gamma/tests", *folder),
        ("gamma/tests/testthat", *folder),
        ("gamma/tests/testthat/test-mean.R", *file),
    ]
    assert {tuple(entry[3:]) for entry in entries(path)} == {(release.R_PACKAGE_TIME, 0, 0, "", "")}
    # The same files, written again later, give the same bytes, and gzip writes no name and no time
    for written in (repo.root / "r").rglob("*"):
        if written.is_file():
            os.utime(written, (1_900_000_000, 1_900_000_000))
    again = release.build_r_package(repo.root / "r", (tmp_path / "again").mkdir() or tmp_path / "again")
    assert again.read_bytes() == path.read_bytes()
    header = path.read_bytes()[:10]
    assert header[3] == 0 and header[4:8] == bytes(4)
    assert gzip.decompress(path.read_bytes())


def test_set_description_version_changes_only_its_version(tmp_path):
    path = tmp_path / "DESCRIPTION"
    path.write_text("Package: x\nDescription: Versions\n    Version: 9\nVersion:  0.1.0\nDepends: R (>= 4.4)\n")
    release.set_description_version(path, "1.2.3")
    assert path.read_text() == "Package: x\nDescription: Versions\n    Version: 9\nVersion:  1.2.3\nDepends: R (>= 4.4)\n"


def test_set_version_changes_only_the_projects_version(tmp_path):
    path = tmp_path / "pyproject.toml"
    path.write_text('[tool.x]\nversion = "9"\n\n[project]  # the package\nname = "x"\nversion = "0.1.0"  # pinned\n\n[tool.y]\nversion = "8"\n')
    release.set_version(path, "1.0.0")
    assert path.read_text() == '[tool.x]\nversion = "9"\n\n[project]  # the package\nname = "x"\nversion = "1.0.0"  # pinned\n\n[tool.y]\nversion = "8"\n'


# The notes


def test_notes(repo, tmp_path):
    repo.tag("1.0.0")
    repo.write("py/alpha/parse.py", brick())
    repo.remove("py/alpha/stats/total.py")
    repo.write("py/alpha/utils/frames.py", "def tidy(x):\n    return sorted(x)\n")
    repo.set_version("2.0.0")
    repo.add_r()
    manifest = build(repo, tmp_path)
    text = release.notes(manifest)
    assert text.startswith(f"alpha and gamma 2.0.0, at {manifest['commit'][:12]}.\n\nSince 1.0.0: 3 bricks added, 1 changed and 1 removed.\n")
    assert "### Added\n\n- `alpha/parse`\n- `gamma/mean`\n- `gamma/ts.scaled`\n" in text
    assert "### Changed\n\n- `alpha/tidy`\n" in text
    assert "### Removed\n\n- `alpha/stats.total`\n" in text
    assert f"| `{manifest['libraries'][0]['wheel']}` | `{manifest['libraries'][0]['sha256']}` |" in text
    assert "1 sample dagboard, whose files" in text
    assert f"The source archive, `source.zip`, which the dagboard.ai app pins: SHA-256 `{manifest['source']['sha256']}`." in text


def test_the_first_release_s_notes(at_root, tmp_path):
    text = release.notes(build(at_root, tmp_path))
    assert text.startswith("alpha 1.0.0, at ")
    assert "The first release: 3 bricks added, 0 changed and 0 removed." in text
    assert "### Changed" not in text and "sample" not in text and "R source" not in text


# Workspace format 4


def to_format4(repo, version=None):
    """Moves the repo to workspace format 4, as git mv would, and commits it: the Python library to
    logicbricks/python/alpha, the R library, if any, to logicbricks/r/gamma, and pyproject.toml's
    tables to settings.json and pyenv.json, with requirements beside them, the licence, and the
    agents' and CI's files, which no release carries."""
    version = version or globals()["version"](repo)
    r = (repo.root / "r" / "DESCRIPTION").is_file()
    repo.git("mv", f"{repo.py}alpha", "logicbricks-alpha")
    (repo.root / "logicbricks" / "python").mkdir(parents=True)
    repo.git("mv", "logicbricks-alpha", "logicbricks/python/alpha")
    repo.git("rm", "-q", f"{repo.py}pyproject.toml")
    if repo.py:
        repo.git("rm", "-q", f"{repo.py}README.md")
    if r:
        (repo.root / "logicbricks" / "r").mkdir()
        repo.git("mv", "r", "logicbricks/r/gamma")
        repo.write("renv.json", '{ "format": 4, "release": "py-2026.10", "r": ">=4.4", "packages": { "stats": "*" } }\n')
    library = '{ "python": "alpha", "r": "gamma" }' if r else '{ "python": "alpha" }'
    repo.write("settings.json", f'{{\n  "format": 4,\n  "name": "Alpha",\n  "description": "Test bricks.",\n  "version": "{version}",\n  "library": {library}\n}}\n')
    repo.write("pyenv.json", '{\n  "format": 4,\n  "release": "py-2026.10",\n  "python": ">=3.11",\n  "packages": { "numpy": ">=2.1" },\n  "browserExclude": []\n}\n')
    repo.write("requirements.in", "# The bricks' packages\\nnumpy>=2.1\n".replace("\\n", "\n"))
    repo.write("requirements.txt", "numpy==2.4.6\n")
    repo.write("README.md", "# Alpha\n")
    repo.write("LICENSE", "Apache License\nVersion 2.0, January 2004\n")
    repo.write("NOTICE", "Alpha\n")
    for path in ("AGENTS.md", "CLAUDE.md", ".claude/settings.json", ".github/workflows/ci.yml"):
        repo.write(path, "{}\n")
    repo.py = "logicbricks/python/"
    repo.set_version(version)
    return repo.commit("Move to workspace format 4")


@pytest.fixture
def format4(repo):
    """A repo with a Python and an R library and the samples, released as 1.0.0 in format 3, in py/
    and r/, and moved to format 4."""
    repo.add_r()
    released(repo)
    to_format4(repo)
    return repo


def test_a_format_4_repo_s_libraries_are_in_logicbricks(format4):
    folders = release.library_folders(format4.root)
    assert folders == [format4.root / "logicbricks" / "python", format4.root / "logicbricks" / "r" / "gamma"]
    assert [release.project_of(folder) for folder in folders] == [
        {"name": "alpha", "distribution": "alpha", "version": "1.0.0"}, {"name": "gamma", "distribution": "gamma", "version": "1.0.0"},
    ]
    # Its wheel's distribution, which format 4 doesn't name
    assert release.wheel_distribution(folders[0]) == "microquant-alpha"
    assert release.describe_folder(folders[0]) == format4.root


def test_a_format_4_repo_reads_only_the_library_settings_json_names(format4):
    format4.write("logicbricks/python/other/__init__.py", "")
    format4.write("logicbricks/python/other/extra.py", brick())
    format4.commit()
    assert release.library_folders(format4.root)[0] == format4.root / "logicbricks" / "python"
    assert sorted(release.library_now(format4.root / "logicbricks" / "python")["modules"]) == [
        "alpha", "alpha.stats", "alpha.stats.mean", "alpha.stats.total", "alpha.tidy", "alpha.utils", "alpha.utils.frames",
    ]
    assert since(format4, "1.0.0") == {"added": [], "changed": [], "removed": []}


@pytest.mark.parametrize("layout", ["repo", "at_root"])
def test_moving_to_format_4_changes_no_brick(layout, request):
    repo = request.getfixturevalue(layout)
    if layout == "repo":
        repo.add_r()
    released(repo)
    to_format4(repo, "1.1.0")
    # Each library is found where it was at the release, by its name, so its bricks keep their ids
    assert since(repo, "1.0.0") == {"added": [], "changed": [], "removed": []}
    api = FakeApi()
    assert check(repo, api) == {"version": "1.1.0", "tag": "v1.1.0", "tagged": False, "previous": "v1.0.0", "needs": None}
    assert api.asked == []
    assert status(repo)["described"] is False


def test_the_bricks_changed_after_the_move_to_format_4(format4):
    format4.write("logicbricks/python/alpha/utils/frames.py", "def tidy(x):\n    return sorted(x)\n")
    format4.write("logicbricks/python/alpha/parse.py", brick())
    format4.remove("logicbricks/python/alpha/stats/total.py")
    format4.write("logicbricks/r/gamma/inst/bricks/mean.R", r_brick("median(x)"))
    format4.commit()
    assert since(format4, "1.0.0") == {"added": ["alpha/parse"], "changed": ["alpha/tidy", "gamma/mean"], "removed": ["alpha/stats.total"]}


def test_a_format_4_repo_s_version_is_in_settings_json_and_the_r_library_s_description(format4):
    settings = (format4.root / "settings.json").read_text()
    format4.set_version("1.2.0")
    assert (format4.root / "settings.json").read_text() == settings.replace('"1.0.0"', '"1.2.0"')
    assert "Version: 1.2.0\n" in (format4.root / "logicbricks/r/gamma/DESCRIPTION").read_text()
    assert version(format4) == "1.2.0"
    # The two must agree
    format4.write("logicbricks/r/gamma/DESCRIPTION", DESCRIPTION.format(version="1.3.0"))
    with pytest.raises(release.ReleaseError, match=r"The libraries carry different versions \(alpha 1\.2\.0, gamma 1\.3\.0\)"):
        release.libraries_version(release.library_folders(format4.root))


def test_set_json_value_changes_only_its_value(tmp_path):
    path = tmp_path / "settings.json"
    text = '{\n  "format": 4,\n  "library": { "python": "alpha" },\n  "version": "1.0.0",\n  "appearance": { "version": "x" }\n}\n'
    path.write_text(text)
    release.set_json_value(path, "version", "1.2.0")
    assert path.read_text() == text.replace('"1.0.0"', '"1.2.0"')
    release.set_json_value(path, "release", "py-2026.10")
    assert json.loads(path.read_text()) == {**json.loads(text), "version": "1.2.0", "release": "py-2026.10"}


def test_a_format_4_bump_writes_settings_json_and_the_environment_release(format4):
    format4.write("logicbricks/python/alpha/parse.py", brick())
    format4.commit()
    describer = FakeDescriber()
    assert release.bump(format4.root, api=FakeApi(), describer=describer, environment="py-2026.11") == "1.1.0"
    assert json.loads((format4.root / "settings.json").read_text())["version"] == "1.1.0"
    assert [json.loads((format4.root / name).read_text())["release"] for name in ("pyenv.json", "renv.json")] == ["py-2026.11", "py-2026.11"]
    # Described from the library's folder, which bridge_core reads its workspace from
    assert describer.described == [format4.root / "logicbricks" / "python"]
    assert (description(format4)["name"], description(format4)["distribution"], description(format4)["version"]) == ("alpha", "alpha", "1.1.0")
    format4.commit()
    assert status(format4) == {"version": "1.1.0", "tag": "v1.1.0", "tagged": False, "changed": [], "next": None, "described": True}
    # An environment release is never lowered
    assert release.set_environment_release(format4.root, "py-2026.09") == []
    assert json.loads((format4.root / "pyenv.json").read_text())["release"] == "py-2026.11"


def test_the_environment_release_is_the_workspace_s(tmp_path):
    space = workspace(tmp_path)
    with pytest.raises(release.ReleaseError, match="isn't a checkout of the dagboard.ai workspace: it has no singleuser/workers/pyodide-host/build/plan.ts"):
        release.ApiCheck(workspace=space).environment_release()
    (space / release.ENVIRONMENT_PLAN).write_text("export const ENVIRONMENT_RELEASE = 'py-2026.11';\n")
    assert release.ApiCheck(workspace=space).environment_release() == "py-2026.11"
    with pytest.raises(release.NeedsWorkspace):
        release.ApiCheck().environment_release()


def test_a_format_4_description_leaves_out_pyenv_json_s_browser_exclude(format4):
    format4.write("pyenv.json", '{ "format": 4, "browserExclude": ["stats"] }\n')
    assert sorted(release.browser_bricks(format4.root / "logicbricks" / "python")) == ["tidy"]


def test_the_wheel_of_a_format_4_library_is_built_from_a_pyproject_toml_it_writes(format4):
    folder = release.library_folders(format4.root)[0]
    project = tomllib.loads(release.wheel_project(folder))
    assert project["build-system"]["build-backend"] == "hatchling.build"
    assert project["project"] == {
        "name": "microquant-alpha", "version": "1.0.0", "description": "Test bricks.", "readme": "README.md", "license": "Apache-2.0",
        "license-files": ["LICENSE", "NOTICE"], "requires-python": ">=3.11", "dependencies": ["numpy>=2.1"],
    }
    assert project["tool"]["hatch"]["build"]["targets"]["wheel"] == {
        "packages": ["logicbricks/python/alpha"], "exclude": ["*_test.py", "logicbricks/python/alpha/tests"],
    }
    format4.write(".gitignore", "*.log\n")
    format4.write("logicbricks/python/alpha/run.log", "ignored\n")
    format4.write("logicbricks/python/alpha/__pycache__/tidy.cpython-312.pyc", "cached\n")
    assert release.wheel_files(folder) == [
        "LICENSE", "NOTICE", "README.md", "logicbricks/python/alpha/__init__.py", "logicbricks/python/alpha/data/prices.csv",
        "logicbricks/python/alpha/stats/__init__.py", "logicbricks/python/alpha/stats/mean.py", "logicbricks/python/alpha/stats/total.py",
        "logicbricks/python/alpha/tidy.py", "logicbricks/python/alpha/utils/__init__.py", "logicbricks/python/alpha/utils/frames.py",
    ]


def test_a_format_4_release(format4, tmp_path):
    manifest = build(format4, tmp_path)
    out = tmp_path / "out"
    wheel = "microquant_alpha-1.0.0-py3-none-any.whl"
    assert manifest["libraries"][0] == {
        "name": "alpha", "distribution": "microquant-alpha", "wheel": wheel, "sha256": hashlib.sha256((out / wheel).read_bytes()).hexdigest(),
        "requirements": {"file": "requirements.txt", "sha256": hashlib.sha256(b"numpy==2.4.6\n").hexdigest()},
    }
    assert manifest["libraries"][1]["package"] == "gamma_1.0.0.tar.gz"
    assert (out / "requirements.txt").read_text() == "numpy==2.4.6\n"
    # The release of 1.0.0, the first, whose tag is the move's parent
    assert manifest["bricks"]["added"] == ["alpha/stats.mean", "alpha/stats.total", "alpha/tidy", "gamma/mean", "gamma/ts.scaled"]
    # The repo as a workspace, without the agents' and CI's files or this folder
    assert list(source_archive(tmp_path)) == [
        "LICENSE", "NOTICE", "README.md", "answers/mean.json", "dagboards/Mean.dgb", "dagboards/README.md", "dagboards/index.json",
        "logicbricks/python/alpha/__init__.py", "logicbricks/python/alpha/data/prices.csv", "logicbricks/python/alpha/stats/__init__.py",
        "logicbricks/python/alpha/stats/mean.py", "logicbricks/python/alpha/stats/total.py", "logicbricks/python/alpha/tidy.py",
        "logicbricks/python/alpha/utils/__init__.py", "logicbricks/python/alpha/utils/frames.py",
        "logicbricks/r/gamma/DESCRIPTION", "logicbricks/r/gamma/NAMESPACE", "logicbricks/r/gamma/R/scale.R", "logicbricks/r/gamma/inst/bricks/mean.R",
        "logicbricks/r/gamma/inst/bricks/ts/scaled.R", "logicbricks/r/gamma/tests/testthat/test-mean.R",
        "pyenv.json", "renv.json", "requirements.in", "requirements.txt", "settings.json",
    ]
    assert manifest["dirty"] is False
    format4.write("settings.json", (format4.root / "settings.json").read_text().replace("Test bricks.", "Bricks."))
    assert build(format4, tmp_path)["dirty"] is True


def test_the_api_check_describes_each_library_where_it_was_at_the_release(at_root, tmp_path, monkeypatch):
    tagged = released(at_root)
    to_format4(at_root)
    at_root.write("logicbricks/python/alpha/stats/mean.py", brick("return 0"))
    at_root.commit()
    described = []

    def describe(self, python, folder):
        described.append((Path(folder), (Path(folder) / "pyproject.toml").is_file()))
        modules = described_modules(folder)
        return {name.partition(".")[2]: {"doc": modules[name][1].decode()} for name in release.brick_ids("alpha", modules).values()}

    monkeypatch.setattr(release.ApiCheck, "venv", lambda self, folder: "python")
    monkeypatch.setattr(release.ApiCheck, "describe", describe)
    node = tmp_path / "node"
    node.write_text(f"#!{sys.executable}\nimport json, sys\nbricks = json.load(sys.stdin)\n"
                    "print(json.dumps({brick: 'breaking' if apis['after'] != apis['before'] else 'same' for brick, apis in bricks.items()}))\n")
    node.chmod(0o755)
    api = release.ApiCheck(node=str(node), workspace=workspace(tmp_path))
    assert api(at_root.root, tagged, release.library_folders(at_root.root), ["alpha/stats.mean", "alpha/tidy"]) == {
        "alpha/stats.mean": "breaking", "alpha/tidy": "same",
    }
    # At the release, the format-3 library at its worktree's root, and now, the format-4 workspace
    assert [has_pyproject for _, has_pyproject in described] == [True, False]
    assert described[1][0] == at_root.root


# This repo


def test_this_repos_libraries_carry_one_version():
    folders = release.library_folders()
    if not folders:
        pytest.skip("no library beside this folder, as in the copy that the repo is refreshed from")
    assert release.parse_version(release.format_version(release.libraries_version(folders)))


# A release that pip builds


@pytest.mark.slow
@pytest.mark.parametrize("at_root_layout", [False, True], ids=["py", "root"])
def test_a_release_from_a_clean_clone(tmp_path, at_root_layout):
    origin = Repo(tmp_path / "origin", at_root=at_root_layout)
    origin.tag("1.0.0")
    origin.set_version("1.0.1")
    origin.write(f"{origin.py}alpha/stats/mean.py", brick("return 0"))
    # The script in release/, at the root, as in the repo
    origin.write("release/release.py", Path(release.__file__).read_text())
    head = origin.commit()
    clone = tmp_path / "clone"
    subprocess.run(["git", "clone", "-q", str(origin.root), str(clone)], check=True)
    out = tmp_path / "out"
    result = subprocess.run([sys.executable, str(clone / "release" / "release.py"), "build", "--out", str(out)], capture_output=True, text=True)
    assert result.returncode == 0, result.stderr
    samples = "0 samples" if at_root_layout else "1 sample"
    assert result.stdout == f"{out}: 1.0.1, test_alpha-1.0.1-py3-none-any.whl, {samples}; since v1.0.0, 0 bricks added, 1 changed and 0 removed\n"
    manifest = json.loads((out / "manifest.json").read_text())
    assert (manifest["commit"], manifest["dirty"], manifest["previous"]["tag"], manifest["bricks"]["changed"]) == (head, False, "v1.0.0", ["alpha/stats.mean"])
    wheel = out / manifest["libraries"][0]["wheel"]
    assert hashlib.sha256(wheel.read_bytes()).hexdigest() == manifest["libraries"][0]["sha256"]
    with zipfile.ZipFile(wheel) as z:
        assert "alpha/__init__.py" in z.namelist()
        # The script isn't the library's
        assert not any(name.startswith("release/") for name in z.namelist())
        assert "Version: 1.0.1\n" in z.read("test_alpha-1.0.1.dist-info/METADATA").decode()


@pytest.mark.slow
def test_a_format_4_release_from_a_clean_clone(tmp_path):
    origin = Repo(tmp_path / "origin", at_root=True)
    origin.tag("1.0.0")
    to_format4(origin, "1.0.1")
    origin.write("logicbricks/python/alpha/stats/mean_test.py", "def test_mean():\n    pass\n")
    origin.write("release/release.py", Path(release.__file__).read_text())
    head = origin.commit()
    clone = tmp_path / "clone"
    subprocess.run(["git", "clone", "-q", str(origin.root), str(clone)], check=True)
    out = tmp_path / "out"
    result = subprocess.run([sys.executable, str(clone / "release" / "release.py"), "build", "--out", str(out)], capture_output=True, text=True)
    assert result.returncode == 0, result.stderr
    assert result.stdout == f"{out}: 1.0.1, microquant_alpha-1.0.1-py3-none-any.whl, 0 samples; since v1.0.0, 0 bricks added, 0 changed and 0 removed\n"
    manifest = json.loads((out / "manifest.json").read_text())
    assert (manifest["commit"], manifest["dirty"], manifest["libraries"][0]["distribution"]) == (head, False, "microquant-alpha")
    # The checkout keeps no pyproject.toml
    assert subprocess.run(["git", "-C", str(clone), "status", "--porcelain"], capture_output=True, text=True).stdout == ""
    with zipfile.ZipFile(out / manifest["libraries"][0]["wheel"]) as z:
        names = z.namelist()
        metadata = z.read("microquant_alpha-1.0.1.dist-info/METADATA").decode()
    # The library's package, as format 3's wheel holds it, without its tests or anything else of the repo
    assert sorted(name for name in names if ".dist-info/" not in name) == [
        "alpha/__init__.py", "alpha/data/prices.csv", "alpha/stats/__init__.py", "alpha/stats/mean.py", "alpha/stats/total.py",
        "alpha/tidy.py", "alpha/utils/__init__.py", "alpha/utils/frames.py",
    ]
    for line in ("Name: microquant-alpha", "Version: 1.0.1", "Summary: Test bricks.", "Requires-Python: >=3.11", "Requires-Dist: numpy>=2.1",
                 "License-Expression: Apache-2.0", "License-File: LICENSE", "License-File: NOTICE"):
        assert f"\n{line}\n" in metadata
