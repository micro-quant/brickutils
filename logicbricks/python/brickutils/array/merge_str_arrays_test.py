import unittest
from .merge_str_arrays import handle as merge_str_arrays

class TestMergeStrArraysFunction(unittest.TestCase):

    def test_merge_str_arrays_basic(self):
        self.assertEqual(merge_str_arrays(["a"], ["b"]), ["a", "b"])

    def test_merge_str_arrays_keeps_order_and_duplicates(self):
        self.assertEqual(merge_str_arrays(["AAPL", "MSFT"], ["MSFT", "IBM"]), ["AAPL", "MSFT", "MSFT", "IBM"])
        self.assertEqual(merge_str_arrays([], []), [])

    def test_inputs_not_changed(self):
        x, y = ["AAPL"], ["IBM"]
        merge_str_arrays(x, y)
        self.assertEqual((x, y), (["AAPL"], ["IBM"]))
