import pandas as pd


def to_times(values):
    '''values as times, as pandas.to_datetime reads them. Times written with offsets that differ,
    as a local time's offset changes when the clocks go forward or back, such as
    2024-03-31T01:00:00+01:00 and 2024-03-31T03:00:00+02:00, are the instants they name, in UTC.'''
    try:
        return pd.to_datetime(values)
    except (TypeError, ValueError) as error:
        # pandas refuses times of several offsets unless it converts them all to UTC
        try:
            return pd.to_datetime(values, utc=True)
        except (TypeError, ValueError):
            raise error from None


def handle(df:pd.DataFrame, timestamps_col:str, symbols_col:str, fields_col:str, values_col:str) -> pd.Series:
    """
    Converts a long-format DataFrame, one row per timestamp, symbol and field, into a timeseries.

    The timeseries is a Series indexed by (timestamp, id, field), the levels other timeseries
    bricks expect. The timestamps column is converted with pandas.to_datetime, so it can hold
    dates, timestamps or date strings such as "2024-01-31". Times written with offsets that differ,
    as a local time's offset changes when the clocks go forward or back, are converted to UTC. Named levels of the DataFrame's
    index can be used as columns too.

    Parameters:
        df (pandas.DataFrame): Input DataFrame, one row per timestamp, symbol and field.
        timestamps_col (str): Name of the column holding the timestamps.
        symbols_col (str): Name of the column holding the ids, such as tickers.
        fields_col (str): Name of the column holding the fields, such as "close".
        values_col (str): Name of the column holding the values.

    Returns:
        pandas.Series: The values, indexed by (timestamp, id, field), in the DataFrame's row order.
    """
    df = df.reset_index()
    timestamps = to_times(df[timestamps_col])
    multi_index = pd.MultiIndex.from_arrays(
        [timestamps, df[symbols_col], df[fields_col]], names=['timestamp', 'id', 'field'])
    if multi_index.has_duplicates:
        raise ValueError('Each timestamp, symbol and field must appear in one row only; some appear in several.')
    return pd.Series(df[values_col].to_numpy(), index=multi_index)


input_fixtures = dict(
    df=pd.DataFrame({
        'date': ['2024-01-02', '2024-01-02', '2024-01-03', '2024-01-03'],
        'ticker': ['AAPL', 'MSFT', 'AAPL', 'MSFT'],
        'field': ['close', 'close', 'close', 'close'],
        'price': [185.5, 370.5, 184.25, 370.75],
    }),
    timestamps_col='date',
    symbols_col='ticker',
    fields_col='field',
    values_col='price',
)
