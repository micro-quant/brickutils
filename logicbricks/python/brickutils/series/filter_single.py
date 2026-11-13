import pandas as pd
from brickutils.series._sample import sample_ts
from brickutils.series.filter import handle as filter_values

def handle(s: pd.Series, index: str, value: str) -> pd.Series:
    '''
    Keeps the rows of a series whose value on one index level equals `value`.

    The same as `utils.series.filter` with a single value. For example, on a
    (timestamp, id, field) timeseries, index="id" and value="AAPL" keeps AAPL's rows.

    Args:
        s (pd.Series): The series to filter.
        index (str): The name of the index level to look at, such as "id" or "field". It is a
            level name, not an index value.
        value (str): The value of that level to keep.

    Returns:
        pd.Series: The matching rows of `s`, in their input order, with the same index levels.
    '''
    return filter_values(s, index, [value])


input_fixtures = dict(s=sample_ts(), index='id', value='AAPL')
