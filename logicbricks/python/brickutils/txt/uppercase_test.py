import unittest
from brickutils.txt.uppercase import handle as uppercase

class TestUppercaseFunction(unittest.TestCase):
    
    def test_uppercase_basic(self):
        self.assertEqual(uppercase("hello"), "HELLO")
        self.assertEqual(uppercase("world"), "WORLD")
        self.assertEqual(uppercase("test"), "TEST")
        
    def test_uppercase_mixed_case(self):
        self.assertEqual(uppercase("HeLLo"), "HELLO")
        self.assertEqual(uppercase("WorLD"), "WORLD")
        
    def test_uppercase_numbers_and_symbols(self):
        self.assertEqual(uppercase("1234"), "1234")
        self.assertEqual(uppercase("hello123"), "HELLO123")
        self.assertEqual(uppercase("!@#"), "!@#")
        
    def test_uppercase_empty_string(self):
        self.assertEqual(uppercase(""), "")
        
    def test_uppercase_whitespace(self):
        self.assertEqual(uppercase(" "), " ")
        self.assertEqual(uppercase("  hello  "), "  HELLO  ")