import logging
import os
from datetime import date
from pathlib import Path

from dotenv import load_dotenv

from nit_tools import NITClient


logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
)


BASE_DIR = Path(__file__).parent
load_dotenv(BASE_DIR / ".env")

client = NITClient.connect(
    email=os.getenv("EMAIL"),
    password=os.getenv("PASSWORD"),
    auth_file=BASE_DIR / ".nit-auth.json",
    headless=True,
    require_class_id=True,
    cache_ttl=86400,
)

group = client.my_class()
reports = BASE_DIR / "reports"

print(group.export_teachers(reports / "teachers.xlsx", style="simple"))
print(group.export_students(reports / "students.xlsx", style="simple"))
print(client.export_user(reports / "user.xlsx", style="simple"))
today = date.today()
start = date(today.year if today.month >= 9 else today.year - 1, 9, 1)


print(client.export_marks(
    start,
    today,
    reports / "marks.xlsx",
    style="simple",
    report_type="combo",
))
