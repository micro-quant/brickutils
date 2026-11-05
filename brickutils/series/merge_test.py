import unittest
import numpy as np
import pandas as pd
from brickutils.series.merge import handle as merge
from brickutils.series._sample import sample_ts, worker_ts

class TestMergeFunction(unittest.TestCase):
    
    def test_merge_basic(self):
        s1 = pd.Series([1, 2, None], index=["a", "b", "c"])
        s2 = pd.Series([None, 3, 4], index=["a", "b", "d"])
        result = merge(s1, s2)
        expected = pd.Series([1, 2, None, 4], index=["a", "b", "c", "d"])
        pd.testing.assert_series_equal(result, expected)
        
    def test_merge_overlap(self):
        s1 = pd.Series([1, 2, 3], index=["a", "b", "c"])
        s2 = pd.Series([3, 4, 5], index=["b", "c", "d"])
        result = merge(s1, s2)
        expected = pd.Series([1.0, 2.0, 3.0, 5.0], index=["a", "b", "c", "d"])
        pd.testing.assert_series_equal(result, expected)
        
    def test_merge_empty(self):
        s1 = pd.Series([], dtype=float)
        s2 = pd.Series([1, 2], index=["a", "b"])
        result = merge(s1, s2)
        expected = pd.Series([1, 2], index=["a", "b"])
        # Floats in pandas 3, which no longer leaves an empty series out of the result's type
        pd.testing.assert_series_equal(result, expected, check_dtype=False)
        
    def test_merge_no_overlap(self):
        s1 = pd.Series([1, 2], index=["a", "b"])
        s2 = pd.Series([3, 4], index=["c", "d"])
        result = merge(s1, s2)
        expected = pd.Series([1.0, 2.0, 3.0, 4.0], index=["a", "b", "c", "d"])
        pd.testing.assert_series_equal(result, expected)

    def test_merge_timeseries_with_different_ids(self):
        s = sample_ts()
        ids = s.index.get_level_values("id")
        s1, s2 = s[ids != "IBM"], s[ids == "IBM"]
        result = merge(s1, s2)
        self.assertEqual(list(result.index.names), ["timestamp", "id", "field"])
        self.assertEqual(len(result), len(s))
        for id in ["AAPL", "MSFT", "IBM"]:
            pd.testing.assert_series_equal(result.xs(id, level="id"), s.xs(id, level="id"))
        pd.testing.assert_series_equal(s1, s[ids != "IBM"])

    def test_merge_timeseries_fills_gaps_from_second(self):
        dates = ["2024-01-02", "2024-01-03"]
        s1 = worker_ts({"AAPL": [1.0, 2.0], "MSFT": [np.nan, 20.0]}, dates)
        s2 = worker_ts({"AAPL": [9.0, 9.0], "MSFT": [10.0, 99.0]}, dates)
        result = merge(s1, s2)
        self.assertEqual(result.xs("AAPL", level="id").tolist(), [1.0, 2.0])
        self.assertEqual(result.xs("MSFT", level="id").tolist(), [10.0, 20.0])