import unittest
import pandas as pd
from .multiply import handle as multiply
from ._sample import sample_ts

class TestMultiply(unittest.TestCase):

    def test_handle_with_positive_multiplier(self):
        s = pd.Series([1, 2, 3, 4, 5])
        multiplier = 2.0
        expected = pd.Series([2.0, 4.0, 6.0, 8.0, 10.0])
        result = multiply(s, multiplier)
        pd.testing.assert_series_equal(result, expected)

    def test_handle_with_negative_multiplier(self):
        s = pd.Series([1, 2, 3, 4, 5])
        multiplier = -1.0
        expected = pd.Series([-1.0, -2.0, -3.0, -4.0, -5.0])
        result = multiply(s, multiplier)
        pd.testing.assert_series_equal(result, expected)

    def test_handle_with_zero_multiplier(self):
        s = pd.Series([1, 2, 3, 4, 5])
        multiplier = 0.0
        expected = pd.Series([0.0, 0.0, 0.0, 0.0, 0.0])
        result = multiply(s, multiplier)
        pd.testing.assert_series_equal(result, expected)

    def test_handle_with_empty_series(self):
        s = pd.Series([])
        multiplier = 2.0
        expected = pd.Series([])
        result = multiply(s, multiplier)
        pd.testing.assert_series_equal(result, expected)

    def test_handle_with_timeseries(self):
        s = sample_ts()
        result = multiply(s, 100.0)
        self.assertEqual(result.xs(('AAPL', 'close'), level=['id', 'field']).tolist(),
                         [10000.0, 10100.0, 10200.0, 10300.0])
        msft = result.xs(('MSFT', 'open'), level=['id', 'field'])
        self.assertTrue(pd.isna(msft.iloc[0]))
        self.assertEqual(msft.iloc[1:].tolist(), [20050.0, 20150.0, 20250.0])
        pd.testing.assert_index_equal(result.index, s.index)
        pd.testing.assert_series_equal(s, sample_ts())