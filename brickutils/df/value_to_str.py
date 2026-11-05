import datetime

import numpy as np
import pandas as pd


def value_to_str(value) -> str:
    '''
    Converts one dataframe label or cell value to text. A helper for the dataframe bricks, not a brick.

    - Text is returned unchanged.
    - Integers and booleans give their usual text: 2024 gives "2024", True gives "True".
    - Floats give the fewest digits that identify them. Dataframes travel between bricks with
      float32 precision, so a cell entered as 410.2 gives "410.2", not "410.20001220703125".
    - Timestamps and dates give ISO 8601 text, such as "2024-09-30T08:00:00+00:00" or "2024-09-30".
    - A missing value (None, NaN, NaT) gives an empty string.
    - Anything else gives str(value).

    Args:
        value: One label or cell value.

    Returns:
        str: The value as text.
    '''
    if value is None:
        return ''
    if isinstance(value, str):
        return value
    if pd.api.types.is_scalar(value) and pd.isna(value):
        return ''
    if isinstance(value, (bool, np.bool_)):
        return str(bool(value))
    if isinstance(value, (int, np.integer)):
        return str(int(value))
    if isinstance(value, (float, np.floating)):
        as_float32 = np.float32(value)
        if np.isfinite(as_float32) and float(as_float32) == float(value):
            # the shortest digits that identify the float32, written the way Python writes floats
            return str(float(str(as_float32)))
        return str(float(value))
    if isinstance(value, np.datetime64):
        value = pd.Timestamp(value)
    if isinstance(value, (datetime.datetime, datetime.date)):
        return value.isoformat()
    return str(value)
