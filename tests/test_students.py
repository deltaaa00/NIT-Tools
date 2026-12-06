from pathlib import Path
import tempfile
import unittest
from unittest.mock import Mock, patch
from xml.etree import ElementTree as ET
from zipfile import ZipFile

from nit_tools import NITClient, Student
from nit_tools.reports import write_students_report

NS = {'s': 'http://schemas.openxmlformats.org/spreadsheetml/2006/main'}


def student(index=0):
    return {
        'id': f'student-{index}', 'fullName': f'Student {index:02}',
        'firstName': 'Example', 'lastName': 'Student', 'email': 'student@example.invalid',
        'phoneNumber': '0123456789', 'birthDay': '2012-01-01',
        'address': {'street': 'Example Street'}, 'relations': [{'id': 'relation-id'}],
        'subjects': [
            {'schoolId': 999, 'schoolName': 'Other School', 'class': {'id': 'wrong', 'name': 'Other'}},
            {'schoolId': 75, 'schoolName': 'Example School', 'class': {'id': 'class-a', 'name': '9-A', 'hasNushRule': True},
             'roles': [{'displayName': 'Student'}]},
        ], 'isActive': True,
    }


class StudentsTests(unittest.TestCase):
    def setUp(self):
        self.client = NITClient('token', 75, 'student-0', class_id='class-a')
        self.group = self.client.my_class()

    def test_student_membership_and_private_repr(self):
        parsed = Student.from_dict(student(), 75, 'class-a')
        self.assertEqual(parsed.class_name, '9-A')
        self.assertEqual(parsed.class_id, 'class-a')
        self.assertTrue(parsed.class_info.has_nush_rule)
        self.assertEqual(parsed.school_name, 'Example School')
        self.assertEqual(parsed.relations, [{'id': 'relation-id'}])
        self.assertNotIn('0123456789', repr(parsed))
        self.assertNotIn('relation-id', repr(parsed))

    @patch('nit_tools.my_class.time.sleep')
    def test_fetches_all_26_students_with_exact_filters(self, sleep):
        self.client._get = Mock(side_effect=[
            {'data': [student(i) for i in range(20)], 'total': 26},
            {'data': [student(i) for i in range(20, 26)], 'total': 26},
        ])
        result = self.group.get_students()
        self.assertEqual(len(result), 26)
        params = self.client._get.call_args.kwargs['params']
        self.assertEqual(params['skip'], 20)
        self.assertEqual(params['filter[filters][0][value]'], 1)
        self.assertEqual(params['filter[filters][1][value]'], 'class-a')
        self.assertEqual(params['filter[filters][2][field]'], 'includeRelations')
        self.assertEqual(params['filter[filters][2][value]'], 'true')
        self.assertEqual(self.client._get.call_args.kwargs['alias'], 'users-all')
        sleep.assert_called_once_with(0.5)

    def test_find_student_and_optional_relations(self):
        self.client._get = Mock(return_value={'data': [student()], 'total': 1})
        self.assertEqual(self.group.get_student('student-0').id, 'student-0')
        self.assertIsNone(self.group.get_student('missing'))
        self.group.get_students(include_relations=False)
        self.assertNotIn('filter[filters][2][field]', self.client._get.call_args.kwargs['params'])

    def test_excel_reuses_list_and_excludes_sensitive_extra_fields(self):
        self.client._get = Mock(side_effect=AssertionError('No API call expected'))
        with tempfile.TemporaryDirectory() as folder:
            path = self.group.export_students(Path(folder) / 'students.xlsx', students=[Student.from_dict(student(), 75, 'class-a')])
            with ZipFile(path) as book:
                sheet = ET.fromstring(book.read('xl/worksheets/sheet1.xml'))
                strings = ET.fromstring(book.read('xl/sharedStrings.xml'))
                values = [''.join(item.itertext()) for item in strings.findall('s:si', NS)]
                self.assertIn('0123456789', values)
                self.assertIn('9-A', values)
                self.assertIn('Home address', values)
                self.assertIn('Example Street', values)
                self.assertIn('Birth date', values)
                self.assertIn('2012-01-01', values)
                self.assertIn('[{"id": "relation-id"}]', values)
                self.assertEqual(sheet.find('.//s:pane', NS).attrib['topLeftCell'], 'B2')
        self.client._get.assert_not_called()

    def test_empty_excel(self):
        with tempfile.TemporaryDirectory() as folder:
            path = write_students_report([], 'class-a', Path(folder) / 'empty.xlsx')
            with ZipFile(path) as book:
                self.assertIn(b'No students found.', book.read('xl/sharedStrings.xml'))

    def test_extra_fields_align_across_students_and_preserve_literal_values(self):
        first = student(0)
        first.update(sex=0, emailConfirmed=False, workPlace={'position': '=Example'},
                     additionalInfo={'interests': ['Music', 'Art']})
        second = student(1)
        second.pop('birthDay')
        second['customField'] = 'Only second student'
        with tempfile.TemporaryDirectory() as folder:
            path = write_students_report(
                [Student.from_dict(second, 75), Student.from_dict(first, 75)],
                'class-a', Path(folder) / 'extra.xlsx')
            with ZipFile(path) as book:
                sheet = ET.fromstring(book.read('xl/worksheets/sheet1.xml'))
                strings = ET.fromstring(book.read('xl/sharedStrings.xml'))
                values = [''.join(item.itertext()) for item in strings.findall('s:si', NS)]
                cells = {item.attrib['r']: item for item in sheet.findall('.//s:c', NS)}

                def value(ref):
                    node = cells[ref].find('s:v', NS)
                    return values[int(node.text)] if node is not None else None

                columns = {value(ref): ref[:-1] for ref in cells if ref.endswith('1')}
                self.assertEqual(value(columns['Birth date'] + '2'), '2012-01-01')
                self.assertIsNone(value(columns['Birth date'] + '3'))
                self.assertEqual(value(columns['sex'] + '2'), '0')
                self.assertEqual(value(columns['emailConfirmed'] + '2'), 'false')
                self.assertEqual(value(columns['workPlace.position'] + '2'), '=Example')
                self.assertEqual(value(columns['additionalInfo.interests'] + '2'), '["Music", "Art"]')
                self.assertEqual(value(columns['customField'] + '3'), 'Only second student')
                self.assertTrue(all(cell.find('s:f', NS) is None for cell in cells.values()))
                self.assertNotIn('Other School', values)
