def handle(txt:str) -> str:
    '''
    Converts the given text to uppercase, such as "Hello, world" to "HELLO, WORLD".

    Characters without an uppercase form, such as digits and punctuation, stay as they are.

    Args:
        txt (str): Text to convert.

    Returns:
        str: The text in uppercase.
    '''
    return txt.upper()


input_fixtures = dict(txt='Hello, world')
