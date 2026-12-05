"""Runnable NIT examples. See README.md for installation instructions.

python examples.py token --date 2026-11-30
python examples.py login
python examples.py auto --show-browser

Token mode requires NIT_TOKEN, NIT_SCHOOL_ID, and NIT_USER_ID.
Login modes require NIT_EMAIL and NIT_PASSWORD.
"""

import argparse
import json
import os
from datetime import date
from pathlib import Path

from nit_tools import AuthResult, NITClient, Teacher, login


def inspect_diary(client: NITClient, day: date | str) -> None:
    """Read a cached day, establish a baseline, and poll for later changes."""
    print(client.get_day(day))
    client.get_changes(day)
    # Call again later in your application's polling schedule.
    for change in client.get_changes(day):
        print(change.subject, change.kind, change.action)


def grade_statistics(client: NITClient, start: date | str, end: date | str) -> None:
    """Print descriptive grade statistics for an inclusive period."""
    for stats in client.get_statistics(start, end):
        print(stats.subject, stats.count, stats.average, stats.change)


async def async_diary(day: date | str):
    """Read a diary without blocking the application's event loop."""
    from nit_tools import AsyncNITClient

    async with await AsyncNITClient.connect(
        email=os.environ.get("NIT_EMAIL"), password=os.environ.get("NIT_PASSWORD"),
    ) as client:
        return await client.get_day(day)


def diary_with_token(day: date) -> dict:
    """Fetch the diary using an existing access token."""
    client = NITClient(
        token=os.environ["NIT_TOKEN"],
        school_id=os.environ["NIT_SCHOOL_ID"],
        user_id=os.environ["NIT_USER_ID"],
    )
    return client.get_diary(day)


def browser_login(*, headless: bool = True) -> AuthResult:
    """Obtain a token and the active school/user IDs through Playwright."""
    return login(
        email=os.environ["NIT_EMAIL"],
        password=os.environ["NIT_PASSWORD"],
        headless=headless,
    )


def diary_with_reauthentication(day: date, *, headless: bool = True) -> dict:
    """Sign in and automatically repeat login once after an HTTP 401."""
    client = NITClient.connect(
        os.environ.get("NIT_EMAIL"), os.environ.get("NIT_PASSWORD"),
        headless=headless,
    )
    return client.get_diary(day)



def export_grade_report(start: date | str, end: date | str, path: str | Path) -> Path:
    """Export a period to Excel using the browser's authenticated session."""
    client = NITClient.connect(
        os.environ.get("NIT_EMAIL"), os.environ.get("NIT_PASSWORD"), headless=False,
    )
    return client.export_marks(start, end, path)


def download_homework_files(day: date | str, folder: str | Path = "homework") -> list[Path]:
    """Save the day's homework attachments using a reusable authenticated client."""
    client = NITClient.connect(
        os.environ.get("NIT_EMAIL"), os.environ.get("NIT_PASSWORD"), headless=False,
    )
    return client.download_homework(day, folder)


def get_class_teachers(auth: AuthResult, class_id: str) -> list[Teacher]:
    """List the class-associated teachers using an existing session."""
    client = NITClient.from_auth(auth)
    return client.my_class(class_id).get_teachers()


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("example", choices=("token", "login", "auto"))
    parser.add_argument("--date", type=date.fromisoformat, default=date.today())
    parser.add_argument("--show-browser", action="store_true")
    args = parser.parse_args()

    if args.example == "token":
        result = diary_with_token(args.date)
    elif args.example == "login":
        auth = browser_login(headless=not args.show_browser)
        # The token is available as auth.token; avoid printing it by default.
        result = {"school_id": auth.school_id, "user_id": auth.user_id}
    else:
        result = diary_with_reauthentication(args.date, headless=not args.show_browser)
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
