import pandas
from brickutils.series._sample import sample_ts

def handle(series:pandas.Series, levels:list[int]=None) -> pandas.DataFrame:
   '''
   Converts a pandas Series to a DataFrame by moving index levels into the columns (unstacking).

   For a (timestamp, id, field) timeseries, the default gives one row per timestamp and id and
   one column per field; levels=[1, 2] gives one row per timestamp and one column per id and
   field. A Series with a single index becomes a one-column DataFrame, the column named after
   the Series, or "value" when it has no name.

   Args:
      series (pandas.Series): The Series to convert.
      levels (list[int], optional): The positions of the index levels to move into the columns,
         counting from 0. Defaults to the last level.

   Returns:
      pandas.DataFrame: The resulting DataFrame, with NaN where a row and column have no value.
   '''
   if series.index.nlevels == 1 and levels is None:
      return series.to_frame(name='value' if series.name is None else series.name)
   if levels is None:
      return series.unstack()
   return series.unstack(level=levels)


input_fixtures = dict(series=sample_ts())
