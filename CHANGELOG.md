# Changelog

Changes that affect library users are recorded here.

## 0.3.2 — 2026-12-07

- Add `homework_updated_at` (`datetime | None`) to `Lesson`, parsed from
  `homeworkUpdatedAt` when present.

## 0.3.1 — 2026-12-06

- Select only the journal sheet when opening combo reports, preventing grouped
  edits from copying grades onto Summary.

## 0.3.0 — 2026-12-06

- Add optional disk diary caching, enabled by default by `connect()` in `.nit-cache`.
- Add `combo` reports containing journal, summary and source-grade sheets.
- Respect `report_type="summary"` for simple reports, with plain summary and
  source-grade sheets instead of a journal grid.
- Store single numeric grades as Excel numbers in journal reports and source
  grade tables; retain multiple daily grades together as text in journal cells.
- Retry API connection failures and timeouts twice before raising `NetworkError`.
- Add optional `simple` Excel styles with native gridlines and plain data tables;
  simple marks reports contain only subjects, dates and marks.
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
