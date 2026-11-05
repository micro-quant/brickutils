import requests
from requests.exceptions import RequestException
import unittest
from unittest.mock import patch, Mock
from .read_img_url_to_bytes import handle as read_img_url_to_bytes_handle, TIMEOUT_SECONDS


def mock_response(content=b'image_bytes', headers=None):
    response = Mock()
    response.status_code = 200
    response.content = content
    response.headers = {} if headers is None else headers
    return response


class TestReadImgUrlToBytes(unittest.TestCase):

    @patch('requests.get')
    def test_handle_with_valid_url(self, mock_get):
        mock_get.return_value = mock_response(headers={'Content-Type': 'image/webp'})

        url = "https://microquant.io/img/mq-title.webp"
        result = read_img_url_to_bytes_handle(url)
        self.assertEqual(result, b'\n\nimage/webp\x12\x0bimage_bytes')

    @patch('requests.get')
    def test_handle_uses_a_timeout(self, mock_get):
        mock_get.return_value = mock_response(headers={'Content-Type': 'image/png'})

        url = "https://example.com/logo.png"
        read_img_url_to_bytes_handle(url)
        mock_get.assert_called_once_with(url, timeout=TIMEOUT_SECONDS)

    @patch('requests.get')
    def test_handle_keeps_only_the_mime_type(self, mock_get):
        mock_get.return_value = mock_response(headers={'Content-Type': 'Image/SVG+XML; charset=utf-8'})

        result = read_img_url_to_bytes_handle("https://example.com/logo.svg")
        self.assertEqual(result, b'\n\rimage/svg+xml\x12\x0bimage_bytes')

    @patch('requests.get')
    def test_handle_with_invalid_url(self, mock_get):
        # Mock the response to simulate a failed GET request
        mock_response_ = Mock()
        mock_response_.raise_for_status.side_effect = requests.exceptions.RequestException
        mock_get.return_value = mock_response_

        url = "https://invalid-url"
        with self.assertRaises(RequestException):
            read_img_url_to_bytes_handle(url)

    @patch('requests.get')
    def test_handle_with_timeout(self, mock_get):
        mock_get.side_effect = requests.exceptions.Timeout

        with self.assertRaises(RequestException):
            read_img_url_to_bytes_handle("https://slow.example.com/img.png")

    @patch('requests.get')
    def test_handle_without_content_type(self, mock_get):
        mock_get.return_value = mock_response(headers={})

        with self.assertRaisesRegex(ValueError, 'no Content-Type'):
            read_img_url_to_bytes_handle("https://example.com/img")

    @patch('requests.get')
    def test_handle_with_a_content_type_that_is_not_an_image(self, mock_get):
        mock_get.return_value = mock_response(content=b'<html></html>', headers={'Content-Type': 'text/html; charset=utf-8'})

        with self.assertRaisesRegex(ValueError, 'text/html, not an image'):
            read_img_url_to_bytes_handle("https://example.com/page")
