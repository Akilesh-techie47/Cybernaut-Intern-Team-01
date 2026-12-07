# VolunteerConnect — Live Shift Planner

A multi-role Django application for community volunteer scheduling. Volunteers browse
published shifts and request places; organizers and zone leads manage approvals,
capacity, attendance and announcements. The page polls a JSON endpoint every three
seconds so vacancy counts and pending requests stay fresh, and it shows a stale banner
when the connection is lost.

This project is built against the SRS in `Mini Project 1 (1).pdf` (SRS 10,
version 2.0). The assigned title is fixed.

## Stack

- Django 5.x, SQLite, Django templates and small vanilla JavaScript.
- No DRF, Channels, Celery or Redis.
- Live updates use polling at `/api/state/` every 3 seconds.

## Quick start (development)

### Windows PowerShell

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
$env:SECRET_KEY = "dev-only-change-me"
$env:DEBUG = "1"
python manage.py migrate
python manage.py seed_demo
python manage.py runserver
```

### macOS / Linux

```bash
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
export SECRET_KEY="dev-only-change-me"
export DEBUG=1
python manage.py migrate
python manage.py seed_demo
python manage.py runserver
```

Open <http://127.0.0.1:8000/>. `seed_demo` prints the synthetic demo usernames and
either the `DEMO_PASSWORD` you supplied or a generated password. Set `DEMO_PASSWORD`
before seeding if you want a reproducible demo login.

## Tests

```bash
python manage.py test
```

The suite has 46 tests covering the 16-item checklist in `AGENTS.md`, including a
two-thread last-seat approval race, overlap and duplicate rejection, role/zone
authorization, capacity reduction with audit history, idempotency, CSRF, API counts,
search/filter and empty states.

## Role-permission matrix

| Action | Volunteer | Zone Lead | Organizer | Admin |
|---|---|---|---|---|
| Browse published shifts | ✅ | ✅ | ✅ | ✅ |
| Sign up / withdraw | ✅ | ✅ | ✅ | ✅ |
| View own schedule | ✅ | ✅ | ✅ | ✅ |
| Approve / reject signups | ❌ | ✅ (own zone) | ✅ | ✅ |
| Mark attendance | ❌ | ✅ (own zone) | ✅ | ✅ |
| Change shift capacity | ❌ | ❌ | ✅ | ✅ |
| Post announcements | ❌ | ❌ | ✅ | ✅ |
| View dashboard | ❌ | ✅ (own zone) | ✅ | ✅ |
| View full audit log | ❌ | ❌ | ✅ (scoped) | ✅ |
| Manage users / roles | ❌ | ❌ | ❌ | ✅ |

Zone Lead scope is enforced server-side. A Zone Lead acting outside their zone
receives HTTP 403 and the action is audited as rejected.

## Signup state transitions

```mermaid
stateDiagram-v2
    [*] --> PENDING : volunteer signs up
    PENDING --> APPROVED : coordinator approves
    PENDING --> REJECTED : coordinator rejects
    PENDING --> WITHDRAWN : volunteer withdraws
    APPROVED --> WITHDRAWN : volunteer withdraws
    APPROVED --> NEEDS_REASSIGNMENT : capacity cut (LIFO)
    NEEDS_REASSIGNMENT --> APPROVED : coordinator promotes (re-checks capacity & overlap)
    NEEDS_REASSIGNMENT --> WITHDRAWN : volunteer withdraws
    REJECTED --> [*] : terminal
    WITHDRAWN --> [*] : terminal
```

- Only `APPROVED` counts toward capacity.
- `PENDING`, `APPROVED`, `NEEDS_REASSIGNMENT` are mutually exclusive per (volunteer, shift)
  (unique constraint `uniq_active_signup_per_volunteer_shift`).
- `REJECTED` and `WITHDRAWN` are terminal; a volunteer may sign up again.

## ER diagram

```mermaid
erDiagram
    ZONE ||--o{ EVENT : has
    ZONE ||--o{ SHIFT : "has (via event)"
    ZONE ||--o{ PROFILE : "zone lead assigned to"
    EVENT ||--o{ SHIFT : has
    SHIFT ||--o{ SIGNUP : has
    USER ||--|| PROFILE : "1-to-1"
    USER ||--o{ SIGNUP : volunteers for
    USER ||--o{ ANNOUNCEMENT : authors
    USER ||--o{ ATTENDANCE : records
    USER ||--o{ AUDIT_LOG : acts as
    SIGNUP ||--|| ATTENDANCE : has
    SHIFT ||--o{ ANNOUNCEMENT : related to
    EVENT ||--o{ ANNOUNCEMENT : related to
    ZONE ||--o{ ANNOUNCEMENT : scoped to

    ZONE {
        int id PK
        string name UK
        string description
        bool is_active
        datetime created_at
        datetime updated_at
    }
    EVENT {
        int id PK
        int zone_id FK
        string title
        string description
        datetime starts_at
        datetime ends_at
        string status
        datetime created_at
        datetime updated_at
    }
    SHIFT {
        int id PK
        int event_id FK
        int zone_id FK
        string title
        datetime starts_at
        datetime ends_at
        int capacity
        string status
        bigint lock_version
        datetime created_at
        datetime updated_at
    }
    PROFILE {
        int id PK
        int user_id FK UK
        string role
        int zone_id FK
        bool approved
        string phone
        datetime created_at
        datetime updated_at
    }
    SIGNUP {
        int id PK
        int volunteer_id FK
        int shift_id FK
        string status
        string request_token
        string reason
        datetime approved_at
        datetime needs_reassignment_at
        string capacity_change_ref
        int decided_by_id FK
        datetime created_at
        datetime updated_at
    }
    ATTENDANCE {
        int id PK
        int signup_id FK UK
        datetime checked_in_at
        datetime checked_out_at
        int recorded_by_id FK
        datetime created_at
        datetime updated_at
    }
    ANNOUNCEMENT {
        int id PK
        int author_id FK
        int zone_id FK
        int event_id FK
        string title
        string body
        bool is_public
        datetime created_at
        datetime updated_at
    }
    AUDIT_LOG {
        int id PK
        int actor_id FK
        string action
        string target_type
        string target_id
        json old_state
        json new_state
        string result
        string reason
        string request_id
        datetime created_at
    }
    USER {
        int id PK
        string username UK
        string password
        string email
        string first_name
        string last_name
        bool is_staff
        bool is_superuser
        datetime date_joined
    }
```

## Why Django

Django was chosen over lighter frameworks (Flask, FastAPI) because the SRS requires:
- Built-in authentication with users, groups and permissions, extended by a `Profile.role`
  field — no custom auth boilerplate.
- ORM with migrations, check constraints, partial unique indexes and `F()` expressions for
  the atomic capacity logic.
- Admin site with read-only registration for `Signup`, `Shift`, `Attendance`,
  `AuditLog` — coordinators can inspect but not edit history.
- CSRF middleware protecting every POST; the test suite verifies it with
  `Client(enforce_csrf_checks=True)`.
- Test runner with `TestCase`, `TransactionTestCase` and `close_old_connections()`
  support for the two-thread race test.
- Template system with auto-escaping; the live layer never uses `innerHTML`.

All of these would have to be re-implemented or composed from third-party packages in
a micro-framework, increasing surface area and audit burden. Django's batteries-included
approach matches the fixed scope and the 15+ test requirement.

## Polling and stale behavior

The browser loads `static/live.js` after login. Every 3 seconds it:

1. `GET /api/state/` with `credentials: "same-origin"`.
2. On 200: parses JSON, updates every `[data-live-field]` element with `textContent`
   only, refreshes the dashboard counters, writes `Last updated HH:MM:SS`.
3. On network error, non-200, or response older than 10 s: increments a failure counter.
   After 2 consecutive failures it shows a red banner **Disconnected - data may be stale**.
4. On 401: shows **Session expired - please log in** and stops polling until the tab
   becomes visible again.
5. When the server recovers, the next successful poll clears the banner automatically.

No optimistic UI: the server is authoritative. A signup button only sends the request;
the live counters update when the coordinator approves and the next poll returns the
new `approved_count` and `vacancies`.

## Concurrency approach

Simultaneous approvals for the last seat are the critical race.

1. **Write-first lock**: inside `transaction.atomic()`, the service does
   `Shift.objects.filter(pk=shift_id).update(lock_version=F("lock_version") + 1)`.
   This forces SQLite to serialise writers because `SELECT ... FOR UPDATE` is a no-op
   on SQLite.
2. **Re-read and re-validate**: after the lock update the shift is fetched again and
   `approved_count` is computed *inside* the same transaction.
3. **Partial unique constraint**: `uniq_active_signup_per_volunteer_shift` prevents
   duplicate active signups even if a pre-check is stale.
4. **Retry wrapper**: `@_retry_on_locked` catches `OperationalError: database is locked`
   (or `database table is locked`), sleeps with exponential backoff and retries up to
   5 times.
5. **No outer atomic**: the service asserts `not connection.in_atomic_block` (unless
   `settings.TESTING`) so that rejection audit rows written after rollback are not
   swallowed.

The two-thread test in `test_services.py` (`LastSeatRaceTests`) uses a `Barrier` so
both threads call `approve_signup` at the same instant. Exactly one succeeds, the
other receives `CapacityError`, and both outcomes are audited.

## Capacity-cut policy (mentor's CP-5 hidden challenge)

**Allow the change; demote the excess; never delete history.**

- In one `transaction.atomic()` block, acquire the write-first lock, re-read the shift
  and compute `approved_count`.
- Set the new capacity.
- If `approved_count > new_capacity`, demote the excess **most recently approved**
  signups (LIFO: `-approved_at`, then `-id`) to `NEEDS_REASSIGNMENT`.
- Write `needs_reassignment_at`, `reason="capacity_reduced"` and a `capacity_change_ref`
  linking all demoted rows.
- Write one shift-level audit row (old/new capacity, affected signup IDs) plus one
  audit row per demoted signup.
- Create one announcement for the shift/zone — **it must not contain volunteer names**.
- After commit: `approved_count <= capacity`, and no two approved signups for the same
  volunteer overlap.

**Restoring** is explicit: a coordinator clicks **Restore** on a `needs_reassignment`
signup. The `promote_signup` service re-checks capacity and overlap, sets the status
back to `APPROVED`, and writes an audit row. No silent auto-promotion.

## Assumptions

- SQLite is the demo database. The `timeout=20` option and the retry wrapper mitigate
  lock contention; production would use PostgreSQL with `SELECT FOR UPDATE`.
- All demo data is synthetic. No Aadhaar, health, financial or home-address fields
  exist. `Profile.phone` is optional and left empty in the seed.
- `DEBUG=1` and a generated `SECRET_KEY` are acceptable for the local demo; production
  must set a real key and `DEBUG=0`.
- The API does not implement WebSockets or SSE; 3-second polling is the only live
  mechanism.
- Coordinators see the full shift list on the dashboard; volunteers only see published,
  future shifts.
- A volunteer whose profile `approved=False` cannot sign up — the service raises
  `UnapprovedVolunteerError` and the view returns 403.

## Security and privacy

- **Server-side authorization on every view and service.** Hidden buttons are not a
  control; every action checks `can_manage_shift`, `require_volunteer`, etc., and
  returns HTTP 403 on violation.
- **CSRF protection stays enabled.** No `@csrf_exempt`; the test suite verifies it.
- **No secrets in the repository.** `.env.example` is committed; `.env`, database
  files, cookies and credentials are ignored.
- **Audit on success and rejection.** Accepted actions write inside the atomic block.
  Rejected actions are caught, an audit row with `result=REJECTED` is written in
  autocommit, then the domain exception is re-raised. The test `test_rejected_action_leaves_an_audit_row`
  asserts this.
- **Idempotency.** Signup/approval requests accept a client-generated `request_token`
  (UUID). Repeating the same token returns the original row and writes a
  `signup.idempotent_replay` audit entry.
- **Safe error templates.** Custom `403.html`, `404.html`, `500.html` with no stack
  traces.
- **Admin safety.** `Signup`, `Shift`, `Attendance`, `AuditLog` are read-only in
  Django admin. `Profile` and `User` remain editable.

## Two-browser demo script

1. **Seed and run**
   ```bash
   python manage.py migrate
   python manage.py seed_demo
   python manage.py runserver
   ```

2. **Browser A (volunteer)**: open a normal window, log in as `vol1`.
   **Browser B (organizer)**: open a private/incognito window, log in as `organizer1`.

3. **Change 1 — Signup** (volunteer A):
   - On `/shifts/` click **Request a place** on "Cleanup setup" (capacity 2, currently 0 approved).
   - The request appears as **Pending** on the volunteer's card.
   - On the organizer's dashboard the **Pending requests** table shows `vol1` → "Cleanup setup".
   - Capture the audit timestamp: open `/audit/` (organizer) and note the `signup.create` row.

4. **Change 2 — Approval** (organizer B):
   - Click **Approve** on that pending row.
   - Within one poll (≤ 3 s) the volunteer's "My schedule" shows **Approved** and the
     live vacancy on the shift card drops from 2 to 1.
   - Capture the audit timestamp: `signup.approve` row with `result=accepted`.

5. **Change 3 — Capacity cut** (organizer B):
   - On "Cleanup setup" (now 1 approved, capacity 2) reduce capacity to **1** via the
     dashboard form.
   - The shift remains at 1 approved; no demotion occurs.
   - Now reduce capacity to **0**.
   - The approved signup moves to **Needs reassignment**, an announcement appears
     ("Capacity change: Cleanup setup … 1 approved signup(s) moved to needs reassignment"),
     and the audit log shows one `shift.capacity_change` row plus one
     `signup.needs_reassignment` row.
   - Capture the audit timestamp.

6. **Rejected action** (volunteer A):
   - Try to open the direct approval URL `/dashboard/signups/<id>/approve/` — 403 page.
   - Try to sign up for an overlapping shift (e.g. "Cleanup sorting" overlaps with
     "Cleanup setup") — the service rejects with `OverlapError`, the view shows an error
     message, and an audit row `signup.create` with `result=rejected` is written.

7. **Disconnected state**:
   - Stop the runserver (`Ctrl+C`).
   - Within 10 seconds the red **Disconnected - data may be stale** banner appears on
     both browsers with the last successful update time.
   - Restart `runserver`. The next poll clears the banner automatically; counters are
     correct.

The three timestamped state changes are **signup**, **approval** and **capacity cut**.
The rejected action and stale state are demonstrated separately.

## AI assistance disclosure

AI assistance is used for planning, code generation, test scaffolding and documentation.
All generated code is reviewed and run by the student. Only synthetic data is used.

## Render Deployment

This project can be deployed to [Render.com](https://render.com/) as a Django Web Service
with PostgreSQL.

### Prerequisites
- A GitHub account with the repository pushed
- A Render account

### Deployment Steps

1. **Push to GitHub**
   ```bash
   git add -A
   git commit -m "Prepare for Render deployment"
   git push origin master
   ```

2. **Create Render Web Service**
   - Go to [Render.com](https://render.com/) and create a new Web Service
   - Connect your GitHub repository
   - Set the following options:
     - **Environment**: Python
     - **Build Command**: `bash build.sh`
     - **Start Command**: `gunicorn volunteerconnect.wsgi:application`
     - **Root Directory**: `.` (the project root)

3. **Configure Environment Variables**
   In the Render dashboard, go to your service's "Environment" section and add:
   - `DEBUG`: `0`
   - `SECRET_KEY`: A secure random string (generate with `python -c "import secrets; print(secrets.token_urlsafe(50))"`)
   - `ALLOWED_HOSTS`: `https://${service.internalDomain},https://${service.domain}` (Render will substitute these)
   - `CSRF_TRUSTED_ORIGINS`: `https://${service.internalDomain},https://${service.domain}` (Render will substitute these)
   - `DATABASE_URL`: Render automatically provides this via the attached PostgreSQL database

4. **Database**
   - Render automatically provisions a PostgreSQL database and sets `DATABASE_URL`
   - The `render.yaml` configuration includes a free-plan PostgreSQL database
   - Migrations run automatically on every deploy via `build.sh`
   - **Do not** run `seed_demo` automatically - it is for local development only

5. **Create an Administrator**
   After the first deploy, you can create an admin user via the Render console or by running:
   ```bash
   python manage.py createsuperuser
   ```
   Or via the API/Roadie after the first poll.

6. **Seed Demo Data (Local Only)**
   To populate synthetic demo data for local testing:
   ```bash
   python manage.py migrate
   python manage.py seed_demo
   ```
   **Do not** run `seed_demo` on Render production - the free plan does not support
   automated seeding. Use the admin interface or API instead.

7. **Verify Deployment**
   - **Static files**: Visit the service URL; ensure no 404s on CSS/JS
   - **Login/Signup**: Test volunteer signup and organizer approval flow
   - **Live polling**: The dashboard should show "Live" status with updating vacancy counts
   - **API**: Visit `/api/state/` and `/health/` endpoints
   - **Admin**: Access `/admin/` with the superuser credentials

### Important Free-Plan Limitations
- The service will sleep after 15 minutes of inactivity (first cold start 30-60s)
- No custom domains on the free plan
- PostgreSQL free plan has limited connections and storage
- Only one web service per free account
- No guaranteed uptime

### Local Development vs Production
- **Local**: Set `DEBUG=1` (default), `SECRET_KEY` generated locally, SQLite database
- **Production (Render)**: Set `DEBUG=0`, `SECRET_KEY` from environment, PostgreSQL via `DATABASE_URL`
- The `settings.py` configuration automatically falls back to SQLite when `DATABASE_URL` is absent
- Run `python manage.py check` to verify configuration validity

### Rolling Back
If deployment causes issues, you can:
- Roll back to a previous commit in the Render dashboard
- Set `DEBUG=1` temporarily to diagnose
- Disable the service entirely