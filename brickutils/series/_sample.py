"""
Sample timeseries shaped the way faasd-worker hands them to bricks, for input_fixtures and tests.

This is not a brick: the worker skips modules whose name starts with an underscore.

A timeseries reaching a brick is a pandas Series whose MultiIndex is the full product of its
levels, timestamp first. The timestamp level has object dtype and holds timezone-aware UTC
pandas Timestamps, and the rows an id has no data for hold NaN.
"""
import pandas as pd


def worker_ts(data: dict, dates: list) -> pd.Series:
    '''
    Builds a timeseries in the shape faasd-worker delivers.

    Args:
        data (dict): One list of values per series, one value per date (NaN where there is none).
            Keys are (id, field) tuples for a (timestamp, id, field) index, or id strings for a
            (timestamp, id) index. Missing (id, field) pairs are filled with NaN.
        dates (list): The timestamps, as anything pandas.Timestamp accepts; read as UTC.

    Returns:
        pd.Series: The values on the product of dates, ids and fields, in that order.
    '''
    timestamps = pd.Index([pd.Timestamp(d, tz='UTC') for d in dates], dtype=object)
    missing = [float('nan')] * len(dates)
    keys = list(data)
    if keys and isinstance(keys[0], tuple):
        ids = list(dict.fromkeys(k[0] for k in keys))
        fields = list(dict.fromkeys(k[1] for k in keys))
        index = pd.MultiIndex.from_product([timestamps, ids, fields], names=['timestamp', 'id', 'field'])
        values = [data.get((i, f), missing)[t] for t in range(len(dates)) for i in ids for f in fields]
    else:
        index = pd.MultiIndex.from_product([timestamps, keys], names=['timestamp', 'id'])
        values = [data[i][t] for t in range(len(dates)) for i in keys]
    # Before pandas 2.3, from_product turns the timestamp level into datetime64[ns, UTC]. Keep it
    # object, as the worker delivers it with its own pandas.
    index = index.set_levels(index.levels[0].astype(object), level=0)
    return pd.Series(values, index=index, dtype=float)


SAMPLE_DATES = ['2024-01-02', '2024-01-03', '2024-01-04', '2024-01-05']


def sample_ts() -> pd.Series:
    '''
    A small daily timeseries: AAPL, MSFT and IBM, each with a close and an open price, over 4 days.

    MSFT starts a day late, so its first rows hold NaN. Every value is distinct, and exact in
    float32, the precision arrays travel in.
    '''
    nan = float('nan')
    return worker_ts({
        ('AAPL', 'close'): [100.0, 101.0, 102.0, 103.0],
        ('AAPL', 'open'): [99.5, 100.5, 101.5, 102.5],
        ('MSFT', 'close'): [nan, 201.0, 202.0, 203.0],
        ('MSFT', 'open'): [nan, 200.5, 201.5, 202.5],
        ('IBM', 'close'): [300.0, 301.0, 302.0, 303.0],
        ('IBM', 'open'): [299.5, 300.5, 301.5, 302.5],
    }, SAMPLE_DATES)
