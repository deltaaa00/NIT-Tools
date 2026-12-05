from datetime import date
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from xml.etree import ElementTree as ET
from zipfile import ZipFile

from nit_tools import Mark, MarkRecord, NITClient
from nit_tools.reports import write_marks_report

NS = {'s': 'http://schemas.openxmlformats.org/spreadsheetml/2006/main'}


def day(value, marks=None):
    return {'date': value + 'T00:00:00Z', 'subjects': [
        {'number': 1, 'subject': 'Algebra', 'marks': marks or []},
    ]}


class PeriodTests(unittest.TestCase):
    @patch('nit_tools.client.time.sleep')
    @patch.object(NITClient, 'get_diary')
    def test_report_pauses_only_between_actual_requests(self, get, sleep):
        get.side_effect = [{'data': [day('2026-11-10'), day('2026-11-11')]}, {'data': [day('2026-11-12')]}]
        NITClient('token', 75, 'user').get_days_between('2026-11-10', '2026-11-12')
        self.assertEqual(get.call_count, 2)
        sleep.assert_called_once_with(0.5)

    @patch.object(NITClient, 'get_diary')
    def test_batch_response_is_reused_and_period_is_inclusive(self, get):
        get.return_value = {'data': [day('2026-11-10'), day('2026-11-11'), day('2026-11-12')]}
        result = NITClient('token', 75, 'user').get_days_between('2026-11-11', '2026-11-12')
        self.assertEqual([item.date for item in result], [date(2026, 11, 11), date(2026, 11, 12)])
        get.assert_called_once_with(date(2026, 11, 11))

    @patch.object(NITClient, 'get_diary')
    def test_mark_dates_deduplication_and_missing_dates(self, get):
        duplicate = {'id': 'a', 'point': '10', 'day': '2026-11-11T00:00:00Z'}
        get.return_value = {'data': [day('2026-11-11', [duplicate, duplicate,
            {'point': '12'}, {'point': '12'},
            {'id': 'outside', 'point': '8', 'day': '2026-11-10T00:00:00Z'}])]}
        client = NITClient('token', 75, 'user')
        result = client.get_marks_between('2026-11-11', '2026-11-12', subject=' algebra ')
        self.assertEqual([item.mark.point for item in result], ['10', '12', '12'])
        self.assertEqual(get.call_count, 2)

    def test_invalid_period(self):
        with self.assertRaises(ValueError):
            NITClient('token', 75, 'user').get_marks_between('2026-12-01', '2026-11-01')


class ReportTests(unittest.TestCase):
    def record(self, point, subject='Algebra', **raw):
        return MarkRecord(date(2026, 11, 11), subject, 1, Mark.from_dict({'point': point, **raw}))

    def test_detailed_journal_dates_marks_and_borders(self):
        with tempfile.TemporaryDirectory() as folder:
            path = write_marks_report([self.record('10'), self.record('12')], date(2026, 11, 10), date(2026, 11, 12), Path(folder) / 'journal.xlsx', report_type='detailed')
            with ZipFile(path) as book:
                sheet = ET.fromstring(book.read('xl/worksheets/sheet1.xml'))
                strings = ET.fromstring(book.read('xl/sharedStrings.xml'))
                text = [''.join(item.itertext()) for item in strings.findall('s:si', NS)]
                cells = {cell.attrib['r']: cell for cell in sheet.findall('.//s:c', NS)}
                self.assertEqual(text[int(cells['A1'].find('s:v', NS).text)], 'Subject')
                self.assertEqual(text[int(cells['A2'].find('s:v', NS).text)], 'Algebra')
                self.assertEqual(text[int(cells['C2'].find('s:v', NS).text)], '10, 12')
                self.assertIsNone(cells['B2'].find('s:v', NS))
                self.assertIsNone(cells['D2'].find('s:v', NS))
                self.assertEqual(text[int(cells['B1'].find('s:v', NS).text)], '10.11.2026')
                self.assertEqual(text[int(cells['D1'].find('s:v', NS).text)], '12.11.2026')
                self.assertIsNone(sheet.find('s:mergeCells', NS))
                self.assertEqual(sheet.find('.//s:pane', NS).attrib['topLeftCell'], 'B2')
                styles = ET.fromstring(book.read('xl/styles.xml')).find('s:cellXfs', NS)
                for cell in cells.values():
                    self.assertNotEqual(styles[int(cell.attrib['s'])].attrib['borderId'], '0')

    def test_saved_excel_numeric_caches_and_safe_text(self):
        records = [self.record('10'), self.record('12'), self.record('', absense=0),
                   self.record(None, 'Music', letterMark='A'), self.record('=1+1', '=Subject')]
        with tempfile.TemporaryDirectory() as folder:
            path = write_marks_report(records, date(2026, 11, 1), date(2026, 11, 30), Path(folder) / 'report.xlsx')
            with ZipFile(path) as book:
                summary = ET.fromstring(book.read('xl/worksheets/sheet1.xml'))
                details = ET.fromstring(book.read('xl/worksheets/sheet2.xml'))
                # Four grade records, excluding the attendance-only entry.
                cells = details.findall('.//s:sheetData/s:row/s:c', NS)
                mark_cells = [cell for cell in cells if cell.attrib['r'].startswith('E') and int(cell.attrib['r'][1:]) >= 8]
                self.assertEqual(len(mark_cells), 4)
                self.assertTrue(all(cell.find('s:f', NS) is None for cell in cells))
                formulas = {cell.attrib['r']: cell for cell in summary.findall('.//s:c', NS) if cell.find('s:f', NS) is not None}
                # Alphabetical subject grouping puts Algebra on row 9.
                self.assertEqual(float(formulas['E9'].find('s:v', NS).text), 11)
                self.assertEqual(float(formulas['F9'].find('s:v', NS).text), 10)
                self.assertEqual(float(formulas['G9'].find('s:v', NS).text), 12)
                self.assertEqual(float(formulas['D10'].find('s:v', NS).text), 0)
                self.assertIsNone(formulas['E10'].find('s:v', NS).text)

    def test_empty_report_and_atomic_failure(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / 'report.xlsx'
            write_marks_report([], date(2026, 11, 1), date(2026, 11, 30), path)
            self.assertTrue(ZipFile(path).testzip() is None)
            original = path.read_bytes()
            with patch('xlsxwriter.Workbook', side_effect=OSError('disk error')):
                with self.assertRaises(OSError):
                    write_marks_report([], date(2026, 11, 1), date(2026, 11, 30), path)
            self.assertEqual(path.read_bytes(), original)
            self.assertEqual(list(Path(folder).iterdir()), [path])
