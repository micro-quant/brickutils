"""The tests' marker for the slow ones, which pip builds wheels in: pytest -m "not slow" leaves
them out. A conftest.py rather than a pytest.ini, so that it holds when pytest runs from the repo's
root too."""


def pytest_configure(config):
    config.addinivalue_line("markers", "slow: takes more than 5 s with its setup")
