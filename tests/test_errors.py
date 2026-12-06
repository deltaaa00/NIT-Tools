from datetime import date, datetime, timedelta, timezone
from email.utils import format_datetime
import unittest
from unittest.mock import patch

import requests

from nit_tools import (
    AccessDeniedError, AuthenticationError, InvalidResponseError, LoginError,
    NITClient, NITError, NetworkError, NotFoundError, RateLimitError, ServerError,
)
from nit_tools.errors import http_error
from test_client import response


class ErrorTests(unittest.TestCase):
    def test_http_error_mapping_preserves_status_and_reference(self):
        for status, kind in ((401, AuthenticationError), (403, AccessDeniedError),
                             (404, NotFoundError), (429, RateLimitError), (503, ServerError), (400, NITError)):
            with self.subTest(status=status):
                error = http_error(status, {'CF-Ray': 'example-reference'})
                self.assertIsInstance(error, kind)
                self.assertIsInstance(error, NITError)
                self.assertEqual(error.status_code, status)
                self.assertEqual(error.request_id, 'example-reference')

    def test_retry_after_seconds_date_and_invalid_values(self):
        self.assertEqual(http_error(429, {'Retry-After': '30'}).retry_after, 30)
        future = format_datetime(datetime.now(timezone.utc) + timedelta(seconds=90), usegmt=True)
        self.assertTrue(88 <= http_error(429, {'retry-after': future}).retry_after <= 90)
        self.assertIsNone(http_error(429, {'Retry-After': 'invalid'}).retry_after)
        self.assertIsNone(http_error(429).retry_after)

    def test_login_error_is_an_authentication_error(self):
        error = LoginError('Browser login failed')
        self.assertIsInstance(error, AuthenticationError)
        self.assertIsNone(error.status_code)
        self.assertEqual(str(error), 'Browser login failed')

    @patch('nit_tools.client.requests.get')
    def test_api_uses_typed_errors_and_does_not_retry_rate_limit(self, get):
        get.return_value = response(429)
        get.return_value.headers = {'Retry-After': '15'}
        with self.assertRaises(RateLimitError) as caught:
            NITClient('token', 75, 'student').get_diary(date.today())
        self.assertEqual(caught.exception.retry_after, 15)
        self.assertEqual(get.call_count, 1)

    @patch('nit_tools.client.time.sleep')
    @patch('nit_tools.client.requests.get')
    def test_network_error_does_not_expose_request_details(self, get, sleep):
        get.side_effect = requests.ConnectionError('private request detail')
        with self.assertRaises(NetworkError) as caught:
            NITClient('token', 75, 'student').get_diary(date.today())
        self.assertNotIn('private', str(caught.exception))
        self.assertTrue(caught.exception.__suppress_context__)
        self.assertEqual(get.call_count, 3)
        self.assertEqual([call.args[0] for call in sleep.call_args_list], [1, 2])

    @patch('nit_tools.client.requests.get')
    def test_invalid_json_has_a_clear_error(self, get):
        get.return_value = response(200)
        get.return_value.json.side_effect = ValueError('private response body')
        with self.assertRaises(InvalidResponseError):
            NITClient('token', 75, 'student').get_diary(date.today())

    @patch('nit_tools.client.time.sleep')
    @patch('nit_tools.client.requests.get')
    def test_transient_network_failure_retries_the_same_request(self, get, sleep):
        success = response(200)
        success.json.return_value = {'data': []}
        get.side_effect = [requests.Timeout('private'), requests.ConnectionError('private'), success]
        result = NITClient('token', 75, 'student').get_diary(date.today())
        self.assertEqual(result, {'data': []})
        self.assertEqual(get.call_count, 3)
        self.assertEqual(get.call_args_list[0], get.call_args_list[2])
        self.assertEqual([call.args[0] for call in sleep.call_args_list], [1, 2])
