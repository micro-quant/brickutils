# brickutils: the utility bricks

**Build intelligible apps by assembling code bricks.**

The standard bricks of [dagboard.ai](https://dagboard.ai/?ref=github): small Python functions that convert, pick, reshape and combine the data in a dagboard.

[![Licence: Apache-2.0](https://img.shields.io/badge/licence-Apache--2.0-blue)](LICENSE)
[![Latest release](https://img.shields.io/github/v/release/micro-quant/brickutils?label=release)](https://github.com/micro-quant/brickutils/releases/latest)
[![CI](https://github.com/micro-quant/brickutils/actions/workflows/ci.yml/badge.svg?branch=aimain)](https://github.com/micro-quant/brickutils/actions/workflows/ci.yml)
[![Discord](https://img.shields.io/badge/Discord-join%20us-5865F2?logo=discord&logoColor=white)](https://discord.gg/JAra84ZFuR)

**[Try them in your browser](https://dagboard.ai/?ref=github)** · **[The dagboard.ai app's repository](https://github.com/micro-quant/dagboard)**

`brickutils` is the library of general-purpose bricks that every microQuant environment has. A brick is a Python function that a dagboard runs as one of its nodes. The bricks here are small building blocks:
- they convert values between types;
- they pick cells, rows and columns out of dataframes;
- they reshape, filter and combine timeseries;
- they build lists of dates.

The finance examples (market data feeds, indicators, performance and statistics) are in the `examples` library, in [micro-quant/samples](https://github.com/micro-quant/samples). This repo is the library's home: bricks change here, and its releases publish them.

## The repo

The repo is a dagboard.ai workspace, in the app's workspace format 4, whose library is the bricks:

| Path | What's there |
|---|---|
| `settings.json` | The workspace's settings: its format, `4`, its name, its description, the library's version and its name, `library.python`, `brickutils`. |
| `pyenv.json` | What the bricks need of the dagboard.ai app's managed Python environment: its oldest release they run on (`release`), Python's version (`python`), the packages they import with the oldest version of each (`packages`), and the modules a browser can't run (`browserExclude`). |
| `logicbricks/python/brickutils/` | The library's Python package, whose modules are the bricks. |
| `requirements.in`, `requirements.txt` | The packages the bricks import, with their floors, and their pins, which the workers install. |
| `release/` | The script that cuts the releases ([`release/`](release/README.md)). |
| `.dagboard/libraries/brickutils.json` | The bricks' description, which each release's commit holds. |

## What's in it

The Python package is `logicbricks/python/brickutils/`, and a brick's name is its module path inside it.
Dagboards refer to a brick by its library and that path, for example `brickutils/series.merge` in the dagboard.ai app.
Whatever runs the bricks puts `logicbricks/python` on Python's path, so the package imports as `brickutils` there, and bricks import each other by that name, such as `from brickutils.df.value_to_str import value_to_str`.

| Folder | What's there |
|---|---|
| `array/` | Lists: `merge_str_arrays` joins two lists of strings; `schedule` returns evenly spaced UTC timestamps between two dates. |
| `cast/` | Conversions between types and shapes: `bool_to_str`, `float_to_int`, `int_to_float`, `list_to_str`, `single_str_to_list`, `str_to_list`, `series_to_df`, `series_to_ts` and `df_to_ts`. `bytes_to_any.py` is a helper that bricks call to return a file, such as an image, with its MIME type. |
| `df/` | Values out of a dataframe: `filter` (named columns and rows), `get_cell_as_float`, `get_col_as_list`, `select_cell` (a cell's labels), `select_col` (a column's label) and `select_single_cell` (a cell as text). |
| `df/cells/`, `df/rows/` | The label of a single cell or row, such as one selected in a table widget: `cells.get_col_index_value_as_str` and `rows.get_row_index_value_as_str`. |
| `img/` | `read_img_url_to_bytes` downloads an image for a dashboard to show. |
| `series/` | Timeseries: `align_ts_start`, `apply_lag`, `filter`, `filter_single`, `merge`, `multiply` and `sub_series`. `_sample.py` builds sample timeseries for fixtures and tests. |
| `txt/` | Text: `uppercase`. |

Each brick's docstring says what it does, its inputs and its output. The app shows it with the brick.

## How a brick works

A brick is a module with a function named `handle`:

```python
def handle(txt: str, times: int = 2) -> str:
    '''
    Repeats a text, such as "ab" to "abab".

    :param txt: The text to repeat.
    :param times: How many times to repeat it; 2 when left empty.
    :return: The text, repeated.
    '''
    return txt * times

input_fixtures = dict(txt='ab')
```

- **The type hints are the contract.** The worker reads them to describe the brick's inputs and outputs, and to decode the inputs it receives.
  - Every input needs a type hint, or a default the type can be read from. So does the return value.
  - Return a value of the declared type.
  - The types are `str`, `int`, `float`, `bool`, `bytes`, `datetime.date`, `datetime.datetime`, lists such as `List[str]`, dicts with string keys, `pd.Series` and `pd.DataFrame`.
  - When `handle` returns a `TypedDict`, the brick has one output per key.
- **The docstring is what users see.** Write it for the person building a dagboard: what the brick does, each input with its units, and the output.
- **`input_fixtures` are sample inputs.** It is a dict at module level with a sample value for each input that has no default. The app uses them as sample inputs.
- **`brick_kind = 'link'` marks a Link Brick,** a brick that is an API or data client. It runs as any brick does, and the app shows it with its own icon and group. `brick_secrets` lists the names of the secrets it reads from its environment, such as `brick_secrets = ['TWELVEDATA_API_KEY']`: names only, never values, and never as inputs. microQuant's multi-user edition sets them as the runtime's environment variables.
- **Some modules aren't listed.** The worker lists each module that has a `def handle(...)`, except:
  - files whose name starts with `_`;
  - test files: names ending in `_test.py` or starting with `test_`;
  - modules in a folder without an `__init__.py`.

  A module without `handle` is a helper. Bricks can import it, for example `from brickutils.df.value_to_str import value_to_str`, but users don't see it.
- **Bricks run in an empty working folder on a shared worker.** Don't rely on local files or on the current folder. Don't change your inputs: copy them first. Raise an error whose message says what to fix.
- **Dagboards store the brick's name, input names and output type.** Changing any of them breaks existing dagboards. To rename a brick or an input, add the new brick and keep the old one.

## Timeseries

A timeseries input reaches a brick in the shape the workers deliver:
- **Index:** a `pd.Series` with a 3-level MultiIndex `(timestamp, id, field)`, such as `(2024-01-02, "AAPL", "close")`.
  - Series with one value per id, such as returns, have 2 levels: `(timestamp, id)`.
  - The OHLC feeds in `examples` emit 2 levels, `(timestamp, "id.field")`, such as `"AAPL.close"`.
  - A brick should accept what the bricks before it emit.
- **Timestamps:** the `timestamp` level is a `DatetimeIndex` in UTC, `datetime64[ns, UTC]`, whatever zone or dtype the brick before it sent, so date arithmetic such as `.normalize()`, `.year` or adding a `pd.Timedelta` works on it as it is. A brick called from Python with other timestamps, such as `object` ones, can convert them with `pd.to_datetime(..., utc=True)`, which leaves a UTC `DatetimeIndex` as it is.
- **Padding:** the series is padded with NaN to the full product of its index levels. An id with fewer dates than the others (a ragged id) gets NaN rows. Handle missing values per id, so that one short id doesn't cut the others.
- **Precision:** arrays of floats travel as float32, about 7 significant digits.

## Run the tests

The tests are unittest files next to the code, named `<module>_test.py`, and pytest runs them.
`conftest.py` puts `logicbricks/python` on Python's path, as the workers do, so the bricks import as `brickutils`.
From the repo's root:

```bash
python3 -m venv .venv && . .venv/bin/activate
pip install -r requirements.txt pytest
python -m pytest -m "not slow"
```

Tests should use inputs in the worker's shape: several ids and fields, one ragged id, a UTC `DatetimeIndex` timestamp level and NaN padding. `series/_sample.py` builds them.

## Check every brick

The [dagboard.ai repository](https://github.com/micro-quant/dagboard) checks every brick of the release that its app pins, the way the app runs it: its Python bridge describes each brick under Pyodide, and its library's checks compute the samples that use them.
This repo's CI runs the tests above and builds a release with `release/release.py`, as the release workflow does.

## The library in the app

The dagboard.ai app reads the library from the workspace's files:
- `settings.json`'s `library.python` is what the app calls the library, `brickutils`, so its bricks are `brickutils/<module.path>` there;
- `pyenv.json`'s `browserExclude` lists the modules, by path in `brickutils`, that a browser can't run, each with what's under it, and the app leaves them out.
  There are none: `img.read_img_url_to_bytes` runs there when the image's host allows cross-origin reads;
- `pyenv.json`'s `packages` are the managed environment's packages that the bricks import, which the app loads for them.
  A brick can't import any other.

The app lists the bricks from metadata computed ahead, since a browser can't import them all to describe them.
Each release's commit holds it at `.dagboard/libraries/brickutils.json`, and `release/release.py` writes it ([`release/`](release/README.md)).

## The wheel

Each release carries the Python distribution `microquant-brickutils`, whose import package is `brickutils`, as a wheel, with the `requirements.txt` that the workers install it with.
The repo has no `pyproject.toml`: `release/release.py build` writes one, for hatchling, from `settings.json`'s version and description, `pyenv.json`'s `python` and `requirements.in`'s packages, and builds the wheel from a copy of the package, so the checkout keeps none.
The wheel holds the package without its tests.
`pip install` from a checkout doesn't work: install the release's wheel.

## Update dependencies

`requirements.in` lists the packages the bricks import, each with the oldest version they need, which both `requirements.txt`'s pin and Pyodide's build meet, and `requirements.txt` pins them.
`pyenv.json`'s `packages` name the same packages with the same floors, for the app, and `pyenv_test.py` checks that they match, that the pins meet the floors, and that the modules a browser runs import only what `pyenv.json` declares.
To update the dependencies, regenerate `requirements.txt` from `requirements.in` with pip-tools' `pip-compile`, from the repo's root:

```bash
python3 -m venv .venv && . .venv/bin/activate && pip install pip-tools
pip-compile && pip install -r requirements.txt
```

## Licence

Apache License 2.0: see [`LICENSE`](LICENSE) and [`NOTICE`](NOTICE).
