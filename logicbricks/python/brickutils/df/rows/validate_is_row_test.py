import unittest
import pandas as pd
from brickutils.df.rows import validate_is_row as module
from brickutils.df.rows.validate_is_row import validate_is_row
from brickutils.df._frames_for_tests import selected_rows, clicked_row


class TestValidateIsRow(unittest.TestCase):
    def test_is_not_a_brick(self):
        self.assertFalse(hasattr(module, "handle"))

    def test_single_row_with_several_columns(self):
        self.assertTrue(validate_is_row(clicked_row()))

    def test_single_row_with_multi_index(self):
        self.assertTrue(validate_is_row(selected_rows().iloc[[4]]))

    def test_too_many_rows(self):
        with self.assertRaisesRegex(ValueError, "expected a row, but found 6 rows"):
            validate_is_row(selected_rows())

    def test_empty(self):
        with self.assertRaisesRegex(ValueError, "expected a row, but found 0 rows"):
            validate_is_row(pd.DataFrame())
