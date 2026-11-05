from typing import List

def handle(x:List[str], y:List[str]) -> List[str]:
    """
    Joins two lists of strings into one: the items of `x`, then the items of `y`.

    Duplicates are kept. For example ["AAPL", "MSFT"] and ["IBM"] give ["AAPL", "MSFT", "IBM"].

    Args:
        x (List[str]): The first list of strings.
        y (List[str]): The second list of strings.

    Returns:
        List[str]: A new list with all the items of `x` followed by all the items of `y`.
    """
    return x + y


input_fixtures = dict(x=['AAPL', 'MSFT'], y=['IBM'])
