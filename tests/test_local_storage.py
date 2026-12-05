import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import Mock

from nit_tools import AuthResult, load_auth, save_auth
from nit_tools.auth import _capture_local_storage, _storage_contains_token


class LocalStorageTests(unittest.TestCase):
    def test_plain_and_nested_tokens(self):
        token = 'confirmed-access-token'
        for value in (token, 'Bearer ' + token, json.dumps({'access_token': token, 'id_token': 'other'}), json.dumps({'session': [{'accessToken': token}]})):
            self.assertTrue(_storage_contains_token(value, token))
        for value in ('other', '{', json.dumps({'id_token': 'other'})):
            self.assertFalse(_storage_contains_token(value, token))

    def test_capture_excludes_other_origins_and_unrelated_entries(self):
        context = Mock()
        context.storage_state.return_value = {'origins': [
            {'origin': 'https://app.nit.school', 'localStorage': [
                {'name': 'access_token', 'value': 'confirmed-token'},
                {'name': 'theme', 'value': 'light'},
                {'name': 'id_token', 'value': 'different-token'},
            ]},
            {'origin': 'https://other.example', 'localStorage': [{'name': 'access_token', 'value': 'confirmed-token'}]},
        ]}
        self.assertEqual(_capture_local_storage(context, 'confirmed-token'), {'access_token': 'confirmed-token'})

    def test_storage_roundtrip_and_old_files(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / 'auth.json'
            auth = AuthResult('private-token', '75', 'user', local_storage={'access_token': 'private-token'})
            save_auth(path, auth)
            self.assertEqual(load_auth(path), auth)
            self.assertNotIn('private-token', repr(auth))
            data = json.loads(path.read_text())
            data.pop('local_storage')
            path.write_text(json.dumps(data))
            self.assertEqual(load_auth(path).local_storage, {})
