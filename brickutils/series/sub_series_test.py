import unittest
import pandas as pd
from .sub_series import handle as sub_series_handle
from ._sample import sample_ts

def utc(day):
    return pd.Timestamp(day, tz='UTC')

class TestSubSeries(unittest.TestCase):

    def test_handle_with_valid_indices(self):
        series = pd.Series([10, 20, 30, 40, 50])
        start = 1
        end = 4
        expected = pd.Series([20, 30, 40], index=[1, 2, 3])
        result = sub_series_handle(series, start, end)
        pd.testing.assert_series_equal(result, expected)

    def test_handle_with_no_start_index(self):
        series = pd.Series([10, 20, 30, 40, 50])
        start = None
        end = 3
        expected = pd.Series([10, 20, 30], index=[0, 1, 2])
        result = sub_series_handle(series, start, end)
        pd.testing.assert_series_equal(result, expected)

    def test_handle_with_no_end_index(self):
        series = pd.Series([10, 20, 30, 40, 50])
        start = 2
        end = None
        expected = pd.Series([30, 40, 50], index=[2, 3, 4])
        result = sub_series_handle(series, start, end)
        pd.testing.assert_series_equal(result, expected)

    def test_handle_with_no_indices(self):
        series = pd.Series([10, 20, 30, 40, 50])
        start = None
        end = None
        expected = pd.Series([10, 20, 30, 40, 50])
        result = sub_series_handle(series, start, end)
        pd.testing.assert_series_equal(result, expected)

    def test_handle_with_empty_series(self):
        series = pd.Series([])
        start = 1
        end = 3
        expected = pd.Series([])
        result = sub_series_handle(series, start, end)
        pd.testing.assert_series_equal(result, expected)

    def test_timeseries_keeps_timestamps_for_every_id(self):
        series = sample_ts()
        result = sub_series_handle(series, 1, 3)
        timestamps = result.index.get_level_values('timestamp')
        self.assertEqual(timestamps.unique().tolist(), [utc('2024-01-03'), utc('2024-01-04')])
        self.assertEqual(result.xs(('AAPL', 'close'), level=['id', 'field']).tolist(), [101.0, 102.0])
        self.assertEqual(result.xs(('MSFT', 'close'), level=['id', 'field']).tolist(), [201.0, 202.0])
        self.assertEqual(result.xs(('IBM', 'open'), level=['id', 'field']).tolist(), [300.5, 301.5])
        self.assertEqual(list(result.index.names), ['timestamp', 'id', 'field'])

    def test_timeseries_negative_start(self):
        result = sub_series_handle(sample_ts(), start=-1)
        self.assertEqual(result.index.get_level_values('timestamp').unique().tolist(), [utc('2024-01-05')])
        self.assertEqual(len(result), 3 * 2)

    def test_timeseries_positions_in_time_order(self):
        result = sub_series_handle(sample_ts().iloc[::-1], 0, 1)
        self.assertEqual(result.index.get_level_values('timestamp').unique().tolist(), [utc('2024-01-02')])
