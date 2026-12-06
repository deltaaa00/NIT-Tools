"""Check the plain style through the public contact/profile export methods."""
from pathlib import Path
import tempfile
import unittest
from unittest.mock import Mock
from xml.etree import ElementTree as ET
from zipfile import ZipFile

from nit_tools import NITClient, Student, UserProfile
from test_students import student
from test_teachers_report import example_teacher
from test_user import profile

NS = {'s': 'http://schemas.openxmlformats.org/spreadsheetml/2006/main'}


class SimpleContactTests(unittest.TestCase):
    def test_all_contact_exports_keep_plain_grid_and_literal_data(self):
        client = NITClient('token', 75, 'student', class_id='class')
        client._get = Mock(side_effect=AssertionError('Supplied data must be reused'))
        group = client.my_class()
        with tempfile.TemporaryDirectory() as folder:
            exports = [
                (lambda path: group.export_students(
                    path, students=[Student.from_dict(student(), 75)], style='simple'),
                 1, 'Student 00'),
                (lambda path: group.export_teachers(
                    path, teachers=[example_teacher()], style='simple'),
                 1, '=Example Teacher'),
                (lambda path: client.export_user(
                    path, user=UserProfile.from_dict(profile(), 75), style='simple'),
                 3, '=Literal text'),
            ]
            for index, (export, sheet_count, expected) in enumerate(exports):
                with self.subTest(export=index):
                    path = export(Path(folder) / f'{index}.xlsx')
                    with ZipFile(path) as book:
                        strings = ET.fromstring(book.read('xl/sharedStrings.xml'))
                        values = [''.join(item.itertext()) for item in strings.findall('s:si', NS)]
                        self.assertIn(expected, values)
                        self.assertIn('0123456789', values)
                        sheets = [name for name in book.namelist()
                                  if name.startswith('xl/worksheets/sheet') and name.endswith('.xml')]
                        self.assertEqual(len(sheets), sheet_count)
                        for name in sheets:
                            sheet = ET.fromstring(book.read(name))
                            self.assertNotEqual(sheet.find('.//s:sheetView', NS).get('showGridLines'), '0')
                            for element in ('s:autoFilter', 's:mergeCells', './/s:pane', './/s:f'):
                                self.assertIsNone(sheet.find(element, NS))
                            cells = sheet.findall('.//s:c', NS)
                            self.assertEqual(cells[0].get('r'), 'A1')
                            self.assertTrue(all('s' not in cell.attrib for cell in cells))
        client._get.assert_not_called()
