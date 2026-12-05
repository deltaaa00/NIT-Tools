# Preparing a release

This document covers release checks and the automatic GitHub Release-to-PyPI
workflow. Local validation commands do not publish; the release workflow does.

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

The regular CI remains one Ubuntu/Python 3.12 test job. Publishing is handled
by a separate workflow triggered only by a published GitHub Release.

## Automatic PyPI publishing

`.github/workflows/publish.yml` follows the same Trusted Publishing approach as
`deltaaa00/iprad`: it runs on `release: published`, uses Python 3.12 in the `pypi`
environment, and obtains a short-lived identity through `id-token: write`.
No PyPI API token is stored in GitHub secrets.

### One-time PyPI setup

For a new project, open [PyPI account publishing settings](https://pypi.org/manage/account/publishing/)
and add a pending GitHub Trusted Publisher with these exact values:

| Field | Value |
| --- | --- |
| PyPI project name | `nit-tools` |
| GitHub owner | `deltaaa00` |
| Repository name | `NIT-Tools` |
| Workflow filename | `publish.yml` |
| Environment name | `pypi` |

If the PyPI project already belongs to you, add the same publisher through that
project's **Publishing** settings instead. Pending publishers do not reserve
the package name. Setup on PyPI is required before the upload can succeed;
committing the workflow alone does not authorize PyPI publication. See the
[official Trusted Publishing setup](https://docs.pypi.org/trusted-publishers/creating-a-project-through-oidc/).

### Publish a version

1. Set `version` in `pyproject.toml`, update the changelog, and commit/push.
2. Create a GitHub Release with a matching tag, such as `v0.1.0` for `0.1.0`.
3. Publish the release. Draft releases do not trigger publishing.

The workflow checks the tag against the package version, installs the library,
runs its synthetic tests, builds the wheel and source archive, validates their
metadata and contents, and uploads them to PyPI with Trusted Publishing.
There is no `skip-existing`: each new release needs a new version/file set.

Before the PyPI upload, it saves both files as the `nit-tools-dist` artifact for
30 days. Download them from **Actions → Publish to PyPI → the run → Artifacts**.
Artifacts remain available if the later PyPI authorization/upload step fails.
A push or pull request runs normal CI and does not publish a package.

