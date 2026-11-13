import unittest
from .int_to_float import handle as int_to_float

class TestIntToFloatFunction(unittest.TestCase):

    def test_int_to_float_basic(self):
        self.assertEqual(int_to_float(1), 1.0)

    def test_int_to_float_type(self):
        self.assertIsInstance(int_to_float(-3), float)
        self.assertEqual(int_to_float(-3), -3.0)
