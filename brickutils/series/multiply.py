import pandas as pd
from brickutils.series._sample import sample_ts

def handle(s: pd.Series, multiplier: float) -> pd.Series:
    '''
    Multiplies every value of a series by a number, such as 100 to turn fractions into percent.

    Missing values (NaN) stay missing.

    Args:
        s (pd.Series): The series to multiply, such as a timeseries.
        multiplier (float): The number to multiply each value by.

    Returns:
        pd.Series: A new series with the same index and each value multiplied by `multiplier`.
    '''
    return s*multiplier


input_fixtures = dict(s=sample_ts(), multiplier=2.0)
