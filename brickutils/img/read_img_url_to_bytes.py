import requests
from brickutils.cast.bytes_to_any import bytes_to_any

TIMEOUT_SECONDS = 30


def handle(url: str) -> bytes:
    '''
    Downloads the image at a URL and returns it with its MIME type, so that a dashboard can show it.

    The output is an 'AnyBytes' struct serialized as bytes (our internal version of Google's
    protocol buffer Any): the image's bytes together with its MIME type, such as image/png or
    image/webp, taken from the response's Content-Type header.

    When the brick runs in a browser, the image's host must allow cross-origin reads: its
    answer needs an Access-Control-Allow-Origin header for any origin, or for the app's.

    Args:
        url (str): The URL of the image.

    Returns:
        bytes: The image's bytes and its MIME type, as 'AnyBytes'.

    Raises:
        requests.RequestException: if the server doesn't answer within 30 seconds, can't be
            reached, or returns an HTTP error.
        ValueError: if the response has no Content-Type, or one that isn't image/*.
    '''
    response = requests.get(url, timeout=TIMEOUT_SECONDS)
    response.raise_for_status()

    content_type = response.headers.get('Content-Type') or ''
    mime_type = content_type.split(';')[0].strip().lower()
    if not mime_type:
        raise ValueError("%s returned no Content-Type, so it can't be read as an image" % url)
    if not mime_type.startswith('image/'):
        raise ValueError("%s returned %s, not an image" % (url, mime_type))

    return bytes_to_any(mime_type, response.content)


input_fixtures = dict(url = "https://microquant.io/img/mq-title.webp")
