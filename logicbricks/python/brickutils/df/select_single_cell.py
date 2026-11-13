import pandas as pd
from brickutils.df.value_to_str import value_to_str

def handle(df: pd.DataFrame, colIdx: int, rowIdx: int) -> str:
    '''
    Returns one cell of a dataframe as text, picked by column and row position.

    The row index counts as the first columns, as if the dataframe had been reset_index()-ed:
    with a single-level index, colIdx=0 gives the row label and colIdx=1 the first column.
    So on a clicked row like {key: "semiconductors", name: "Semiconductors"}, colIdx=0 gives
    "semiconductors". rowIdx counts rows from 0. Negative positions count from the end.

    The cell is converted to text: 410.2 gives "410.2", a timestamp gives ISO 8601 text such
    as "2024-09-30T00:00:00+00:00", and an empty cell (NaN) gives "". To get a number instead,
    use get_cell_as_float, whose column position doesn't count the row index.

    Args:
        df (pd.DataFrame): The dataframe to pick the cell from.
        colIdx (int): The column position, counting the row index levels first.
        rowIdx (int): The row position.

    Returns:
        str: The cell as text.

    Raises:
        IndexError: If colIdx or rowIdx is out of range.
    '''
    index_levels = df.index.nlevels
    col_count = index_levels + len(df.columns)
    if not -col_count <= colIdx < col_count:
        raise IndexError(f"colIdx {colIdx} is out of range for {col_count} columns, counting {index_levels} index level(s)")
    col = colIdx % col_count
    if col < index_levels:
        label = df.index[rowIdx]
        value = label[col] if isinstance(df.index, pd.MultiIndex) else label
    else:
        value = df.iloc[rowIdx, col - index_levels]
    return value_to_str(value)

input_fixtures = dict(
    df=pd.DataFrame({"name": ["Semiconductors"], "symbol": ["^YH31130020"], "market weight": [0.28258708]},
                    index=pd.Index(["semiconductors"], name="key")),
    colIdx=0,
    rowIdx=0
)
