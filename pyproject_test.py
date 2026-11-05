"""pyproject.toml packages the library for pip and micropip, while the worker images install
requirements.txt, compiled from requirements.in: both name the same packages, every module
a browser can't run is there, and [tool.bricks] packages declares what the others import beyond
the managed Python environment's base."""
import ast
import importlib.metadata
import re
import sys
import tomllib
import unittest
from pathlib import Path

FOLDER = Path(__file__).resolve().parent
PACKAGE = "brickutils"
# The managed Python environment's base, which every brick may import
BASE = {"numpy", "pandas", "protobuf"}


def package_name(requirement):
    # The normalized name of a requirement such as "pandas>=2.2.3" (PEP 503)
    name = re.match(r"\s*([A-Za-z0-9][A-Za-z0-9._-]*)", requirement).group(1)
    return re.sub(r"[-_.]+", "-", name).lower()


class TestPyproject(unittest.TestCase):

    def setUp(self):
        with open(FOLDER / "pyproject.toml", "rb") as f:
            self.pyproject = tomllib.load(f)

    def test_names_the_packages_of_requirements_in(self):
        lines = [line.split("#")[0].strip() for line in (FOLDER / "requirements.in").read_text().splitlines()]
        required = {package_name(line) for line in lines if line}
        self.assertEqual({package_name(d) for d in self.pyproject["project"]["dependencies"]}, required)

    def test_each_browser_exclude_names_a_module(self):
        for prefix in self.pyproject["tool"]["bricks"]["browser-exclude"]:
            path = FOLDER / PACKAGE / Path(*prefix.split("."))
            self.assertTrue(path.with_suffix(".py").is_file() or (path / "__init__.py").is_file(), prefix)

    def test_declares_what_its_browser_modules_import(self):
        bricks = self.pyproject["tool"]["bricks"]
        declared = set(bricks["packages"])
        self.assertTrue(declared <= {package_name(d) for d in self.pyproject["project"]["dependencies"]}, declared)
        excluded = [Path(*prefix.split(".")) for prefix in bricks["browser-exclude"]]
        distributions = importlib.metadata.packages_distributions()
        for path in sorted((FOLDER / PACKAGE).rglob("*.py")):
            module = path.relative_to(FOLDER / PACKAGE)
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
                for top in {name.partition(".")[0] for name in names} - {PACKAGE, *sys.stdlib_module_names}:
                    packages = {package_name(d) for d in distributions.get(top, [top])}
                    self.assertTrue(packages & (declared | BASE), f"{module} imports {top}, which [tool.bricks] packages doesn't declare")


if __name__ == '__main__':
    unittest.main()
