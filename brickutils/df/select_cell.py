import pandas as pd
from brickutils.df.value_to_str import value_to_str

def handle(df: pd.DataFrame, colIdx: int, rowIdx: int) -> list:
    '''
    Returns the column and row labels of one cell of a dataframe, as a list of text. It
    returns where the cell is, not what it holds: use select_single_cell or get_cell_as_float
    for the value.

    The list has one item for each level of the column label, then one for each level of the
    row label: ["close", "AAPL"] for single-level labels, or ["Close", "2024-09-30T00:00:00+00:00",
    "MSFT"] for a (Date, Ticker) row index. colIdx counts the value columns only (the row
    index isn't counted) and rowIdx counts rows; negative positions count from the end.

    Labels are converted to text: 2024 gives "2024", and a timestamp gives ISO 8601 text.

    Args:
        df (pd.DataFrame): The dataframe that holds the cell.
        colIdx (int): The column position, not counting the row index.
        rowIdx (int): The row position.

    Returns:
        list: The levels of the column label, then those of the row label, as text.

    Raises:
        IndexError: If colIdx or rowIdx is out of range.
    '''
    col_label = df.columns[colIdx]
    row_label = df.index[rowIdx]
    col_levels = list(col_label) if isinstance(df.columns, pd.MultiIndex) else [col_label]
    row_levels = list(row_label) if isinstance(df.index, pd.MultiIndex) else [row_label]
    return [value_to_str(level) for level in col_levels + row_levels]

input_fixtures = dict(
    df=pd.DataFrame([[1]], index=['a'], columns=['x']),
    colIdx=0,
    rowIdx=0
)
