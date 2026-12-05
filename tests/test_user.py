from datetime import date
from pathlib import Path
import tempfile
import unittest
from unittest.mock import Mock, patch
from xml.etree import ElementTree as ET
from zipfile import ZipFile

from nit_tools import NITClient, UserProfile
from nit_tools.reports import write_user_report

NS = {'s': 'http://schemas.openxmlformats.org/spreadsheetml/2006/main'}


def profile(user_id='student'):
    return {
        'id': user_id, 'fullName': 'Example Student', 'firstName': 'Example', 'lastName': 'Student',
        'email': 'user@example.invalid', 'phoneNumber': '0123456789', 'birthDay': '2012-06-28T00:00:00Z',
        'sex': 0, 'code': 'CODE001', 'emailConfirmed': False,
        'subjects': [
            {'schoolId': 999, 'schoolName': 'Other', 'class': {'id': 'other', 'name': 'Other'}},
            {'schoolId': 75, 'schoolName': 'Example School', 'class': {'id': 'class-a', 'name': '9-A'},
             'roles': [{'displayName': 'Student'}], 'isStudent': True},
        ],
        'relations': [{'id': 'relation', 'firstName': 'Example', 'lastName': 'Related',
                       'phoneNumber': '0987654321', 'type': 0}],
        'address': {'city': 'Example City'}, 'additionalInfo': {'interests': '=Literal text'},
        'profileImage': 'https://example.invalid/image.jpeg?signature=example',
    }


class UserTests(unittest.TestCase):
    def test_typed_profile(self):
        user = UserProfile.from_dict(profile(), 75)
        self.assertEqual(user.birth_date, date(2012, 6, 28))
        self.assertEqual(user.class_id, 'class-a')
        self.assertEqual(user.class_name, '9-A')
        self.assertEqual(user.school.name, 'Example School')
        self.assertEqual(user.relations[0].full_name, 'Related Example')
        self.assertEqual(user.relations[0].type, 0)
        self.assertNotIn('user@example.invalid', repr(user))
        self.assertNotIn('0987654321', repr(user.relations[0]))

    def test_missing_and_redacted_dates(self):
        for birthday in (None, '', '28T00:00:00Z'):
            data = profile()
            data['birthDay'] = birthday
            self.assertIsNone(UserProfile.from_dict(data, 75).birth_date)

    def test_current_user_and_explicit_user(self):
        client = NITClient('token', 75, 'student')
        client._get = Mock(return_value=profile())
        client.get_user()
        client._get.assert_called_once_with('/users/student', params={}, alias='users')
        self.assertEqual(client.class_id, 'class-a')
        client._get.return_value = profile('other')
        client.class_id = 'keep-own-class'
        client.get_user('other')
        self.assertEqual(client.class_id, 'keep-own-class')

    def test_user_id_is_encoded_as_one_path_segment(self):
        client = NITClient('token', 75, 'student')
        client._get = Mock(return_value=profile('other/id'))
        client.get_user('other/id')
        client._get.assert_called_once_with('/users/other%2Fid', params={}, alias='users')

    def test_excel_date_and_literal_text(self):
        with tempfile.TemporaryDirectory() as folder:
            path = write_user_report(UserProfile.from_dict(profile(), 75), Path(folder) / 'user.xlsx')
            with ZipFile(path) as book:
                root = ET.fromstring(book.read('xl/workbook.xml'))
                self.assertEqual([item.attrib['name'] for item in root.find('s:sheets', NS)], ['Profile', 'Schools', 'Relations'])
                sheet = ET.fromstring(book.read('xl/worksheets/sheet1.xml'))
                values = ET.fromstring(book.read('xl/sharedStrings.xml'))
                strings = [''.join(item.itertext()) for item in values.findall('s:si', NS)]
                cells = {item.attrib['r']: item for item in sheet.findall('.//s:c', NS)}
                date_cell = cells['B9']
                self.assertIsNone(date_cell.attrib.get('t'))
                self.assertGreater(float(date_cell.find('s:v', NS).text), 40000)
                styles = ET.fromstring(book.read('xl/styles.xml'))
                style = styles.find('s:cellXfs', NS)[int(date_cell.attrib['s'])]
                number_formats = {item.attrib['numFmtId']: item.attrib['formatCode'] for item in styles.find('s:numFmts', NS)}
                self.assertEqual(number_formats[style.attrib['numFmtId']], 'dd.mm.yyyy')
                self.assertIn('0123456789', strings)
                self.assertIn('=Literal text', strings)
                self.assertIn('No', strings)
                self.assertIn('0', strings)
                self.assertIsNotNone(sheet.find('s:hyperlinks', NS))
                self.assertTrue(all(item.find('s:f', NS) is None for item in cells.values()))

    def test_export_reuses_profile_and_validates_conflicting_ids(self):
        client = NITClient('token', 75, 'student')
        client._get = Mock(side_effect=AssertionError('No additional request expected'))
        user = UserProfile.from_dict(profile(), 75)
        with tempfile.TemporaryDirectory() as folder:
            path = client.export_user(Path(folder) / 'user.xlsx', user=user)
            self.assertTrue(path.exists())
            with self.assertRaises(ValueError):
                client.export_user(Path(folder) / 'user.xlsx', user=user, user_id='other')
        client._get.assert_not_called()
