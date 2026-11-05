import unittest
from .bool_to_str import handle as bool_to_str

class TestBoolToStrFunction(unittest.TestCase):

    def test_bool_to_str_basic(self):
        self.assertEqual(bool_to_str(True), "True")
        self.assertEqual(bool_to_str(False), "False")
