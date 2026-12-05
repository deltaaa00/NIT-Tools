import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import Mock, patch

from nit_tools import AuthResult, LoginError, auto_auth, load_auth, save_auth


class AutoAuthTests(unittest.TestCase):
    @patch('nit_tools.auth.login')
    def test_old_session_is_refreshed_when_class_is_required(self, login):
        save_auth(self.path, self.auth)
        login.return_value = AuthResult('new-token', '75', 'user', class_id='detected-class')
        result = auto_auth('email', 'password', path=self.path, require_class_id=True)
        login.assert_called_once_with('email', 'password')
        self.assertEqual(result.class_id, 'detected-class')
        self.assertEqual(load_auth(self.path).class_id, 'detected-class')

    @patch('nit_tools.auth.login')
    def test_missing_class_after_refresh_has_a_specific_error(self, login):
        login.return_value = self.auth
        with self.assertRaisesRegex(LoginError, 'Login succeeded'):
            auto_auth('email', 'password', path=self.path, require_class_id=True)
        self.assertEqual(load_auth(self.path), self.auth)

    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        self.addCleanup(self.folder.cleanup)
        self.path = Path(self.folder.name) / 'session.json'
        self.auth = AuthResult('private-token', '75', 'user', {'user-agent': 'Browser'}, [
            {'name': 'session', 'value': 'private-cookie', 'domain': '.nit.school'},
        ])

    @patch('nit_tools.auth.login')
    def test_cached_session_needs_no_credentials_or_browser(self, login):
        save_auth(self.path, self.auth)
        provider = Mock(side_effect=AssertionError('Must not request credentials'))
        result = auto_auth(path=self.path, credential_provider=provider)
        self.assertEqual(result, self.auth)
        login.assert_not_called()
        provider.assert_not_called()

    @patch('nit_tools.auth.login')
    def test_missing_file_logs_in_and_saves(self, login):
        login.return_value = self.auth
        result = auto_auth('email', 'password', path=self.path, headless=False, action_delay=1)
        login.assert_called_once_with('email', 'password', headless=False, action_delay=1)
        self.assertEqual(result, load_auth(self.path))
        self.assertNotIn('password', self.path.read_text())

    @patch.dict(os.environ, {'NIT_EMAIL': 'env-email', 'NIT_PASSWORD': 'env-password'})
    @patch('nit_tools.auth.login')
    def test_environment_credentials(self, login):
        login.return_value = self.auth
        auto_auth(path=self.path)
        login.assert_called_once_with('env-email', 'env-password')

    @patch.dict(os.environ, {}, clear=True)
    @patch('nit_tools.auth.login')
    def test_corrupt_file_uses_lazy_provider(self, login):
        self.path.write_text('{')
        login.return_value = self.auth
        provider = Mock(return_value=('email', 'password'))
        auto_auth(path=self.path, credential_provider=provider)
        provider.assert_called_once_with()
        self.assertEqual(load_auth(self.path), self.auth)

    @patch('nit_tools.auth.login')
    def test_force_replaces_cached_session(self, login):
        save_auth(self.path, AuthResult('old', '75', 'user'))
        login.return_value = self.auth
        auto_auth('email', 'password', path=self.path, force=True)
        login.assert_called_once()
        self.assertEqual(load_auth(self.path), self.auth)

    @patch('nit_tools.auth.login', side_effect=LoginError('Login failed'))
    def test_failed_refresh_preserves_saved_file(self, login):
        save_auth(self.path, self.auth)
        previous = self.path.read_bytes()
        with self.assertRaises(LoginError):
            auto_auth('email', 'password', path=self.path, force=True)
        self.assertEqual(previous, self.path.read_bytes())

    @patch.dict(os.environ, {}, clear=True)
    @patch('nit_tools.auth.login')
    def test_missing_credentials_does_not_start_browser(self, login):
        with self.assertRaises(ValueError):
            auto_auth(path=self.path)
        login.assert_not_called()
