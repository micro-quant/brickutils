import unittest
import numpy as np
import pandas as pd
from pandas.testing import assert_series_equal
from .apply_lag import handle as apply_lag_handle
from ._sample import sample_ts, worker_ts

def utc(day):
    return pd.Timestamp(day, tz='UTC')

class TestApplyLag(unittest.TestCase):

    def setUp(self):
        # Create a sample multi-indexed time series
        index = pd.MultiIndex.from_tuples(
            [(pd.Timestamp('2023-01-01'), 'A'), (pd.Timestamp('2023-01-02'), 'A'),
             (pd.Timestamp('2023-01-03'), 'A'), (pd.Timestamp('2023-01-01'), 'B'),
             (pd.Timestamp('2023-01-02'), 'B'), (pd.Timestamp('2023-01-03'), 'B')],
            names=['timestamp', 'id']
        )
        self.series = pd.Series([1, 2, 3, 4, 5, 6], index=index)

    def test_handle_with_lag_1(self):
        lag = 1
        expected_index = pd.MultiIndex.from_tuples(
            [(pd.Timestamp('2023-01-02'), 'A'), (pd.Timestamp('2023-01-03'), 'A'),
             (pd.Timestamp('2023-01-02'), 'B'), (pd.Timestamp('2023-01-03'), 'B')],
            names=['timestamp', 'id']
        )
        expected_series = pd.Series([1, 2, 4, 5], index=expected_index)
        result = apply_lag_handle(self.series, lag)
        assert_series_equal(result, expected_series)

    def test_handle_with_lag_2(self):
        lag = 2
        expected_index = pd.MultiIndex.from_tuples(
            [(pd.Timestamp('2023-01-03'), 'A'), (pd.Timestamp('2023-01-03'), 'B')],
            names=['timestamp', 'id']
        )
        expected_series = pd.Series([1, 4], index=expected_index)
        result = apply_lag_handle(self.series, lag)
        assert_series_equal(result, expected_series)

    def test_handle_with_lag_0(self):
        lag = 0
        expected_series = self.series
        result = apply_lag_handle(self.series, lag)
        assert_series_equal(result, expected_series)
        self.assertIsNot(result, self.series)

    def test_handle_with_lag_greater_than_length(self):
        lag = 4
        # int64, as the brick returns: dtype=int is int32 in Pyodide (wasm32)
        expected_series = pd.Series([], dtype='int64', index=pd.MultiIndex.from_tuples([], names=['timestamp', 'id']))
        result = apply_lag_handle(self.series, lag)
        assert_series_equal(result, expected_series, check_index_type=False)

    def test_handle_with_non_datetime_index(self):
        series = pd.Series([1, 2, 3], index=pd.MultiIndex.from_tuples(
            [(1, 'A'), (2, 'A'), (3, 'A')], names=['timestamp', 'id']))
        with self.assertRaises(ValueError):
            apply_lag_handle(series, 1)

    def test_worker_timeseries_shifts_each_id_and_field(self):
        result = apply_lag_handle(sample_ts(), 1)
        self.assertEqual(list(result.index.names), ['timestamp', 'id', 'field'])
        self.assertEqual(result.index.get_level_values('timestamp').unique().tolist(),
                         [utc('2024-01-03'), utc('2024-01-04'), utc('2024-01-05')])
        # Each value is the same id and field one timestamp earlier
        self.assertEqual(result.xs(('AAPL', 'close'), level=['id', 'field']).tolist(), [100.0, 101.0, 102.0])
        self.assertEqual(result.xs(('AAPL', 'open'), level=['id', 'field']).tolist(), [99.5, 100.5, 101.5])
        self.assertEqual(result.xs(('IBM', 'close'), level=['id', 'field']).tolist(), [300.0, 301.0, 302.0])
        # MSFT starts a day late: its first lagged value is the padding NaN
        msft = result.xs(('MSFT', 'close'), level=['id', 'field'])
        self.assertTrue(np.isnan(msft.iloc[0]))
        self.assertEqual(msft.iloc[1:].tolist(), [201.0, 202.0])

    def test_negative_lag_leads(self):
        result = apply_lag_handle(sample_ts(), -1)
        self.assertEqual(result.index.get_level_values('timestamp').unique().tolist(),
                         [utc('2024-01-02'), utc('2024-01-03'), utc('2024-01-04')])
        self.assertEqual(result.xs(('AAPL', 'close'), level=['id', 'field']).tolist(), [101.0, 102.0, 103.0])
        self.assertEqual(result.xs(('MSFT', 'open'), level=['id', 'field']).tolist(), [200.5, 201.5, 202.5])

    def test_two_level_timeseries(self):
        series = worker_ts({'AAPL': [1.0, 2.0, 3.0], 'MSFT': [np.nan, 20.0, 30.0]},
                           ['2024-01-02', '2024-01-03', '2024-01-04'])
        result = apply_lag_handle(series, 1)
        expected = worker_ts({'AAPL': [1.0, 2.0], 'MSFT': [np.nan, 20.0]}, ['2024-01-03', '2024-01-04'])
        assert_series_equal(result, expected)

    def test_unsorted_input_shifts_in_time_order(self):
        series = sample_ts()
        expected = apply_lag_handle(series, 1)
        result = apply_lag_handle(series.iloc[::-1], 1)
        assert_series_equal(result.sort_index(), expected.sort_index())

    def test_timestamp_level_found_by_name(self):
        series = sample_ts().reorder_levels(['id', 'field', 'timestamp'])
        result = apply_lag_handle(series, 1)
        self.assertEqual(list(result.index.names), ['id', 'field', 'timestamp'])
        self.assertEqual(result.xs(('AAPL', 'close'), level=['id', 'field']).tolist(), [100.0, 101.0, 102.0])

    def test_single_level_datetime_index(self):
        series = pd.Series([1.0, 2.0, 3.0], index=pd.date_range('2024-01-01', periods=3, tz='UTC'))
        result = apply_lag_handle(series, 1)
        assert_series_equal(result, pd.Series([1.0, 2.0], index=series.index[1:]), check_freq=False)

    def test_input_not_changed(self):
        series = sample_ts()
        apply_lag_handle(series, 2)
        assert_series_equal(series, sample_ts())
