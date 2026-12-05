import unittest
from unittest.mock import MagicMock, Mock, patch

from nit_tools import AuthResult, NITClient, NITError, Teacher


def teacher(user_id='teacher-1', full_name='Example Teacher', *, classes=None, subjects=None):
    return {
        'id': user_id, 'fullName': full_name, 'firstName': 'Example', 'lastName': 'Teacher',
        'middleName': None, 'email': 'teacher@example.invalid', 'phoneNumber': 'example-phone',
        'subjects': [
            {'schoolId': 75, 'schoolName': 'Example school', 'teacherClasses': classes or [],
             'subjects': subjects if subjects is not None else [{'id': 'math', 'name': 'Algebra'}],
             'roles': [{'displayName': 'Teacher'}]},
            {'schoolId': 999, 'schoolName': 'Other school', 'teacherClasses': [{'id': 'class-a', 'name': 'Other class'}],
             'subjects': [{'id': 'other', 'name': 'Music'}], 'roles': []},
        ],
        'isActive': True,
    }


def response(status, data=None):
    result = MagicMock()
    result.status_code = status
    result.ok = status < 400
    result.json.return_value = data
    result.headers = {}
    result.content = b''
    result.history = []
    return result


class TeacherTests(unittest.TestCase):
    def test_subjects_and_class_references_are_scoped_to_school(self):
        raw = teacher()
        parsed = Teacher.from_dict(raw, '75')
        self.assertEqual(parsed.subjects, ['Algebra'])
        self.assertEqual(parsed.teacher_classes, [])
        self.assertEqual(parsed.school_name, 'Example school')
        self.assertEqual(parsed.roles, ['Teacher'])
        self.assertEqual(parsed.phone, 'example-phone')
        self.assertIs(parsed.raw, raw)
        self.assertNotIn('example-phone', repr(parsed))
        self.assertNotIn('teacher@example.invalid', repr(parsed))

    def test_null_school_lists_are_supported(self):
        parsed = Teacher.from_dict({'id': 't', 'subjects': None}, 75)
        self.assertEqual(parsed.subjects, [])
        self.assertIsNone(parsed.email)
        self.assertIsNone(parsed.school_name)


class MyClassTests(unittest.TestCase):
    def setUp(self):
        self.client = NITClient('token', 75, 'student')
        self.group = self.client.my_class('class-a')

    @patch('nit_tools.client.requests.get')
    def test_request_matches_supplied_filters_and_uses_shared_session(self, get):
        auth = AuthResult('token', '75', 'student', {'user-agent': 'Browser'}, [
            {'name': 'session', 'value': 'secret', 'domain': '.nit.school', 'secure': True},
        ])
        get.return_value = response(200, {'data': [teacher()], 'total': 1})
        result = NITClient.from_auth(auth).my_class('class-a').get_teachers()
        self.assertEqual(result[0].full_name, 'Example Teacher')
        self.assertEqual(get.call_args.args[0], 'https://api.nit.school/api/v1/users')
        options = get.call_args.kwargs
        self.assertEqual(options['params']['filter[filters][0][value]'], 2)
        self.assertEqual(options['params']['filter[filters][1][value]'], 'class-a')
        self.assertEqual(options['params']['sort[0][field]'], 'fullName')
        self.assertNotIn('skip', options['params'])
        self.assertEqual(options['headers']['Alias'], 'users-all')
        self.assertEqual(options['headers']['Authorization'], 'Bearer token')
        self.assertEqual(next(iter(options['cookies'])).value, 'secret')

    @patch('nit_tools.my_class.time.sleep')
    def test_pagination_and_subject_filter(self, sleep):
        self.client._get = Mock(side_effect=[
            {'data': [teacher('b', 'Z Teacher')], 'total': 2},
            {'data': [teacher('a', 'A Teacher', subjects=[{'name': 'Physics'}])], 'total': 2},
        ])
        result = self.group.get_teachers(' algebra ', page_size=1)
        self.assertEqual([item.id for item in result], ['b'])
        sleep.assert_called_once_with(0.5)
        self.assertEqual(self.client._get.call_args.kwargs['params']['skip'], 1)

    def test_empty_class(self):
        self.client._get = Mock(return_value={'data': [], 'total': 0})
        self.assertEqual(self.group.get_teachers(), [])
        self.assertIsNone(self.group.get_class_teacher())

    def test_class_teacher_candidates_and_ambiguity(self):
        target = teacher(classes=[{'id': 'class-a', 'name': '9-A', 'hasNushRule': True}])
        self.client._get = Mock(return_value={'data': [target, teacher('teacher-2')], 'total': 2})
        self.assertEqual(self.group.get_class_teacher().id, 'teacher-1')
        other = teacher('teacher-3', classes=[{'id': 'class-a', 'name': '9-A'}])
        self.client._get.return_value = {'data': [target, other], 'total': 2}
        with self.assertRaises(ValueError):
            self.group.get_class_teacher()
        self.assertEqual(len(self.group.get_class_teachers()), 2)

    @patch('nit_tools.my_class.time.sleep')
    def test_repeated_page_cannot_loop_forever(self, sleep):
        self.client._get = Mock(return_value={'data': [teacher()], 'total': 2})
        with self.assertRaises(RuntimeError):
            self.group.get_teachers(page_size=1)
        self.assertEqual(self.client._get.call_count, 2)

    @patch('nit_tools.client.requests.get')
    def test_users_401_reauthenticates_once(self, get):
        refresh = Mock(return_value=AuthResult('new-token', '75', 'student'))
        get.side_effect = [response(401), response(200, {'data': [teacher()], 'total': 1})]
        self.client._reauthenticate = refresh
        self.group.get_teachers()
        refresh.assert_called_once_with()
        self.assertEqual(get.call_args.kwargs['headers']['Authorization'], 'Bearer new-token')
        self.assertEqual(get.call_args.kwargs['headers']['Alias'], 'users-all')

    @patch('nit_tools.client.requests.get')
    def test_users_403_is_not_retried(self, get):
        get.return_value = response(403)
        with self.assertRaises(NITError):
            self.group.get_teachers()
        self.assertEqual(get.call_count, 1)

    def test_validation(self):
        with self.assertRaises(ValueError):
            self.client.my_class(' ')
        with self.assertRaises(ValueError):
            self.group.get_teachers(page_size=0)
