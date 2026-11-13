import unittest
import pandas as pd
from brickutils.cast.series_to_df import handle
from brickutils.series._sample import sample_ts

class TestSeriesToDf(unittest.TestCase):
   def setUp(self):
      self.series = pd.Series(
         [1, 2, 3, 4],
         index=pd.MultiIndex.from_tuples(
            [('2021-01-01', 'AAPL', 'open'), ('2021-01-01', 'AAPL', 'close'),
             ('2021-01-02', 'AAPL', 'open'), ('2021-01-02', 'AAPL', 'close')],
            names=['date', 'symbol', 'field']
         )
      )

   def test_handle_no_levels(self):
      result = handle(self.series)
      expected = self.series.unstack()
      pd.testing.assert_frame_equal(result, expected)

   def test_handle_single_level(self):
      result = handle(self.series, levels=[2])
      expected = self.series.unstack(level=2)
      pd.testing.assert_frame_equal(result, expected)

   def test_handle_multiple_levels(self):
      result = handle(self.series, levels=[0, 2])
      expected = self.series.unstack(level=[0, 2])
      pd.testing.assert_frame_equal(result, expected)

   def test_handle_empty_series(self):
      empty_series = pd.Series(dtype=float)
      result = handle(empty_series)
      self.assertEqual(result.shape, (0, 1))
      self.assertEqual(list(result.columns), ['value'])

   def test_handle_single_index(self):
      series = pd.Series([1.0, 2.0], index=['a', 'b'])
      expected = pd.DataFrame({'value': [1.0, 2.0]}, index=['a', 'b'])
      pd.testing.assert_frame_equal(handle(series), expected)
      named = handle(series.rename('price'))
      self.assertEqual(list(named.columns), ['price'])

   def test_handle_invalid_level(self):
      with self.assertRaises(IndexError):
         handle(self.series, levels=[3])

   def test_handle_timeseries(self):
      ts = sample_ts()
      result = handle(ts)
      self.assertEqual(list(result.columns), ['close', 'open'])
      self.assertEqual(list(result.index.names), ['timestamp', 'id'])
      self.assertEqual(result.xs('AAPL', level='id')['close'].tolist(), [100.0, 101.0, 102.0, 103.0])
      msft = result.xs('MSFT', level='id')['open']
      self.assertTrue(pd.isna(msft.iloc[0]))
      self.assertEqual(msft.iloc[1:].tolist(), [200.5, 201.5, 202.5])
      pd.testing.assert_series_equal(ts, sample_ts())

   def test_handle_timeseries_ids_and_fields_as_columns(self):
      result = handle(sample_ts(), levels=[1, 2])
      self.assertEqual(len(result), 4)
      self.assertEqual(result[('IBM', 'close')].tolist(), [300.0, 301.0, 302.0, 303.0])
