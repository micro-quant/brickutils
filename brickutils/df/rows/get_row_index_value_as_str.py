from brickutils.df.rows.validate_is_row import validate_is_row
from brickutils.df.value_to_str import value_to_str
import pandas as pd

def handle(df: pd.DataFrame, row_index_idx: int) -> str:
    '''
    Returns the row label of a single-row dataframe as text.

    The dataframe must have one row, with any number of columns, such as a row selected in a
    table widget. When the row label has several levels (MultiIndex), row_index_idx picks the
    level: with a (Date, Ticker) index, 0 gives the date and 1 the ticker. With a single-level
    index, row_index_idx must be 0. Negative positions count from the last level.

    Labels that aren't text are converted: 7 gives "7", and a timestamp gives ISO 8601 text
    such as "2024-09-30T00:00:00+00:00".

    Args:
        df (pd.DataFrame): A dataframe with exactly one row.
        row_index_idx (int): The level of the row label to return; 0 for a single-level index.

    Returns:
        str: The row label (or the chosen level of it) as text.

    Raises:
        ValueError: If the dataframe doesn't have exactly one row.
        IndexError: If row_index_idx is out of range for the levels of the row label.
    '''
    validate_is_row(df)
    label = df.index[0]
    if isinstance(df.index, pd.MultiIndex):
        value = label[row_index_idx]
    elif row_index_idx in (0, -1):
        value = label
    else:
        raise IndexError(f"index out of range, a single-index dataframe can only be accessed at row_index_idx = 0, not {row_index_idx}")
    return value_to_str(value)

input_fixtures = dict(df = pd.DataFrame({"id":["id-1"], "id2":["id-2"], "value":[123]}).set_index(["id", "id2"]), row_index_idx=0)
