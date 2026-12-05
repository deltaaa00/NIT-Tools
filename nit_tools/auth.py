"""Browser login and capture of the active NIT diary identity."""

from dataclasses import dataclass, field
import platform
import json
import os
import tempfile
from pathlib import Path
from typing import Callable
import logging
import shlex
import sys
from time import monotonic
import requests

from playwright.sync_api import sync_playwright, Error as PlaywrightError
from .errors import AuthenticationError


logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class AuthResult:
    token: str = field(repr=False)
    school_id: str
    user_id: str
    headers: dict[str, str] = field(default_factory=dict, repr=False)
    cookies: list[dict] = field(default_factory=list, repr=False)
    local_storage: dict[str, str] = field(default_factory=dict, repr=False)
    class_id: str | None = None


class LoginError(AuthenticationError):
    """Login did not produce an authenticated request with a school identity."""

    def __init__(self, message: str):
        super().__init__(message=message)


def _storage_contains_token(value: str, token: str) -> bool:
    """Find the confirmed API token in plain or JSON-encoded storage values."""
    if value == token or value == f"Bearer {token}":
        return True
    try:
        data = json.loads(value)
    except (ValueError, TypeError):
        return False

    def contains(item) -> bool:
        if isinstance(item, str):
            return item == token or item == f"Bearer {token}"
        if isinstance(item, dict):
            return any(contains(child) for child in item.values())
        if isinstance(item, list):
            return any(contains(child) for child in item)
        return False

    return contains(data)


def _capture_local_storage(context, token: str) -> dict[str, str]:
    """Keep storage entries containing the access token confirmed by the API."""
    state = context.storage_state()
    storage = {}
    for origin in state.get('origins', []):
        if origin.get('origin') != 'https://app.nit.school':
            continue
        for item in origin.get('localStorage', []):
            if _storage_contains_token(item['value'], token):
                storage[item['name']] = item['value']
    return storage


def _profile_classes(payload) -> dict[tuple[str, str], set[str]]:
    """Read class IDs only from user records and their school memberships.

    teacherClasses is deliberately ignored: it describes other classes and
    cannot establish the student's own class.
    """
    found: dict[tuple[str, str], set[str]] = {}

    def visit(value):
        if isinstance(value, dict):
            user_id = value.get('id')
            schools = value.get('subjects')
            if isinstance(user_id, str) and isinstance(schools, list):
                for school in schools:
                    if not isinstance(school, dict) or school.get('schoolId') is None:
                        continue
                    student_class = school.get('class')
                    class_id = student_class.get('id') if isinstance(student_class, dict) else school.get('studentClassId')
                    if isinstance(class_id, str) and class_id.strip():
                        found.setdefault((str(school['schoolId']), user_id), set()).add(class_id)
            for child in value.values():
                visit(child)
        elif isinstance(value, list):
            for child in value:
                visit(child)

    visit(payload)
    return found


def login(
    email: str,
    password: str,
    *,
    headless: bool = True,
    timeout: float = 120,
    action_delay: float = 0.5,
    user_agent: str | None = None,
    locale: str = "uk-UA",
    timezone_id: str = "Europe/Kyiv",
    viewport: tuple[int, int] = (1366, 768),
    email_selector: str = 'input[placeholder="youremail@gmail.com"]',
    password_selector: str = 'input[type="password"]',
    submit_selector: str | None = None,
) -> AuthResult:
    """Sign in using a fresh browser and return the active school/user IDs.

    Selectors are configurable until the live login form has been verified.
    A school must be selected in the UI if the account has no default school.
    With headless=False the user can complete additional interactive steps.
    No credentials, browser profile or token are written to disk.
    Browser settings are configurable and do not bypass automation detection.
    """
    if not email or not password or timeout <= 0:
        raise ValueError("Provide email, password and a positive timeout")
    if action_delay < 0:
        raise ValueError("action_delay must be non-negative")
    if len(viewport) != 2 or any(size <= 0 for size in viewport):
        raise ValueError("viewport must contain a positive width and height")
    result = None
    detected_classes: dict[tuple[str, str], set[str]] = {}

    def capture(response):
        nonlocal result
        url = requests.utils.urlparse(response.url)
        if url.hostname in {"api.nit.school", "is.nit.school", "app.nit.school"} and response.status >= 400:
            # Exclude query strings and response bodies, which may contain secrets.
            logger.warning("Browser received HTTP %s from %s%s", response.status, url.hostname, url.path)
        if url.hostname != "api.nit.school" or not 200 <= response.status < 300:
            return
        if 'json' in response.headers.get('content-type', '').lower():
            try:
                for identity, ids in _profile_classes(response.json()).items():
                    detected_classes.setdefault(identity, set()).update(ids)
            except (ValueError, PlaywrightError):
                logger.debug("Could not inspect API response for student class metadata")
        if url.path.rstrip("/") != "/api/v1/dashboard/diary":
            return
        headers = response.request.all_headers()
        authorization = headers.get("authorization", "")
        school = headers.get("x-nit-requested-school-id")
        user = headers.get("x-nit-requested-user-id")
        if authorization.lower().startswith("bearer ") and school and user:
            if result is None:
                logger.info("Diary access confirmed in browser; token, school and user IDs captured")
            # Carry application metadata into requests without copying cookies.
            metadata = {
                key: value for key, value in headers.items()
                if key in {"user-agent", "x-nit-client-version", "x-nit-client", "x-nit-locale"}
            }
            result = AuthResult(authorization[7:], school, user, metadata)

    try:
        with sync_playwright() as playwright:
            logger.info("Launching Chromium (headless=%s)", headless)
            try:
                browser = playwright.chromium.launch(headless=headless)
            except PlaywrightError as exc:
                if "Executable doesn't exist" in str(exc):
                    command = f"{shlex.quote(sys.executable)} -m playwright install chromium"
                    logger.error("Chromium is not installed. Run: %s", command)
                    raise LoginError(f"Chromium is not installed. Run: {command}") from None
                logger.error("Chromium could not start")
                raise LoginError("Chromium could not start; check the browser installation and desktop environment") from None
            try:
                # Match the User-Agent version to the browser actually launched.
                browser_platform = {
                    "Darwin": "Macintosh; Intel Mac OS X 10_15_7",
                    "Windows": "Windows NT 10.0; Win64; x64",
                }.get(platform.system(), "X11; Linux x86_64")
                default_user_agent = (
                    f"Mozilla/5.0 ({browser_platform}) AppleWebKit/537.36 "
                    f"(KHTML, like Gecko) Chrome/{browser.version} Safari/537.36"
                )
                logger.info("Creating browser context (locale=%s, timezone=%s)", locale, timezone_id)
                context = browser.new_context(
                    user_agent=user_agent or default_user_agent,
                    locale=locale,
                    timezone_id=timezone_id,
                    viewport={"width": viewport[0], "height": viewport[1]},
                    color_scheme="light",
                )
                context.on("response", capture)
                page = context.new_page()
                deadline = monotonic() + timeout

                def remaining():
                    seconds = deadline - monotonic()
                    if seconds <= 0:
                        raise LoginError("Timed out waiting for a successful diary request. Open the diary in the browser after login and select the intended student/school.")
                    return seconds * 1000

                logger.info("Opening NIT login page")
                page.goto("https://app.nit.school/login", timeout=remaining())
                logger.info("Waiting for email field and entering email")
                page.locator(email_selector).first.fill(email, timeout=remaining())
                logger.info("Pausing for %.2f seconds", action_delay)
                page.wait_for_timeout(min(action_delay * 1000, remaining()))
                logger.info("Entering password")
                page.locator(password_selector).first.fill(password, timeout=remaining())
                logger.info("Pausing for %.2f seconds before submitting", action_delay)
                page.wait_for_timeout(min(action_delay * 1000, remaining()))
                logger.info("Submitting login form")
                submit = (
                    page.locator(submit_selector).first
                    if submit_selector is not None
                    else page.get_by_role("button", name="Увійти", exact=True)
                )
                submit.click(timeout=remaining())
                logger.info("Waiting for a successful diary request; open the diary in the browser if it does not open automatically")
                while result is None:
                    page.wait_for_timeout(min(200, remaining()))
                # Give profile requests that finish after the diary a short grace period.
                class_deadline = min(deadline, monotonic() + 2)
                identity = (str(result.school_id), result.user_id)
                while not detected_classes.get(identity) and monotonic() < class_deadline:
                    page.wait_for_timeout(min(100, max(0, (class_deadline - monotonic()) * 1000)))
                for origin in context.storage_state().get('origins', []):
                    if origin.get('origin') != 'https://app.nit.school':
                        continue
                    for item in origin.get('localStorage', []):
                        try:
                            metadata = json.loads(item['value'])
                        except (ValueError, TypeError):
                            continue
                        for key, ids in _profile_classes(metadata).items():
                            detected_classes.setdefault(key, set()).update(ids)
                candidates = detected_classes.get(identity, set())
                if not candidates:
                    logger.info("Requesting the authenticated user's profile to determine class ID")
                    try:
                        profile_response = context.request.get(
                            'https://api.nit.school/api/v1/users/' + requests.utils.quote(result.user_id, safe=''),
                            headers={
                                **result.headers,
                                'Authorization': f'Bearer {result.token}',
                                'X-NIT-REQUESTED-SCHOOL-ID': result.school_id,
                                'X-NIT-REQUESTED-USER-ID': result.user_id,
                                'Alias': 'users',
                                'Accept': 'application/json',
                                'Referer': 'https://app.nit.school/',
                            },
                            timeout=remaining(),
                        )
                        try:
                            if profile_response.ok:
                                candidates = _profile_classes(profile_response.json()).get(identity, set())
                            else:
                                logger.warning("Class discovery profile request returned HTTP %s", profile_response.status)
                        finally:
                            profile_response.dispose()
                    except (ValueError, PlaywrightError):
                        logger.warning("Could not read class metadata from the authenticated profile")
                class_id = next(iter(candidates)) if len(candidates) == 1 else None
                if class_id:
                    logger.info("Student class ID detected for the selected user and school")
                else:
                    logger.warning("Student class ID unavailable or ambiguous; pass class_id explicitly for my_class")
                cookies = context.cookies("https://api.nit.school/")
                local_storage = _capture_local_storage(context, result.token)
                if local_storage:
                    logger.info("Access token found in localStorage; captured %s authentication entries", len(local_storage))
                else:
                    logger.info("No matching access token in localStorage; using the confirmed API request token")
                logger.info("Login completed; captured %s API session cookies", len(cookies))
                return AuthResult(result.token, result.school_id, result.user_id, result.headers, cookies, local_storage, class_id)
            finally:
                logger.info("Closing browser")
                browser.close()
    except LoginError:
        raise
    except PlaywrightError:
        logger.error("Browser login failed")
        # Playwright errors may contain filled values or request details.
        raise LoginError("NIT browser login failed; check credentials, selectors and browser installation") from None


def load_auth(path: Path) -> AuthResult | None:
    """Read saved credentials without logging their values."""
    path = Path(path)
    if not path.exists():
        return None
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        values = [data[key] for key in ("token", "school_id", "user_id")]
        if not all(isinstance(value, str) and value.strip() for value in values):
            raise ValueError("Invalid credential fields")
        headers = data.get("headers", {})
        if not isinstance(headers, dict) or not all(isinstance(k, str) and isinstance(v, str) for k, v in headers.items()):
            raise ValueError("Invalid saved headers")
        cookies = data.get("cookies", [])
        if not isinstance(cookies, list) or not all(
            isinstance(cookie, dict) and all(isinstance(cookie.get(key), str) for key in ("name", "value", "domain"))
            and isinstance(cookie.get("expires", -1), (int, float))
            for cookie in cookies
        ):
            raise ValueError("Invalid saved cookies")
        logger.info("Loaded saved authentication data")
        local_storage = data.get("local_storage", {})
        if not isinstance(local_storage, dict) or not all(isinstance(k, str) and isinstance(v, str) for k, v in local_storage.items()):
            raise ValueError("Invalid saved localStorage")
        class_id = data.get('class_id')
        if class_id is not None and (not isinstance(class_id, str) or not class_id.strip()):
            raise ValueError("Invalid saved class_id")
        return AuthResult(*values, headers=headers, cookies=cookies, local_storage=local_storage, class_id=class_id)
    except (ValueError, KeyError, TypeError):
        logger.warning("Saved authentication file is invalid; login is required")
        return None


def save_auth(path: Path, auth: AuthResult) -> None:
    """Atomically save the token and IDs in an owner-only file."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = None
    try:
        with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", dir=path.parent, delete=False) as handle:
            temporary = Path(handle.name)
            os.chmod(temporary, 0o600)
            json.dump({"token": auth.token, "school_id": auth.school_id, "user_id": auth.user_id, "headers": auth.headers, "cookies": auth.cookies, "local_storage": auth.local_storage, "class_id": auth.class_id}, handle, indent=2)
        temporary.replace(path)
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)
    logger.info("Saved authentication data to %s", path)


def auto_auth(
    email: str | None = None,
    password: str | None = None,
    *,
    path: str | Path = ".nit-auth.json",
    force: bool = False,
    require_class_id: bool = False,
    credential_provider: Callable[[], tuple[str, str]] | None = None,
    **login_options,
) -> AuthResult:
    """Reuse saved authentication, or log in and save a new browser session.

    Credentials are required only for a fresh login. Pass them directly, set
    NIT_EMAIL/NIT_PASSWORD, or supply a lazy credential_provider. Login options
    such as headless and action_delay are forwarded to login(). Set force=True
    when used after an HTTP 401 to avoid reloading the rejected credentials.
    Loading a file does not validate its token with the server.
    """
    path = Path(path)
    if not force:
        saved = load_auth(path)
        if saved is not None:
            if not require_class_id or saved.class_id is not None:
                return saved
            logger.info("Saved session has no class ID; refreshing authentication to capture student class metadata")
    email = email or os.environ.get("NIT_EMAIL")
    password = password or os.environ.get("NIT_PASSWORD")
    if (not email or not password) and credential_provider is not None:
        supplied_email, supplied_password = credential_provider()
        email = email or supplied_email
        password = password or supplied_password
    if not email or not password:
        raise ValueError("Login requires email and password: pass them to auto_auth(), set NIT_EMAIL/NIT_PASSWORD, or provide credential_provider")
    logger.info("No reusable authentication or forced refresh; starting browser login")
    result = login(email, password, **login_options)
    save_auth(path, result)
    if require_class_id and result.class_id is None:
        raise LoginError(
            "Login succeeded, but the student class was not found in profile responses. "
            "The session was saved. Provide class_id explicitly or inspect the student's profile response structure."
        )
    return result


