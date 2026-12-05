"""Synthetic tests for caching, change tracking, statistics, and async access."""

import asyncio
from copy import deepcopy
from datetime import date
import threading
import time
import unittest
from unittest.mock import patch

from nit_tools import AsyncNITClient, NITClient


def payload(homework='Read', point='10', url='https://example.com/a'):
    return {'data': [{'date': '2026-11-01T00:00:00Z', 'subjects': [{
        'number': 1, 'subject': 'Math', 'homework': homework,
        'marks': [{'id': 'mark', 'point': point}],
        'homeworkAttachments': [{'id': 'file', 'fileName': 'task.pdf', 'filePath': url}],
    }]}], 'total': 1}


class InsightTests(unittest.TestCase):
    def setUp(self):
        self.client = NITClient('token', 75, 'user')

    def test_cache_refresh_expiry_and_copy(self):
        with patch.object(self.client, '_get', return_value=payload()) as get:
            with patch('nit_tools.client.time.monotonic', return_value=0):
                first = self.client.get_day('2026-11-01')
                first.lessons[0].raw['homework'] = 'Changed locally'
                self.assertEqual(self.client.get_day('2026-11-01').lessons[0].homework, 'Read')
                self.assertEqual(get.call_count, 1)
                self.client.get_day('2026-11-01', refresh=True)
                self.assertEqual(get.call_count, 2)
            with patch('nit_tools.client.time.monotonic', return_value=61):
                self.client.get_day('2026-11-01')
            self.assertEqual(get.call_count, 3)
            self.client.clear_cache()
            self.client.get_day('2026-11-01')
            self.assertEqual(get.call_count, 4)

    def test_cache_disabled_and_identity_scoped(self):
        self.client.cache_ttl = 0
        with patch.object(self.client, '_get', return_value=payload()) as get:
            self.client.get_day('2026-11-01')
            self.client.get_day('2026-11-01')
            self.assertEqual(get.call_count, 2)
        self.client.cache_ttl = 60
        with patch.object(self.client, '_get', return_value=payload()) as get:
            self.client.get_day('2026-11-01')
            self.client.user_id = 'another'
            self.client.get_day('2026-11-01')
            self.assertEqual(get.call_count, 2)

    def test_invalid_cache_ttl(self):
        for ttl in (-1, float('nan'), float('inf')):
            with self.assertRaises(ValueError):
                NITClient('token', 75, 'user', cache_ttl=ttl)

    def test_cached_period_does_not_sleep(self):
        with patch.object(self.client, '_get', return_value=payload()) as get:
            self.client.get_day('2026-11-01')
            with patch('nit_tools.client.time.sleep') as sleep:
                self.client.get_days_between('2026-11-01', '2026-11-01')
                sleep.assert_not_called()
            self.assertEqual(get.call_count, 1)

    def test_omitted_day_keeps_change_baseline(self):
        with patch.object(self.client, '_get', side_effect=[payload(), {'data': []}, payload('Write')]):
            self.client.get_changes('2026-11-01')
            self.assertEqual(self.client.get_changes('2026-11-01'), [])
            changes = self.client.get_changes('2026-11-01')
            self.assertEqual((changes[0].before, changes[0].after), ('Read', 'Write'))

    def test_changes_baseline_updates_removal_and_url_renewal(self):
        updated = payload('Write', '12', 'https://example.com/new-signature')
        removed = deepcopy(updated)
        removed['data'][0]['subjects'][0]['marks'] = []
        with patch.object(self.client, '_get', side_effect=[payload(), payload(url='https://example.com/renewed'), updated, removed]):
            self.assertEqual(self.client.get_changes('2026-11-01'), [])
            self.assertEqual(self.client.get_changes('2026-11-01'), [])
            changes = self.client.get_changes('2026-11-01')
            self.assertEqual([c.kind for c in changes], ['homework', 'marks'])
            self.assertTrue(all(c.action == 'updated' for c in changes))
            self.assertEqual(self.client.get_changes('2026-11-01')[0].action, 'removed')

    def test_failed_poll_keeps_baseline(self):
        with patch.object(self.client, '_get', side_effect=[payload(), RuntimeError('offline'), payload('Write')]):
            self.client.get_changes('2026-11-01')
            with self.assertRaises(RuntimeError):
                self.client.get_changes('2026-11-01')
            self.assertEqual(self.client.get_changes('2026-11-01')[0].before, 'Read')

    def test_statistics_numeric_text_attendance_and_trend(self):
        from nit_tools.models import Mark, MarkRecord
        marks = [MarkRecord(date(2026, 11, d), 'Math', 1, Mark(p, None, {}))
                 for d, p in [(1, '8'), (20, '12'), (21, 'pass'), (22, '')]]
        with patch.object(self.client, 'get_marks_between', return_value=marks):
            stats = self.client.get_statistics('2026-11-01', '2026-11-30')[0]
        self.assertEqual((stats.count, stats.numeric_count, stats.average, stats.change), (3, 2, 10, 4))


class AsyncTests(unittest.IsolatedAsyncioTestCase):
    async def test_nonblocking_and_serialized(self):
        client = AsyncNITClient('token', 75, 'user')
        active = []
        maximum = []

        def work(*args, **kwargs):
            active.append(threading.get_ident())
            maximum.append(len(active))
            time.sleep(.04)
            active.pop()
            return 'done'

        async with client:
            with patch.object(client._client, 'get_day', side_effect=work):
                tasks = [asyncio.create_task(client.get_day('2026-11-01')) for _ in range(2)]
                await asyncio.sleep(.005)
                self.assertFalse(tasks[0].done())
                self.assertEqual(await asyncio.gather(*tasks), ['done', 'done'])
        self.assertEqual(max(maximum), 1)
        with self.assertRaises(RuntimeError):
            await client.get_day('2026-11-01')

    async def test_class_proxy(self):
        async with AsyncNITClient('token', 75, 'user', class_id='class') as client:
            with patch('nit_tools.my_class.MyClass.get_teachers', return_value=[]):
                self.assertEqual(await client.my_class().get_teachers(), [])

    async def test_cancellation_does_not_overlap_next_call(self):
        client = AsyncNITClient('token', 75, 'user')
        entered = threading.Event()
        release = threading.Event()
        order = []

        def work(day):
            order.append(day)
            if day == 'first':
                entered.set()
                release.wait(2)
            return day

        async with client:
            with patch.object(client._client, 'get_day', side_effect=work):
                first = asyncio.create_task(client.get_day('first'))
                await asyncio.to_thread(entered.wait, 2)
                first.cancel()
                with self.assertRaises(asyncio.CancelledError):
                    await first
                second = asyncio.create_task(client.get_day('second'))
                await asyncio.sleep(.01)
                self.assertEqual(order, ['first'])
                release.set()
                self.assertEqual(await second, 'second')

    async def test_connect_runs_outside_event_loop(self):
        thread_id = threading.get_ident()
        observed = []

        def connect(**kwargs):
            observed.append(threading.get_ident())
            return NITClient('token', 75, 'user')

        with patch('nit_tools.async_client.NITClient.connect', side_effect=connect):
            async with await AsyncNITClient.connect(email='synthetic@example.com') as client:
                self.assertEqual(client.user_id, 'user')
        self.assertNotEqual(observed, [thread_id])
