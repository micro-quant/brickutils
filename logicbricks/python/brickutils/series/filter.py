import pandas as pd
from typing import List
from brickutils.series._sample import sample_ts

def handle(s: pd.Series, index: str, values: List[str]) -> pd.Series:
    '''
    Keeps the rows of a series whose value on one index level is in a list.

    For example, on a (timestamp, id, field) timeseries, index="id" and values=["AAPL", "MSFT"]
    keeps AAPL and MSFT, and index="field" and values=["close"] keeps the close prices.

    Args:
        s (pd.Series): The series to filter.
        index (str): The name of the index level to look at, such as "id" or "field". It is a
            level name, not an index value.
        values (List[str]): The values of that level to keep. An empty list keeps no rows.

    Returns:
        pd.Series: The matching rows of `s`, in their input order, with the same index levels.
    '''
    return s[s.index.get_level_values(index).isin(values)]


input_fixtures = dict(s=sample_ts(), index='id', values=['AAPL', 'MSFT'])
