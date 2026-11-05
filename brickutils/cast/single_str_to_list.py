from typing import List

def handle(a:str) -> List[str]:
    '''
    Puts one string into a list: "AAPL" gives ["AAPL"].

    Use it, for example, to pass one ticker to a brick that takes a list.

    Args:
        a (str): The string.

    Returns:
        List[str]: The list [a].
    '''
    return [a]


input_fixtures = dict(a='AAPL')
