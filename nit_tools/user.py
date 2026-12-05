"""Typed user profiles from the NIT student API."""

from dataclasses import dataclass, field
from datetime import date
from typing import Any

from .my_class import ClassReference


@dataclass
class UserSchool:
    school_id: str
    name: str | None
    full_name: str | None
    class_info: ClassReference | None
    subjects: list[str]
    roles: list[str]
    is_student: bool
    raw: dict[str, Any] = field(repr=False)

    @classmethod
    def from_dict(cls, data: dict) -> 'UserSchool':
        info = data.get('class')
        return cls(
            school_id=str(data['schoolId']), name=data.get('schoolName'), full_name=data.get('schoolFullName'),
            class_info=ClassReference(info['id'], info['name'], info.get('hasNushRule')) if info else None,
            subjects=[item['name'] for item in (data.get('subjects') or [])],
            roles=[item['displayName'] for item in (data.get('roles') or [])],
            is_student=data.get('isStudent', False), raw=data,
        )


@dataclass
class UserRelation:
    id: str
    first_name: str | None
    last_name: str | None
    middle_name: str | None
    phone: str | None = field(repr=False)
    email: str | None = field(repr=False)
    type: int | None
    raw: dict[str, Any] = field(repr=False)

    @property
    def full_name(self) -> str:
        return self.raw.get('fullName') or ' '.join(part for part in (self.last_name, self.first_name, self.middle_name) if part)

    @classmethod
    def from_dict(cls, data: dict) -> 'UserRelation':
        return cls(data['id'], data.get('firstName'), data.get('lastName'), data.get('middleName'),
                   data.get('phoneNumber'), data.get('email'), data.get('type'), data)


@dataclass
class UserProfile:
    id: str
    full_name: str
    first_name: str | None
    last_name: str | None
    middle_name: str | None
    email: str | None = field(repr=False)
    phone: str | None = field(repr=False)
    birth_date: date | None = field(repr=False)
    sex: int | None
    code: str | None = field(repr=False)
    email_confirmed: bool | None
    schools: list[UserSchool]
    relations: list[UserRelation] = field(repr=False)
    address: dict = field(repr=False)
    workplace: dict = field(repr=False)
    additional_info: dict = field(repr=False)
    profile_image: str | None = field(repr=False)
    selected_school_id: str
    raw: dict[str, Any] = field(repr=False)

    @property
    def school(self) -> UserSchool | None:
        return next((school for school in self.schools if school.school_id == self.selected_school_id), None)

    @property
    def class_id(self) -> str | None:
        school = self.school
        return school.class_info.id if school and school.class_info else None

    @property
    def class_name(self) -> str | None:
        school = self.school
        return school.class_info.name if school and school.class_info else None

    @classmethod
    def from_dict(cls, data: dict, school_id: str | int) -> 'UserProfile':
        birthday = data.get('birthDay')
        try:
            birth_date = date.fromisoformat(birthday.split('T', 1)[0]) if birthday else None
        except (ValueError, AttributeError):
            # Keep redacted or malformed originals in raw without inventing a date.
            birth_date = None
        return cls(
            id=data['id'], full_name=data.get('fullName') or '',
            first_name=data.get('firstName'), last_name=data.get('lastName'), middle_name=data.get('middleName'),
            email=data.get('email'), phone=data.get('phoneNumber'), birth_date=birth_date,
            sex=data.get('sex'), code=data.get('code'), email_confirmed=data.get('emailConfirmed'),
            schools=[UserSchool.from_dict(item) for item in (data.get('subjects') or [])],
            relations=[UserRelation.from_dict(item) for item in (data.get('relations') or [])],
            address=data.get('address') or {}, workplace=data.get('workPlace') or {},
            additional_info=data.get('additionalInfo') or {}, profile_image=data.get('profileImage'),
            selected_school_id=str(school_id), raw=data,
        )
