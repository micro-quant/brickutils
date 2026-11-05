import math

def handle(x:float) -> int:
    '''
    Converts a float to an int by dropping its fractional part (truncating toward zero).

    For example 2.7 gives 2 and -2.7 gives -2; it doesn't round.

    Args:
        x (float): The float value to convert. It must be a finite number: NaN or infinity
            raises a ValueError.

    Returns:
        int: The integer part of `x`.
    '''
    if not math.isfinite(x):
        raise ValueError(f'Cannot convert {x} to an integer.')
    return int(x)


input_fixtures = dict(x=2.7)
