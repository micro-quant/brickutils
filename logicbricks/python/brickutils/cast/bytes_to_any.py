'''
A helper, not a brick: bricks call bytes_to_any to return a file, such as an image, with its MIME type.

It has no `handle`, so the worker doesn't list it.
'''


def encode_field(field_number: int, wire_type: int, value: bytes):
    '''
    This is a helper function to mimic the encoding of protobuf, for the values of 'wire_types' see https://protobuf.dev/programming-guides/encoding/#structure
    '''
    key = (field_number << 3) | wire_type
    buf = b''
    buf += encode_varint(key)
    if wire_type == 2:
        buf += encode_varint(len(value))
    buf += value
    return buf

def encode_varint(value: int):
    buf = b''
    while value >= 0x80:
        buf += bytes([(value & 0x7f) | 0x80])
        value >>= 7
    buf += bytes([value])
    return buf

def bytes_to_any(mime_type: str, value: bytes) -> bytes:
    '''
    Wraps binary data and its MIME type (such as image/png) in an 'AnyBytes' struct, serialized as bytes.

    'AnyBytes' is our internal data type for arbitrary binary data: the worker's wire_types.Any
    message, whose field 1 (type_ref) holds the MIME type and field 2 (value) the data. A brick
    that returns these bytes with the output type `bytes` sends the data with its MIME type, which
    dashboards use to show it, for example as an image.

    Args:
        mime_type (str): The MIME type of value, such as image/png.
        value (bytes): The binary data.

    Returns:
        bytes: The serialized 'AnyBytes' struct.
    '''
    if not isinstance(mime_type, str):
        raise TypeError("mime_type must be a str, got %s" % type(mime_type).__name__)
    if not isinstance(value, (bytes, bytearray)):
        raise TypeError("value must be bytes, got %s" % type(value).__name__)
    mime_type_field = encode_field(1, 2, mime_type.encode('utf-8'))
    value_field = encode_field(2, 2, bytes(value))
    return mime_type_field + value_field
