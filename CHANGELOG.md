# Changelog

Changes that affect library users are recorded here.

## Unreleased

- Include birth dates and additional supplied API fields in teacher and student
  reports, preserving unknown codes, nested information, and relations.
- Include available home addresses in teacher and student Excel contact reports.

## 0.2.0 — 2026-12-05

- Add configurable in-memory diary caching and explicit refresh. Diary reads now
  reuse responses for 60 seconds by default; set `cache_ttl=0` to disable caching.
- Add snapshot-based homework, mark, and attachment change tracking.
- Add per-subject grade statistics and half-period comparisons.
- Add AsyncNITClient with serialized worker execution and async class access.

## 0.1.0

Initial student API client:

- Browser login, saved authentication, automatic class discovery, and one retry after HTTP 401.
- `NITClient.connect()` with reusable token, headers, cookies, and session metadata.
- Typed diary days, lessons, homework attachments, marks, and period queries.
- Class teachers, classmates, user profiles, and related people.
- Summary and detailed Excel grade reports and teacher, student, and user exports.
- Streamed homework attachment downloads with safe filenames and atomic saves.
- Typed HTTP, network, and JSON response exceptions.
- Synthetic tests that run without a NIT account or browser download.

This is an initial release of an unofficial, reverse-engineered API client.
Teacher account workflows are not implemented.
