import pandas as pd

def handle(df: pd.DataFrame, colId: str) -> list:
    '''
    Returns one column of a dataframe as a list, picked by name.

    colId can also name a level of the row index, such as "Ticker" in a (Date, Ticker) index;
    an unnamed single-level index is called "index". The items keep the column's type
    (numbers, text or timestamps), so the list can feed any list input; empty number cells
    are NaN.

    Args:
        df (pd.DataFrame): The dataframe to read the column from.
        colId (str): The name of a column, or of a row index level.

    Returns:
        list: The values of the column, from the first row to the last.

    Raises:
        KeyError: If no column or index level has that name.
    '''
    return df.reset_index()[colId].tolist()

input_fixtures = dict(df=pd.DataFrame({'a': [1, 2, 3], 'b': [4, 5, 6]}), colId='a')
