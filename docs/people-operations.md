# Employee operations

Employee operations sections in the navigation:

- `/people/workflows`: employee onboarding/offboarding and assigned tasks.
- `/people/requests`: employee service requests and their decisions/messages.
- `/people/departments`: Admin catalogue CRUD, search and employee counts.

## Use

An Admin starts a workflow, selecting an existing Employee or entering their name,
department and job title. Each Employee can have one active workflow; completed
or cancelled workflows remain in history. Both kinds start with five editable
tasks. Assign each task to an active org member and choose its deadline from the browser calendar;
members see only their assigned tasks. Admins can add/edit/remove tasks and
complete the workflow after all tasks are done. Each mutation locks the workflow
and checks its revision to refuse stale actions. The employee is a separate
record from both a Candidate and a login account.

Organisation members submit requests for themselves. Requests initially go to
the oldest active Admin. An Admin can reassign them to another active org member.
Only the requester, current assignee and Admins can read a request or its messages
through the API. Reviewers can start review, approve or reject; rejection needs
a reason and self-approval/rejection is refused. Approval is followed by explicit
completion. Requester/Admin cancellation is allowed before approval. Messages
are append-only and available until completion, rejection or cancellation.
Existing user invitation/account management supplies employee access.

Task assignments and request changes produce in-app notifications with links.
The app lifespan also runs a reminder worker every minute; overdue unfinished
tasks in active workflows notify the task's assignee and workflow creator once
per Tehran calendar day. Inactive users are skipped. Completed/cancelled
workflows stop reminders. Delivery requires the backend to be running.

## Storage and permissions

Migration `0018` follows `0017`, creating `employees`, `employment_workflows`,
`employment_tasks`, `employee_requests`, `employee_request_entries`. It uses
tenant composite foreign keys, indexed references, a unique partial index on an
employee's active workflow, forced tenant RLS and restricted column grants.
Request entries cannot be updated or deleted by the app role. Participant and
Admin permissions are enforced in the API; RLS enforces the organisation boundary.
The notification helper temporarily scopes trusted delivery to the recipient and
restores the actor before further queries.

Apply schema in another environment with `uv run alembic upgrade head` from
`backend/`; restart that environment's backend through its normal operating
procedure. Public demo operations are governed by `docs/agents/temporary-demo.md`.

Dates use Gregorian ISO date values in APIs/Postgres and native browser calendar
inputs, matching the event editor's interaction with no time field for these
date-only workflows. Summary display remains Persian Jalali; overdue boundaries
use Asia/Tehran. The `tzdata` runtime
dependency supplies IANA data on Windows too.

These features track human work. They do not execute payroll settlements,
provision IT accounts or generate signed employment certificates. Requests use
text messages and results; file attachment storage is outside this implementation.

## Verification

`backend/tests/test_people.py` covers workflows/templates, revisions, incomplete
completion refusal, assigned-member permissions, request decisions and messages,
participant privacy, cross-tenant API/RLS and overdue reminder deduplication.
The local browser smoke in `.scratch/people-operations/` uses the
migrated disposable `hr_test` database and synthetic users, without live mail/AI.

Verified on 2026-11-17: full backend suite **318 passed**; frontend **27 passed**;
TypeScript/Vite build and focused Ruff checks passed. Existing unrelated frontend
lint warnings remain; these additions introduce none. Real browser smoke passed
workflow creation, task assignment/edit/completion/addition, request creation,
comment/cancellation and notification navigation. Screenshots were inspected at
1440px and 390px, with no horizontal overflow or browser page errors. A relative
anchor was added to the notification badge to prevent mobile overflow.

Follow-up: migration `0019` adds an org-owned `departments` catalogue and an
indexed composite FK from Employees to their organisation's department. Existing
nonempty unit names are preserved, and blank units become null. Initial units
come from the server for each organisation; the frontend does not define them.
Admins use the **واحدهای سازمانی** menu or `GET /api/people/departments` and can register units with
`POST /api/people/departments {"name":"..."}`. Employee writes validate catalogue
membership. Both employee forms use a server-loaded Select. The handwritten
Jalali parser and its two obsolete tests were removed when native date inputs
were introduced; the frontend suite now contains 25 tests.
Follow-up verification: 46 focused people/schema/RLS tests passed, along with
the frontend build, 25 existing frontend tests and focused Ruff checks.

Migration `0020` enables `PATCH /api/people/departments/{encoded-name}` and
`DELETE /api/people/departments/{encoded-name}`. Name changes cascade to Employee
references. Duplicate names return 409; a referenced unit cannot be deleted
(409 `PEOPLE_DEPARTMENT_IN_USE`). API row/key-share locks protect concurrent
employee assignment and catalogue mutation. Creation, rename and deletion write
org Activity. The browser confirms deletion and explains occupied units.
Defaults are seeded only during org creation, including additional organisations;
deleting the final unit does not recreate defaults on the next read.

Apply `0020` before running the catalogue-locking application code: PostgreSQL
requires UPDATE privilege for `SELECT ... FOR KEY SHARE` as well as SELECT.
The narrow UPDATE(name) grant in 0020 supplies this; leaving the database at 0019
causes employee creation with a department to return 500 (`permission denied
for table departments`). This was confirmed from the development PostgreSQL log;
employee/workflow creation both return 201 with 0020 applied.

Department CRUD verification: **63 backend tests passed** across people,
authentication, user administration, schema and RLS; **25 frontend tests passed**.
Build and focused Ruff checks passed; frontend lint has only existing warnings.
`browser_departments.py` passed against the real isolated test API, including
menu navigation, create/rename/delete, employee rename cascade and occupied-unit
deletion refusal. Desktop (1440px) and mobile (390px) screenshots were inspected;
no page errors or horizontal overflow occurred. Migration `0020` is applied to
the local development database.

Browser verification: after migrating `hr_test`, run
`backend/.venv/Scripts/python.exe .scratch/people-operations/serve_test.py` from the
repository root; in a second terminal run
`uv run --no-project --with playwright python .scratch/people-operations/browser_smoke.py`.
For catalogue CRUD, run `browser_departments.py` in the same directory instead.
The script uses installed Edge in headless mode. Stop the dedicated local server
afterward. Do not run a database-resetting pytest session concurrently with it.
