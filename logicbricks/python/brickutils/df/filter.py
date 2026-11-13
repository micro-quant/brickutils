import pandas

def handle(df:pandas.DataFrame, columns:list[str]=None, rows:list[str]=None) -> pandas.DataFrame:
    '''
    Keeps only the named columns and rows of a pandas DataFrame.

    Names must match the labels exactly; names that match nothing are ignored, so a name list
    that matches nothing gives an empty dataframe. The kept columns and rows stay in the order
    the names list them. Leave columns or rows empty to keep them all. Row names match the
    labels of a single-level row index.

    Args:
        df (pandas.DataFrame): The DataFrame to filter.
        columns (list[str], optional): The column labels to keep. Defaults to None (all columns).
        rows (list[str], optional): The row labels to keep. Defaults to None (all rows).

    Returns:
        pandas.DataFrame: A new DataFrame with only the kept columns and rows.
    '''
    if columns:
        df = df.filter(items=columns)
    if rows:
        df = df.filter(items=rows, axis=0)
    return df

input_fixtures = dict(
    df=pandas.DataFrame({"close": [227.79, 428.02, 72.5], "volume": [34e6, 16e6, 2e6]},
                        index=pandas.Index(["AAPL", "MSFT", "VOD.L"], name="ticker")),
    columns=["close"],
    rows=["MSFT", "VOD.L"],
)
