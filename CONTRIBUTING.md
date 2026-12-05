# Contributing

## Local setup

Use Python 3.10 or later, create a virtual environment, and install the project:

```sh
python -m venv .venv
source .venv/bin/activate
python -m pip install -e ".[dev]"
```

On Windows, activate it with `.venv\Scripts\Activate.ps1` in PowerShell.
Install Chromium with `python -m playwright install chromium` only when testing
real login. Unit tests mock browser/network interactions and need no account.

## Checks

```sh
python -m ruff check .
python -m unittest discover -s tests -v
python -m build
python -m twine check dist/*
python scripts/check_distribution.py dist
```

Run test discovery with `-s tests`: some test modules share fixtures through
that discovery path. Do not run `test_script.py` as a unit test; it performs
real login and creates reports.

## Changes and tests

- Keep documentation, comments, and docstrings in English.
- Preserve the distinction between missing values, empty strings, and zero.
- Keep API requests scoped to the selected user, school, and class.
- Add synthetic fixtures for new response shapes; do not copy real profiles.
- Test meaningful failure cases such as denied access, pagination, and partial downloads.
- Update the API reference and changelog when public behavior changes.
- Keep examples as ordinary Python functions or scripts, with no new CLI layer.

Public models expose `.raw` for fields that are not yet modeled. Do not infer
the meaning of undocumented role, attendance, or relation codes. New endpoint
support should state which request and response shape it is based on.

## Pull requests

Explain the problem, the resulting behavior, and the checks you ran. Include
a small redacted example only when it helps reproduce a schema issue.

Never attach real `.env` files, session JSON, JWTs, signed storage URLs, report
workbooks, or student/teacher contact data. See [SECURITY.md](SECURITY.md) for
handling security-related reports and [docs/releasing.md](docs/releasing.md)
for release preparation.
