"""Class teachers and classmates accessed through the student API."""

from dataclasses import dataclass, field
import time
from pathlib import Path
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from .client import NITClient


@dataclass
class ClassReference:
    id: str
    name: str
    has_nush_rule: bool | None = None


@dataclass
class Teacher:
    id: str
    full_name: str
    first_name: str | None
    last_name: str | None
    middle_name: str | None
    email: str | None = field(repr=False)
    phone: str | None = field(repr=False)
    subjects: list[str]
    school_name: str | None
    teacher_classes: list[ClassReference]
    roles: list[str]
    is_active: bool
    raw: dict[str, Any] = field(repr=False)

    @classmethod
    def from_dict(cls, data: dict, school_id: str | int) -> "Teacher":
        """Expose subjects and class references for the requested school only."""
        schools = [school for school in (data.get('subjects') or [])
                   if str(school.get('schoolId')) == str(school_id)]
        subjects = list(dict.fromkeys(
            subject['name'] for school in schools for subject in (school.get('subjects') or [])
        ))
        classes = {}
        for school in schools:
            for item in school.get('teacherClasses') or []:
                classes[item['id']] = ClassReference(item['id'], item['name'], item.get('hasNushRule'))
        return cls(
            id=data['id'], full_name=data.get('fullName') or '',
            first_name=data.get('firstName'), last_name=data.get('lastName'), middle_name=data.get('middleName'),
            email=data.get('email'), phone=data.get('phoneNumber'), subjects=subjects,
            school_name=schools[0].get('schoolName') if schools else None,
            teacher_classes=list(classes.values()),
            roles=list(dict.fromkeys(role['displayName'] for school in schools for role in (school.get('roles') or []))),
            is_active=data.get('isActive', False), raw=data,
        )


@dataclass
class Student:
    id: str
    full_name: str
    first_name: str | None
    last_name: str | None
    middle_name: str | None
    email: str | None = field(repr=False)
    phone: str | None = field(repr=False)
    school_name: str | None
    class_info: ClassReference | None
    roles: list[str]
    is_active: bool
    relations: list[dict] = field(repr=False)
    raw: dict[str, Any] = field(repr=False)

    @property
    def class_id(self) -> str | None:
        return self.class_info.id if self.class_info else None

    @property
    def class_name(self) -> str | None:
        return self.class_info.name if self.class_info else None

    @classmethod
    def from_dict(cls, data: dict, school_id: str | int, class_id: str | None = None) -> "Student":
        schools = [school for school in (data.get('subjects') or [])
                   if str(school.get('schoolId')) == str(school_id)]
        if class_id is not None:
            schools = [school for school in schools if (school.get('class') or {}).get('id') == class_id]
        school = schools[0] if schools else {}
        info = school.get('class')
        return cls(
            id=data['id'], full_name=data.get('fullName') or '',
            first_name=data.get('firstName'), last_name=data.get('lastName'), middle_name=data.get('middleName'),
            email=data.get('email'), phone=data.get('phoneNumber'), school_name=school.get('schoolName'),
            class_info=ClassReference(info['id'], info['name'], info.get('hasNushRule')) if info else None,
            roles=list(dict.fromkeys(role['displayName'] for role in (school.get('roles') or []))),
            is_active=data.get('isActive', False), relations=data.get('relations') or [], raw=data,
        )


class MyClass:
    def __init__(self, client: "NITClient", class_id: str):
        if not isinstance(class_id, str) or not class_id.strip():
            raise ValueError('class_id must be a non-empty string')
        self._client = client
        self.class_id = class_id.strip()

    def _get_users(
        self, user_type: int, *, include_relations: bool = False,
        page_size: int = 20, request_delay: float = 0.5,
    ) -> list[dict]:
        """Fetch every page for one class, retaining the supplied API filters."""
        if isinstance(page_size, bool) or not isinstance(page_size, int) or page_size <= 0:
            raise ValueError('page_size must be a positive integer')
        if request_delay < 0:
            raise ValueError('request_delay must be non-negative')
        params = {
            'take': page_size,
            'filter[logic]': 'and',
            'filter[filters][0][field]': 'type',
            'filter[filters][0][operator]': 'eq',
            'filter[filters][0][value]': user_type,
            'filter[filters][1][field]': 'studentClassId',
            'filter[filters][1][operator]': 'eq',
            'filter[filters][1][value]': self.class_id,
            'sort[0][field]': 'fullName',
            'sort[0][dir]': 'asc',
        }
        if include_relations:
            params.update({
                'filter[filters][2][field]': 'includeRelations',
                'filter[filters][2][operator]': 'eq',
                'filter[filters][2][value]': 'true',
            })
        users = {}
        offset = 0
        while True:
            if offset:
                time.sleep(request_delay)
                params['skip'] = offset
            payload = self._client._get('/users', params=dict(params), alias='users-all')
            items, total = payload['data'], payload['total']
            if not isinstance(items, list) or isinstance(total, bool) or not isinstance(total, int) or total < 0:
                raise ValueError('Unexpected class users response structure')
            if not items and offset < total:
                raise RuntimeError('User pagination returned an empty page before total was reached')
            for item in items:
                if item['id'] in users:
                    raise RuntimeError('User pagination returned duplicate users; the list may have changed or skip is unsupported')
                users[item['id']] = item
            offset += len(items)
            if offset >= total:
                break
        return sorted(users.values(), key=lambda item: (item.get('fullName') or '').casefold())

    def get_teachers(
        self, subject: str | None = None, *, page_size: int = 20, request_delay: float = 0.5,
    ) -> list[Teacher]:
        """Fetch teachers, optionally filtering their school-wide subject names."""
        result = [Teacher.from_dict(item, self._client.school_id) for item in
                  self._get_users(2, page_size=page_size, request_delay=request_delay)]
        if subject is not None:
            query = subject.strip().casefold()
            result = [teacher for teacher in result if any(name.strip().casefold() == query for name in teacher.subjects)]
        return result

    def get_students(
        self, *, include_relations: bool = True,
        page_size: int = 20, request_delay: float = 0.5,
    ) -> list[Student]:
        """Return all classmates, including every paginated API result."""
        return [Student.from_dict(item, self._client.school_id, self.class_id) for item in
                self._get_users(1, include_relations=include_relations,
                                page_size=page_size, request_delay=request_delay)]

    def get_student(self, student_id: str) -> Student | None:
        """Find a student within this class; return None when absent."""
        return next((student for student in self.get_students() if student.id == student_id), None)

    def export_students(
        self, path: str | Path | None = None, *, students: list[Student] | None = None, style: str = 'styled',
    ) -> Path:
        """Save a class contact sheet, optionally reusing fetched classmates."""
        from .reports import write_students_report

        target = Path(path) if path is not None else Path('reports') / f'students_{self.class_id}.xlsx'
        if target.suffix.lower() != '.xlsx':
            raise ValueError('Report path must have an .xlsx extension')
        if students is None:
            students = self.get_students()
        return write_students_report(students, self.class_id, target, style=style)

    def get_class_teachers(self) -> list[Teacher]:
        """Return candidates whose teacherClasses includes this class ID."""
        return [teacher for teacher in self.get_teachers()
                if any(item.id == self.class_id for item in teacher.teacher_classes)]

    def export_teachers(
        self, path: str | Path | None = None, *, teachers: list[Teacher] | None = None,
        subject: str | None = None, style: str = 'styled',
    ) -> Path:
        """Export teachers to Excel, optionally reusing a previously fetched list."""
        from .reports import write_teachers_report

        target = Path(path) if path is not None else Path('reports') / f'teachers_{self.class_id}.xlsx'
        if target.suffix.lower() != '.xlsx':
            raise ValueError('Report path must have an .xlsx extension')
        if teachers is None:
            teachers = self.get_teachers(subject=subject)
        elif subject is not None:
            query = subject.strip().casefold()
            teachers = [teacher for teacher in teachers
                        if any(name.strip().casefold() == query for name in teacher.subjects)]
        return write_teachers_report(teachers, self.class_id, target, style=style)

    def get_class_teacher(self) -> Teacher | None:
        """Return one class-teacher candidate, None, or raise if ambiguous."""
        candidates = self.get_class_teachers()
        if len(candidates) > 1:
            raise ValueError('Multiple class-teacher candidates; use get_class_teachers()')
        return candidates[0] if candidates else None
