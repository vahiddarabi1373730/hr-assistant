# Employee operations: lifecycle and service requests

Requested 2026-11-17. Independent of Candidate, Resume, Role and Application.

- Employee record: name, department and job title, created/edited by org Admin.
  Employees do not require application accounts. Existing organisation members
  perform checklist tasks and submit their own service requests.
- Onboarding/offboarding: one active workflow per Employee, target date, editable
  default checklist, assigned active org members, optional task deadlines,
  done/reopen, completion timestamps and audit history. All tasks must be done
  before completion. Closed workflows cannot be changed. Admins manage; members
  see only workflows with tasks assigned to them and only their own tasks.
- Daily in-app overdue reminders to assigned member and workflow creator while
  active, deduplicated per task/recipient/day in Asia/Tehran. Assignment alerts.
- Service requests: employment certificate, information correction,
  introduction letter and other; subject, description, participant messages,
  initial routing to first active Admin, explicit Admin reassignment.
  Pending -> in progress -> approved/rejected; approved -> completed.
  Requester/Admin may cancel pending/in-progress requests. Rejection needs a
  reason; nobody approves/rejects their own request. Terminal requests immutable.
  Visibility is requester, current assignee and Admin, enforced at HTTP boundary;
  tenant isolation is also enforced by forced PostgreSQL RLS/composite FKs.
- Persian RTL UI; native calendar inputs and Jalali display, Gregorian API/storage. List filters,
  pagination, mobile layout, error/retry, explicit confirmation of closure/deletion.
  Uses current shadcn/Base UI components, Vazirmatn and existing semantic tokens.
- No external messages/provider calls in these workflows. Completion records
  human work; it does not create/revoke real IT accounts or perform financial transfers.

## Design plan

Palette follows existing app: background #071633, card #0b1d42, primary #0878ff,
text #f3f6ff, secondary text #a4b5d3, border #1a3567. Vazirmatn throughout.
Right-aligned work lists; workflow detail foregrounds each task, responsible
person and deadline. Request detail pairs correspondence with a compact action
sidebar, stacked underneath on mobile. Status badges and progress carry meaning;
no decorative dashboard metrics. Review: preserve established app styling and
give task completion and request decisions their own visible working surfaces.

## Delivery and verification

See `docs/people-operations.md`. Implementation tracked in two separate issues.
