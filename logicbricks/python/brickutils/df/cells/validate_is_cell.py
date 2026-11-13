import pandas as pd


def validate_is_cell(df: pd.DataFrame) -> bool:
    '''
    Checks that a dataframe is a single cell: one row and one column. A helper for the cell
    bricks, not a brick. The row and column labels may have several levels (MultiIndex).

    Args:
        df (pd.DataFrame): The dataframe to check.

    Returns:
        bool: True when the dataframe is a single cell.

    Raises:
        ValueError: If the dataframe doesn't have exactly one row and one column.
    '''
    row_count = len(df.index)
    if row_count != 1:
        raise ValueError(f"expected a cell, but found {row_count} rows in dataframe")
    col_count = len(df.columns)
    if col_count != 1:
        raise ValueError(f"expected a cell, but found {col_count} columns in dataframe")
    return True
