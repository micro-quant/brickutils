import pandas as pd
from brickutils.series._sample import sample_ts


def handle(series: pd.Series, start: int = None, end: int = None) -> pd.Series:
    '''
    Keeps the timestamps (or rows) of a series from position `start` up to, not including, `end`.

    Positions work like a Python slice: they count from 0, negative positions count from the
    end, and an empty `start` or `end` means the first or the last. For example start=0, end=5
    keeps the first five timestamps and start=-5 the last five.

    For a timeseries, or any Series with a MultiIndex, positions count the distinct timestamps
    in time order (the level named "timestamp", or else the first level), and every id and field
    keeps the rows on those timestamps. For a Series with a single index, positions count rows.

    Args:
        series (pd.Series): The series to cut, such as a (timestamp, id, field) timeseries.
        start (int, optional): The position of the first timestamp or row to keep. Defaults to
            the first.
        end (int, optional): The position after the last timestamp or row to keep. Defaults to
            the end.

    Returns:
        pd.Series: The rows of `series` in that range, in their input order, with the same index.
    '''
    if series.index.nlevels == 1:
        return series.iloc[start:end].copy()
    names = list(series.index.names)
    ts_level = names.index('timestamp') if 'timestamp' in names else 0
    timestamps = series.index.get_level_values(ts_level)
    kept = timestamps.unique().sort_values()[start:end]
    return series[timestamps.isin(kept)]


input_fixtures = dict(series=sample_ts(), start=1, end=3)
