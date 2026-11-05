import unittest
from .float_to_int import handle as float_to_int

class TestFloatToIntFunction(unittest.TestCase):

    def test_float_to_int_basic(self):
        self.assertEqual(float_to_int(1.0), 1)

    def test_float_to_int_truncates_toward_zero(self):
        self.assertEqual(float_to_int(2.7), 2)
        self.assertEqual(float_to_int(-2.7), -2)

    def test_float_to_int_not_finite(self):
        for x in (float('nan'), float('inf'), float('-inf')):
            with self.assertRaises(ValueError):
                float_to_int(x)
