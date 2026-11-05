import numpy as np
import pandas as pd

def handle(df: pd.DataFrame, col_idx: int = 0, row_idx: int = 0) -> float:
    '''
    Returns the number in one cell of a dataframe, picked by column and row position.

    Positions count the value columns and rows only; the row index isn't counted, so col_idx=0
    is the first column after the index. Negative positions count from the end. Use it to pass
    a number from a table, such as the close price of a clicked row, to a float input.
    select_single_cell returns the same kind of cell as text.

    Integer cells are returned as floats (17 gives 17.0) and an empty cell gives NaN.
    Dataframes travel between bricks with float32 precision, so a cell entered as 410.2
    gives 410.2, not 410.20001220703125.

    Args:
        df (pd.DataFrame): The dataframe to pick the cell from.
        col_idx (int): The column position, not counting the row index. Defaults to 0.
        row_idx (int): The row position. Defaults to 0.

    Returns:
        float: The number in the cell.

    Raises:
        IndexError: If col_idx or row_idx is out of range.
        TypeError: If the cell holds something other than a number, such as text or a date.
    '''
    value = df.iloc[row_idx, col_idx]
    if value is None or value is pd.NA:
        return float('nan')
    if isinstance(value, (bool, np.bool_)) or not isinstance(value, (int, float, np.integer, np.floating)):
        raise TypeError(
            f"the cell at col_idx={col_idx}, row_idx={row_idx} holds {type(value).__name__} {value!r}, "
            "not a number; use select_single_cell to get it as text")
    number = float(value)
    as_float32 = np.float32(number)
    if np.isfinite(as_float32) and float(as_float32) == number:
        # the shortest digits that identify the float32, as value_to_str writes them
        return float(str(as_float32))
    return number

input_fixtures = dict(
    df=pd.DataFrame({"name": ["Semiconductors"], "symbol": ["^YH31130020"], "market weight": [0.28258708]},
                    index=pd.Index(["semiconductors"], name="key")),
    col_idx=2,
    row_idx=0
)
