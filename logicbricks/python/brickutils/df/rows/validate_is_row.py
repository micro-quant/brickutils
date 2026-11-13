import pandas as pd


def validate_is_row(df: pd.DataFrame) -> bool:
    '''
    Checks that a dataframe is a single row, with any number of columns. A helper for the row
    bricks, not a brick. The row label may have several levels (MultiIndex).

    Args:
        df (pd.DataFrame): The dataframe to check.

    Returns:
        bool: True when the dataframe has exactly one row.

    Raises:
        ValueError: If the dataframe doesn't have exactly one row.
    '''
    row_count = len(df.index)
    if row_count != 1:
        raise ValueError(f"expected a row, but found {row_count} rows in dataframe")
    return True
