"""Local diary snapshots and descriptive grade statistics."""

from collections import defaultdict
from copy import deepcopy
from dataclasses import dataclass
from datetime import date
from math import isfinite
from statistics import mean
from typing import Any

from .models import DiaryDay, MarkRecord


@dataclass
class DiaryChange:
    """One added, updated, or removed item compared with the last snapshot."""

    date: date
    subject: str
    lesson_number: int
    kind: str
    action: str
    before: Any
    after: Any


@dataclass
class GradeStatistics:
    subject: str
    count: int
    numeric_count: int
    average: float | None
    minimum: float | None
    maximum: float | None
    first_half_average: float | None
    second_half_average: float | None
    change: float | None


def grade_statistics(records: list[MarkRecord], start: date, end: date) -> list[GradeStatistics]:
    groups = defaultdict(list)
    midpoint = start + (end - start) // 2
    for record in records:
        # Attendance records are not grades; text grades still count.
        if record.point not in (None, '') and str(record.point).strip():
            groups[record.subject].append(record)
    result = []
    for subject, marks in sorted(groups.items()):
        numeric = []
        for record in marks:
            try:
                value = float(record.point)
            except (TypeError, ValueError):
                continue
            if isfinite(value):
                numeric.append((record.date, value))
        values = [value for _, value in numeric]
        first = [value for day, value in numeric if day <= midpoint]
        second = [value for day, value in numeric if day > midpoint]
        a, b = mean(first) if first else None, mean(second) if second else None
        result.append(GradeStatistics(
            subject, len(marks), len(values), mean(values) if values else None,
            min(values) if values else None, max(values) if values else None,
            a, b, b - a if a is not None and b is not None else None,
        ))
    return result


def snapshot(day: DiaryDay) -> dict:
    """Keep only relevant fields; signed URL renewal is not an attachment change."""
    result = {}
    for lesson in day.lessons:
        key = (lesson.number, lesson.subject)
        marks = {}
        for index, mark in enumerate(lesson.marks):
            identity = mark.raw.get('id') or ('position', index)
            marks[identity] = deepcopy(mark.raw)
        result[key] = {
            'homework': lesson.homework,
            'marks': marks,
            'attachments': {item.id or item.name: item.name for item in lesson.attachments},
        }
    return result


def compare(day: date, before: dict, after: dict) -> list[DiaryChange]:
    changes = []
    for number, subject in sorted(before.keys() | after.keys()):
        old, new = before.get((number, subject), {}), after.get((number, subject), {})
        for kind in ('homework', 'marks', 'attachments'):
            left, right = old.get(kind), new.get(kind)
            pairs = [(left, right)] if kind == 'homework' else [
                ((left or {}).get(key), (right or {}).get(key))
                for key in sorted((left or {}).keys() | (right or {}).keys(), key=str)
            ]
            for previous, current in pairs:
                if previous != current:
                    action = 'added' if previous is None else 'removed' if current is None else 'updated'
                    changes.append(DiaryChange(day, subject, number, kind, action, previous, current))
    return changes
