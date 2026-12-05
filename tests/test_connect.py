import os
from datetime import date
from pathlib import Path
import tempfile
import unittest
from unittest.mock import Mock, patch

from nit_tools import AuthResult, NITClient, load_auth, save_auth
from test_client import response


class ConnectTests(unittest.TestCase):
    @patch('nit_tools.client.requests.get')
    @patch('nit_tools.auth.login')
    def test_login_refresh_and_cache_are_automatic(self, login, get):
        old = AuthResult('old', '75', 'student', class_id='class-a')
        fresh = AuthResult('fresh', '75', 'student', {'user-agent': 'Browser'},
                           [{'name': 'session', 'value': 'new-cookie', 'domain': '.nit.school'}], class_id='class-a')
        login.side_effect = [old, fresh]
        get.side_effect = [response(401), response(200, {'data': []})]
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / 'auth.json'
            client = NITClient.connect('email', 'password', auth_file=path, headless=False,
                                       login_options={'action_delay': 1}, timeout=12)
            self.assertEqual(client.get_diary(date(2026, 11, 30)), {'data': []})
            self.assertEqual(login.call_count, 2)
            login.assert_called_with('email', 'password', headless=False, action_delay=1)
            self.assertEqual(load_auth(path), fresh)
            self.assertEqual(get.call_args.kwargs['headers']['Authorization'], 'Bearer fresh')
            self.assertEqual(next(iter(get.call_args.kwargs['cookies'])).value, 'new-cookie')
            self.assertEqual(get.call_args.kwargs['timeout'], 12)
            with patch.dict(os.environ, {}, clear=True):
                cached = NITClient.connect(auth_file=path)
            self.assertEqual(cached.class_id, 'class-a')
            self.assertEqual(login.call_count, 2)

    @patch.dict(os.environ, {}, clear=True)
    @patch('nit_tools.client.requests.get')
    @patch('nit_tools.auth.login')
    def test_provider_called_only_when_cached_token_is_rejected(self, login, get):
        get.side_effect = [response(401), response(200, {'data': []})]
        login.return_value = AuthResult('new', '75', 'student')
        provider = Mock(return_value=('email', 'password'))
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / 'auth.json'
            save_auth(path, AuthResult('old', '75', 'student'))
            client = NITClient.connect(auth_file=path, credential_provider=provider)
            provider.assert_not_called()
            client.get_diary(date.today())
            provider.assert_called_once_with()

    @patch('nit_tools.auth.login')
    def test_force_login_replaces_cached_session(self, login):
        login.return_value = AuthResult('fresh', '75', 'student')
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / 'auth.json'
            save_auth(path, AuthResult('old', '75', 'student'))
            NITClient.connect('email', 'password', auth_file=path, force=True)
            self.assertEqual(load_auth(path).token, 'fresh')
            login.assert_called_once()

    def test_reserved_settings_are_rejected(self):
        with self.assertRaises(ValueError):
            NITClient.connect(login_options={'force': True})
