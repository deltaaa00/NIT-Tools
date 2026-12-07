import unittest
from datetime import date
from unittest.mock import patch
from nit_tools import DiaryDay, NITClient


class DiaryTests(unittest.TestCase):
    def setUp(self):
        self.payload = {'date': '2026-11-30T00:00:00Z', 'subjects': [
            {'number': 1, 'subject': 'Algebra', 'homework': None},
            {'number': 2, 'subject': 'Algebra', 'homework': '  '},
            {'number': 3, 'subject': 'Biology', 'homework': '',
             'homeworkAttachments': [{'id': 'a', 'fileName': 'task.pdf', 'filePath': 'https://example.org/task.pdf'}],
             'marks': [{'point': '', 'absense': 0}]},
            {'number': 4, 'subject': 'Algebra', 'homework': 'Exercise 1', 'marks': [{'point': '10', 'absense': None}]},
        ]}

    def test_homework_filters_empty_text_and_keeps_attachments(self):
        day = DiaryDay.from_dict(self.payload)
        self.assertEqual([x.number for x in day.get_homework()], [3, 4])
        self.assertEqual([x.number for x in day.get_lessons(' algebra ')], [1, 2, 4])
        self.assertEqual(day.get_homework('biology')[0].attachments[0].name, 'task.pdf')

    def test_marks_preserve_attendance_and_string_points(self):
        lessons = DiaryDay.from_dict(self.payload).get_marks()
        self.assertEqual(lessons[0].marks[0].absence, 0)
        self.assertEqual(lessons[1].marks[0].point, '10')
        self.assertEqual(lessons[0].raw['subject'], 'Biology')

    def test_day_exposes_homework_and_flat_marks(self):
        day = DiaryDay.from_dict(self.payload)
        self.assertEqual([lesson.number for lesson in day.homework], [3, 4])
        self.assertEqual(day.marks[1].subject, 'Algebra')
        self.assertEqual(day.marks[1].date, date(2026, 11, 30))
        self.assertEqual(day.marks[1].mark.point, '10')

    @patch.object(NITClient, 'get_diary')
    def test_exact_day_and_missing_day(self, get):
        get.return_value = {'data': [self.payload, {'date': '2026-12-01T00:00:00Z', 'subjects': []}]}
        client = NITClient('token', 75, 'user')
        self.assertEqual(client.get_day('2026-12-01').lessons, [])
        self.assertIsNone(client.get_day(date(2026, 12, 2)))
        self.assertEqual(client.get_homework('2026-12-02'), [])
        self.assertEqual(client.get_day('2026-11-30').date, date(2026, 11, 30))

    def test_homework_updated_at(self):
        from datetime import datetime, timezone
        day = DiaryDay.from_dict({'date': '2026-12-04T00:00:00Z', 'subjects': [
            {'number': 1, 'subject': 'Algebra', 'homework': 'Ex 1', 'homeworkUpdatedAt': '2026-12-04T12:54:47.135Z'},
            {'number': 2, 'subject': 'Biology', 'homework': 'Ex 2'},
            {'number': 3, 'subject': 'Physics', 'homework': None, 'homeworkUpdatedAt': None},
        ]})
        self.assertEqual(
            day.lessons[0].homework_updated_at,
            datetime(2026, 12, 4, 12, 54, 47, 135000, tzinfo=timezone.utc),
        )
        self.assertIsNone(day.lessons[1].homework_updated_at)
        self.assertIsNone(day.lessons[2].homework_updated_at)
