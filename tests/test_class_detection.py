from pathlib import Path
import tempfile
import unittest

from nit_tools import AuthResult, NITClient, load_auth, save_auth
from nit_tools.auth import _profile_classes


class ClassDetectionTests(unittest.TestCase):
    def test_profile_class_is_scoped_to_student_and_school(self):
        payload = {'data': [
            {'id': 'student', 'subjects': [
                {'schoolId': 75, 'class': {'id': 'my-class', 'name': '9-A'}},
                {'schoolId': 99, 'class': {'id': 'other-school-class'}},
            ]},
            {'id': 'other-student', 'subjects': [{'schoolId': 75, 'class': {'id': 'other-class'}}]},
            {'id': 'teacher', 'subjects': [{'schoolId': 75, 'class': None,
                'teacherClasses': [{'id': 'wrong-class'}]}]},
        ]}
        found = _profile_classes(payload)
        self.assertEqual(found[('75', 'student')], {'my-class'})
        self.assertEqual(found[('99', 'student')], {'other-school-class'})
        self.assertNotIn(('75', 'teacher'), found)

    def test_ambiguous_profile_classes_are_not_silently_chosen(self):
        found = _profile_classes({'id': 'student', 'subjects': [
            {'schoolId': 75, 'class': {'id': 'first'}},
            {'schoolId': 75, 'class': {'id': 'second'}},
        ]})
        self.assertEqual(found[('75', 'student')], {'first', 'second'})

    def test_default_class_and_explicit_override(self):
        auth = AuthResult('token', '75', 'student', class_id='detected')
        client = NITClient.from_auth(auth)
        self.assertEqual(client.my_class().class_id, 'detected')
        self.assertEqual(client.my_class('explicit').class_id, 'explicit')
        self.assertEqual(NITClient.from_auth(auth, class_id='override').my_class().class_id, 'override')
        with self.assertRaises(ValueError):
            client.my_class(' ')
        with self.assertRaisesRegex(ValueError, 'not detected'):
            NITClient('token', '75', 'student').my_class()

    def test_class_id_survives_auth_file_round_trip(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / 'auth.json'
            save_auth(path, AuthResult('token', '75', 'student', class_id='detected'))
            self.assertEqual(load_auth(path).class_id, 'detected')
