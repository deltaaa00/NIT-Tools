"""Small synchronous client based on the observed NIT diary request."""

import logging
import time
from copy import deepcopy
from math import isfinite
from datetime import date, timedelta
from pathlib import Path
from typing import TYPE_CHECKING, Callable

import requests

from .auth import AuthResult, auto_auth
from .cache import DiaryCache
from .errors import InvalidResponseError, NetworkError, NITError, http_error
from .models import Attachment, DiaryDay, Lesson, MarkRecord, parse_date
from .user import UserProfile

if TYPE_CHECKING:
    from .my_class import MyClass
    from .insights import DiaryChange, GradeStatistics


logger = logging.getLogger(__name__)


class NITClient:
    def __init__(
        self,
        token: str,
        school_id: str | int,
        user_id: str,
        *,
        locale: str = "uk",
        timeout: float = 30,
        reauthenticate: Callable[[], AuthResult] | None = None,
        headers: dict[str, str] | None = None,
        cookies: list[dict] | None = None,
        class_id: str | None = None,
        cache_ttl: float = 60,
        cache_dir: str | Path | None = None,
    ):
        if not token.strip() or not str(school_id).strip() or not user_id.strip():
            raise ValueError("token, school_id and user_id must be non-empty")
        if not isfinite(cache_ttl) or cache_ttl < 0:
            raise ValueError("cache_ttl must be finite and non-negative")
        self._disk_cache = DiaryCache(cache_dir) if cache_dir is not None else None
        self.cache_ttl = cache_ttl
        self._diary_cache = {}
        self._snapshots = {}
        self._token = token
        self.school_id = str(school_id)
        self.user_id = user_id
        self.locale = locale
        self.timeout = timeout
        self._reauthenticate = reauthenticate
        self._headers = dict(headers or {})
        self._cookies = self._cookie_jar(cookies or [])
        self.class_id = class_id

    @staticmethod
    def _cookie_jar(cookies: list[dict]) -> requests.cookies.RequestsCookieJar:
        """Preserve cookie domains, paths, secure flags and expiration."""
        jar = requests.cookies.RequestsCookieJar()
        for cookie in cookies:
            expires = cookie.get("expires", -1)
            jar.set(
                cookie["name"], cookie["value"], domain=cookie["domain"],
                path=cookie.get("path", "/"), secure=cookie.get("secure", False),
                expires=int(expires) if expires > 0 else None,
            )
        return jar

    @classmethod
    def from_auth(cls, auth: AuthResult, **kwargs) -> "NITClient":
        """Create a client with the identity and application headers from login."""
        kwargs.setdefault('class_id', auth.class_id)
        return cls(auth.token, auth.school_id, auth.user_id, headers=auth.headers, cookies=auth.cookies, **kwargs)

    @classmethod
    def connect(
        cls, email: str | None = None, password: str | None = None, *,
        auth_file: str | Path = '.nit-auth.json', headless: bool = True,
        force: bool = False, require_class_id: bool = False,
        credential_provider: Callable[[], tuple[str, str]] | None = None,
        timeout: float = 30, locale: str = 'uk', login_options: dict | None = None,
        cache_ttl: float = 60, cache_dir: str | Path | None = '.nit-cache',
    ) -> "NITClient":
        """Load a saved session or log in, and refresh it once on HTTP 401.

        Credentials/provider are retained in memory for future logins, never
        stored in the authentication file. This method does not load .env or
        prompt for input; applications can do so through credential_provider.
        """
        options = dict(login_options or {})
        reserved = {'email', 'password', 'path', 'force', 'headless', 'require_class_id', 'credential_provider'}
        if reserved.intersection(options):
            raise ValueError('Use connect parameters rather than login_options for authentication settings')

        def authenticate(force_login: bool = False) -> AuthResult:
            return auto_auth(
                email, password, path=auth_file, headless=headless, force=force_login,
                require_class_id=require_class_id, credential_provider=credential_provider,
                **options,
            )

        auth = authenticate(force)
        return cls.from_auth(auth, reauthenticate=lambda: authenticate(True), timeout=timeout, locale=locale, cache_ttl=cache_ttl, cache_dir=cache_dir)

    def download_attachment(
        self, attachment: Attachment, folder: str | Path = 'homework', *, overwrite: bool = False,
    ) -> Path:
        """Stream one signed attachment to disk, without sending the API token."""
        from .downloads import download_attachment

        agent = requests.structures.CaseInsensitiveDict(self._headers).get('User-Agent')
        return download_attachment(attachment, folder, timeout=self.timeout, user_agent=agent, overwrite=overwrite)

    def download_homework(
        self, day: date | str, folder: str | Path = 'homework', *,
        subject: str | None = None, overwrite: bool = False, request_delay: float = 0.5,
    ) -> list[Path]:
        """Save homework attachments under folder/date/lesson_subject/filename.

        Homework text and lesson URLs are not downloaded. Repeated attachment
        IDs are downloaded once per call. Completed files remain if a later
        download fails; the failed file is never committed partially.
        """
        from .downloads import safe_filename

        if request_delay < 0:
            raise ValueError('request_delay must be non-negative')
        target_day = parse_date(day)
        root = Path(folder).resolve()
        downloaded = []
        seen = set()
        for lesson in self.get_homework(target_day, subject):
            directory = root / target_day.isoformat() / f'{lesson.number:02d}_{safe_filename(lesson.subject)}'
            if not directory.resolve().is_relative_to(root):
                raise ValueError('Homework folder resolves outside the requested destination')
            for attachment in lesson.attachments:
                identity = attachment.id or attachment.url
                if identity in seen:
                    continue
                if downloaded:
                    time.sleep(request_delay)
                downloaded.append(self.download_attachment(attachment, directory, overwrite=overwrite))
                seen.add(identity)
        return downloaded

    def get_days(self, day: date | str, *, refresh: bool = False) -> list[DiaryDay]:
        """Return all days provided by the API for the requested date."""
        payload = self.get_diary(parse_date(day), refresh=True) if refresh else self.get_diary(parse_date(day))
        return [DiaryDay.from_dict(item) for item in payload["data"]]

    def get_day(self, day: date | str, *, refresh: bool = False) -> DiaryDay | None:
        """Return exactly the requested day, or None if the API omits it."""
        target = parse_date(day)
        return next((item for item in self.get_days(target, refresh=refresh) if item.date == target), None)

    def get_lessons(self, day: date | str, subject: str | None = None) -> list[Lesson]:
        """Return a day's lessons, optionally filtered by subject."""
        result = self.get_day(day)
        return result.get_lessons(subject) if result else []

    def get_homework(self, day: date | str, subject: str | None = None) -> list[Lesson]:
        """Return lessons containing homework text or attachments."""
        return [lesson for lesson in self.get_lessons(day, subject) if lesson.has_homework]

    def get_marks(self, day: date | str, subject: str | None = None) -> list[Lesson]:
        """Return lessons containing grades or attendance records."""
        return [lesson for lesson in self.get_lessons(day, subject) if lesson.marks]

    def get_days_between(
        self, start: date | str, end: date | str, *, request_delay: float = 0.5,
    ) -> list[DiaryDay]:
        """Fetch an inclusive period, reusing days from multi-day responses.

        Omitted dates are not synthesized as empty school days. HTTP errors
        propagate so a failed fetch cannot silently produce a partial report.
        """
        start, end = parse_date(start), parse_date(end)
        if start > end:
            raise ValueError("start must be on or before end")
        if request_delay < 0:
            raise ValueError("request_delay must be non-negative")
        days: dict[date, DiaryDay] = {}
        current = start
        requested = False
        while True:
            if current not in days:
                cached = self._diary_cache.get((self.school_id, self.user_id, current))
                needs_request = not cached or time.monotonic() - cached[0] >= self.cache_ttl
                if requested and needs_request:
                    logger.info("Pausing %.2f seconds before the next report request", request_delay)
                    time.sleep(request_delay)
                for item in self.get_days(current):
                    if start <= item.date <= end:
                        days[item.date] = item
                requested = requested or needs_request
            if current == end:
                break
            current += timedelta(days=1)
        return [days[key] for key in sorted(days)]

    def get_marks_between(
        self, start: date | str, end: date | str, subject: str | None = None,
        *, request_delay: float = 0.5,
    ) -> list[MarkRecord]:
        """Return dated mark/attendance records, deduplicated by API mark ID."""
        start, end = parse_date(start), parse_date(end)
        records = []
        seen = set()
        for day in self.get_days_between(start, end, request_delay=request_delay):
            for lesson in day.get_marks(subject):
                for mark in lesson.marks:
                    mark_date = date.fromisoformat(mark.raw['day'].split('T', 1)[0]) if mark.raw.get('day') else day.date
                    if not start <= mark_date <= end:
                        continue
                    mark_id = mark.raw.get('id')
                    if mark_id and mark_id in seen:
                        continue
                    if mark_id:
                        seen.add(mark_id)
                    records.append(MarkRecord(mark_date, lesson.subject, lesson.number, mark))
        return sorted(records, key=lambda item: (item.date, item.lesson_number, item.subject))

    def export_marks(
        self, start: date | str, end: date | str, path: str | Path | None = None,
        *, subject: str | None = None, report_type: str = 'summary', style: str = 'styled', request_delay: float = 0.5,
    ) -> Path:
        """Save an Excel grade report and return its path."""
        from .reports import write_marks_report

        start, end = parse_date(start), parse_date(end)
        if start > end:
            raise ValueError("start must be on or before end")
        if report_type not in {'summary', 'detailed', 'combo'}:
            raise ValueError("report_type must be summary, detailed or combo")
        target = Path(path) if path is not None else Path('reports') / f'marks_{report_type}_{start}_{end}.xlsx'
        if target.suffix.lower() != '.xlsx':
            raise ValueError("Report path must have an .xlsx extension")
        records = self.get_marks_between(start, end, subject, request_delay=request_delay)
        return write_marks_report(records, start, end, target, report_type=report_type, style=style)

    def get_diary(self, day: date | str, *, refresh: bool = False) -> dict:
        """Return the full diary response for a date, including data and total.

        NIT returned multiple days for the observed request. No assumption is
        made that the response contains only the requested date.
        """
        day = parse_date(day)
        key = (self.school_id, self.user_id, day)
        cached = self._diary_cache.get(key)
        if not refresh and cached and time.monotonic() - cached[0] < self.cache_ttl:
            return deepcopy(cached[1])
        if not refresh and self._disk_cache:
            disk_entry = self._disk_cache.read(self.school_id, self.user_id, self.locale, day, self.cache_ttl)
            if disk_entry is not None:
                payload, age = disk_entry
                try:
                    [DiaryDay.from_dict(item) for item in payload['data']]
                except (KeyError, TypeError, ValueError):
                    pass
                else:
                    self._diary_cache[key] = (time.monotonic() - age, deepcopy(payload))
                    return payload
        # Use English names explicitly so the process locale cannot change them.
        weekdays = ("Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun")
        months = ("Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec")
        value = f"{weekdays[day.weekday()]} {months[day.month - 1]} {day.day:02d} {day.year}"
        payload = self._get("/dashboard/diary", params={"date": value}, alias="user-diary")
        # Parse before caching: malformed data must never replace a valid entry.
        try:
            days = [DiaryDay.from_dict(item) for item in payload["data"]]
        except (KeyError, TypeError, ValueError):
            return payload
        if self.cache_ttl:
            stamp = time.monotonic()
            self._diary_cache = {k: v for k, v in self._diary_cache.items() if stamp - v[0] < self.cache_ttl}
            for item in days:
                item_key = (self.school_id, self.user_id, item.date)
                self._diary_cache[item_key] = (stamp, deepcopy(payload))
            self._diary_cache[(self.school_id, self.user_id, day)] = (stamp, deepcopy(payload))
            if self._disk_cache:
                for cached_day in {day, *(item.date for item in days)}:
                    self._disk_cache.write(self.school_id, self.user_id, self.locale, cached_day, payload)
        return payload

    def clear_cache(self) -> None:
        """Discard cached diary responses without resetting change snapshots."""
        self._diary_cache.clear()
        if self._disk_cache:
            self._disk_cache.clear(self.school_id, self.user_id, self.locale)

    def get_changes(self, day: date | str) -> list["DiaryChange"]:
        """Refresh one day and compare it with the previous successful snapshot.

        The first call establishes a baseline and returns an empty list.
        Omitted days leave the baseline unchanged to avoid false removals.
        """
        from .insights import compare, snapshot

        target = parse_date(day)
        current = self.get_day(target, refresh=True)
        if current is None:
            return []
        key = (self.school_id, self.user_id, target)
        latest = snapshot(current)
        previous = self._snapshots.get(key)
        changes = [] if previous is None else compare(target, previous, latest)
        self._snapshots[key] = latest
        return changes

    def get_statistics(
        self, start: date | str, end: date | str, subject: str | None = None,
        *, request_delay: float = 0.5,
    ) -> list["GradeStatistics"]:
        """Return per-subject grade counts, numeric statistics, and half-period change."""
        from .insights import grade_statistics

        start, end = parse_date(start), parse_date(end)
        records = self.get_marks_between(start, end, subject, request_delay=request_delay)
        return grade_statistics(records, start, end)

    def my_class(self, class_id: str | None = None) -> "MyClass":
        """Bind the class submodule to this client's authenticated session."""
        from .my_class import MyClass

        selected = self.class_id if class_id is None else class_id
        if selected is None:
            raise ValueError("Class ID was not detected. Log in again to capture the student profile, or pass class_id explicitly.")
        return MyClass(self, selected)

    def get_user(self, user_id: str | None = None) -> UserProfile:
        """Fetch one profile; default to the authenticated user."""
        target = self.user_id if user_id is None else user_id
        if not isinstance(target, str) or not target.strip():
            raise ValueError('user_id must be a non-empty string')
        payload = self._get('/users/' + requests.utils.quote(target, safe=''), params={}, alias='users')
        profile = UserProfile.from_dict(payload, self.school_id)
        if profile.id == self.user_id and profile.class_id is not None:
            self.class_id = profile.class_id
        return profile

    def export_user(
        self, path: str | Path | None = None, *, user_id: str | None = None,
        user: UserProfile | None = None, style: str = 'styled',
    ) -> Path:
        """Export a profile, school memberships and related people to Excel."""
        from .reports import write_user_report

        if user is not None and user_id is not None and user.id != user_id:
            raise ValueError('user and user_id refer to different profiles')
        target_id = user.id if user is not None else (self.user_id if user_id is None else user_id)
        # Avoid treating a supplied ID as a filesystem path.
        target = Path(path) if path is not None else Path('reports') / f'user_{requests.utils.quote(target_id, safe="")}.xlsx'
        if target.suffix.lower() != '.xlsx':
            raise ValueError('Report path must have an .xlsx extension')
        profile = user if user is not None else self.get_user(user_id)
        return write_user_report(profile, target, style=style)

    def _get(self, path: str, *, params: dict, alias: str) -> dict:
        """Make an authenticated API GET with one shared reauthentication policy."""
        for attempt in range(2):
            logger.info("Requesting %s (attempt %s)", path, attempt + 1)
            for network_attempt in range(3):
                try:
                    response = requests.get(
                        "https://api.nit.school/api/v1" + path,
                        params=params,
                        headers={
                            "X-NIT-CLIENT-VERSION": "v1.11.3.0",
                            "Content-Type": "application/json",
                            **self._headers,
                            "Authorization": f"Bearer {self._token}",
                            "X-NIT-REQUESTED-SCHOOL-ID": self.school_id,
                            "X-NIT-REQUESTED-USER-ID": self.user_id,
                            "X-NIT-LOCALE": self.locale,
                            "X-NIT-CLIENT": "web",
                            "Alias": alias,
                            "Referer": "https://app.nit.school/",
                            "Accept": "application/json",
                        },
                        timeout=self.timeout,
                        cookies=self._cookies,
                    )
                    break
                except (requests.ConnectionError, requests.Timeout):
                    if network_attempt < 2:
                        delay = 2 ** network_attempt
                        logger.warning("API connection interrupted for %s; retrying in %s seconds", path, delay)
                        time.sleep(delay)
                        continue
                    logger.error("API connection failed for %s after 3 attempts", path)
                    raise NetworkError(message="Could not connect to the NIT API after 3 attempts") from None
                except requests.RequestException:
                    logger.error("API request failed for %s", path)
                    raise NetworkError(message="Could not connect to the NIT API") from None
            with response:
                logger.info("API %s returned HTTP %s", path, response.status_code)
                if response.status_code == 401 and attempt == 0 and self._reauthenticate:
                    logger.info("Access token rejected; reauthenticating")
                    auth = self._reauthenticate()
                    self.clear_cache()
                    self._token = auth.token
                    self.school_id = str(auth.school_id)
                    self.user_id = auth.user_id
                    self._headers = dict(auth.headers)
                    self._cookies = self._cookie_jar(auth.cookies)
                    self.class_id = auth.class_id
                    logger.info("Credentials updated; retrying API request")
                    continue
                if not response.ok:
                    logger.error("API %s request failed (HTTP %s)", path, response.status_code)
                    if response.status_code == 403:
                        logger.error(
                            "API access forbidden; verify the selected school/user and access in the web app. "
                            "Response Content-Type: %s",
                            response.headers.get("Content-Type", "unknown"),
                        )
                        logger.error(
                            "Response diagnostics: server=%s, bytes=%s, redirected=%s, browser metadata=%s",
                            response.headers.get("Server", "unknown"),
                            len(response.content),
                            bool(response.history),
                            ", ".join(sorted(self._headers)) or "none",
                        )
                        logger.error("Request reference (CF-Ray): %s", response.headers.get("CF-Ray", "unavailable"))
                    raise http_error(response.status_code, response.headers)
                try:
                    data = response.json()
                except ValueError:
                    raise InvalidResponseError(message="NIT API did not return valid JSON") from None
                if not isinstance(data, dict):
                    raise InvalidResponseError(message="Expected a JSON object from NIT API")
                logger.info("API response decoded successfully")
                return data
        raise RuntimeError("Unreachable retry state")
