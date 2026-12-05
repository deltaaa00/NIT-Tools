<p align="center">
  <a href="https://app.nit.school/">
    <img src="https://raw.githubusercontent.com/deltaaa00/NIT-Tools/main/docs/assets/nit-logo.jpg" alt="NIT service logo" width="112" height="112">
  </a>
</p>

# nit-tools

[![PyPI](https://img.shields.io/pypi/v/nit-tools)](https://pypi.org/project/nit-tools/)
[![Python 3.10+](https://img.shields.io/badge/python-3.10%2B-3776AB?logo=python&logoColor=white)](#installation)
[![License: Apache-2.0](https://img.shields.io/badge/license-Apache--2.0-52796F)](https://github.com/deltaaa00/NIT-Tools/blob/main/LICENSE)
[![API: student only](https://img.shields.io/badge/API-student%20only-D28B26)](https://github.com/deltaaa00/NIT-Tools/blob/main/docs/api.md)
[![Status: alpha](https://img.shields.io/badge/status-alpha-707780)](https://github.com/deltaaa00/NIT-Tools/blob/main/CHANGELOG.md)

An unofficial Python client for the **student-facing NIT electronic diary**.
Read lessons, homework, marks, classmates, teachers, and profiles; download
homework attachments; and create Excel reports. Use `NITClient` in synchronous
scripts or `AsyncNITClient` in bots and async applications. Both support diary
caching, change tracking, and grade statistics.

**Independent project:** nit-tools is not affiliated with, endorsed by, or
maintained by NIT or the operators of nit.school. The official service is
[the NIT electronic diary](https://app.nit.school/); platform information is
available at [nit.school](https://nit.school/). The logo above identifies the
service, not an affiliation; see the [asset notice](https://github.com/deltaaa00/NIT-Tools/blob/main/docs/assets/README.md).

The implementation is based on reverse engineering of requests made by the
website to its internal API. It signs in through the normal website and uses
access granted to the authenticated account. The project is intended for lawful,
authorized use. Its open-source license does not grant rights to other people's
data or override the service's [terms of use](https://nit.school/en/terms-of-use)
or applicable law.

**Student API only.** Teacher account workflows are not implemented. Support
for the teacher API may be considered in the future.

## Features

| Task | API |
| --- | --- |
| Read a typed diary day, homework, and marks | `get_day()`, `get_homework()`, `get_marks()` |
| Reuse diary responses or fetch fresh data | `cache_ttl`, `get_day(..., refresh=True)`, `clear_cache()` |
| Detect homework, grade, and attachment changes | `get_changes()` |
| Calculate per-subject grade statistics | `get_statistics()` |
| Export grade journals and people to Excel | `export_marks()`, `export_user()`, class export methods |
| Read teachers and classmates | `my_class().get_teachers()`, `my_class().get_students()` |
| Download homework files | `download_homework()` |
| Use the library without blocking an async application | `AsyncNITClient` |

## Contents

- [Installation](#installation)
- [Quick start](#quick-start)
- [Authentication and saved sessions](#authentication-and-saved-sessions)
- [Diary, homework, and marks](#diary-homework-and-marks)
- [Caching, changes, and statistics](#caching-changes-and-statistics)
- [Async applications](#async-applications)
- [Excel reports](#excel-reports)
- [Teachers and classmates](#teachers-and-classmates)
- [User profiles](#user-profiles)
- [Homework downloads](#homework-downloads)
- [Errors and logging](#errors-and-logging)
- [Troubleshooting and limitations](#troubleshooting-and-limitations)
- [Development](#development)
- [License](#license)

The [API reference](https://github.com/deltaaa00/NIT-Tools/blob/main/docs/api.md) documents public methods, arguments, return
types, and models. See [release preparation](https://github.com/deltaaa00/NIT-Tools/blob/main/docs/releasing.md) for packaging
and GitHub release checks.

## Installation

Requires **Python 3.10+**. Install from PyPI:

```sh
pip install nit-tools
python -m playwright install chromium
```

Upgrade an existing installation:

```sh
pip install --upgrade nit-tools
```

Version **0.2.0** adds caching, change tracking, grade statistics, and the async
client. Existing synchronous methods remain available. Diary reads now reuse
responses for 60 seconds by default; use `refresh=True` for an immediate update,
or `cache_ttl=0` to preserve request-on-every-read behavior.

Alternatively, install from a checkout or downloaded copy of this repository:

```sh
python -m venv .venv
source .venv/bin/activate
python -m pip install .
python -m playwright install chromium
```

On Windows PowerShell, activate the environment with
`.venv\Scripts\Activate.ps1`. Use `python -m pip install -e .` when editing the
library locally.

Playwright authentication is always included. Installing the Python package
does not install its Chromium browser; the separate Playwright command above
is required for fresh login. Reading an existing saved session does not launch
a browser.

## Quick start

Copy [.env.example](https://github.com/deltaaa00/NIT-Tools/blob/main/.env.example) to `.env` beside your script:

```env
EMAIL=your@email.com
PASSWORD=your-password
```

Then connect:

```python
import os
from dotenv import load_dotenv
from nit_tools import NITClient

load_dotenv()

client = NITClient.connect(
    email=os.getenv("EMAIL"),
    password=os.getenv("PASSWORD"),
    auth_file=".nit-auth.json",
    headless=False,
)

# ISO date strings and datetime.date objects work with the convenience methods.
day = client.get_day("2026-11-30")
if day is not None:
    for lesson in day.lessons:
        print(lesson.number, lesson.subject, lesson.homework)
```

For a complete minimal example, run:

```sh
python test_script.py
```

[test_script.py](https://github.com/deltaaa00/NIT-Tools/blob/main/test_script.py) reads `.env` from its own directory and creates:

- `reports/teachers.xlsx` — teacher names, subjects, and contacts.
- `reports/november_2026.xlsx` — a detailed grade journal for November 2026.

Edit the dates and output paths directly in that script. It has no CLI options.
[examples.py](https://github.com/deltaaa00/NIT-Tools/blob/main/examples.py) contains additional importable examples.

## Authentication and saved sessions

`NITClient.connect()` handles the common workflow:

1. Read the saved token, IDs, headers, cookies, and session metadata.
2. If the file is missing or invalid, log in through Playwright and save a new session.
3. On an API HTTP **401**, log in again, update the file, and retry the request once.

HTTP **403** and **429** do not trigger a fresh login or automatic retries.
Credentials are needed only for fresh login, including a later reauthentication.
Use a separate session file for each account.

```python
client = NITClient.connect(
    email=os.getenv("EMAIL"),
    password=os.getenv("PASSWORD"),
    headless=False,
    require_class_id=True,
    timeout=30,
    login_options={"timeout": 120, "action_delay": 0.5},
)
```

- `headless=False` shows the browser so you can finish school/student selection.
- `require_class_id=True` refreshes an older saved session if it lacks a class ID.
- `timeout` applies to API and download requests; the timeout inside
  `login_options` is the browser login timeout.
- `force=True` ignores a saved session and performs a fresh login.

The library does not load `.env` or prompt on its own. Pass credentials, set
`NIT_EMAIL`/`NIT_PASSWORD`, or provide a `credential_provider` that returns
`(email, password)`. The `EMAIL`/`PASSWORD` example works because your script
reads them and passes them explicitly.

For lower-level control, use `login()`, `auto_auth()`, `load_auth()`,
`save_auth()`, or `NITClient.from_auth()`. Details are in the
[authentication reference](https://github.com/deltaaa00/NIT-Tools/blob/main/docs/api.md#authentication).

Session files contain credentials in plain JSON, with owner-only permissions
where supported. Passwords are not saved there. Token-related `localStorage`
entries are retained when they match a successful diary request's access token;
unrelated storage is excluded. `.env`, default sessions, `reports/`, and
`homework/` are ignored by Git. Custom paths need equivalent exclusions.

## Diary, homework, and marks

### One day

`get_day()` returns a `DiaryDay`, not raw JSON:

```python
day = client.get_day("2026-11-30")
if day is not None:
    print(day.date, day.is_day_off)
    print(day.homework)  # Lessons that contain homework text or attachments.

    for record in day.marks:
        print(record.subject, record.date, record.point)

    for lesson in day.lessons:
        print(lesson.number, lesson.subject, lesson.content)
        for attachment in lesson.attachments:
            print(attachment.name)
```

If the API omits the requested day, the result is `None`. An existing day with
no lessons is an object with `lessons == []`. These are different cases.

### Filtered lists

```python
lessons = client.get_lessons("2026-11-30")
homework = client.get_homework("2026-11-30", subject="Алгебра")
graded_lessons = client.get_marks("2026-11-30")

for lesson in graded_lessons:
    for mark in lesson.marks:
        print(lesson.subject, mark.point, mark.absence)
```

Subject filters match exact names, ignoring case and surrounding whitespace.
`get_homework()` includes attachment-only assignments and excludes blank text
without attachments. `get_marks()` returns **lessons containing mark records**,
including attendance-only records. `mark.point` remains a string such as `"10"`
or `""`; `mark.absence` remains the API code, including zero.

Diary helpers reuse cached responses for 60 seconds by default. To filter an already fetched day,
call `day.get_lessons()`, `day.get_homework()`, or `day.get_marks()` instead.

### A period

```python
records = client.get_marks_between("2026-11-01", "2026-11-30")
for record in records:
    print(record.date, record.subject, record.point)

days = client.get_days_between("2026-11-01", "2026-11-30")
```

Both dates are inclusive. Period methods reuse dates returned in multi-day
responses and pause **0.5 seconds** between actual API requests. Set
`request_delay` to change that pause. Mark records retain date and subject;
duplicate API mark IDs are removed, while records without IDs are preserved.

For the original response, call `get_diary(datetime.date(...))`. `get_days()`
returns every day from a single response; neither method assumes a fixed week
length. Modeled days, lessons, and marks expose `.raw` for additional API fields.

## Caching, changes, and statistics

Diary responses are cached **in memory**, per user, school, and date, for
60 seconds. Returned data is copied so local edits cannot corrupt the cache.
Set `cache_ttl=0` on `NITClient.connect()` or the constructor to disable caching.
Errors are never cached; reauthentication clears cached responses.

```python
day = client.get_day("2026-11-30")
fresh_day = client.get_day("2026-11-30", refresh=True)
client.clear_cache()

# First call establishes a baseline; subsequent calls return differences.
client.get_changes("2026-11-30")
# Poll again later, for example from your application's scheduler.
for change in client.get_changes("2026-11-30"):
    print(change.subject, change.kind, change.action, change.before, change.after)

for stats in client.get_statistics("2026-11-01", "2026-11-30"):
    print(stats.subject, stats.count, stats.average, stats.change)
```

`get_changes()` always refreshes. It reports added, updated, and removed
homework, mark records, and attachments. Renewed signed attachment URLs are
ignored. Failed requests and omitted dates preserve the previous baseline.
Snapshots last only for this client instance; they are not saved to disk.
Lessons are matched by number and subject; moving a lesson appears as removals
and additions. Marks without IDs are matched by their position.

Statistics include grade count, numeric count, average, minimum, maximum, and
averages for the two calendar halves of the requested period. `change` is the
second-half average minus the first-half average, or `None` when either half
has no numeric grades. Attendance-only records are excluded; text grades count
but do not affect averages. These are unweighted descriptive statistics.

## Async applications

```python
from nit_tools import AsyncNITClient

async def read_diary(email, password):
    async with await AsyncNITClient.connect(
        email=email, password=password, require_class_id=True,
    ) as client:
        day = await client.get_day("2026-11-30")
        teachers = await client.my_class().get_teachers()
        return day, teachers
```

Client methods are awaited, including exports, downloads, statistics, and change
tracking. `my_class()` returns a proxy immediately; await its methods.
`from_auth()` and the token constructor also work without awaiting creation.
Each client uses one worker thread and serializes calls, including requests
whose caller was cancelled. Cancellation does not interrupt an in-flight HTTP
request or browser login. Use an async context manager or `await client.aclose()`
to wait for pending work and release the worker. This is a threaded async
adapter around the Requests client, not a separate HTTP transport.

## Excel reports

### Grades: `summary` and `detailed`

```python
client.export_marks(
    "2026-11-01", "2026-11-30", "reports/summary.xlsx",
    report_type="summary",
)

client.export_marks(
    "2026-11-01", "2026-11-30", "reports/november.xlsx",
    report_type="detailed",
    request_delay=0.5,
)
```

| Type | Layout |
| --- | --- |
| `summary` (default) | `Summary` sheet with counts, arithmetic average, minimum, and maximum; `Grades` sheet with individual marks, dates, subjects, assessment types, notes, and IDs. |
| `detailed` | Teacher-style journal: subjects in the first column, every calendar date in the period in subsequent columns, marks at their intersections. |

Both formats have visible cell borders. The detailed table starts on row 1,
freezes the subject column and date header, leaves empty days blank, and puts
multiple marks from one day in the same cell separated by commas. It includes
subjects with grade records, not every scheduled subject.

Attendance-only records are excluded from the grade workbook. Text marks remain
visible but are excluded from numeric statistics. Averages are unweighted
arithmetic means, **not official semester grades**. An empty result still creates
a workbook with an explanatory message. An API failure stops export rather
than silently writing a partial report.

All export methods return a `Path`, create parent directories, and replace an
existing destination only after successful generation. Without a grade output
path, the default is `reports/marks_TYPE_START_END.xlsx`. Files are saved locally;
there is no web download interface.

### People

```python
my_class = client.my_class()
my_class.export_teachers("reports/teachers.xlsx")
my_class.export_students("reports/students.xlsx")
client.export_user("reports/user.xlsx")
```

Teacher and student reports contain names, contacts, school/class details, roles,
and active status. They do not export birth dates, home addresses, account codes,
or relation data. The explicitly requested **user profile report** includes
personal profile fields and related people across `Profile`, `Schools`, and
`Relations` sheets. Dates are real Excel dates formatted as `dd.mm.yyyy`; phone
numbers and account codes are text.

Already fetched objects can be exported without a second API call:

```python
teachers = my_class.get_teachers()
my_class.export_teachers("reports/teachers.xlsx", teachers=teachers)

students = my_class.get_students()
my_class.export_students("reports/students.xlsx", students=students)

user = client.get_user()
client.export_user("reports/user.xlsx", user=user)
```

## Teachers and classmates

```python
my_class = client.my_class()  # Detected class from the authenticated session.
# my_class = client.my_class(class_id="your-class-id")  # Explicit override.

teachers = my_class.get_teachers()
algebra_teachers = my_class.get_teachers(subject="Алгебра")
students = my_class.get_students()
student = my_class.get_student("student-id")  # None if absent from this class.

for teacher in teachers:
    print(teacher.full_name, teacher.subjects, teacher.email, teacher.phone)

for student in students:
    print(student.full_name, student.class_name)
```

Class discovery uses the selected student's profile, matching both user and
school, with the user's `/users/{id}` endpoint as a fallback during login.
An explicit ID takes precedence. Missing or ambiguous IDs produce a clear error
rather than selecting someone else's class. `client.get_user()` also updates
the client's default class when your own profile provides it.

Both lists fetch all pages using `take`/`skip`, with a 0.5-second pause between
pages. Repeated or prematurely empty pages raise an error. Student requests
include `includeRelations=true` by default; disable it with
`get_students(include_relations=False)`.

Teacher subjects are **school-wide subjects**, not proof that each is taught
to the selected class. `get_class_teacher()` uses `teacherClasses` to identify
a candidate class teacher. It returns `None` if absent and raises `ValueError`
if multiple candidates match; use `get_class_teachers()` to inspect them all.
This interpretation of `teacherClasses` is inferred from response structure.

## User profiles

```python
user = client.get_user()  # Defaults to the authenticated user.
print(user.full_name, user.birth_date, user.class_name)
print(user.address, user.additional_info)

for relation in user.relations:
    print(relation.full_name, relation.type)

other = client.get_user("user-id")  # Only when NIT grants your account access.
```

`UserProfile.birth_date` is a Python `date`; missing or malformed values become
`None`, with the original retained in `.raw`. `user.school` selects the active
school membership. Sex, relation, and attendance codes are preserved rather
than assigned undocumented meanings. Profile-image URLs may expire and are
exported as hyperlinks, without downloading images.

## Homework downloads

```python
files = client.download_homework("2026-11-30", folder="homework")
files = client.download_homework("2026-11-30", "homework", subject="Алгебра")

# One attachment from an already fetched lesson:
for lesson in client.get_homework("2026-11-30"):
    for attachment in lesson.attachments:
        saved = client.download_attachment(attachment, "homework")
```

Downloads return `Path` objects under
`folder/YYYY-MM-DD/NUMBER_SUBJECT/filename`. They fetch fresh diary data, stream
files to temporary paths, and commit each completed download atomically.
Repeated attachment IDs are downloaded once per call; a 0.5-second delay applies
between files. Homework text and lesson URLs are not downloaded.

Filenames are sanitized. Existing files are preserved with suffixes such as
`task (2).pdf`; use `overwrite=True` for replacement after successful download.
If a later file fails, earlier completed files remain. Signed HTTPS URLs are
used without forwarding the API token or cookies to storage. Expired links may
produce HTTP 403; fetch current homework data rather than repeatedly logging in.

## Errors and logging

```python
from nit_tools import AuthenticationError, AccessDeniedError, RateLimitError

try:
    day = client.get_day("2026-11-30")
except AuthenticationError:
    print("Authentication could not be restored.")
except AccessDeniedError:
    print("Access denied for this account or resource.")
except RateLimitError as error:
    print("Retry after:", error.retry_after)
```

| Exception | Meaning |
| --- | --- |
| `AuthenticationError` | HTTP 401 after any configured retry; base for browser `LoginError`. |
| `AccessDeniedError` | HTTP 403; no automatic reauthentication. |
| `NotFoundError` | HTTP 404. |
| `RateLimitError` | HTTP 429; `retry_after` contains seconds or `None`. |
| `ServerError` | HTTP 5xx. |
| `NetworkError` | Connection, timeout, or interrupted streaming. |
| `InvalidResponseError` | Invalid JSON or a non-object API response. |
| `NITError` | Common base class and other HTTP errors. |

HTTP errors expose `status_code` and optional `request_id` from `CF-Ray`.
Non-HTTP errors have no HTTP status code. Invalid arguments and ambiguous
class-teacher matches use `ValueError`. Filesystem failures remain `OSError`
subclasses. Rate limits are not retried automatically.

Enable library logs in your application:

```python
import logging

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(name)s: %(message)s",
)
```

Login steps, request statuses, and export/download progress are logged. Passwords,
Bearer tokens, full response bodies, and signed download URLs are excluded.
Avoid sharing `.raw` contents or generated reports in public diagnostics.

## Troubleshooting and limitations

- **Chromium is missing:** run `python -m playwright install chromium` using the
  same Python environment as your application.
- **Class ID is missing:** use `require_class_id=True` with `connect()`, fetch
  your own profile, or pass an explicit ID to `my_class()`.
- **Login needs interaction:** use `headless=False` and finish the required
  school/student selection. Browser selectors are configurable through
  `login_options`; defaults are in the [API reference](https://github.com/deltaaa00/NIT-Tools/blob/main/docs/api.md#login).
- **HTTP 403:** inspect access in the official app and the request reference;
  a 403 does not establish that a token is expired. Storage 403 can indicate an
  expired signed link. Do not treat every 403 as a reason to repeat login.
- **Changing API:** this is a reverse-engineered internal API, not a public SDK
  contract. Shapes and website selectors may change.
- **Coverage:** unit tests use synthetic responses and mocked networking.
  They do not certify live service availability, pagination behavior, or all
  account configurations. Period results reflect records returned by the diary;
  they are not a completeness guarantee for every official journal column.
- **Execution:** `NITClient` is synchronous. Use `AsyncNITClient` in an async
  application; it moves blocking operations and browser login into a worker.

## Development

```sh
python -m pip install -e ".[dev]"
python -m ruff check .
python -m unittest discover -s tests -v
python -m build
python -m twine check dist/*
python scripts/check_distribution.py dist
```

Unit tests need no NIT account or downloaded browser. GitHub Actions is configured
for one test job on Ubuntu with Python 3.12. Packaging and metadata checks
remain available as local release commands. Publishing a GitHub Release runs
the separate PyPI build/publish workflow after one-time Trusted Publisher setup.
See [PyPI publishing](https://github.com/deltaaa00/NIT-Tools/blob/main/docs/releasing.md#automatic-pypi-publishing). See
[CONTRIBUTING.md](https://github.com/deltaaa00/NIT-Tools/blob/main/CONTRIBUTING.md), [CHANGELOG.md](https://github.com/deltaaa00/NIT-Tools/blob/main/CHANGELOG.md),
[SECURITY.md](https://github.com/deltaaa00/NIT-Tools/blob/main/SECURITY.md), and the [release checklist](https://github.com/deltaaa00/NIT-Tools/blob/main/docs/releasing.md).

## License

Copyright **2026 deltaaa00**. Licensed under **Apache-2.0**; see
[LICENSE](https://github.com/deltaaa00/NIT-Tools/blob/main/LICENSE) and [NOTICE](https://github.com/deltaaa00/NIT-Tools/blob/main/NOTICE).

The license covers this project's code. NIT and other service names and marks
remain the property of their respective owners. Use the
[official NIT electronic diary](https://app.nit.school/) for the official service.
