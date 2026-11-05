import pandas as pd
from brickutils.df.cells.validate_is_cell import validate_is_cell
from brickutils.df.value_to_str import value_to_str

def handle(df: pd.DataFrame, col_idx: int) -> str:
    '''
    Returns the column label of a single-cell dataframe as text.

    The dataframe must have one row and one column, such as a cell selected in a table widget.
    When the column label has several levels (MultiIndex columns), col_idx picks the level;
    otherwise col_idx must be 0. Negative positions count from the last level.

    Labels that aren't text are converted: a column labelled 2024 gives "2024", and a timestamp
    gives ISO 8601 text such as "2024-09-30T00:00:00+00:00".

    Args:
        df (pd.DataFrame): A dataframe with exactly one row and one column.
        col_idx (int): The level of the column label to return; 0 for single-level columns.

    Returns:
        str: The column label (or the chosen level of it) as text.

    Raises:
        ValueError: If the dataframe isn't a single cell.
        IndexError: If col_idx is out of range for the levels of the column label.
    '''
    validate_is_cell(df)
    label = df.columns[0]
    if isinstance(df.columns, pd.MultiIndex):
        value = label[col_idx]
    elif col_idx in (0, -1):
        value = label
    else:
        raise IndexError(f"index out of range, single-level columns can only be accessed at col_idx = 0, not {col_idx}")
    return value_to_str(value)

input_fixtures = dict(df = pd.DataFrame({"id":["id-1"], "id2":["id-2"], "value":[123]}).set_index(["id", "id2"]), col_idx=0)
