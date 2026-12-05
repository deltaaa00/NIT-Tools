import json
import os
from pathlib import Path
import tempfile
import unittest
from nit_tools import AuthResult, load_auth, save_auth


class AuthFileTests(unittest.TestCase):
    def test_round_trip_and_replace(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / 'auth.json'
            self.assertIsNone(load_auth(path))
            save_auth(path, AuthResult('old-token', '75', 'user'))
            save_auth(path, AuthResult('new-token', '76', 'new-user'))
            self.assertEqual(load_auth(path), AuthResult('new-token', '76', 'new-user'))
            self.assertEqual(set(json.loads(path.read_text())), {'token', 'school_id', 'user_id', 'headers', 'cookies', 'local_storage', 'class_id'})
            if os.name == 'posix':
                self.assertEqual(path.stat().st_mode & 0o777, 0o600)
            self.assertEqual(list(Path(folder).iterdir()), [path])

    def test_invalid_file_requires_login(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / 'auth.json'
            for content in ('{', '{}', 'null', '{"token": 123, "school_id": "75", "user_id": "user"}'):
                path.write_text(content)
                self.assertIsNone(load_auth(path))
