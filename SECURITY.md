# Security and personal data

## Reporting a vulnerability

Use the repository's **Security → Advisories → Report a vulnerability** option
when private vulnerability reporting is available. If it is unavailable, open
an issue asking for a private contact method without including the sensitive
details. Do not post credentials or other people's personal information.

Provide the affected library version, a synthetic reproduction, and the
expected impact. Do not use another person's account to demonstrate an issue.

## Local files

`.env` contains login credentials. `.nit-auth.json` contains access tokens,
cookies, and token-related localStorage entries. Reports and homework files
can contain personal information. These paths are ignored by Git by default;
custom destinations need equivalent exclusions.

Session files are written atomically with owner-only permissions on systems
that support them. They are plain JSON, not encrypted. Passwords are not stored
in session files. Treat a saved session as an account credential.

Library logs exclude passwords, Bearer tokens, response bodies, and signed
download URLs. Application-level debug logging, printing `.raw`, or serializing
models may still disclose personal data. Redact it before sharing diagnostics.

If credentials have been committed, remove them from version history and
revoke the exposed credentials/sessions. Adding a `.gitignore` rule does not
remove secrets from earlier commits.

## Scope

The library is an unofficial client. It uses the permissions granted by NIT;
it does not bypass school or account access rules. Teacher account workflows
are not supported. Before upgrading, read the changelog and run your own
application checks against the access and response shapes you depend on.
