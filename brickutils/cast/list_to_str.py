from typing import List

def handle(a: List[str], separator: str = ', ') -> str:
    '''
    Joins a list of strings into one string, such as ["AAPL", "MSFT"] into "AAPL, MSFT".

    Items that aren't strings are converted with str(). An empty list gives an empty string.

    Args:
        a (List[str]): The strings to join, in order.
        separator (str, optional): The text put between items. Defaults to ", ".

    Returns:
        str: The items joined by the separator.
    '''
    return separator.join(str(x) for x in a)


input_fixtures = dict(a=['AAPL', 'MSFT'])
