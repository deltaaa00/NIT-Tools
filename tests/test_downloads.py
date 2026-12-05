from datetime import date
from pathlib import Path
import tempfile
import unittest
from unittest.mock import MagicMock, Mock, patch

import requests

from nit_tools import AccessDeniedError, Attachment, Lesson, NITClient, NetworkError, RateLimitError
from nit_tools.downloads import safe_filename


def download_response(status=200, chunks=None, headers=None):
    result = MagicMock()
    result.__enter__.return_value = result
    result.status_code = status
    result.ok = 200 <= status < 300
    result.headers = headers or {}
    result.iter_content.return_value = iter(chunks if chunks is not None else [b'file content'])
    return result


class DownloadTests(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        self.addCleanup(self.folder.cleanup)
        self.path = Path(self.folder.name)
        self.attachment = Attachment('file-1', 'task.pdf', 'https://storage1.nit.school/task.pdf?signature=private')
        self.client = NITClient('api-secret', 75, 'student', headers={'User-Agent': 'Browser'})

    @patch('nit_tools.downloads.requests.get')
    def test_streaming_and_no_api_credentials_on_storage(self, get):
        get.return_value = download_response(chunks=[b'first', b'', b'second'])
        path = self.client.download_attachment(self.attachment, self.path)
        self.assertEqual(path.read_bytes(), b'firstsecond')
        self.assertEqual(path.name, 'task.pdf')
        options = get.call_args.kwargs
        self.assertTrue(options['stream'])
        self.assertEqual(options['headers'], {'Accept': '*/*', 'User-Agent': 'Browser'})
        self.assertNotIn('cookies', options)
        self.assertNotIn('auth', options)
        self.assertEqual(list(self.path.iterdir()), [path])

    @patch('nit_tools.downloads.requests.get')
    def test_duplicate_names_do_not_overwrite_and_explicit_overwrite_works(self, get):
        get.side_effect = [download_response(chunks=[value]) for value in (b'first', b'second', b'new')]
        first = self.client.download_attachment(self.attachment, self.path)
        second = self.client.download_attachment(self.attachment, self.path)
        self.assertEqual(first.name, 'task.pdf')
        self.assertEqual(second.name, 'task (2).pdf')
        self.assertEqual(first.read_bytes(), b'first')
        self.assertEqual(second.read_bytes(), b'second')
        result = self.client.download_attachment(self.attachment, self.path, overwrite=True)
        self.assertEqual(result, first)
        self.assertEqual(first.read_bytes(), b'new')

    @patch('nit_tools.downloads.requests.get')
    def test_interrupted_download_preserves_existing_file_and_cleans_temporary(self, get):
        target = self.path / 'task.pdf'
        target.write_bytes(b'original')
        def broken_stream(**kwargs):
            yield b'partial'
            raise requests.ConnectionError('https://storage.example/?signature=private')
        result = download_response()
        result.iter_content.side_effect = broken_stream
        get.return_value = result
        with self.assertRaises(NetworkError) as caught:
            self.client.download_attachment(self.attachment, self.path, overwrite=True)
        self.assertNotIn('private', str(caught.exception))
        self.assertEqual(target.read_bytes(), b'original')
        self.assertEqual(list(self.path.iterdir()), [target])
        result.__exit__.assert_called_once()

    @patch('nit_tools.downloads.requests.get')
    def test_storage_403_does_not_trigger_login(self, get):
        get.return_value = download_response(403)
        self.client._reauthenticate = Mock()
        with self.assertRaises(AccessDeniedError):
            self.client.download_attachment(self.attachment, self.path)
        self.client._reauthenticate.assert_not_called()
        self.assertEqual(list(self.path.iterdir()), [])

    @patch('nit_tools.downloads.requests.get')
    def test_storage_rate_limit_preserves_retry_after(self, get):
        get.return_value = download_response(429, headers={'Retry-After': '20'})
        with self.assertRaises(RateLimitError) as caught:
            self.client.download_attachment(self.attachment, self.path)
        self.assertEqual(caught.exception.retry_after, 20)

    @patch('nit_tools.downloads.requests.get')
    def test_attachment_filename_cannot_escape_destination(self, get):
        get.return_value = download_response()
        attachment = Attachment('file', r'..\..\outside.txt', self.attachment.url)
        path = self.client.download_attachment(attachment, self.path)
        self.assertEqual(path.parent, self.path)
        self.assertEqual(path.name, 'outside.txt')
        self.assertEqual(safe_filename('..'), 'attachment')
        self.assertEqual(safe_filename('CON.txt'), '_CON.txt')
        self.assertLessEqual(len(safe_filename('Д' * 200 + '.pdf').encode('utf-8')), 220)

    @patch('nit_tools.client.time.sleep')
    @patch('nit_tools.downloads.requests.get')
    def test_homework_folders_deduplication_filter_and_delay(self, get, sleep):
        get.side_effect = [download_response(), download_response()]
        lessons = [Lesson.from_dict({
            'number': 3, 'subject': 'Algebra', 'homeworkAttachments': [
                {'id': 'a', 'fileName': 'task.pdf', 'filePath': self.attachment.url},
                {'id': 'a', 'fileName': 'task.pdf', 'filePath': self.attachment.url},
                {'id': 'b', 'fileName': 'task.pdf', 'filePath': self.attachment.url},
            ],
        })]
        self.client.get_homework = Mock(return_value=lessons)
        result = self.client.download_homework('2026-11-30', self.path, subject='Algebra')
        self.client.get_homework.assert_called_once_with(date(2026, 11, 30), 'Algebra')
        self.assertEqual([path.name for path in result], ['task.pdf', 'task (2).pdf'])
        self.assertEqual(result[0].parent, self.path.resolve() / '2026-11-30' / '03_Algebra')
        self.assertEqual(get.call_count, 2)
        sleep.assert_called_once_with(0.5)

    def test_empty_homework_does_not_create_folders(self):
        self.client.get_homework = Mock(return_value=[])
        result = self.client.download_homework('2026-11-30', self.path / 'new')
        self.assertEqual(result, [])
        self.assertFalse((self.path / 'new').exists())

    @patch('nit_tools.downloads.requests.get')
    def test_non_https_or_embedded_credentials_are_rejected(self, get):
        for url in ('file:///etc/passwd', 'http://example.org/file', 'https://user:password@example.org/file'):
            with self.subTest(url=url), self.assertRaises(ValueError):
                self.client.download_attachment(Attachment('id', 'file', url), self.path)
        get.assert_not_called()

    def test_existing_symlink_cannot_redirect_homework_outside_folder(self):
        with tempfile.TemporaryDirectory() as outside:
            try:
                (self.path / '2026-11-30').symlink_to(outside, target_is_directory=True)
            except (OSError, NotImplementedError):
                self.skipTest('Symlinks are unavailable')
            self.client.get_homework = Mock(return_value=[Lesson.from_dict({'number': 1, 'subject': 'Algebra'})])
            with self.assertRaises(ValueError):
                self.client.download_homework('2026-11-30', self.path)
            self.assertEqual(list(Path(outside).iterdir()), [])
