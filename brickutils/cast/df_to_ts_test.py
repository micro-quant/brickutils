import unittest

import pandas as pd
from brickutils.cast.df_to_ts import handle
from brickutils.series.align_ts_start import handle as align_ts_start

class TestDfToTs(unittest.TestCase):

    def setUp(self):
        self.df = pd.DataFrame({
            'timestamps': ['2021-01-01', '2021-01-01', '2021-01-02'],
            'symbols': ['AAPL', 'GOOG', 'AAPL'],
            'fields': ['open', 'open', 'close'],
            'values': [132.43, 1725.60, 129.41]
        })

    def test_df_to_ts_basic(self):
        result = handle(self.df, 'timestamps', 'symbols', 'fields', 'values')

        expected_index = pd.MultiIndex.from_tuples(
            [(pd.Timestamp('2021-01-01'), 'AAPL', 'open'), (pd.Timestamp('2021-01-01'), 'GOOG', 'open'),
             (pd.Timestamp('2021-01-02'), 'AAPL', 'close')],
            names=['timestamp', 'id', 'field']
        )
        expected_series = pd.Series([132.43, 1725.60, 129.41], index=expected_index)

        pd.testing.assert_series_equal(result, expected_series)

    def test_input_not_changed(self):
        before = self.df.copy()
        handle(self.df, 'timestamps', 'symbols', 'fields', 'values')
        pd.testing.assert_frame_equal(self.df, before)

    def test_index_columns_and_utc_timestamps(self):
        df = pd.DataFrame({
            'date': [pd.Timestamp('2024-01-02', tz='UTC'), pd.Timestamp('2024-01-03', tz='UTC')],
            'ticker': ['MSFT', 'MSFT'],
            'field': ['close', 'close'],
            'price': [370.5, 370.75],
        }).set_index('date')
        result = handle(df, 'date', 'ticker', 'field', 'price')
        self.assertEqual(result.index.get_level_values('timestamp').tolist(),
                         [pd.Timestamp('2024-01-02', tz='UTC'), pd.Timestamp('2024-01-03', tz='UTC')])
        self.assertEqual(result.tolist(), [370.5, 370.75])

    def test_offsets_across_a_clock_change(self):
        # A local export writes each time with its offset, which changes when the clocks go forward
        df = pd.DataFrame({
            'time': ['2024-03-31T01:00:00+01:00', '2024-03-31T03:00:00+02:00'],
            'meter': ['M1', 'M1'],
            'field': ['kwh', 'kwh'],
            'value': [1.0, 2.0],
        })
        result = handle(df, 'time', 'meter', 'field', 'value')
        self.assertEqual(list(result.index.get_level_values('timestamp')),
                         [pd.Timestamp('2024-03-31T00:00:00Z'), pd.Timestamp('2024-03-31T01:00:00Z')])
        self.assertEqual(result.tolist(), [1.0, 2.0])

    def test_duplicate_rows(self):
        df = pd.concat([self.df, self.df.iloc[:1]])
        with self.assertRaises(ValueError):
            handle(df, 'timestamps', 'symbols', 'fields', 'values')

    def test_output_works_with_timeseries_bricks(self):
        result = align_ts_start(handle(self.df, 'timestamps', 'symbols', 'fields', 'values'))
        self.assertEqual(result.index.get_level_values('timestamp').unique().tolist(),
                         [pd.Timestamp('2021-01-02')])
