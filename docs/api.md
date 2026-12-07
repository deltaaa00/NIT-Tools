# API reference

All names below are exported from `nit_tools`. The client is synchronous.
Examples assume an authenticated `client`; see the [quick start](../README.md#quick-start).
Dates are inclusive where a range is accepted. Convenience methods take either
an ISO `YYYY-MM-DD` string or a `datetime.date`; the raw `get_diary()` method
takes a `date` object.

## Contents

- [Client construction](#client-construction)
- [Authentication](#authentication)
- [Diary methods](#diary-methods)
- [Downloads](#downloads)
- [Grade reports](#grade-reports)
- [Class methods](#class-methods)
- [User methods](#user-methods)
- [Data models](#data-models)
- [Exceptions](#exceptions)

## Client construction

### `NITClient.connect()`

```text
NITClient.connect(
    email=None,
    password=None,
    *,
    auth_file=".nit-auth.json",
    headless=True,
    force=False,
    require_class_id=False,
    credential_provider=None,
    timeout=30,
    locale="uk",
    login_options=None,
) -> NITClient
```

| Argument | Behavior |
| --- | --- |
| `email`, `password` | Used only when a fresh login is needed. Missing values fall back to `NIT_EMAIL` and `NIT_PASSWORD`, then the provider. |
| `auth_file` | String or `Path`; session JSON to load or atomically replace. Relative paths use the current working directory. |
| `headless` | `True` hides Chromium; `False` allows interaction. |
| `force` | Ignore the initial saved session and sign in again. |
| `require_class_id` | Refresh a cached session without a class ID; fail clearly if the new login still cannot identify the class. |
| `credential_provider` | Optional function returning `(email, password)`. Called only when login needs missing credentials. |
| `timeout` | Requests timeout for API and file downloads. It is not a total report deadline. |
| `locale` | API locale header. Browser locale is separately configured through `login_options`. |
| `login_options` | Dictionary of extra `login()` settings, such as browser `timeout`, `action_delay`, or selectors. Do not repeat `connect()` authentication arguments here. |

The returned client has a callback that forces fresh authentication after the
first API HTTP 401 and repeats the failed GET once. A second 401 raises
`AuthenticationError`. HTTP 403, 429, server errors, and network errors are not
retried automatically. Loading a session does not proactively test its token.

### `NITClient.from_auth(auth, **client_options)`

Construct a client from `AuthResult`, carrying token, school/user IDs, browser
metadata, scoped cookies, and the default class ID. This does **not** install a
reauthentication callback by itself; pass `reauthenticate=` if needed.

### `NITClient(token, school_id, user_id, *, ...)`

Direct construction accepts `locale="uk"`, `timeout=30`, `reauthenticate=None`,
`headers=None`, `cookies=None`, and `class_id=None`. `cookies` is a list of
Playwright-style cookie dictionaries with domain/path/secure/expiry metadata.
A callback must return a fresh `AuthResult`. A token alone may not reproduce
all authenticated browser session behavior; prefer `connect()` or `from_auth()`.

The public `school_id`, `user_id`, and `class_id` attributes describe the current
session. They are updated after reauthentication. Keep each client associated
with one intended account; concurrent refreshes are not coordinated.

## Authentication

### `login()`

```text
login(
    email, password, *, headless=True, timeout=120, action_delay=0.5,
    user_agent=None, locale="uk-UA", timezone_id="Europe/Kyiv",
    viewport=(1366, 768),
    email_selector='input[placeholder="youremail@gmail.com"]',
    password_selector='input[type="password"]',
    submit_selector=None,
) -> AuthResult
```

Opens the NIT login page, fills the form, and waits for a successful diary API
response carrying a Bearer token and selected school/user IDs. The default
submit locator is a button with exact accessible name `Увійти`.
`submit_selector` overrides it with a CSS selector.

`action_delay` is a nonnegative pause between email, password, and submit steps.
The browser User-Agent uses the launched Chromium version unless overridden.
The context uses the specified locale/timezone/viewport and a light theme.
These settings do not guarantee that a service accepts browser automation.

The selected student's class is looked up in profile responses and JSON
localStorage records. If needed, the known `/users/{user_id}` profile endpoint
is requested through the authenticated browser context. Only a single class
matching both selected school and user is accepted; `teacherClasses` is not
used to determine the student's class.

The return value includes API-applicable cookies and token-containing
localStorage entries from `https://app.nit.school`. The confirmed request token
remains the source for API authorization if storage has no match. The browser
is closed when login completes or fails. This function does not write files.

### `auto_auth()`

```text
auto_auth(
    email=None, password=None, *, path=".nit-auth.json", force=False,
    require_class_id=False, credential_provider=None, **login_options,
) -> AuthResult
```

Loads a well-formed saved session first. Missing or invalid data triggers
`login()` and `save_auth()`. Email/password fallback and lazy provider behavior
match `connect()`. `force=True` is essential in a reauthentication callback;
otherwise it would reload rejected credentials.

If `require_class_id=True` and class discovery fails after fresh login, the
validly authenticated session is saved but a `LoginError` explains the missing
class. File read/write permission errors are not treated as missing files.

### `load_auth(path)` / `save_auth(path, auth)`

`load_auth()` returns `AuthResult` or `None` for absent/invalid JSON or fields.
Older session files lacking optional cookies, localStorage, or class metadata
are accepted. `save_auth()` creates parent directories and atomically replaces
the file using owner-only permissions where supported. Passwords are never
included. Both accept a `Path` or path string.

## Diary methods

| Method | Return value |
| --- | --- |
| `get_day(day)` | `DiaryDay` for exactly that date, or `None` when the API omits it. |
| `get_days(day)` | `list[DiaryDay]` from one API response, which may cover multiple days. |
| `get_diary(day)` | Original `dict` containing `data`, `total`, and other returned fields. Requires a `date` object. |
| `get_lessons(day, subject=None)` | `list[Lesson]` for one day. |
| `get_homework(day, subject=None)` | Lessons with nonblank homework text or attachments. |
| `get_marks(day, subject=None)` | Lessons containing mark records, including attendance-only records. |
| `get_days_between(start, end, *, request_delay=0.5)` | Sorted days returned for the inclusive period. |
| `get_marks_between(start, end, subject=None, *, request_delay=0.5)` | `list[MarkRecord]`, sorted by mark date, lesson number, and subject. |

Subject matching ignores case and outer whitespace but is otherwise exact.
Missing days give empty lists in one-day list helpers. Period methods reuse
multi-day responses and request uncovered dates individually. They do not
synthesize dates absent from the API. Network/HTTP failure aborts the operation.

`get_marks_between()` uses each mark's API `day` when present, otherwise its
lesson day. It filters the range and deduplicates nonempty mark IDs. Equal
records without IDs are not assumed to be duplicates.

For local filtering with no request, use `DiaryDay.get_lessons(subject=None)`,
`get_homework(subject=None)`, and `get_marks(subject=None)`. `day.homework` is
an equivalent convenience property. `day.marks` is a flattened list of
`MarkRecord`, while `day.get_marks()` returns `Lesson` objects.

## Downloads

```text
client.download_homework(
    day, folder="homework", *, subject=None, overwrite=False, request_delay=0.5,
) -> list[Path]

client.download_attachment(attachment, folder="homework", *, overwrite=False) -> Path
```

The first method fetches current homework and stores files under
`folder/YYYY-MM-DD/NUMBER_SUBJECT/filename`. It downloads repeated attachment IDs
once per call and pauses between actual downloads. No attachment means `[]`.
The second method saves one `Attachment` directly into the selected folder.

Only HTTPS URLs without embedded credentials are accepted. File paths supplied
by the API are reduced to sanitized names. Signed storage URLs are fetched
without API authorization headers or session cookies. Downloads are streamed;
temporary files are deleted on failure. Completed earlier files remain if a
later download fails. A storage 401/403 does not launch browser reauthentication.

Default collision behavior creates suffixes, such as `task (2).pdf`, without
overwriting an existing file. `overwrite=True` atomically replaces the target
after the complete transfer. Filesystem errors propagate; storage HTTP and
network failures use the public exceptions described below.

## Grade reports

```text
client.export_marks(
    start, end, path=None, *, subject=None, report_type="summary", request_delay=0.5,
) -> Path
```

- `start` and `end` are inclusive dates; reversed bounds raise `ValueError`.
- `path` must end in `.xlsx`. Default:
  `reports/marks_TYPE_START_END.xlsx`.
- `subject` filters exact subject names ignoring case/outer whitespace.
- `request_delay` controls pauses between actual API fetches.
- `summary` writes statistics and source rows on `Summary` and `Grades` sheets.
- `detailed` writes one `Detailed` journal: subjects by row, calendar dates by
  column, comma-separated marks in each cell. Subjects without grade records
  are not included. Very long periods must fit within Excel's column limit.

Attendance-only records are excluded. Non-numeric marks are kept as text but
not used in count-of-numeric-grades, arithmetic average, minimum, or maximum.
The average does not apply official semester weighting. Formula results are
cached for viewers and can recalculate in Excel. Exports describe available
API data, not an independently verified full journal.

## Class methods

`client.my_class(class_id=None) -> MyClass` selects the explicit ID or the
client's detected default. Missing IDs raise `ValueError`. The class object
uses the parent's current token, headers, cookies, and retry policy.

| Method | Behavior |
| --- | --- |
| `get_teachers(subject=None, *, page_size=20, request_delay=0.5)` | All associated teachers, optionally filtered by school-wide subject. |
| `get_class_teachers()` | Candidate teachers whose `teacherClasses` contains this class ID. |
| `get_class_teacher()` | One candidate, `None`, or `ValueError` for multiple candidates. |
| `get_students(*, include_relations=True, page_size=20, request_delay=0.5)` | All classmates, with the API's relation records when requested. |
| `get_student(student_id)` | A matching student in the class, or `None`; fetches the class list. |
| `export_teachers(path=None, *, teachers=None, subject=None)` | Excel contact sheet; reuse `teachers=` to skip another request. |
| `export_students(path=None, *, students=None)` | Excel contact sheet; reuse `students=` to skip another request. |

`get_teachers()` sends type filter `2`; `get_students()` sends type filter `1`
and includes `includeRelations=true` unless disabled. Both send the class
filter, sort by `fullName`, and paginate with `take` and `skip`. An empty page
before `total`, repeated users, or an unexpected response shape causes an
error rather than silent truncation. Every class query fetches fresh data.

Teacher subject names and memberships are scoped to the selected school.
The endpoint lists school-wide subjects for each teacher; it does not prove
which subjects they teach to the selected class. Candidate class-teacher
identification is an interpretation of `teacherClasses`, not a confirmed role
lookup. Student relation type values remain undocumented API codes.

Default paths are `reports/teachers_CLASS_ID.xlsx` and
`reports/students_CLASS_ID.xlsx`. Tables have borders, filters, wrapped text,
and frozen headers. Contact reports include a Home address column using available
`address` fields (`region`, `city`, `street`, `building`), or the address text
when supplied as a string. Missing addresses leave the cell blank. Reports also include Birth date and additional fields present in the supplied
user records, including identifiers, account codes, workplace, additional information,
and relations. Nested objects use dotted API field names; lists use JSON text.
Unknown codes and birth date values are preserved as supplied by the API.
School membership data remains limited to the existing selected-school columns.
No extra profile requests are made; unavailable fields remain blank. Phone numbers are text to preserve leading zeros.
Empty lists still produce a workbook with a message. Existing destinations
are replaced only after successful export.

## User methods

```text
client.get_user(user_id=None) -> UserProfile
client.export_user(path=None, *, user_id=None, user=None) -> Path
```

Both default to the authenticated user. Fetching another profile still depends
on server-granted access. A successful fetch of your own profile updates the
client's default class ID when the active school provides one. Fetching another
user does not change that default.

`get_user()` uses `/users/{id}` with alias `users`. IDs are encoded as one URL
path segment. `export_user()` reuses `user=` when provided; conflicting `user`
and `user_id` arguments raise `ValueError`. Default path:
`reports/user_USER_ID.xlsx`.

The workbook contains `Profile` key/value rows, `Schools` memberships, and
`Relations` records. It includes the requested personal profile details, unlike
the narrower class contact reports. Birth dates are typed Excel dates; phone
numbers and account codes are text. Image URLs become native hyperlinks and
may expire. Unknown sex and relation codes remain numeric codes represented
without inferred labels.

## Data models

Models are dataclasses with attributes. API objects that expose `.raw` retain
the original dictionary; it can contain sensitive data. Most models are mutable.
`AuthResult` is frozen, but its contained dictionaries/lists are still mutable.
Avoid changing these containers unless that is intentional.

| Model | Main attributes |
| --- | --- |
| `AuthResult` | `token`, `school_id`, `user_id`, `headers`, `cookies`, `local_storage`, `class_id`. No `raw`. |
| `DiaryDay` | `date`, `lessons`, `is_day_off`, `raw`; computed `homework` and `marks`. |
| `Lesson` | `number`, `subject`, `homework`, `content`, `marks`, `attachments`, `is_checked`, `is_required_to_submit`, `homework_updated_at`, `raw`; computed `has_homework`. |
| `Attachment` | `id`, `name`, `url`. The signed URL can expire. No `raw`. |
| `Mark` | `point: str or None`, `absence: int or None`, `raw`. |
| `MarkRecord` | `date`, `subject`, `lesson_number`, `mark`; convenience `point` and `absence`. |
| `ClassReference` | `id`, `name`, `has_nush_rule`. No `raw`. |
| `Teacher` | `id`, `full_name`, `first_name`, `last_name`, `middle_name`, `email`, `phone`, `subjects`, `school_name`, `teacher_classes`, `roles`, `is_active`, `raw`. |
| `Student` | Name/contact fields, `school_name`, `class_info`, `roles`, `is_active`, `relations`, `raw`; computed `class_id` and `class_name`. |
| `UserProfile` | Name/contact fields, `birth_date`, `sex`, `code`, `email_confirmed`, `schools`, `relations`, `address`, `workplace`, `additional_info`, `profile_image`, `selected_school_id`, `raw`; computed `school`, `class_id`, and `class_name`. |
| `UserSchool` | `school_id`, `name`, `full_name`, `class_info`, `subjects`, `roles`, `is_student`, `raw`. |
| `UserRelation` | `id`, name/contact fields, `type`, `raw`; computed `full_name`. |

Important details:

- `point` is not automatically converted to an integer. Empty strings and
  zero-valued attendance codes remain distinct from `None`.
- `Mark.raw` retains the API's misspelled `absense` field and all other metadata.
- `Teacher.subjects` and `UserSchool.subjects` are lists of names.
- `Student.relations` is a list of original dictionaries; `UserProfile.relations`
  is a list of `UserRelation` objects.
- `UserProfile.birth_date` parses the ISO calendar date. Missing or malformed
  originals remain in `.raw` while `birth_date` is `None`.
- Most contact/profile fields are excluded from model `repr`, but this does not
  anonymize the object or its `.raw` dictionary. Signed `Attachment.url` values
  and explicitly accessed fields should not be posted publicly.

## Exceptions

All public HTTP/network/decode errors inherit from `NITError`:

| Type | Trigger and extra fields |
| --- | --- |
| `AuthenticationError` | HTTP 401. |
| `LoginError` | Browser login failure or required class discovery failure; also an `AuthenticationError`. |
| `AccessDeniedError` | HTTP 403. |
| `NotFoundError` | HTTP 404. |
| `RateLimitError` | HTTP 429; `retry_after: float or None`. Supports seconds or an HTTP date in `Retry-After`. |
| `ServerError` | HTTP 500–599. |
| `NetworkError` | Requests connection, timeout, or interrupted streaming. |
| `InvalidResponseError` | API response cannot be decoded as a JSON object. |
| `NITError` | Other unsuccessful HTTP responses and the common base. |

`status_code` is set for HTTP failures and `None` for non-HTTP failures.
`request_id` contains `CF-Ray` when available. Error messages do not retain
response bodies or signed URL query strings. Network error chaining is
suppressed to avoid exposing request details in a default traceback.

Argument errors and ambiguous class-teacher selection use `ValueError`.
Pagination inconsistency uses `RuntimeError`. Filesystem failures propagate
as `OSError` subclasses. Permission failures are not automatically treated as
expired tokens. No retry loop is installed for 403, 429, or 5xx errors.


## Diary cache and change tracking

`NITClient(..., cache_ttl=60)` and `NITClient.connect(..., cache_ttl=60)`
configure an in-memory diary cache in seconds. Zero disables it; negative and
non-finite values are rejected. `get_diary(day, refresh=False)`,
`get_days(day, refresh=False)`, and `get_day(day, refresh=False)` accept
`refresh=True` to bypass it. `clear_cache()` clears responses, not snapshots.
Multi-day responses seed the cache for each returned date.

`get_changes(day) -> list[DiaryChange]` fetches fresh data and compares it with
its last successful in-memory snapshot for that user, school, and date.
The first call returns `[]`. Errors propagate; omitted dates do not reset the
baseline. `DiaryChange` exposes `date`, `subject`, `lesson_number`, `kind`
(`homework`, `marks`, `attachments`), `action` (`added`, `updated`, `removed`),
`before`, and `after`. Attachment values are filenames; refreshed signed URLs
are ignored. Snapshots are not persisted across client instances.

## Grade statistics

`get_statistics(start, end, subject=None, *, request_delay=0.5)` returns
`list[GradeStatistics]`, sorted by subject. Inclusive dates and subject filtering
follow `get_marks_between()`. Each result exposes `subject`, `count`,
`numeric_count`, `average`, `minimum`, `maximum`, `first_half_average`,
`second_half_average`, and `change`. Counts exclude attendance-only entries;
text grades contribute only to `count`. Only finite numeric values affect
statistics. Empty numeric groups return `None` for numeric summaries.
The first half ends at `start + (end - start) // 2`; `change` is the second-half
mean minus the first-half mean, or `None` if either is missing. No grades yield
an empty list. These are unweighted means, not official grades.

## AsyncNITClient

`AsyncNITClient` accepts the same token constructor arguments as `NITClient`.
`AsyncNITClient.from_auth(auth, **kwargs)` returns an instance synchronously;
`await AsyncNITClient.connect(...)` performs login in a worker.
Await public client methods, for example `await client.get_day(day)` and
`await client.export_marks(start, end)`. Read identity attributes normally.
`client.my_class(class_id=None)` returns a proxy with awaitable methods.

Calls use a single worker per client, preserving serialization of authentication,
cache, and snapshot changes. Cancellation cannot terminate blocking work;
subsequent calls remain queued behind that work. `async with client` and
`await client.aclose()` wait for queued work and close the worker. Calls after
closure raise `RuntimeError`. This adapter uses Requests and the existing sync
Playwright implementation in a worker; it adds no HTTP dependency.

### Excel report styles

All Excel exports accept `style="styled"` (the existing default) or
`style="simple"`. This applies to `client.export_marks`, `client.export_user`,
`client.my_class().export_students` and `client.my_class().export_teachers`, as well
as the corresponding functions in `nit_tools.reports`.

`simple` keeps the native Excel grid visible and writes plain headers and data
starting at A1, without fills, borders, merged titles, filters or frozen panes.
Contact and profile reports retain their data columns. Marks use a single sheet
with subjects in rows and every date in the requested period in columns (`dd.mm`),
for `report_type="detailed"`. With `report_type="summary"`, the workbook contains
plain `Summary` and `Grades` sheets with counts, averages, minima and maxima. Multiple marks on one day are separated by commas;
single numeric marks are stored as Excel numbers. Multiple marks in a cell
remain text and are ignored by ordinary `AVERAGE`/`SUM` formulas. Days without marks remain blank. An empty marks report contains only headers.

```python
client.export_marks("2026-11-11", "2026-11-12", style="simple")
client.my_class().export_students(style="simple")
client.my_class().export_teachers(style="simple")
client.export_user(style="simple")
```

API GET requests retry connection failures and timeouts up to twice, waiting
1 and 2 seconds. Persistent failures raise `NetworkError`; exports do not save
partial reports. HTTP errors are not retried by this network policy.

### Persistent diary cache and combined reports

`NITClient.connect()` saves diary responses in `.nit-cache/` relative to the
current working directory. Set `cache_dir=None` to disable disk storage, or
supply another directory. Direct `NITClient(...)` construction uses memory only
unless `cache_dir` is supplied. Disk entries share `cache_ttl` (60 seconds by
default) with the memory cache. For reuse across script runs, choose a longer TTL:

```python
client = NITClient.connect(cache_dir=".nit-cache", cache_ttl=86400)
client.export_marks("2026-09-01", "2026-12-06", "reports/marks.xlsx",
                    report_type="combo", style="simple")
```

Entries are separated by school, user and locale. Expired or corrupt entries
are fetched again; `refresh=True` bypasses both caches. `clear_cache()` clears
memory and the current identity's disk entries. Cached data can remain stale
until its TTL expires. The directory contains private diary data, uses atomic
file replacement, and is excluded from Git and release archives. Cache write
failures do not prevent API reads.

`report_type="combo"` creates a journal (`Marks` for simple, `Detailed` for styled),
`Summary`, and source `Grades` sheets in one workbook. Grades are fetched only
once. Multiple grades on one date stay in the same journal cell; summary
calculations use individual source grades and include all numeric marks.
Only the journal sheet is selected on opening; edits to it do not also apply
to `Summary` through grouped sheet selection.
