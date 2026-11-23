# Server department catalogue and native calendar controls

Status: resolved

Requested: replace department free text with a server-provided select and match
the event editor's native browser calendar interaction for employment dates.

Implemented tenant-owned departments, preserved exact legacy employee units in
migration 0019, composite employee-to-department FK, scoped catalogue API and
validated employee assignment. New organisations receive initial server-side
units. Employee create/edit selects load the catalogue. Workflow target dates
and optional task deadlines use the existing Input component with `type=date`;
these workflows store calendar dates without a time of day. Summary display
continues using Jalali. Removed the obsolete handwritten Jalali parser/input.

## Comments

Focused database/API tests cover selection, unknown units, null units, custom
units, Admin access and tenant isolation. Browser smoke now exercises both
department selects, date control type and the saved values.
