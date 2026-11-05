import unittest
import pandas as pd
from brickutils.df.cells import validate_is_cell as module
from brickutils.df.cells.validate_is_cell import validate_is_cell
from brickutils.df._frames_for_tests import selected_rows


class TestValidateIsCell(unittest.TestCase):
    def test_is_not_a_brick(self):
        self.assertFalse(hasattr(module, "handle"))

    def test_single_cell(self):
        self.assertTrue(validate_is_cell(pd.DataFrame({"IVV": [0.82]}, index=pd.Index(["MSFT"], name="id"))))

    def test_single_cell_with_multi_index_rows(self):
        cell = selected_rows()[["Close"]].iloc[[4]]
        self.assertTrue(validate_is_cell(cell))

    def test_too_many_rows(self):
        with self.assertRaisesRegex(ValueError, "expected a cell, but found 6 rows"):
            validate_is_cell(selected_rows()[["Close"]])

    def test_too_many_columns(self):
        with self.assertRaisesRegex(ValueError, "expected a cell, but found 2 columns"):
            validate_is_cell(selected_rows().iloc[[0]])

    def test_no_columns(self):
        with self.assertRaisesRegex(ValueError, "found 0 columns"):
            validate_is_cell(pd.DataFrame({"value": [123]}).set_index("value"))

    def test_empty(self):
        with self.assertRaisesRegex(ValueError, "found 0 rows"):
            validate_is_cell(pd.DataFrame())

    def test_does_not_change_its_input(self):
        df = selected_rows()[["Close"]].iloc[[0]]
        before = df.copy()
        validate_is_cell(df)
        pd.testing.assert_frame_equal(df, before)
