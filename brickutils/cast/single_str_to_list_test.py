import unittest
from .single_str_to_list import handle as single_str_to_list

class TestSingleStrToListFunction(unittest.TestCase):
    
    def test_single_str_to_list_basic(self):
        self.assertEqual(single_str_to_list("a"), ["a"])