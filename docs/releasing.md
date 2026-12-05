# Preparing a release

This document covers creating a reviewable source tree and release artifacts.
It does not upload files, create a remote repository, or publish to PyPI.

## Before the first GitHub push

1. Create the intended GitHub repository and confirm its visibility and owner.
2. Review the source tree with `git status --short` and inspect the files you
   will commit. `.env`, sessions, reports, virtual environments, and downloaded
   homework must remain local. Include the safe `.env.example`.
3. Confirm `LICENSE` and `NOTICE` identify **2026 deltaaa00**, and that project
   metadata declares **Apache-2.0**.
4. Enable GitHub Actions and, if available, private vulnerability reporting and
   secret scanning for the repository. The workflows require no NIT account.
5. Once the actual repository URL is known, optionally add repository and issue
   tracker links under `[project.urls]` in `pyproject.toml`. Do not publish a
   placeholder URL or imply that the package is an official NIT SDK.

If this directory is not yet a Git repository, initialize it locally first:

```sh
git init -b main
git status --short
```

Use your normal reviewed commit and push workflow after inspecting the files.
Do not commit secrets and then rely on `.gitignore` to remove their history.

## Validate the source

```sh
python -m pip install -e ".[dev]"
python -m ruff check .
python -m unittest discover -s tests -v
```

Ruff checks syntax and critical error categories; it does not enforce a full
formatting rewrite. Tests use synthetic responses and mocked networking, so no
browser installation or real credentials are needed.

For a release intended to include a live smoke check, use your own authorized
account in a local environment. Check cached-session reuse, HTTP 401 refresh,
class detection, paginated classmates, and one report/download. Record which
live scenarios were actually checked; passing unit tests is not live API proof.
Never attach the resulting personal reports or session file to the release.

## Build clean artifacts

Check `dist/` and move aside earlier release artifacts before building a new
version. Build both formats and inspect them:

```sh
python -m build
python -m twine check dist/*
python scripts/check_distribution.py dist
```

The wheel should contain only the library and package metadata. The source
archive includes documentation, examples, tests, and development scripts.
Both include `LICENSE` and `NOTICE`; private/generated paths are excluded by
`MANIFEST.in`. The archive checker also checks metadata and scans for accidental
JWTs or AWS-style signed URLs. It is an additional check, not a general-purpose
secret-scanning service.

Test installation outside the checkout so source imports cannot mask missing
wheel files. For example, create a fresh environment in a temporary directory,
install the wheel into it, and run from that temporary directory:

```python
from nit_tools import NITClient, AuthenticationError, UserProfile
```

The simplified CI runs unit tests on Ubuntu with Python 3.12. Perform the
wheel-import check locally before releasing. Installing the wheel normally
installs runtime dependencies, including Playwright. Chromium remains a separate
installation needed only for login.

## Version and release notes

1. Update `[project].version` in `pyproject.toml` when creating a new version.
2. Move the relevant changelog entries into that version's section. Include
   behavior changes and known limitations, without claiming unperformed checks.
3. Run checks again after version/metadata changes.
4. Review a final commit, create the matching version tag, and use the changelog
   as the basis for a GitHub release. Attach only the checked wheel and source
   archive if binary/source assets are desired.

The CI workflow validates pull requests and pushes; it has no automatic
publishing step. PyPI publication is a separate decision that requires checking
name availability and configuring the registry's publishing credentials or
trusted publisher settings.
