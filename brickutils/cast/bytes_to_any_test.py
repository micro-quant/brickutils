import unittest
from .bytes_to_any import bytes_to_any

class TestBytesToAnyFunction(unittest.TestCase):

    def test_bytes_to_any_basic(self):
        self.assertEqual(bytes_to_any('image/png', b'\x12\x02hi'), b'\n\timage/png\x12\x04\x12\x02hi')

    def test_long_values_use_a_multi_byte_length(self):
        value = b'x' * 300
        # 300 is 0b10_0101100: varint bytes 0xac 0x02
        self.assertEqual(bytes_to_any('image/gif', value), b'\n\timage/gif\x12\xac\x02' + value)

    def test_empty_value(self):
        self.assertEqual(bytes_to_any('image/png', b''), b'\n\timage/png\x12\x00')

    def test_rejects_values_that_are_not_bytes(self):
        with self.assertRaises(TypeError):
            bytes_to_any('text/plain', 'not bytes')
        with self.assertRaises(TypeError):
            bytes_to_any(None, b'data')
