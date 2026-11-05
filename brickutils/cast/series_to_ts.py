import pandas as pd
import brickutils.cast.df_to_ts as df_to_ts

def handle(series: pd.Series, timestamps_idx:str, symbols_idx:str, fields_idx:str) -> pd.Series:
    """
    Converts a Series with a three-level index into a timeseries indexed by (timestamp, id, field).

    It picks the index levels to use as timestamps, ids and fields by name, in any order, and
    renames them to the levels other timeseries bricks expect. The timestamps are converted with
    pandas.to_datetime, as in `utils.cast.df_to_ts`. The input series isn't changed.

    Parameters:
        series (pandas.Series): Input series, with named index levels.
        timestamps_idx (str): Name of the index level holding the timestamps.
        symbols_idx (str): Name of the index level holding the ids, such as tickers.
        fields_idx (str): Name of the index level holding the fields, such as "close".

    Returns:
        pandas.Series: The values, indexed by (timestamp, id, field).
    """
    val_col = '_'
    while val_col in series.index.names:
        val_col += '_'
    return df_to_ts.handle(series.reset_index(name=val_col), timestamps_idx, symbols_idx, fields_idx, val_col)


input_fixtures = dict(
    series=pd.Series(
        [185.5, 184.25, 370.5, 370.75],
        index=pd.MultiIndex.from_tuples(
            [('AAPL', 'close', '2024-01-02'), ('AAPL', 'close', '2024-01-03'),
             ('MSFT', 'close', '2024-01-02'), ('MSFT', 'close', '2024-01-03')],
            names=['ticker', 'measure', 'date'])),
    timestamps_idx='date',
    symbols_idx='ticker',
    fields_idx='measure',
)
