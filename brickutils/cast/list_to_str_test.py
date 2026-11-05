import unittest
from .list_to_str import handle as list_to_str

class TestListToStrFunction(unittest.TestCase):

    def test_list_to_str_basic(self):
        self.assertEqual(list_to_str(["a", "b"]), "a, b")

    def test_list_to_str_separator(self):
        self.assertEqual(list_to_str(["AAPL", "MSFT", "IBM"], separator=","), "AAPL,MSFT,IBM")

    def test_list_to_str_empty_and_single(self):
        self.assertEqual(list_to_str([]), "")
        self.assertEqual(list_to_str(["AAPL"]), "AAPL")

    def test_list_to_str_non_strings(self):
        self.assertEqual(list_to_str([1, 2.5]), "1, 2.5")
