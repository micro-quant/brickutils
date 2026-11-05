def handle(x:int) -> float:
    '''
    Converts an int to a float with the same value, such as 3 to 3.0.

    Args:
        x (int): The int value to convert.

    Returns:
        float: `x` as a float.
    '''
    return float(x)


input_fixtures = dict(x=3)
