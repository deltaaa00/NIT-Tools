"""Excel grade reports generated from dated API mark records."""

from collections import defaultdict
from datetime import date, datetime, timedelta
from decimal import Decimal, InvalidOperation
import json
import logging
from pathlib import Path
import tempfile
from typing import TYPE_CHECKING

from .models import MarkRecord

if TYPE_CHECKING:
    from .my_class import Student, Teacher
    from .user import UserProfile

logger = logging.getLogger(__name__)


def _validate_style(style: str) -> None:
    if style not in {'styled', 'simple'}:
        raise ValueError('style must be styled or simple')


def _simple_table(book, name, headers, rows):
    """Write only headers and values, keeping Excel's native grid visible."""
    sheet = book.add_worksheet(name)
    sheet.hide_gridlines(0)
    sheet.write_row(0, 0, headers)
    for row, values in enumerate(rows, 1):
        for col, value in enumerate(values):
            if value is None or value == '':
                continue
            if isinstance(value, (int, float)) and not isinstance(value, bool):
                sheet.write_number(row, col, value)
            else:
                sheet.write_string(row, col, str(value))
    for col in range(len(headers)):
        width = max([len(str(headers[col])),
                     *(len(str(row[col] or '')) for row in rows)])
        sheet.set_column(col, col, min(60, max(10, width + 1)))
    return sheet


def _write_simple_marks(book, grades, start, end):
    days = (end - start).days + 1
    grouped = defaultdict(lambda: defaultdict(list))
    for record in grades:
        grouped[record.subject][record.date].append(record)
    rows = [[subject, *[_day_value(marks.get(start + timedelta(days=i), []))
                       for i in range(days)]] for subject, marks in grouped.items()]
    _simple_table(book, 'Marks',
                  ['Subject', *[(start + timedelta(days=i)).strftime('%d.%m')
                                for i in range(days)]], rows)


def _write_simple_summary(book, grades):
    summary = _simple_table(book, 'Summary',
                            ['Subject', 'All marks', 'Numeric marks', 'Average', 'Minimum', 'Maximum'], [])
    rows = []
    grouped = defaultdict(list)
    for row, record in enumerate(grades, 2):
        numeric = _numeric_point(record)
        grouped[record.subject].append((row, numeric))
        rows.append([record.date.isoformat(), record.subject, record.lesson_number,
                     numeric if numeric is not None else _display_value(record), numeric,
                     *['' if record.mark.raw.get(key) is None else str(record.mark.raw[key])
                       for key in ('journalDayColumnName', 'notes', 'id')]])
    _simple_table(book, 'Grades',
                  ['Date', 'Subject', 'Lesson', 'Mark', 'Numeric point', 'Assessment', 'Notes', 'Mark ID'], rows)
    summary.set_column(0, 0, 38)
    summary.set_column(1, 5, 16)
    for row, (subject, items) in enumerate(grouped.items(), 1):
        values = [value for _, value in items if value is not None]
        first, last = items[0][0], items[-1][0]
        points = f'Grades!E{first}:E{last}'
        summary.write_string(row, 0, subject)
        summary.write_formula(row, 1, f'=COUNTA(Grades!D{first}:D{last})', None, len(items))
        summary.write_formula(row, 2, f'=COUNT({points})', None, len(values))
        for col, function, cached in (
            (3, 'AVERAGE', sum(values) / len(values) if values else ''),
            (4, 'MIN', min(values) if values else ''),
            (5, 'MAX', max(values) if values else ''),
        ):
            summary.write_formula(row, col, f'=IF(C{row + 1}=0,"",{function}({points}))', None, cached)
    summary.activate()


def _display_value(record: MarkRecord) -> str:
    if record.mark.point is not None and str(record.mark.point).strip():
        return str(record.mark.point)
    for key in ('customMark', 'leveledMark', 'letterMark'):
        value = record.mark.raw.get(key)
        if value is not None and value != '':
            return json.dumps(value, ensure_ascii=False) if isinstance(value, (dict, list)) else str(value)
    return ''


def _numeric_point(record: MarkRecord) -> float | None:
    """Only numeric point grades participate in the arithmetic summary."""
    if record.mark.point is None:
        return None
    try:
        value = Decimal(str(record.mark.point).strip().replace(',', '.'))
        if value.is_finite():
            number = float(value)
            if abs(number) != float('inf'):
                return number
    except InvalidOperation:
        pass
    return None


def _day_value(records: list[MarkRecord]) -> str | float:
    """Keep multiple marks together; use numbers for single numeric grades."""
    if len(records) == 1:
        numeric = _numeric_point(records[0])
        if numeric is not None:
            return numeric
    return ', '.join(_display_value(record) for record in records)


def _write_detailed(book, grades: list[MarkRecord], start: date, end: date) -> None:
    """Create a journal grid with a column for every calendar day."""
    sheet = book.add_worksheet('Detailed')
    base = {'font_name': 'Helvetica Neue', 'font_size': 10, 'valign': 'vcenter',
            'border': 1, 'border_color': '#BCC5CD'}
    heading = book.add_format({**base, 'bold': True, 'bg_color': '#E8EBEE', 'align': 'center'})
    subject_format = book.add_format({**base, 'bold': True, 'text_wrap': True})
    cell_formats = [book.add_format({**base, 'align': 'center', 'text_wrap': True, 'bg_color': color})
                    for color in ('#FFFFFF', '#F5F7F9')]
    days = (end - start).days + 1
    sheet.hide_gridlines(2)
    sheet.set_column(0, 0, 42)
    sheet.set_column(1, days, 13)
    sheet.set_row(0, 30)
    sheet.write_string(0, 0, 'Subject', heading)
    for offset in range(days):
        current = start + timedelta(days=offset)
        sheet.write_string(0, offset + 1, current.strftime('%d.%m.%Y'), heading)
    grouped = defaultdict(lambda: defaultdict(list))
    for record in grades:
        grouped[record.subject][record.date].append(record)
    for row, (subject, marks_by_date) in enumerate(grouped.items(), start=1):
        sheet.write_string(row, 0, subject, subject_format)
        max_lines = 2
        for offset in range(days):
            values = marks_by_date.get(start + timedelta(days=offset), [])
            value = _day_value(values)
            text = str(value)
            fmt = cell_formats[(row - 1) % 2]
            if isinstance(value, float):
                sheet.write_number(row, offset + 1, value, fmt)
            elif text:
                sheet.write_string(row, offset + 1, text, fmt)
                max_lines = max(max_lines, (len(text) + 9) // 10)
            else:
                sheet.write_blank(row, offset + 1, None, fmt)
        subject_lines = (len(subject) + 36) // 37
        sheet.set_row(row, max(32, 15 * max(max_lines, subject_lines)))
    if not grouped:
        sheet.write_string(1, 0, 'No grade records for this period.', subject_format)
        for col in range(1, days + 1):
            sheet.write_blank(1, col, None, cell_formats[0])
        sheet.set_row(1, 32)
    sheet.freeze_panes(1, 1)
    if grouped:
        sheet.autofilter(0, 0, len(grouped), days)
    sheet.set_landscape()
    sheet.set_paper(8)
    sheet.fit_to_pages(0, 1)
    sheet.repeat_rows(0)
    sheet.repeat_columns(0)
    sheet.print_area(0, 0, max(1, len(grouped)), days)


def write_marks_report(
    records: list[MarkRecord], start: date, end: date, path: Path,
    *, report_type: str = 'summary', style: str = 'styled',
) -> Path:
    """Write summary and source grades, with formula results cached for viewers.

    Attendance-only records are excluded. Averages are unweighted arithmetic
    means of numeric point grades, not official semester grades.
    """
    import xlsxwriter

    _validate_style(style)
    if start > end:
        raise ValueError('start must be on or before end')
    if report_type not in {'summary', 'detailed', 'combo'}:
        raise ValueError('report_type must be summary, detailed or combo')
    if report_type in {'detailed', 'combo'} and (end - start).days + 2 > 16384:
        raise ValueError('Detailed report exceeds the Excel column limit')
    path = Path(path)
    if path.suffix.lower() != '.xlsx':
        raise ValueError('Report path must have an .xlsx extension')
    grades = sorted(
        (record for record in records if start <= record.date <= end and _display_value(record)),
        key=lambda record: (record.subject.casefold(), record.date, record.lesson_number),
    )
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = None
    try:
        with tempfile.NamedTemporaryFile(dir=path.parent, suffix='.xlsx', delete=False) as handle:
            temporary = Path(handle.name)
        with xlsxwriter.Workbook(str(temporary), {'strings_to_formulas': False, 'strings_to_urls': False}) as book:
            book.set_properties({'title': 'NIT grade report', 'comments': 'Source: NIT student diary API'})
            if report_type == 'combo':
                if style == 'simple':
                    _write_simple_marks(book, grades, start, end)
                    _write_simple_summary(book, grades)
                else:
                    _write_detailed(book, grades, start, end)
                    _write_summary(book, grades, start, end)
                book.worksheets()[0].activate()
            elif style == 'simple' and report_type == 'summary':
                _write_simple_summary(book, grades)
            elif style == 'simple':
                _write_simple_marks(book, grades, start, end)
            elif report_type == 'detailed':
                _write_detailed(book, grades, start, end)
            else:
                _write_summary(book, grades, start, end)
        temporary.replace(path)
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)
    logger.info('Saved %s Excel report with %s grade records to %s', report_type, len(grades), path)
    return path


def _write_summary(book, grades: list[MarkRecord], start: date, end: date) -> None:
    summary = book.add_worksheet('Summary')
    details = book.add_worksheet('Grades')
    base = {'font_name': 'Helvetica Neue', 'font_size': 10, 'valign': 'vcenter', 'border': 1, 'border_color': '#BCC5CD'}
    body = book.add_format(base)
    plain = book.add_format({**base, 'border': 0})
    title = book.add_format({**base, 'font_size': 14, 'bold': True, 'border': 0, 'bottom': 1, 'bottom_color': '#B8BDC3'})
    header = book.add_format({**base, 'bold': True, 'bg_color': '#E8EBEE', 'text_wrap': True})
    note = book.add_format({**base, 'border': 0, 'font_color': '#626B73'})
    number = book.add_format({**base, 'num_format': '0.00'})
    date_format = book.add_format({**base, 'num_format': 'dd.mm.yyyy'})
    wrap = book.add_format({**base, 'text_wrap': True})
    for sheet, label, last_col in ((summary, 'Grade summary', 6), (details, 'Grade details', 8)):
        sheet.hide_gridlines(2)
        sheet.set_column('A:A', 2)
        sheet.set_column(1, last_col, 18, plain)
        sheet.set_column('B:B', 38 if sheet is summary else 13, plain)
        sheet.set_default_row(14)
        sheet.merge_range(1, 1, 1, last_col, label, title)
        sheet.merge_range(2, 1, 2, last_col, sheet.name, note)
        sheet.merge_range(3, 1, 3, last_col, f'Period: {start:%d.%m.%Y} to {end:%d.%m.%Y}', note)
        sheet.freeze_panes(7, 2)
        sheet.set_landscape()
        sheet.fit_to_pages(1, 0)
        sheet.set_paper(9)
        sheet.repeat_rows(6)
    summary.merge_range('B5:G5', 'Unweighted numeric averages; these are not official semester grades.', note)
    details.merge_range('B5:I5', 'Source: https://api.nit.school/api/v1/dashboard/diary', note)
    summary.write_row('B7', ['Subject', 'All marks', 'Numeric marks', 'Average', 'Minimum', 'Maximum'], header)
    details.write_row('B7', ['Date', 'Subject', 'Lesson', 'Mark', 'Numeric point', 'Assessment', 'Notes', 'Mark ID'], header)
    details.set_column('C:C', 38, plain)
    details.set_column('D:F', 14, plain)
    details.set_column('G:H', 36, plain)
    details.set_column('I:I', 28, plain)
    for sheet in (summary, details):
        sheet.set_row(6, 28)
    grouped = defaultdict(list)
    for row, record in enumerate(grades, start=7):
        grouped[record.subject].append((row + 1, _numeric_point(record)))
        details.write_datetime(row, 1, datetime.combine(record.date, datetime.min.time()), date_format)
        details.write_string(row, 2, record.subject, body)
        details.write_number(row, 3, record.lesson_number, body)
        numeric = _numeric_point(record)
        if numeric is not None:
            details.write_number(row, 4, numeric, body)
        else:
            details.write_string(row, 4, _display_value(record), body)
        if numeric is not None:
            details.write_number(row, 5, numeric, number)
        else:
            details.write_blank(row, 5, None, number)
        for column, key in ((6, 'journalDayColumnName'), (7, 'notes'), (8, 'id')):
            value = record.mark.raw.get(key)
            text = '' if value is None else str(value)
            fmt = wrap if column in (6, 7) else body
            if text:
                details.write_string(row, column, text, fmt)
            else:
                details.write_blank(row, column, None, fmt)
        details.set_row(row, 42)
    for row, (subject, items) in enumerate(grouped.items(), start=7):
        first, last = items[0][0], items[-1][0]
        values = [value for _, value in items if value is not None]
        point_range = f"Grades!F{first}:F{last}"
        mark_range = f"Grades!E{first}:E{last}"
        summary.write_string(row, 1, subject, body)
        summary.write_formula(row, 2, f'=COUNTA({mark_range})', body, len(items))
        summary.write_formula(row, 3, f'=COUNT({point_range})', body, len(values))
        for column, function, cached in (
            (4, 'AVERAGE', sum(values) / len(values) if values else ''),
            (5, 'MIN', min(values) if values else ''),
            (6, 'MAX', max(values) if values else ''),
        ):
            formula = f'=IF(D{row + 1}=0,"",{function}({point_range}))'
            summary.write_formula(row, column, formula, number, cached)
    if not grades:
        summary.write_string('B8', 'No grade records were returned for this period.', note)
        details.write_string('B8', 'No grade records were returned for this period.', note)
    else:
        summary.autofilter(6, 1, 6 + len(grouped), 6)
        details.autofilter(6, 1, 6 + len(grades), 8)
    summary.print_area(1, 1, max(7, 6 + len(grouped)), 6)
    details.print_area(1, 1, max(7, 6 + len(grades)), 8)
    summary.activate()


def _home_address(raw: dict) -> str:
    """Format available home address fields without inventing missing parts."""
    address = raw.get('address')
    if isinstance(address, str):
        return address
    if not isinstance(address, dict):
        return ''
    return ', '.join(str(address[key]) for key in ('region', 'city', 'street', 'building')
                     if address.get(key) is not None and address[key] != '')


def _extra_contact_columns(people: list) -> tuple[list[str], list[list[str]]]:
    """Keep additional API fields, preserving unknown codes and empty values."""
    represented = {'fullName', 'email', 'phoneNumber', 'isActive', 'subjects'}

    def flatten(data: dict, prefix: str = '') -> dict:
        result = {}
        for key, value in data.items():
            if not prefix and key in represented:
                continue
            name = f'{prefix}.{key}' if prefix else key
            if isinstance(value, dict) and value:
                result.update(flatten(value, name))
            else:
                result[name] = value
        return result

    records = [flatten(person.raw) for person in people]
    keys = ['birthDay', *sorted({key for record in records for key in record} - {'birthDay'})]
    headers = ['Birth date' if key == 'birthDay' else key for key in keys]

    def literal(value) -> str:
        if value is None:
            return ''
        if isinstance(value, (dict, list, bool)):
            return json.dumps(value, ensure_ascii=False)
        return str(value)

    return headers, [[literal(record.get(key)) for key in keys] for record in records]


def write_teachers_report(teachers: list["Teacher"], class_id: str, path: str | Path, *, style: str = 'styled') -> Path:
    """Save a bordered teacher contact table."""
    teachers = sorted(teachers, key=lambda item: item.full_name.casefold())
    extra_headers, extra_rows = _extra_contact_columns(teachers)
    rows = [
        [teacher.full_name, '\n'.join(teacher.subjects), teacher.email or '', teacher.phone or '',
         teacher.school_name or '', '\n'.join(item.name for item in teacher.teacher_classes),
         'Yes' if any(item.id == class_id for item in teacher.teacher_classes) else 'No',
         '\n'.join(teacher.roles), 'Yes' if teacher.is_active else 'No', _home_address(teacher.raw)]
        for teacher in teachers
    ]
    rows = [row + extra for row, extra in zip(rows, extra_rows)]
    return _write_contacts_report(
        rows, path, 'Teachers', class_id,
        ['Full name', 'Subjects', 'Email', 'Phone', 'School', 'Teacher classes',
         'Class teacher candidate', 'Roles', 'Active', 'Home address', *extra_headers],
        [38, 40, 34, 18, 32, 20, 24, 30, 12, 50, *([30] * len(extra_headers))],
        'Class teacher candidates are inferred from teacherClasses; subjects are school-wide.', style=style,
    )


def write_students_report(students: list["Student"], class_id: str, path: str | Path, *, style: str = 'styled') -> Path:
    """Save student contacts with available home addresses."""
    students = sorted(students, key=lambda item: item.full_name.casefold())
    extra_headers, extra_rows = _extra_contact_columns(students)
    rows = [
        [student.full_name, student.class_name or '', student.email or '', student.phone or '',
         student.school_name or '', '\n'.join(student.roles), 'Yes' if student.is_active else 'No',
         _home_address(student.raw)]
        for student in students
    ]
    rows = [row + extra for row, extra in zip(rows, extra_rows)]
    return _write_contacts_report(
        rows, path, 'Students', class_id,
        ['Full name', 'Class', 'Email', 'Phone', 'School', 'Roles', 'Active', 'Home address', *extra_headers],
        [38, 14, 34, 18, 32, 24, 12, 50, *([30] * len(extra_headers))], style=style,
    )


def _write_contacts_report(
    rows: list[list[str]], path: str | Path, sheet_name: str, class_id: str,
    headers: list[str], widths: list[int], footer: str = '', *, style: str = 'styled',
) -> Path:
    """Write literal text values to an atomic, bordered Excel contact sheet."""
    import xlsxwriter

    _validate_style(style)
    path = Path(path)
    if path.suffix.lower() != '.xlsx':
        raise ValueError('Report path must have an .xlsx extension')
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = None
    try:
        with tempfile.NamedTemporaryFile(dir=path.parent, suffix='.xlsx', delete=False) as handle:
            temporary = Path(handle.name)
        with xlsxwriter.Workbook(str(temporary), {'strings_to_formulas': False, 'strings_to_urls': False}) as book:
            book.set_properties({'title': f'{sheet_name} for class {class_id}', 'comments': 'Source: NIT student API /users'})
            if style == 'simple':
                _simple_table(book, sheet_name, headers, rows)
            else:
                sheet = book.add_worksheet(sheet_name)
                base = {'font_name': 'Helvetica Neue', 'font_size': 10, 'valign': 'vcenter',
                        'border': 1, 'border_color': '#BCC5CD', 'text_wrap': True}
                header = book.add_format({**base, 'bold': True, 'bg_color': '#E8EBEE'})
                formats = [book.add_format({**base, 'bg_color': color}) for color in ('#FFFFFF', '#F5F7F9')]
                sheet.hide_gridlines(2)
                sheet.set_row(0, 32)
                for col, width in enumerate(widths):
                    sheet.set_column(col, col, width)
                sheet.write_row(0, 0, headers, header)
                for row, values in enumerate(rows, start=1):
                    lines = 2
                    fmt = formats[(row - 1) % 2]
                    for col, value in enumerate(values):
                        # Literal strings preserve phone prefixes and prevent formula injection.
                        if value:
                            sheet.write_string(row, col, value, fmt)
                        else:
                            sheet.write_blank(row, col, None, fmt)
                        lines = max(lines, sum(max(1, (len(line) + widths[col] - 4) // (widths[col] - 3)) for line in value.split('\n')))
                    sheet.set_row(row, 15 * lines)
                if rows:
                    sheet.autofilter(0, 0, len(rows), len(headers) - 1)
                else:
                    sheet.merge_range(1, 0, 1, len(headers) - 1, f'No {sheet_name.lower()} found.', formats[0])
                    sheet.set_row(1, 30)
                sheet.freeze_panes(1, 1)
                sheet.set_landscape()
                sheet.set_paper(8)
                sheet.fit_to_pages(1, 0)
                sheet.repeat_rows(0)
                sheet.print_area(0, 0, max(1, len(rows)), len(headers) - 1)
                if footer:
                    sheet.set_footer(footer)
        temporary.replace(path)
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)
    logger.info('Saved %s Excel report with %s records to %s', sheet_name.lower(), len(rows), path)
    return path


def write_user_report(user: 'UserProfile', path: str | Path, *, style: str = 'styled') -> Path:
    """Export the requested profile, schools and related people to one workbook."""
    import xlsxwriter

    _validate_style(style)
    path = Path(path)
    if path.suffix.lower() != '.xlsx':
        raise ValueError('Report path must have an .xlsx extension')
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = None

    def text(value) -> str:
        if value is None:
            return ''
        if isinstance(value, bool):
            return 'Yes' if value else 'No'
        if isinstance(value, (list, dict)):
            return json.dumps(value, ensure_ascii=False)
        return str(value)

    def workplace_rows(data: dict) -> list:
        return [(label, data.get(key)) for key, label in (
            ('institutionName', 'Workplace'), ('address', 'Work address'),
            ('position', 'Position'), ('phone', 'Work phone'),
        )]

    profile_rows = [
        ('User ID', user.id), ('Full name', user.full_name), ('First name', user.first_name),
        ('Last name', user.last_name), ('Middle name', user.middle_name),
        ('Email', user.email), ('Phone', user.phone), ('Birth date', user.birth_date),
        ('Sex code', user.sex), ('Account code', user.code), ('Email confirmed', user.email_confirmed),
        ('Region', user.address.get('region')), ('City', user.address.get('city')),
        ('Street', user.address.get('street')), ('Building', user.address.get('building')),
        *workplace_rows(user.workplace),
        ('Individuality', user.additional_info.get('individuality')),
        ('Interests', user.additional_info.get('interests')),
        ('Locale', user.raw.get('locale')), ('AIKOM ID', user.raw.get('aikomId')),
        ('Profile image', user.profile_image),
    ]
    schools = [[school.school_id, school.name, school.full_name,
                school.class_info.name if school.class_info else None,
                school.class_info.id if school.class_info else None,
                '\n'.join(school.roles), '\n'.join(school.subjects), school.is_student]
               for school in user.schools]
    relations = [[relation.full_name, relation.id, relation.type, relation.email, relation.phone,
                  relation.raw.get('emailConfirmed'), relation.raw.get('code'),
                  (relation.raw.get('workPlace') or {}).get('institutionName'),
                  (relation.raw.get('workPlace') or {}).get('position'),
                  (relation.raw.get('workPlace') or {}).get('address'),
                  (relation.raw.get('workPlace') or {}).get('phone')]
                 for relation in user.relations]
    try:
        with tempfile.NamedTemporaryFile(dir=path.parent, suffix='.xlsx', delete=False) as handle:
            temporary = Path(handle.name)
        with xlsxwriter.Workbook(str(temporary), {'strings_to_formulas': False, 'strings_to_urls': False}) as book:
            book.set_properties({'title': 'NIT user profile', 'comments': 'Source: NIT student API /users/{id}'})
            base = {'font_name': 'Helvetica Neue', 'font_size': 10, 'valign': 'vcenter',
                    'border': 1, 'border_color': '#BCC5CD', 'text_wrap': True}
            header = book.add_format({**base, 'bold': True, 'bg_color': '#E8EBEE'})
            body = book.add_format(base)
            date_style = book.add_format({**base, 'num_format': 'dd.mm.yyyy'})
            link_style = book.add_format({**base, 'font_color': '#1765A8', 'underline': True})

            def table(name, headers, rows, widths):
                if style == 'simple':
                    return _simple_table(book, name, headers,
                                         [[text(value) for value in row] for row in rows])
                sheet = book.add_worksheet(name)
                sheet.hide_gridlines(2)
                sheet.set_row(0, 32)
                sheet.write_row(0, 0, headers, header)
                for col, width in enumerate(widths):
                    sheet.set_column(col, col, width)
                for row, values in enumerate(rows, start=1):
                    line_count = 2
                    for col, value in enumerate(values):
                        literal = text(value)
                        if isinstance(value, date):
                            sheet.write_datetime(row, col, datetime.combine(value, datetime.min.time()), date_style)
                        elif name == 'Profile' and col == 1 and values[0] == 'Profile image' and isinstance(value, str) and value.startswith(('https://', 'http://')):
                            sheet.write_url(row, col, value, link_style, 'Open profile image')
                            literal = 'Open profile image'
                        elif literal:
                            sheet.write_string(row, col, literal, body)
                        else:
                            sheet.write_blank(row, col, None, body)
                        line_count = max(line_count, sum(max(1, (len(line) + widths[col] - 4) // (widths[col] - 3)) for line in literal.split('\n')))
                    sheet.set_row(row, 15 * line_count)
                if not rows:
                    sheet.merge_range(1, 0, 1, len(headers) - 1, f'No {name.lower()} returned.', body)
                    sheet.set_row(1, 30)
                else:
                    sheet.autofilter(0, 0, len(rows), len(headers) - 1)
                sheet.freeze_panes(1, 1)
                sheet.set_landscape()
                sheet.fit_to_pages(1, 0)
                sheet.repeat_rows(0)
                sheet.print_area(0, 0, max(1, len(rows)), len(headers) - 1)
                return sheet

            table('Profile', ['Field', 'Value'], profile_rows, [25, 75]).activate()
            table('Schools', ['School ID', 'School', 'Full school name', 'Class', 'Class ID', 'Roles', 'Subjects', 'Student'], schools,
                  [14, 30, 42, 14, 28, 24, 35, 12])
            table('Relations', ['Full name', 'User ID', 'Relation type code', 'Email', 'Phone', 'Email confirmed', 'Account code',
                                'Workplace', 'Position', 'Work address', 'Work phone'], relations,
                  [38, 28, 20, 34, 18, 18, 18, 30, 25, 38, 18])
        temporary.replace(path)
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)
    logger.info('Saved user profile Excel report to %s', path)
    return path
