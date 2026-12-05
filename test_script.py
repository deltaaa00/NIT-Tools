import os
from pathlib import Path

from dotenv import load_dotenv

from nit_tools import NITClient


BASE_DIR = Path(__file__).parent
load_dotenv(BASE_DIR / ".env")

client = NITClient.connect(
    email=os.getenv("EMAIL"),
    password=os.getenv("PASSWORD"),
    auth_file=BASE_DIR / ".nit-auth.json",
    headless=False,
    require_class_id=True,
)

teachers_report = client.my_class().export_teachers(BASE_DIR / "reports" / "teachers.xlsx")
marks_report = client.export_marks(
    "2026-11-01",
    "2026-11-30",
    BASE_DIR / "reports" / "november_2026.xlsx",
    report_type="detailed",
)

print(f"Teachers report: {teachers_report}")
print(f"Marks report: {marks_report}")
