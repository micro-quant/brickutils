import unittest
import numpy as np
import pandas as pd
from pandas.testing import assert_series_equal
from .align_ts_start import handle as align_ts_start_handle
from ._sample import sample_ts, worker_ts

class TestAlignTsStart(unittest.TestCase):

    def setUp(self):
        # Create a sample multi-indexed time series
        index = pd.MultiIndex.from_tuples(
            [(pd.Timestamp('2023-01-01'), 'A'), (pd.Timestamp('2023-01-02'), 'A'),
             (pd.Timestamp('2023-01-03'), 'A'),
             (pd.Timestamp('2023-01-02'), 'B'), (pd.Timestamp('2023-01-03'), 'B')],
            names=['timestamp', 'id']
        )
        self.series = pd.Series([1, 2, 3, 5, 6], index=index)

    def test_handle_with_aligned_start(self):
        expected_index = pd.MultiIndex.from_tuples(
            [(pd.Timestamp('2023-01-02'), 'A'), (pd.Timestamp('2023-01-03'), 'A'),
             (pd.Timestamp('2023-01-02'), 'B'), (pd.Timestamp('2023-01-03'), 'B')],
            names=['timestamp', 'id']
        )
        expected_series = pd.Series([2, 3, 5, 6], index=expected_index)
        result = align_ts_start_handle(self.series)
        assert_series_equal(result, expected_series)

    def test_handle_with_no_common_start(self):
        index = pd.MultiIndex.from_tuples(
            [(pd.Timestamp('2023-01-01'), 'A'), (pd.Timestamp('2023-01-02'), 'A'),
             (pd.Timestamp('2023-01-03'), 'A'), (pd.Timestamp('2023-01-04'), 'B'),
             (pd.Timestamp('2023-01-05'), 'B'), (pd.Timestamp('2023-01-06'), 'B')],
            names=['timestamp', 'id']
        )
        series = pd.Series([1, 2, 3, 4, 5, 6], index=index)
        expected_index = pd.MultiIndex.from_tuples(
            [(pd.Timestamp('2023-01-04'), 'B'), (pd.Timestamp('2023-01-05'), 'B'),
             (pd.Timestamp('2023-01-06'), 'B')],
            names=['timestamp', 'id']
        )
        expected_series = pd.Series([4, 5, 6], index=expected_index)
        result = align_ts_start_handle(series)
        assert_series_equal(result, expected_series)

    def test_handle_with_empty_series(self):
        series = pd.Series([], dtype=int, index=pd.MultiIndex.from_tuples([], names=['timestamp', 'id']))
        expected_series = pd.Series([], dtype=int, index=pd.MultiIndex.from_tuples([], names=['timestamp', 'id']))
        result = align_ts_start_handle(series)
        assert_series_equal(result, expected_series, check_index_type=False)

    def test_worker_timeseries_drops_leading_padding(self):
        # MSFT starts on 2024-01-03; the worker pads its 2024-01-02 rows with NaN
        series = sample_ts()
        result = align_ts_start_handle(series)
        expected = series[series.index.get_level_values('timestamp') >= pd.Timestamp('2024-01-03', tz='UTC')]
        assert_series_equal(result, expected)
        self.assertFalse(result.isna().any())
        self.assertEqual(result.xs(('MSFT', 'close'), level=['id', 'field']).tolist(), [201.0, 202.0, 203.0])
        self.assertEqual(result.xs(('AAPL', 'open'), level=['id', 'field']).tolist(), [100.5, 101.5, 102.5])

    def test_unsorted_input(self):
        series = sample_ts().iloc[::-1]
        result = align_ts_start_handle(series)
        self.assertEqual(len(result), 3 * 3 * 2)
        assert_series_equal(result.sort_index(), align_ts_start_handle(sample_ts()).sort_index())

    def test_latest_start_over_fields(self):
        # AAPL's open starts last, so every id and field starts there
        nan = np.nan
        series = worker_ts({('AAPL', 'close'): [1.0, 2.0, 3.0], ('AAPL', 'open'): [nan, nan, 3.5],
                            ('MSFT', 'close'): [10.0, 20.0, 30.0]},
                           ['2024-01-02', '2024-01-03', '2024-01-04'])
        result = align_ts_start_handle(series)
        self.assertEqual(result.index.get_level_values('timestamp').unique().tolist(),
                         [pd.Timestamp('2024-01-04', tz='UTC')])

    def test_series_without_values_ignored(self):
        nan = np.nan
        series = worker_ts({'AAPL': [1.0, 2.0, 3.0], 'MSFT': [nan, 20.0, 30.0], 'IBM': [nan, nan, nan]},
                           ['2024-01-02', '2024-01-03', '2024-01-04'])
        result = align_ts_start_handle(series)
        self.assertEqual(result.index.get_level_values('timestamp').unique().tolist(),
                         [pd.Timestamp('2024-01-03', tz='UTC'), pd.Timestamp('2024-01-04', tz='UTC')])

    def test_other_level_names_use_first_level(self):
        series = sample_ts().rename_axis(['timestamps', 'symbols', 'fields'])
        result = align_ts_start_handle(series)
        self.assertEqual(list(result.index.names), ['timestamps', 'symbols', 'fields'])
        self.assertEqual(len(result), 3 * 3 * 2)

    def test_input_not_changed(self):
        series = sample_ts()
        align_ts_start_handle(series)
        assert_series_equal(series, sample_ts())
