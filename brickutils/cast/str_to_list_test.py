import unittest
from .str_to_list import handle as str_to_list

class TestStrToListFunction(unittest.TestCase):
    
    def test_str_to_list_basic(self):
        self.assertEqual(str_to_list("a", "b"), ["a", "b"])