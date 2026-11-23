# Reported employee creation failure

Status: resolved

The user reported that creating an onboarding workflow failed and supplied the
employee POST request, without its HTTP status or response body.

## Comments

2026-11-17: Checked the running local development API through Vite on port 5173.
The supplied session was valid, IT existed in the department catalogue, and the
employee list was empty. Replayed the exact employee payload once; it returned
201 and persisted the requested employee. The user was informed to select that
existing employee when continuing, to avoid duplicate creation. No workflow was
created in the user's organisation because no target date was supplied.

The real-browser workflow smoke against the separate disposable hr_test database
also passed employee creation, native date input, workflow/template creation and
checklist editing, with no page errors. No speculative code change was made.
The original failure remains unconfirmed; requested its status and response body
through the standard question box. Session credentials are not stored here.

Follow-up: the user confirmed HTTP 500. Read the PostgreSQL server log (not the
old redirected application log). At 2026-11-17 06:40:13 Asia/Tehran it records
`permission denied for table departments` for the catalogue name lookup using
`FOR KEY SHARE`. Migration 0019 granted SELECT/INSERT only; the new row lock
also requires UPDATE privilege on at least one selected column. Migration 0020
already fixes this with narrow UPDATE(name), without granting UPDATE(org_id).
The failure happened before that migration was applied to development.

Verified the development database is now at 0020 and the restricted application
role has UPDATE(name) and DELETE, with UPDATE(org_id) still false. Tested both
employee creation and workflow/template creation using the real application
database, supplied session and requested payload inside a rollback-only outer
transaction: both returned 201 and all five checklist tasks were present. No
additional employee/workflow was persisted by this diagnostic. The originally
replayed employee remains available for selection. No further code/migration is
required; the existing 0020 permission fix resolves the recorded failure.
