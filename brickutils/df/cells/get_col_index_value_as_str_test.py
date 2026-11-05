import unittest
import pandas as pd
from brickutils.df.cells.get_col_index_value_as_str import handle, input_fixtures
from brickutils.df._frames_for_tests import selected_rows, as_delivered


class TestGetColIndexValueAsStr(unittest.TestCase):
    def setUp(self):
        self.df = input_fixtures['df']
        self.col_idx = input_fixtures['col_idx']

    def test_handle(self):
        self.assertEqual(handle(self.df, self.col_idx), 'value')

    def test_handle_negative_col_idx(self):
        self.assertEqual(handle(self.df, -1), 'value')

    def test_handle_invalid_col_idx(self):
        with self.assertRaises(IndexError):
            handle(self.df, 3)

    def test_selected_cell_per_ticker(self):
        # one cell per ticker from a widget selection; the ragged ticker's cell is NaN padding
        rows = selected_rows()
        for position, ticker in [(3, 'AAPL'), (4, 'MSFT'), (5, 'VOD.L')]:
            cell = rows[['Close']].iloc[[position]]
            self.assertEqual(rows.index[position][1], ticker)
            self.assertEqual(handle(cell, 0), 'Close')

    def test_integer_column_label(self):
        result = handle(pd.DataFrame(as_delivered([410.2]), index=['MSFT'], columns=[2024]), 0)
        self.assertIsInstance(result, str)
        self.assertEqual(result, '2024')

    def test_timestamp_column_label(self):
        df = pd.DataFrame([[1.5]], index=['MSFT'], columns=pd.Index([pd.Timestamp('2024-09-30', tz='UTC')], dtype=object))
        self.assertEqual(handle(df, 0), '2024-09-30T00:00:00+00:00')

    def test_multi_index_columns_pick_a_level(self):
        df = pd.DataFrame([[1.5]], index=['row'], columns=pd.MultiIndex.from_tuples([('MSFT', 'close')]))
        self.assertEqual(handle(df, 0), 'MSFT')
        self.assertEqual(handle(df, 1), 'close')
        with self.assertRaises(IndexError):
            handle(df, 2)

    def test_handle_single_column(self):
        # a frame with no columns left isn't a cell
        single_col_df = pd.DataFrame({"value": [123]}).set_index("value")
        with self.assertRaisesRegex(ValueError, "expected a cell"):
            handle(single_col_df, 0)

    def test_handle_several_rows(self):
        with self.assertRaisesRegex(ValueError, "expected a cell, but found 6 rows"):
            handle(selected_rows()[['Close']], 0)

    def test_handle_empty_dataframe(self):
        with self.assertRaisesRegex(ValueError, "expected a cell"):
            handle(pd.DataFrame(), self.col_idx)
