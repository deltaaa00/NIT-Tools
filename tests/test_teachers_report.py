from pathlib import Path
import tempfile
import unittest
from unittest.mock import Mock
from xml.etree import ElementTree as ET
from zipfile import ZipFile

from nit_tools import NITClient, Teacher
from nit_tools.reports import write_teachers_report

NS = {'s': 'http://schemas.openxmlformats.org/spreadsheetml/2006/main'}


def example_teacher():
    return Teacher.from_dict({
        'id': 'teacher', 'fullName': '=Example Teacher', 'email': 'teacher@example.invalid',
        'phoneNumber': '0123456789', 'birthDay': '1980-01-01',
        'address': {'street': 'Example Street'}, 'isActive': True,
        'subjects': [{'schoolId': 75, 'schoolName': 'Example School',
                      'subjects': [{'name': 'Algebra'}, {'name': 'Geometry'}],
                      'teacherClasses': [{'id': 'class', 'name': '9-A'}],
                      'roles': [{'displayName': 'Teacher'}]}],
    }, 75)


class TeachersReportTests(unittest.TestCase):
    def test_report_content_borders_and_text_phone(self):
        with tempfile.TemporaryDirectory() as folder:
            path = write_teachers_report([example_teacher()], 'class', Path(folder) / 'teachers.xlsx')
            with ZipFile(path) as book:
                sheet = ET.fromstring(book.read('xl/worksheets/sheet1.xml'))
                strings = ET.fromstring(book.read('xl/sharedStrings.xml'))
                values = [''.join(item.itertext()) for item in strings.findall('s:si', NS)]
                cells = {item.attrib['r']: item for item in sheet.findall('.//s:c', NS)}
                self.assertEqual(values[int(cells['D2'].find('s:v', NS).text)], '0123456789')
                self.assertEqual(values[int(cells['G2'].find('s:v', NS).text)], 'Yes')
                self.assertEqual(values[int(cells['B2'].find('s:v', NS).text)], 'Algebra\nGeometry')
                self.assertEqual(values[int(cells['J1'].find('s:v', NS).text)], 'Home address')
                self.assertEqual(values[int(cells['J2'].find('s:v', NS).text)], 'Example Street')
                self.assertIn('Birth date', values)
                self.assertIn('1980-01-01', values)
                self.assertTrue(all(item.find('s:f', NS) is None for item in cells.values()))
                styles = ET.fromstring(book.read('xl/styles.xml')).find('s:cellXfs', NS)
                for item in cells.values():
                    self.assertNotEqual(styles[int(item.attrib['s'])].attrib['borderId'], '0')
                self.assertEqual(sheet.find('.//s:pane', NS).attrib['topLeftCell'], 'B2')

    def test_reuse_previously_fetched_teachers(self):
        client = NITClient('token', 75, 'student')
        client._get = Mock(side_effect=AssertionError('No new API request expected'))
        with tempfile.TemporaryDirectory() as folder:
            path = client.my_class('class').export_teachers(Path(folder) / 'teachers.xlsx', teachers=[example_teacher()])
            self.assertTrue(path.exists())
        client._get.assert_not_called()

    def test_empty_list_and_invalid_extension(self):
        with tempfile.TemporaryDirectory() as folder:
            path = write_teachers_report([], 'class', Path(folder) / 'empty.xlsx')
            with ZipFile(path) as book:
                self.assertIsNone(book.testzip())
                self.assertIn(b'No teachers found.', book.read('xl/sharedStrings.xml'))
            with self.assertRaises(ValueError):
                write_teachers_report([], 'class', Path(folder) / 'invalid.csv')
