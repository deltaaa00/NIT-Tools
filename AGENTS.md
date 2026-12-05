# Repository Guidelines

## Project Structure & Module Organization

`nit_tools/` contains the synchronous Python client: `auth.py` manages Playwright login and saved sessions; `client.py` exposes diary operations; `models.py`, `user.py`, and `my_class.py` model API data; `downloads.py` handles attachments; `reports.py` generates Excel workbooks; and `errors.py` defines exceptions. Export public interfaces through `nit_tools/__init__.py`.

`tests/` contains synthetic unit tests. `docs/api.md` documents public interfaces, `docs/releasing.md` covers publishing, and `docs/assets/` holds branding assets. `examples.py` provides usage examples; `test_script.py` performs real authentication and report generation.

## Build, Test, and Development Commands

Use Python 3.10 or later:

```sh
python -m pip install -e ".[dev]"         # Install editable code and development tools.
python -m ruff check .                   # Run configured correctness checks.
python -m unittest discover -s tests -v  # Run mocked unit tests.
python -m build                          # Build wheel and source distribution.
python -m twine check dist/*             # Validate package metadata.
python scripts/check_distribution.py dist  # Check archive contents and exclusions.
```

Install Chromium with `python -m playwright install chromium` before testing real login. CI runs unit tests on Ubuntu with Python 3.12.

## Coding Style & Naming Conventions

Use four-space indentation, `snake_case` functions and variables, `PascalCase` classes, and uppercase constants. Follow existing type annotations and module organization. Write documentation, comments, and docstrings in English. Ruff targets Python 3.10; no formatter is enforced.

Preserve distinctions between missing values, empty strings, and zero. Retain unmodeled fields in `.raw`; avoid assigning meanings to undocumented API codes. Keep examples as ordinary Python scripts or functions without adding a CLI layer.

## Testing Guidelines

Use `unittest`, synthetic fixtures, and mocked browser/network interactions. Name files `tests/test_*.py`. Cover meaningful success and failure behavior, including access errors, pagination, session restoration, and interrupted downloads. No numeric coverage threshold is configured. Use discovery with `-s tests` because modules share fixtures through that path.

## Commit & Pull Request Guidelines

History uses concise, imperative commit subjects, sometimes prefixed with `docs:`. Commit and push from this repository using standard Git commands; report blocked Git access instead of silently switching workflows.

PRs should describe the problem, resulting behavior, relevant issues, and validation performed. Identify live behavior that remains unverified. Update the API reference and changelog for public behavior changes.

## Security & Configuration

Use `.env.example` for configuration guidance. Never commit `.env`, session files, JWTs, signed URLs, generated reports, or real student/teacher data. Scope requests to the selected user, school, and class. Keep credentials out of logs.
