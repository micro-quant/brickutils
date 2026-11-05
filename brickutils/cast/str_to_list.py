from typing import List

def handle(a:str, b:str) -> List[str]:
    '''
    Puts two strings into a list, in order: "AAPL" and "MSFT" give ["AAPL", "MSFT"].

    Use it, for example, to pass two tickers to a brick that takes a list.

    Args:
        a (str): The first string.
        b (str): The second string.

    Returns:
        List[str]: The list [a, b].
    '''
    return [a,b]


input_fixtures = dict(a='AAPL', b='MSFT')
