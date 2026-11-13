"""settings.json names the library and pyenv.json declares what it needs of the dagboard.ai app's
managed Python environment, while the worker images install requirements.txt, compiled from
requirements.in: pyenv.json names requirements.in's packages with the same floors, which
requirements.txt's pins meet, every module a browser can't run is there, and the modules a browser
runs import only what pyenv.json declares, or the environment's base."""
import ast
import importlib.metadata
import json
import re
import sys
import unittest
from pathlib import Path

from packaging.requirements import Requirement
from packaging.utils import canonicalize_name

FOLDER = Path(__file__).resolve().parent
# The folder of the Python library's import package, which the workers put on sys.path
PYTHON_BRICKS = FOLDER / "logicbricks" / "python"
# The managed Python environment's base, which every brick may import
BASE = {"numpy", "pandas", "protobuf"}


def requirements(path):
    """The requirements a requirements file lists, without its comments."""
    lines = [line.split("#")[0].strip() for line in path.read_text().splitlines()]
    return [Requirement(line) for line in lines if line]


class TestSettings(unittest.TestCase):

    def setUp(self):
        self.settings = json.loads((FOLDER / "settings.json").read_text())

    def test_is_format_4_with_a_release_version(self):
        self.assertEqual(self.settings["format"], 4)
        self.assertRegex(self.settings["version"], r"^(0|[1-9]\d*)\.(0|[1-9]\d*)\.(0|[1-9]\d*)$")

    def test_names_the_library_whose_package_is_in_logicbricks_python(self):
        name = self.settings["library"]["python"]
        self.assertTrue((PYTHON_BRICKS / name / "__init__.py").is_file(), name)
        self.assertEqual(sorted(path.name for path in PYTHON_BRICKS.iterdir() if path.name != "__pycache__"), [name])


class TestPyenv(unittest.TestCase):

    def setUp(self):
        self.pyenv = json.loads((FOLDER / "pyenv.json").read_text())
        self.package = json.loads((FOLDER / "settings.json").read_text())["library"]["python"]

    def test_names_the_packages_of_requirements_in_with_their_floors(self):
        self.assertEqual(self.pyenv["format"], 4)
        floors = {canonicalize_name(r.name): str(r.specifier) for r in requirements(FOLDER / "requirements.in")}
        self.assertEqual(self.pyenv["packages"], floors)

    def test_requirements_txt_pins_meet_the_floors(self):
        pins = {canonicalize_name(r.name): next(iter(r.specifier)).version for r in requirements(FOLDER / "requirements.txt")}
        for name, floor in self.pyenv["packages"].items():
            self.assertIn(name, pins)
            self.assertTrue(Requirement(f"{name}{floor}").specifier.contains(pins[name]), f"{name} {pins[name]} doesn't meet {floor}")

    def test_each_browser_exclude_names_a_module(self):
        for prefix in self.pyenv["browserExclude"]:
            path = PYTHON_BRICKS / self.package / Path(*prefix.split("."))
            self.assertTrue(path.with_suffix(".py").is_file() or (path / "__init__.py").is_file(), prefix)

    def test_declares_what_its_browser_modules_import(self):
        declared = set(self.pyenv["packages"])
        excluded = [Path(*prefix.split(".")) for prefix in self.pyenv["browserExclude"]]
        distributions = importlib.metadata.packages_distributions()
        for path in sorted((PYTHON_BRICKS / self.package).rglob("*.py")):
            module = path.relative_to(PYTHON_BRICKS / self.package)
            if "tests" in module.parts or module.name.endswith("_test.py") or any(
                    module.with_suffix("") == prefix or prefix in module.parents for prefix in excluded):
                continue
            for node in ast.walk(ast.parse(path.read_text())):
                if isinstance(node, ast.Import):
                    names = [alias.name for alias in node.names]
                elif isinstance(node, ast.ImportFrom) and not node.level and node.module:
                    names = [node.module]
                else:
                    continue
                for top in {name.partition(".")[0] for name in names} - {self.package, *sys.stdlib_module_names}:
                    packages = {canonicalize_name(d) for d in distributions.get(top, [top])}
                    self.assertTrue(packages & (declared | BASE), f"{module} imports {top}, which pyenv.json's packages don't declare")


if __name__ == '__main__':
    unittest.main()
