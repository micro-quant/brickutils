import numpy as np
import pandas as pd
from brickutils.series._sample import sample_ts

DATETIME_KINDS = ('datetime64', 'datetime', 'date', 'empty')


def handle(series: pd.Series, lag: int) -> pd.Series:
    """
    Lags a timeseries: each value moves `lag` timestamps later, separately for each id and field.

    The value at a timestamp becomes the value the same id and field had `lag` timestamps
    earlier. Steps count the rows of each id and field in time order, missing values (NaN)
    included, so on the evenly padded timeseries that dagboards pass around every id moves
    along the same dates. The first `lag` timestamps of each id and field have no earlier value
    and are dropped. A negative lag moves values earlier (a lead) and drops the last `-lag`
    timestamps instead. A lag of 0 returns the series unchanged.

    Parameters:
        series (pd.Series): A timeseries. Its index has a timestamp level, named "timestamp" or
            else the first level, and usually other levels such as (timestamp, id, field) or
            (timestamp, id). Every combination of the other levels is lagged on its own. A
            Series indexed by timestamps alone is lagged as a single series.
        lag (int): The number of timestamps to shift by: positive lags, negative leads.

    Returns:
        pd.Series: The lagged values, with the same index levels and names as `series`, in the
            same row order, without the first `lag` (or last `-lag`) timestamps of each id and
            field.
    """
    index = series.index
    names = list(index.names)
    ts_level = names.index('timestamp') if 'timestamp' in names else 0
    timestamps = index.get_level_values(ts_level)
    if pd.api.types.infer_dtype(timestamps, skipna=True) not in DATETIME_KINDS:
        raise ValueError(
            "The series needs a timestamp level, named 'timestamp' or first, holding dates or timestamps.")
    if lag == 0:
        return series.copy()

    others = [i for i in range(index.nlevels) if i != ts_level]
    if others:
        group = series.groupby(level=others, sort=False, dropna=False).ngroup().to_numpy()
    else:
        group = np.zeros(len(series), dtype=int)
    # Row numbers sorted by group, then time: each group becomes one block in time order.
    order = np.lexsort((pd.factorize(timestamps, sort=True)[0], group))
    sorted_group = group[order]
    position = pd.Series(sorted_group).groupby(sorted_group).cumcount().to_numpy()
    size = np.bincount(sorted_group, minlength=1)[sorted_group]
    keep = position >= lag if lag > 0 else position < size + lag
    rows = order[keep]
    sources = order[np.flatnonzero(keep) - lag]
    in_input_order = np.argsort(rows, kind='stable')
    rows, sources = rows[in_input_order], sources[in_input_order]
    return series.iloc[sources].set_axis(index[rows])


input_fixtures = dict(series=sample_ts(), lag=1)
