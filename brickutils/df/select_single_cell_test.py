import unittest
import pandas as pd
from .select_single_cell import handle as select_single_cell_handle, input_fixtures
from ._frames_for_tests import selected_rows, clicked_row


class TestSelectSingleCell(unittest.TestCase):

    def test_fixture(self):
        self.assertEqual(select_single_cell_handle(**input_fixtures), 'semiconductors')

    def test_handle_with_single_cell(self):
        df = pd.DataFrame([[1]], index=['a'], columns=['x'])
        colIdx = 0
        rowIdx = 0
        expected = 'a'
        result = select_single_cell_handle(df, colIdx, rowIdx)
        self.assertEqual(result, expected)

    def test_handle_with_multiple_cells(self):
        df = pd.DataFrame([[1, 2], [3, 4]], index=['a', 'b'], columns=['x', 'y'])
        colIdx = 1
        rowIdx = 0
        expected = '1'
        result = select_single_cell_handle(df, colIdx, rowIdx)
        self.assertEqual(result, expected)

    def test_handle_with_non_zero_index(self):
        df = pd.DataFrame([[1, 2], [3, 4]], index=['a', 'b'], columns=['x', 'y'])
        colIdx = 0
        rowIdx = 1
        expected = 'b'
        result = select_single_cell_handle(df, colIdx, rowIdx)
        self.assertEqual(result, expected)

    def test_handle_with_string_values(self):
        df = pd.DataFrame([['a', 'b'], ['c', 'd']], index=[0, 1], columns=['x', 'y'])
        colIdx = 1
        rowIdx = 1
        expected = 'c'
        result = select_single_cell_handle(df, colIdx, rowIdx)
        self.assertEqual(result, expected)

    def test_clicked_row_as_in_dagboard_84(self):
        # stored dagboard 84 wires colIdx=0, rowIdx=0 into a string input and needs the row label
        row = clicked_row()
        self.assertEqual(select_single_cell_handle(row, 0, 0), 'semiconductors')
        self.assertEqual(select_single_cell_handle(row, 1, 0), 'Semiconductors')
        self.assertEqual(select_single_cell_handle(row, 3, 0), '0.28258708')

    def test_numeric_cells_are_text(self):
        df = pd.DataFrame({"close": [190.5, 410.2]}, index=["AAPL", "MSFT"])
        result = select_single_cell_handle(df, 1, 1)
        self.assertIsInstance(result, str)
        self.assertEqual(result, '410.2')

    def test_selected_rows_per_ticker(self):
        # (Date, Ticker) index counts as columns 0 and 1; MSFT is NaN padding on the second date
        rows = selected_rows()
        self.assertEqual(select_single_cell_handle(rows, 0, 3), '2024-09-30T00:00:00+00:00')
        self.assertEqual(select_single_cell_handle(rows, 1, 3), 'AAPL')
        expected = {'AAPL': '233.0', 'MSFT': '', 'VOD.L': '73.1'}
        for position in (3, 4, 5):
            ticker = select_single_cell_handle(rows, 1, position)
            self.assertEqual(select_single_cell_handle(rows, 2, position), expected[ticker])
        self.assertEqual(select_single_cell_handle(rows, -1, 0), '34000000.0')

    def test_negative_row(self):
        df = pd.DataFrame({"close": [1.5, 2.5]}, index=["a", "b"])
        self.assertEqual(select_single_cell_handle(df, 1, -1), '2.5')
        self.assertEqual(select_single_cell_handle(df, 0, -1), 'b')

    def test_integer_labels(self):
        df = pd.DataFrame([[1.5]], index=[7], columns=[2024])
        self.assertEqual(select_single_cell_handle(df, 0, 0), '7')
        self.assertEqual(select_single_cell_handle(df, 1, 0), '1.5')

    def test_does_not_change_its_input(self):
        rows = selected_rows()
        before = rows.copy()
        select_single_cell_handle(rows, 2, 0)
        pd.testing.assert_frame_equal(rows, before)

    def test_handle_with_out_of_bounds_index(self):
        df = pd.DataFrame([[1, 2], [3, 4]], index=['a', 'b'], columns=['x', 'y'])
        colIdx = 3
        rowIdx = 0
        with self.assertRaises(IndexError):
            select_single_cell_handle(df, colIdx, rowIdx)
        with self.assertRaises(IndexError):
            select_single_cell_handle(df, -4, rowIdx)
        with self.assertRaises(IndexError):
            select_single_cell_handle(df, 1, 2)
        with self.assertRaises(IndexError):
            select_single_cell_handle(df, 0, 2)
