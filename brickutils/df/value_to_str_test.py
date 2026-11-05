import datetime
import unittest

import numpy as np
import pandas as pd

from brickutils.df.value_to_str import value_to_str
from brickutils.df._frames_for_tests import as_delivered


class TestValueToStr(unittest.TestCase):
    def test_text_is_unchanged(self):
        self.assertEqual(value_to_str("VOD.L"), "VOD.L")
        self.assertEqual(value_to_str(""), "")

    def test_integers(self):
        self.assertEqual(value_to_str(2024), "2024")
        self.assertEqual(value_to_str(np.int64(2024)), "2024")
        self.assertEqual(value_to_str(np.int32(-7)), "-7")

    def test_booleans(self):
        self.assertEqual(value_to_str(True), "True")
        self.assertEqual(value_to_str(np.bool_(False)), "False")

    def test_floats_delivered_with_float32_precision_print_as_typed(self):
        self.assertEqual(value_to_str(as_delivered([410.2])[0]), "410.2")
        self.assertEqual(value_to_str(as_delivered([0.28258708])[0]), "0.28258708")
        self.assertEqual(value_to_str(np.float32(410.2)), "410.2")
        self.assertEqual(value_to_str(as_delivered([34e6])[0]), "34000000.0")
        self.assertEqual(value_to_str(as_delivered([1e20])[0]), "1e+20")
        self.assertEqual(value_to_str(as_delivered([-0.5])[0]), "-0.5")

    def test_floats_with_float64_precision_keep_their_digits(self):
        self.assertEqual(value_to_str(0.1 + 0.2), "0.30000000000000004")
        self.assertEqual(value_to_str(np.float64(1) / 3), "0.3333333333333333")
        self.assertEqual(value_to_str(17.0), "17.0")
        self.assertEqual(value_to_str(float("inf")), "inf")

    def test_timestamps_and_dates_give_iso_8601(self):
        self.assertEqual(value_to_str(pd.Timestamp("2024-09-30T08:00:00Z")), "2024-09-30T08:00:00+00:00")
        self.assertEqual(value_to_str(pd.Timestamp("2024-09-30")), "2024-09-30T00:00:00")
        self.assertEqual(value_to_str(np.datetime64("2024-09-30T08:00:00")), "2024-09-30T08:00:00")
        self.assertEqual(value_to_str(datetime.date(2024, 9, 30)), "2024-09-30")

    def test_missing_values_give_empty_text(self):
        for missing in (None, float("nan"), np.nan, np.float32("nan"), pd.NaT, pd.NA):
            self.assertEqual(value_to_str(missing), "", repr(missing))

    def test_other_values_use_str(self):
        self.assertEqual(value_to_str(pd.Timedelta(days=1)), str(pd.Timedelta(days=1)))
