"""Convenient diary objects with access to the original API fields."""

from dataclasses import dataclass, field
from datetime import date, datetime
from typing import Any


def parse_date(value: date | str) -> date:
    """Accept a date or an ISO YYYY-MM-DD string."""
    if isinstance(value, datetime):
        return value.date()
    return date.fromisoformat(value) if isinstance(value, str) else value


def _parse_datetime(value: str | None) -> datetime | None:
    if not value:
        return None
    return datetime.fromisoformat(f'{value[:-1]}+00:00' if value.endswith('Z') else value)


@dataclass
class Attachment:
    id: str
    name: str
    url: str

    @classmethod
    def from_dict(cls, data: dict) -> "Attachment":
        return cls(data['id'], data['fileName'], data['filePath'])


@dataclass
class Mark:
    point: str | None
    absence: int | None
    raw: dict[str, Any] = field(repr=False)

    @classmethod
    def from_dict(cls, data: dict) -> "Mark":
        # Preserve strings and the API's original misspelled "absense" field.
        return cls(data.get('point'), data.get('absense'), data)


@dataclass
class MarkRecord:
    """A mark with the date and subject needed for a period report."""

    date: date
    subject: str
    lesson_number: int
    mark: Mark

    @property
    def point(self) -> str | None:
        return self.mark.point

    @property
    def absence(self) -> int | None:
        return self.mark.absence


@dataclass
class Lesson:
    number: int
    subject: str
    homework: str | None
    content: str | None
    marks: list[Mark]
    attachments: list[Attachment]
    is_checked: bool
    is_required_to_submit: bool
    homework_updated_at: datetime | None
    raw: dict[str, Any] = field(repr=False)

    @property
    def has_homework(self) -> bool:
        """Include attachment-only assignments, but exclude empty text."""
        return bool((self.homework or '').strip() or self.attachments)

    @classmethod
    def from_dict(cls, data: dict) -> "Lesson":
        return cls(
            number=data['number'], subject=data['subject'],
            homework=data.get('homework'), content=data.get('lessonContent'),
            marks=[Mark.from_dict(item) for item in data.get('marks', [])],
            attachments=[Attachment.from_dict(item) for item in data.get('homeworkAttachments', [])],
            is_checked=data.get('isChecked', False),
            is_required_to_submit=data.get('isRequiredToSubmit', False),
            homework_updated_at=_parse_datetime(data.get('homeworkUpdatedAt')),
            raw=data,
        )


@dataclass
class DiaryDay:
    date: date
    lessons: list[Lesson]
    is_day_off: bool
    raw: dict[str, Any] = field(repr=False)

    @property
    def homework(self) -> list[Lesson]:
        """Lessons containing homework text or attachments, without another request."""
        return self.get_homework()

    @property
    def marks(self) -> list[MarkRecord]:
        """Flatten mark records while preserving their subject and date."""
        return [
            MarkRecord(
                date.fromisoformat(mark.raw['day'].split('T', 1)[0]) if mark.raw.get('day') else self.date,
                lesson.subject, lesson.number, mark,
            )
            for lesson in self.lessons for mark in lesson.marks
        ]

    @classmethod
    def from_dict(cls, data: dict) -> "DiaryDay":
        return cls(
            date=date.fromisoformat(data['date'].split('T', 1)[0]),
            lessons=[Lesson.from_dict(item) for item in data.get('subjects', [])],
            is_day_off=data.get('isDayOff', False), raw=data,
        )

    def get_lessons(self, subject: str | None = None) -> list[Lesson]:
        """Filter by exact subject name, ignoring case and outer whitespace."""
        if subject is None:
            return list(self.lessons)
        return [lesson for lesson in self.lessons if lesson.subject.strip().casefold() == subject.strip().casefold()]

    def get_homework(self, subject: str | None = None) -> list[Lesson]:
        """Return lessons with homework, retaining subject and attachment context."""
        return [lesson for lesson in self.get_lessons(subject) if lesson.has_homework]

    def get_marks(self, subject: str | None = None) -> list[Lesson]:
        """Return lessons with mark records, including attendance-only records."""
        return [lesson for lesson in self.get_lessons(subject) if lesson.marks]
