import unittest
import pandas as pd
from brickutils.cast.series_to_ts import handle

class TestSeriesToTs(unittest.TestCase):
    def setUp(self):
        self.series = pd.Series(
            [1, 2, 3],
            index=pd.MultiIndex.from_tuples(
                [('2021-01-01', 'AAPL', 'open'), ('2021-01-01', 'AAPL', 'close'), ('2021-01-01', 'GOOG', 'open')],
                names=['timestamp', 'symbol', 'field']
            ),
            name='price'
        )
        self.timestamps_idx = 'timestamp'
        self.symbols_idx = 'symbol'
        self.fields_idx = 'field'

    def test_handle(self):
        result = handle(self.series, self.timestamps_idx, self.symbols_idx, self.fields_idx)
        expected = pd.Series([1, 2, 3], index=pd.MultiIndex.from_tuples(
            [(pd.Timestamp('2021-01-01'), 'AAPL', 'open'), (pd.Timestamp('2021-01-01'), 'AAPL', 'close'),
             (pd.Timestamp('2021-01-01'), 'GOOG', 'open')],
            names=['timestamp', 'id', 'field']))
        pd.testing.assert_series_equal(result, expected)

    def test_levels_in_another_order(self):
        series = self.series.reorder_levels(['symbol', 'field', 'timestamp'])
        result = handle(series, self.timestamps_idx, self.symbols_idx, self.fields_idx)
        self.assertEqual(list(result.index.names), ['timestamp', 'id', 'field'])
        self.assertEqual(result.xs(('AAPL', 'close'), level=['id', 'field']).tolist(), [2])

    def test_handle_with_existing_val_col(self):
        series = self.series.copy()
        series.index = series.index.set_names(['timestamp', 'symbol', '_'])
        result = handle(series, self.timestamps_idx, self.symbols_idx, '_')
        self.assertEqual(result.tolist(), [1, 2, 3])
        self.assertEqual(result.index.get_level_values('field').tolist(), ['open', 'close', 'open'])

    def test_input_not_changed(self):
        before = self.series.copy()
        handle(self.series, self.timestamps_idx, self.symbols_idx, self.fields_idx)
        pd.testing.assert_series_equal(self.series, before)
        self.assertEqual(self.series.name, 'price')
