# Department management page and complete catalogue CRUD

Status: resolved

Admin-only menu entry and lazy `/people/departments` page: searchable list,
employee counts, create/edit dialog, duplicate/validation errors, confirmation
before deletion and clear refusal when an Employee still references the unit.
Design follows existing navy/blue semantic tokens and Vazirmatn: compact table
with one row per unit, visible employee count and edit/delete controls, responsive
width and focused task dialogs. Reviewed against existing personnel surfaces.

Migration 0020 grants narrow name-update/delete privileges and cascades department
renames to Employee references. API locks department rows, validates assignments
under key-share locks, scopes every mutation to the Admin's organisation and logs
changes. Duplicate names conflict. Defaults are now seeded at organisation
creation, so deleting the final unit leaves an empty catalogue until a new unit
is deliberately created.

## Comments

Tests cover complete CRUD, employee cascade, occupied-unit refusal, duplicates,
empty catalogue, new-organisation defaults and member/cross-org refusal.
See `docs/people-operations.md` for operating and verification notes.

Verified: 63 targeted backend tests, 25 frontend tests, build and focused Ruff
checks passed. Real browser CRUD passed at desktop/mobile sizes with screenshots
inspected and no page errors or horizontal overflow. Local migration applied.
