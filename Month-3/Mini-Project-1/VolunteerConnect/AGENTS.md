# AGENTS.md — VolunteerConnect build rules

## Mission

Build **VolunteerConnect — Live Shift Planner**, a multi-role Django application for
community-organisation shift scheduling. The title and scenario are fixed by the mentor.
The source of truth is `Mini Project 1 (1).pdf` (SRS 10, version 2.0).

The app must demonstrate:

- A role-based, database-backed workflow for volunteers, organizers, zone leads and admins.
- Live vacancy updates with a visible last-updated time and a disconnected/stale state.
- No overlapping assignments and no over-capacity approved assignments.
- An audit trail for accepted and rejected state changes.
- At least 15 meaningful automated tests (the checklist below has 16 items).
- A README, seed data, `.env.example`, demo evidence and a short report.

## Locked technical decisions

| Area | Decision |
|---|---|
| Framework | Django 5.x |
| Database | SQLite for the demo |
| UI | Django templates + small vanilla JS |
| Live updates | JSON polling every 3 seconds at `/api/state/` |
| Async stack | No DRF, Channels, Celery or Redis |
| Auth | Django auth + a `role` field on `Profile` |
| Tests | Django `TestCase` / `TransactionTestCase` |
| Config | Environment variables via `.env`; commit only `.env.example` |
| Data | Synthetic demo data only |
| Transactions | `ATOMIC_REQUESTS = False`; services own their atomic blocks |

Do not add a dependency unless it is necessary and recorded in `requirements.txt`.

## Non-negotiable engineering rules

1. **Server-side authorization on every view and action.** Never rely on hiding a button.
   Unauthorized actions return HTTP 403, not a redirect that looks like success.
2. **All state-changing signup logic lives in `core/services.py`.** Views call services;
   views do not mutate signup/capacity state directly.
3. **Every service that changes state is wrapped in `transaction.atomic()`.**
4. **Re-validate capacity, overlap, duplicate and permission inside the transaction**,
   after acquiring the write lock. Do not trust values read before the transaction.
5. **`select_for_update()` is not sufficient on SQLite.** It is ignored by SQLite.
   Use a write-first lock: inside `transaction.atomic()`, update
   `Shift.lock_version = F("lock_version") + 1`, then re-read the shift and count. Add
   `"OPTIONS": {"timeout": 20}` for SQLite and a retry wrapper for
   `OperationalError: database is locked`.
6. **Database constraints back up application checks.** At minimum:
   - unique active signup per `(volunteer, shift)`;
   - unique request token per volunteer when non-empty;
   - `capacity >= 0`;
   - `end > start` on events and shifts;
   - unique zone names.
7. **Idempotency.** Signup/approval requests accept a client request token. Repeating the
   same token returns the original result and creates no duplicate row.
8. **CSRF protection stays enabled.** Do not use `@csrf_exempt` on browser endpoints.
9. **Audit every accepted and rejected state change.** Actor, timestamp, action, object,
   old state, new state, result/reason. Never log passwords or secrets.
10. **Rejection audit after rollback.** Catch the domain exception outside the
    `transaction.atomic()` block, write the rejection audit row in autocommit, then
    re-raise. Never wrap service calls in an outer atomic block in views or tests, or the
    rejection audit will be rolled back.
11. **No secrets in the repository.** Use `.env.example`; never commit `.env`, database
    dumps, cookies or credentials.
12. **Synthetic data only.** No Aadhaar, health, financial or home-address data.
13. **Safe error pages.** Custom 403, 404 and 500 templates; no stack traces in production.
14. **Admin safety.** `Signup`, `Shift`, `Attendance` and `AuditLog` are read-only in
    Django admin. `Profile` and `User` stay editable.
15. **API auth.** `/api/state/` returns 401 JSON for anonymous users. The polling JS shows
    “Session expired - please log in”.
16. **No `innerHTML` in polling JS.** Update the DOM with `textContent`.
17. **Small commits.** Commit after each phase with a message describing the phase.

## Domain model

Required entities:

- `Zone` — name (unique), description, is_active, timestamps.
- `Event` — title, description, zone, starts_at, ends_at, status, timestamps.
- `Shift` — event, zone, title, starts_at, ends_at, capacity, status, lock_version,
  timestamps.
- `Profile` — user (one-to-one), role, zone (for zone leads), approved, phone (optional
  synthetic), timestamps.
- `Signup` — volunteer, shift, status, request_token, reason, approved_at,
  needs_reassignment_at, decided_by, timestamps.
- `Attendance` — signup (one-to-one), checked_in_at, checked_out_at, recorded_by,
  timestamps.
- `Announcement` — author, zone/event (optional), title, body, is_public, timestamps.
- `AuditLog` — actor, action, target_type, target_id, old_state, new_state, result,
  reason, request_id, created_at.

### Roles

| Role | Scope |
|---|---|
| Volunteer | Browse published shifts, sign up, withdraw, view own signups |
| Organizer | Create/publish events and shifts, approve/reject, change capacity, announcements |
| Zone Lead | Approve/reject and mark attendance only for shifts in their own zone |
| Admin | Full access, user/role management, all audit logs |

Role checks are enforced in services and in views. A Zone Lead acting outside their zone
gets 403.

### Signup statuses

`pending`, `approved`, `rejected`, `withdrawn`, `needs_reassignment`.

- **Only `approved` counts toward capacity.**
- `pending` is a request. It does **not** reserve a seat and may exceed capacity.
- `needs_reassignment`, `rejected` and `withdrawn` do not count.
- Overlap checks apply to `pending` and `approved` (and to restore/promote).
- Active uniqueness covers `pending`, `approved` and `needs_reassignment`.
- `rejected` and `withdrawn` are terminal; a volunteer may sign up again.

## Capacity-reduction policy (locked)

This is the answer to the mentor's CP-5 hidden challenge.

**Allow the change; demote the excess; never delete history.**

- In one `transaction.atomic()` block, acquire the write-first lock, re-read the shift,
  and compute `approved_count`.
- Set the new capacity.
- If `approved_count > new_capacity`, demote the excess **most recently approved**
  signups (LIFO: `-approved_at`, then `-id`) to `needs_reassignment`.
- Set `needs_reassignment_at`, `reason="capacity_reduced"` and a capacity-change
  reference. Keep every row and all audit history.
- Write one shift-level audit row (old/new capacity, affected signup IDs) plus one audit
  row per demoted signup.
- Create one announcement for the shift/zone. It must not contain volunteer names.
- After commit: `approved_count <= capacity`, and no two approved signups for the same
  volunteer overlap.

**Increasing capacity again / restoring.**

- Do not auto-promote silently.
- Provide an explicit `promote_signup` / `reassign` service that re-checks capacity and
  overlap, sets the signup back to `approved`, and writes an audit row.
- Expose a dashboard button for coordinators.

## Concurrency rules

The dangerous case is two approvals reading the same vacancy and both inserting/approving.

Required service pattern:

```python
with transaction.atomic():
    # Write-first lock: forces SQLite to serialise writers.
    Shift.objects.filter(pk=shift_id).update(lock_version=F("lock_version") + 1)
    shift = Shift.objects.get(pk=shift_id)

    # Re-check permission, duplicate, overlap and capacity here, inside the transaction.
    ...
```

Add a small retry wrapper for `database is locked` in services, tests and the demo. Do not
claim that `select_for_update()` alone solves this on SQLite.

## Required pages and endpoints

- `/` — role-aware home/dashboard.
- `/accounts/login/`, `/accounts/logout/` — auth.
- `/shifts/` — published shifts with server-side search and filters.
- `/shifts/<id>/` — shift detail, signup/withdraw actions.
- `/my-schedule/` — volunteer’s own signups.
- `/dashboard/` — organizer/zone-lead dashboard: approve, reject, capacity, reassignment.
- `/announcements/` — list and create (authorized roles).
- `/audit/` — audit log (admin; organizers see their scope).
- `/api/state/` — JSON snapshot: shift vacancy counts, last server time, recent changes.
- `/health/` — lightweight health check.
- Custom `403.html`, `404.html`, `500.html`.

The page must show:

- “Last updated HH:MM:SS”.
- A red “Disconnected / stale” banner when a poll fails or data is older than 10 seconds.
- Live vacancy counts that update without a full page reload.
- “Session expired - please log in” when the API returns 401.

## 16-test checklist

Each item may contain more than one assertion.

1. **Last-seat race:** two concurrent approvals of two pending signups for a
   capacity-1 shift; exactly one succeeds, one gets a capacity rejection.
2. **Overlap rejected:** a volunteer cannot hold overlapping `pending`/`approved`
   signups, at signup and again at approval.
3. **Duplicate rejected:** a second active signup for the same `(volunteer, shift)` is
   rejected; a withdrawn signup may be re-created.
4. **Unapproved volunteer rejected:** `Profile.approved=False` cannot sign up.
5. **Withdrawal frees the seat:** an approved signup withdrawn frees capacity for another
   approval.
6. **Volunteer cannot approve:** volunteer POST/GET to approval returns 403 and changes
   nothing.
7. **Zone Lead scope:** a Zone Lead can act inside their zone and gets 403 outside it.
8. **Capacity cut:** reducing below approved count demotes exactly the LIFO excess to
   `needs_reassignment`, keeps history, writes shift + per-signup audit rows and creates
   an announcement.
9. **Audit on success and rejection:** both an accepted action and a rejected action
   leave audit rows with actor, time, old/new state and result.
10. **Idempotent retry:** repeating the same request token returns the original result and
    creates no duplicate signup.
11. **Direct URL/POST bypass blocked:** a volunteer cannot reach coordinator actions by
    URL or POST; 403 and no state change.
12. **API state:** `/api/state/` returns 401 JSON anonymously and correct counts for
    authorized roles after signup/approval/capacity changes.
13. **Search and filter:** server-side search, zone, date and vacancy filters return the
    expected shifts.
14. **CSRF enforced:** `Client(enforce_csrf_checks=True)` rejects a POST without a token
    and accepts it with one.
15. **Empty state:** shift list, dashboard and API render cleanly with no data.
16. **Capacity change mid-session:** a capacity change is reflected in the next
    `/api/state/` poll.

Use `TransactionTestCase` with `threading.Barrier` and `close_old_connections()` in each
thread for the true concurrency test, plus a lock retry. Also include a deterministic
stale-state simulation.

Run:

```bash
python manage.py test
```

Do not move to the next phase until this passes.

## Two-browser demo script

1. Seed and run:
   ```bash
   python manage.py migrate
   python manage.py seed_demo
   python manage.py runserver
   ```
2. Browser A: log in as a volunteer. Browser B: log in as the organizer (use a private
   window for the second session).
3. **Change 1 — signup:** Volunteer A signs up for a published shift. The organizer’s
   dashboard shows the pending request and the live pending count. Capture the audit
   timestamp.
4. **Change 2 — approval:** Organizer approves the request. The volunteer’s schedule and
   the live vacancy count update within one poll. Capture the audit timestamp.
5. **Change 3 — capacity cut:** On a shift with several approved signups, organizer
   reduces capacity below the approved count. The excess moves to `needs_reassignment`,
   an announcement appears, and the audit log shows the shift row plus one row per
   demoted signup. Capture the timestamp.
6. **Rejected action:** Volunteer A tries to open a coordinator approval URL or sign up
   for an overlapping shift. The app returns 403 or a clear rejection and writes an audit
   row.
7. **Disconnected state:** stop the server or block the network. Within 10 seconds the red
   stale banner appears with the last successful update time. Restart the server; the
   banner clears automatically on the next successful poll.

The three timestamped state changes are signup, approval and capacity cut. The rejected
action and stale state are demonstrated separately.

## Definition of done

- `python manage.py check` passes.
- `python manage.py test` passes with the 16-item checklist covered (15+ tests).
- `python manage.py migrate` works on a clean database.
- `python manage.py seed_demo` creates 1 admin, 1 organizer, 2 zone leads, 6 volunteers
  (one unapproved), 3 zones, 2 events and about 10 shifts, including two overlapping
  shifts and one capacity-1 shift.
- README covers clean setup, seed, run, role matrix, demo script and test results.
- `.env.example` exists; no `.env` or secrets committed.
- Report includes ER diagram, permission matrix, state transitions, test results and an
  AI-assistance disclosure.
- Git history has small, phase-sized commits.

## Viva preparation

Be ready to explain:

- Why Django rather than Flask: built-in auth, ORM, migrations, admin, CSRF and a test
  runner reduce custom security work.
- How simultaneous approvals are handled: atomic transaction, write-first lock,
  re-check, unique constraint, retry.
- Who can change which records, and why 403 is returned.
- What happens when the client disconnects: polling stops, stale banner appears, no
  optimistic UI claim of success; the server state remains authoritative.
- What happens when capacity is reduced: allow the change, LIFO demotion to
  `needs_reassignment`, audit history preserved, announcement created, explicit restore.
