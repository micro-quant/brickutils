import unittest
import pandas as pd
from .select_col import handle as select_col_handle, input_fixtures
from ._frames_for_tests import selected_rows

class TestSelectCol(unittest.TestCase):

    def test_fixture(self):
        self.assertEqual(select_col_handle(**input_fixtures), 'x')

    def test_handle_with_single_column(self):
        df = pd.DataFrame([[1]], index=['a'], columns=['x'])
        colIdx = 0
        expected = 'x'
        result = select_col_handle(df, colIdx)
        self.assertEqual(result, expected)

    def test_handle_with_multiple_columns(self):
        df = pd.DataFrame([[1, 2], [3, 4]], index=['a', 'b'], columns=['x', 'y'])
        colIdx = 1
        expected = 'y'
        result = select_col_handle(df, colIdx)
        self.assertEqual(result, expected)

    def test_handle_with_non_zero_index(self):
        df = pd.DataFrame([[1, 2], [3, 4]], index=['a', 'b'], columns=['x', 'y'])
        colIdx = 0
        expected = 'x'
        result = select_col_handle(df, colIdx)
        self.assertEqual(result, expected)

    def test_handle_with_string_column_names(self):
        df = pd.DataFrame([[1, 2], [3, 4]], index=['a', 'b'], columns=['first', 'second'])
        colIdx = 1
        expected = 'second'
        result = select_col_handle(df, colIdx)
        self.assertEqual(result, expected)

    def test_selected_rows(self):
        # the row index isn't counted, whatever its levels
        rows = selected_rows()
        self.assertEqual(select_col_handle(rows, 0), 'Close')
        self.assertEqual(select_col_handle(rows, -1), 'Volume')

    def test_integer_column_label(self):
        result = select_col_handle(pd.DataFrame([[1.0]], columns=[2024]), 0)
        self.assertIsInstance(result, str)
        self.assertEqual(result, '2024')

    def test_timestamp_column_label(self):
        df = pd.DataFrame([[1.0]], columns=pd.Index([pd.Timestamp('2024-09-30', tz='UTC')], dtype=object))
        self.assertEqual(select_col_handle(df, 0), '2024-09-30T00:00:00+00:00')

    def test_multi_index_columns_raise(self):
        df = pd.DataFrame([[1.0]], columns=pd.MultiIndex.from_tuples([('MSFT', 'close')]))
        with self.assertRaisesRegex(ValueError, "single-level column labels"):
            select_col_handle(df, 0)

    def test_handle_with_out_of_bounds_index(self):
        df = pd.DataFrame([[1, 2], [3, 4]], index=['a', 'b'], columns=['x', 'y'])
        colIdx = 2
        with self.assertRaises(IndexError):
            select_col_handle(df, colIdx)
