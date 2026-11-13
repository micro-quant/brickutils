import pandas as pd
from brickutils.df.value_to_str import value_to_str

def handle(df: pd.DataFrame, colIdx: int) -> str:
    '''
    Returns the label of one column of a dataframe as text, picked by position.

    colIdx counts the value columns only (the row index isn't counted); negative positions
    count from the end. Labels are converted to text: a column labelled 2024 gives "2024",
    and a timestamp gives ISO 8601 text such as "2024-09-30T00:00:00+00:00".

    Args:
        df (pd.DataFrame): The dataframe whose column label to return.
        colIdx (int): The column position, not counting the row index.

    Returns:
        str: The column label as text.

    Raises:
        IndexError: If colIdx is out of range.
        ValueError: If the column labels have several levels (MultiIndex columns).
    '''
    if isinstance(df.columns, pd.MultiIndex):
        raise ValueError(f"select_col needs single-level column labels, but these have {df.columns.nlevels} levels")
    return value_to_str(df.columns[colIdx])

input_fixtures = dict(
    df=pd.DataFrame([[1]], index=['a'], columns=['x']),
    colIdx=0
)
