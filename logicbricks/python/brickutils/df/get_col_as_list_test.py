import math
import unittest
import pandas as pd
from .get_col_as_list import handle, input_fixtures
from ._frames_for_tests import selected_rows

class TestGetColAsList(unittest.TestCase):
    def setUp(self):
        self.df = input_fixtures['df']
        self.colId = input_fixtures['colId']

    def test_handle(self):
        result = handle(self.df, self.colId)
        self.assertEqual(result, [1, 2, 3])

    def test_handle_invalid_colId(self):
        with self.assertRaises(KeyError):
            handle(self.df, 'invalid_col')

    def test_handle_empty_dataframe(self):
        empty_df = pd.DataFrame()
        with self.assertRaises(KeyError):
            handle(empty_df, self.colId)

    def test_handle_different_col(self):
        result = handle(self.df, 'b')
        self.assertEqual(result, [4, 5, 6])

    def test_selected_rows_column_per_ticker(self):
        # MSFT is ragged: its close on the second date is NaN padding
        rows = selected_rows()
        closes = handle(rows, 'Close')
        tickers = handle(rows, 'Ticker')
        self.assertEqual(tickers, ['AAPL', 'MSFT', 'VOD.L', 'AAPL', 'MSFT', 'VOD.L'])
        by_ticker = {}
        for ticker, close in zip(tickers, closes):
            by_ticker.setdefault(ticker, []).append(close)
        self.assertAlmostEqual(by_ticker['AAPL'][1], 233.0, places=4)
        self.assertAlmostEqual(by_ticker['VOD.L'][1], 73.1, places=4)
        self.assertTrue(math.isnan(by_ticker['MSFT'][1]))
        self.assertTrue(all(isinstance(x, float) for x in closes))

    def test_index_level_by_name(self):
        dates = handle(selected_rows(), 'Date')
        self.assertEqual(dates[0], pd.Timestamp('2024-09-27', tz='UTC'))
        self.assertTrue(all(isinstance(x, pd.Timestamp) for x in dates))

    def test_unnamed_index_is_called_index(self):
        self.assertEqual(handle(pd.DataFrame({'a': [1.5]}, index=['x']), 'index'), ['x'])

    def test_does_not_change_its_input(self):
        rows = selected_rows()
        before = rows.copy()
        handle(rows, 'Ticker')
        pd.testing.assert_frame_equal(rows, before)
