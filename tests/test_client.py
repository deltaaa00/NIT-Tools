import unittest
from datetime import date
from unittest.mock import MagicMock, patch
from nit_tools import AuthResult, NITClient, NITError


def response(status, payload=None):
    result = MagicMock()
    result.status_code = status
    result.ok = status < 400
    result.json.return_value = payload
    return result


class ClientTests(unittest.TestCase):
    @patch('nit_tools.client.requests.get')
    def test_browser_session_cookies_keep_scope(self, get):
        get.return_value = response(200, {'data': []})
        auth = AuthResult('token', '75', 'user', cookies=[{
            'name': 'session', 'value': 'private', 'domain': '.nit.school',
            'path': '/', 'secure': True, 'expires': -1,
        }])
        NITClient.from_auth(auth).get_diary(date.today())
        cookie = next(iter(get.call_args.kwargs['cookies']))
        self.assertEqual(cookie.domain, '.nit.school')
        self.assertTrue(cookie.secure)
        self.assertIsNone(cookie.expires)
        self.assertNotIn('private', repr(auth))

    @patch('nit_tools.client.requests.get')
    def test_browser_headers_are_carried_to_api(self, get):
        get.return_value = response(200, {'data': []})
        auth = AuthResult('token', '75', 'user', {'user-agent': 'Browser UA', 'x-nit-client-version': 'observed-version'})
        NITClient.from_auth(auth).get_diary(date.today())
        import requests
        headers = requests.structures.CaseInsensitiveDict(get.call_args.kwargs['headers'])
        self.assertEqual(headers['User-Agent'], 'Browser UA')
        self.assertEqual(headers['X-NIT-CLIENT-VERSION'], 'observed-version')

    @patch('nit_tools.client.requests.get')
    def test_diary_request(self, get):
        payload = {'data': [{'homework': None}], 'total': 1}
        get.return_value = response(200, payload)
        self.assertEqual(NITClient('token', 75, 'user').get_diary(date(2026, 11, 30)), payload)
        self.assertEqual(get.call_args.kwargs['params'], {'date': 'Mon Nov 30 2026'})
        self.assertEqual(get.call_args.kwargs['headers']['Authorization'], 'Bearer token')

    @patch('nit_tools.client.requests.get')
    def test_refresh_and_retry(self, get):
        get.side_effect = [response(401), response(200, {'data': []})]
        refresh = MagicMock(return_value=AuthResult('new', '76', 'new-user'))
        client = NITClient('old', 75, 'old-user', reauthenticate=refresh)
        self.assertEqual(client.get_diary(date.today()), {'data': []})
        refresh.assert_called_once_with()
        headers = get.call_args.kwargs['headers']
        self.assertEqual(headers['Authorization'], 'Bearer new')
        self.assertEqual(headers['X-NIT-REQUESTED-SCHOOL-ID'], '76')
        self.assertEqual(headers['X-NIT-REQUESTED-USER-ID'], 'new-user')

    @patch('nit_tools.client.requests.get')
    def test_repeated_401_stops(self, get):
        get.return_value = response(401)
        refresh = MagicMock(return_value=AuthResult('new', '75', 'user'))
        with self.assertRaises(NITError):
            NITClient('old', 75, 'user', reauthenticate=refresh).get_diary(date.today())
        self.assertEqual(get.call_count, 2)
        refresh.assert_called_once()

    @patch('nit_tools.client.requests.get')
    def test_no_refresh_for_403(self, get):
        get.return_value = response(403)
        refresh = MagicMock()
        with self.assertRaises(NITError) as error:
            NITClient('old', 75, 'user', reauthenticate=refresh).get_diary(date.today())
        self.assertEqual(error.exception.status_code, 403)
        refresh.assert_not_called()

    def test_token_repr(self):
        self.assertNotIn('secret-token', repr(AuthResult('secret-token', '75', 'user')))
