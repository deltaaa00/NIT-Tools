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

    def test_simple_grid_contains_only_headers_and_marks(self):
        with tempfile.TemporaryDirectory() as folder:
            path = write_marks_report(
                [self.record('10'), self.record('12'), self.record('=literal', subject='Geometry')],
                date(2026, 11, 11), date(2026, 11, 12), Path(folder) / 'simple.xlsx',
                style='simple', report_type='detailed')
            with ZipFile(path) as book:
                sheet = ET.fromstring(book.read('xl/worksheets/sheet1.xml'))
                strings = ET.fromstring(book.read('xl/sharedStrings.xml'))
                texts = [''.join(item.itertext()) for item in strings.findall('s:si', NS)]
                cells = {cell.attrib['r']: cell for cell in sheet.findall('.//s:c', NS)}
                def value(ref):
                    return texts[int(cells[ref].find('s:v', NS).text)]
                self.assertEqual(value('A1'), 'Subject')
                self.assertEqual(value('B1'), '11.11')
                self.assertEqual(value('C1'), '12.11')
                self.assertEqual(value('B2'), '10, 12')
                self.assertEqual(value('B3'), '=literal')
                self.assertIsNone(sheet.find('s:autoFilter', NS))
                self.assertIsNone(sheet.find('s:mergeCells', NS))
                self.assertNotEqual(sheet.find('.//s:sheetView', NS).get('showGridLines'), '0')
                self.assertTrue(all(cell.find('s:f', NS) is None and 's' not in cell.attrib
                                    for cell in cells.values()))
                workbook = ET.fromstring(book.read('xl/workbook.xml'))
                self.assertEqual(len(workbook.findall('s:sheets/s:sheet', NS)), 1)

    def test_combo_contains_journal_summary_and_source_in_both_styles(self):
        with tempfile.TemporaryDirectory() as folder:
            for style, expected in (('simple', ['Marks', 'Summary', 'Grades']),
                                    ('styled', ['Detailed', 'Summary', 'Grades'])):
                with self.subTest(style=style):
                    path = write_marks_report([self.record('10'), self.record('12')],
                                              date(2026, 11, 11), date(2026, 11, 12),
                                              Path(folder) / 'combo.xlsx',
                                              style=style, report_type='combo')
                    with ZipFile(path) as book:
                        workbook = ET.fromstring(book.read('xl/workbook.xml'))
                        self.assertEqual([item.get('name') for item in workbook.findall('s:sheets/s:sheet', NS)], expected)
                        self.assertEqual(workbook.find('s:bookViews/s:workbookView', NS).get('activeTab', '0'), '0')
                        for index in range(1, 4):
                            sheet = ET.fromstring(book.read(f'xl/worksheets/sheet{index}.xml'))
                            view = sheet.find('s:sheetViews/s:sheetView', NS)
                            self.assertEqual(view.get('tabSelected', '0'), '1' if index == 1 else '0')
                        summary = ET.fromstring(book.read('xl/worksheets/sheet2.xml'))
                        cells = {cell.get('r'): cell for cell in summary.findall('.//s:c', NS)}
                        ref = 'D2' if style == 'simple' else 'E8'
                        self.assertEqual(float(cells[ref].find('s:v', NS).text), 11)

    def test_simple_summary_has_cached_statistics_and_source_grades(self):
        with tempfile.TemporaryDirectory() as folder:
            path = write_marks_report(
                [self.record('10'), self.record('12'), self.record('A', subject='Text')],
                date(2026, 11, 11), date(2026, 11, 12), Path(folder) / 'summary.xlsx',
                style='simple', report_type='summary')
            with ZipFile(path) as book:
                workbook = ET.fromstring(book.read('xl/workbook.xml'))
                self.assertEqual([item.get('name') for item in workbook.findall('s:sheets/s:sheet', NS)],
                                 ['Summary', 'Grades'])
                sheet = ET.fromstring(book.read('xl/worksheets/sheet1.xml'))
                cells = {cell.get('r'): cell for cell in sheet.findall('.//s:c', NS)}
                self.assertEqual(cells['D2'].find('s:v', NS).text, '11.0')
                self.assertIn('Grades!E2:E3', cells['D2'].find('s:f', NS).text)
                self.assertEqual(cells['C3'].find('s:v', NS).text, '0')
                self.assertNotEqual(sheet.find('.//s:sheetView', NS).get('showGridLines'), '0')
                self.assertIsNone(sheet.find('s:mergeCells', NS))

    def test_single_numeric_marks_are_numbers_in_all_report_styles(self):
        records = [self.record('10'), self.record('0', subject='Zero'),
                   self.record('10,5', subject='Decimal'),
                   self.record('A', subject='Letter'),
                   self.record('11', subject='Multiple'), self.record('12', subject='Multiple')]
        with tempfile.TemporaryDirectory() as folder:
            for style, report_type, sheet_name, numeric_ref in (
                ('simple', 'detailed', 'sheet1.xml', 'B2'),
                ('styled', 'detailed', 'sheet1.xml', 'B2'),
                ('styled', 'summary', 'sheet2.xml', 'E8'),
            ):
                with self.subTest(style=style, report_type=report_type):
                    path = write_marks_report(records, date(2026, 11, 11), date(2026, 11, 11),
                                              Path(folder) / 'numeric.xlsx',
                                              style=style, report_type=report_type)
                    with ZipFile(path) as book:
                        sheet = ET.fromstring(book.read('xl/worksheets/' + sheet_name))
                        cells = {cell.get('r'): cell for cell in sheet.findall('.//s:c', NS)}
                        cell = cells[numeric_ref]
                        self.assertNotEqual(cell.get('t'), 's')
                        self.assertEqual(float(cell.find('s:v', NS).text), 10)
                        if report_type == 'detailed' or style == 'simple':
                            strings = ET.fromstring(book.read('xl/sharedStrings.xml'))
                            texts = [''.join(item.itertext()) for item in strings]
                            # Sorted rows: Algebra, Decimal, Letter, Multiple, Zero.
                            self.assertEqual(float(cells['B3'].find('s:v', NS).text), 10.5)
                            self.assertEqual(float(cells['B6'].find('s:v', NS).text), 0)
                            self.assertEqual(texts[int(cells['B5'].find('s:v', NS).text)], '11, 12')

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
