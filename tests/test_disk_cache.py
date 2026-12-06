"""Persistent cache behavior with synthetic diary records."""
from pathlib import Path
import tempfile
import unittest
from unittest.mock import Mock, patch

from nit_tools import NITClient
from test_insights import payload


class DiskCacheTests(unittest.TestCase):
    def test_restart_refresh_and_clear(self):
        with tempfile.TemporaryDirectory() as folder:
            first = NITClient('token', 75, 'user', cache_dir=folder)
            first._get = Mock(return_value=payload())
            first.get_day('2026-11-01')
            second = NITClient('token', 75, 'user', cache_dir=folder)
            second._get = Mock(return_value=payload('Updated'))
            self.assertEqual(second.get_day('2026-11-01').lessons[0].homework, 'Read')
            second._get.assert_not_called()
            self.assertEqual(second.get_day('2026-11-01', refresh=True).lessons[0].homework, 'Updated')
            second.clear_cache()
            self.assertFalse(list(Path(folder).rglob('*.json')))
            second.get_day('2026-11-01')
            self.assertEqual(second._get.call_count, 2)

    def test_expiry_corruption_and_identity_isolation(self):
        with tempfile.TemporaryDirectory() as folder:
            with patch('nit_tools.cache.time.time', return_value=100):
                first = NITClient('token', 75, 'user', cache_dir=folder)
                first._get = Mock(return_value=payload())
                first.get_day('2026-11-01')
            for school, user, locale in ((76, 'user', 'uk'), (75, 'other', 'uk'), (75, 'user', 'en')):
                client = NITClient('token', school, user, locale=locale, cache_dir=folder)
                client._get = Mock(return_value=payload())
                client.get_day('2026-11-01')
                client._get.assert_called_once()
            with patch('nit_tools.cache.time.time', return_value=161):
                expired = NITClient('token', 75, 'user', cache_dir=folder)
                expired._get = Mock(return_value=payload())
                expired.get_day('2026-11-01')
                expired._get.assert_called_once()
            for path in Path(folder).rglob('*.json'):
                path.write_text('{broken')
            client = NITClient('token', 75, 'user', cache_dir=folder)
            client._get = Mock(return_value=payload())
            client.get_day('2026-11-01')
            client._get.assert_called_once()
