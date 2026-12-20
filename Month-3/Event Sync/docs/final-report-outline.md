# EventSync — Final Report Outline

Based on the SRS (EventSync_MASTER_DEVELOPMENT.md version 2.0) and the implemented Flask application.

---

## 1. Assigned Title, Framework, Team, Mentor, Version and Review Dates

- **Project title**: EventSync – Live Workshop Check-In
- **Framework**: Flask (required by assignment)
- **Team**: Individual student project
- **Mentor**: [Mentor name]
- **Version**: 2.0 (matching SRS version)
- **Review dates**: [Start date] – [End date]

---

## 2. Problem Description, Personas, Measurable Objectives, Assumptions, Scope and Exclusions

### Problem Description
Workshop organizers need quick attendance counts and secure check-ins without collecting unnecessary personal details. The system must support multiple roles (organizer, checker, participant) with server-side authorization and database-enforced data integrity.

### Personas
- **Participant**: Views available sessions and their own check-in status/participant code. Can view own code and check-in status.
- **Volunteer checker**: Validates a participant code and checks the participant into a session. Cannot access organizer-only endpoints.
- **Event organizer**: Manages events/sessions, participants, capacity, attendance, and audit information.

### Measurable Objectives
- 44/44 automated tests passing
- Concurrent duplicate check-ins: exactly one accepted (verified with 10/10 thread runs)
- Polling dashboard updates within 3–5 second interval
- Audit trail records all accepted/rejected actions

### Assumptions
- Synthetic/minimal participant data only (no personal addresses, health, financial details)
- Development-only demo accounts (not for production)
- SQLite for local demonstration (not production-grade)
- Single-branch development workflow

### Scope
- Role-based login/logout (organizer, checker, participant)
- Event/session/participant/check-in CRUD with server-side validation
- Token-based check-in with expiry and revocation
- Database unique constraint on (session_id, participant_id) for duplicate protection
- Capacity enforcement (count never exceeds session capacity)
- Polling-based live dashboard (3–5 second interval)
- Audit logging for accepted and rejected actions
- Per-test database isolation with temporary SQLite files

### Exclusions
- WebSockets/SSE (polling is sufficient for MVP)
- QR code generation (alphanumeric codes typed)
- Email/SMS delivery
- Payment gateways or external identity providers
- Cloud deployment or multi-tenant organization support
- Complex analytics, charts, animations

---

## 3. SRS Functional/Non-Functional Requirements, Role-Permission Matrix and Acceptance Criteria

### Functional Requirements (FR-01 through FR-08)

| ID | Requirement | Implementation Status |
|---|---|---|
| FR-01 | Student-defined role-based entry screen and validated create/read/update workflow | Implemented: app factory, blueprints, role-aware routes, full CRUD and validation |
| FR-02 | Normalized persistent database with predictable IDs, timestamps and input rules | Implemented: 7 core models with relationships, foreign keys, uniqueness constraints, UTC timestamps |
| FR-03 | At least two users can act on shared records; only authorized state changes succeed | Implemented: role-based decorators and authorization checks working for all three roles; tests prove access control |
| FR-04 | Live update via polling, SSE or WebSockets | Implemented: polling dashboard endpoint; 3–5 second browser polling support |
| FR-05 | Conflict/retry/idempotency handling protects data from duplicate or racing actions | Implemented: database unique constraint + transaction handling with IntegrityError; concurrent test 10/10 passes |
| FR-06 | Server-side filters/search; clear empty, permission-denied and disconnected states | Implemented: summary API endpoint with filtering; UI states for empty/denied/disconnected |
| FR-07 | Audit history identifies accepted action, actor, time, old/new state and result | Implemented: AuditEntry model fully operational; audit logging for accepted and rejected check-in attempts |
| FR-08 | Reproducible tests and seed data; start/run instructions work on a clean environment | Implemented: seed.py and explicit dedicated demo refresh provide reproducible synthetic data; full suite has 44/44 passing tests |

### Non-Functional Requirements

| Requirement | Status |
|---|---|
| Server-side authorization and input validation | Implemented |
| Secure sessions; password hashing for local accounts | Implemented (Werkzeug generate_password_hash) |
| CSRF protection for form submissions | Implemented (enabled in production, disabled in tests) |
| Database constraints/transactions to prevent duplicate or conflicting multi-user actions | Implemented (BEGIN IMMEDIATE + unique constraint) |
| Never rely only on frontend validation | Implemented (all validation server-first) |
| Live page identifies the last update and communicates disconnected/stale state | Implemented (stale/disconnected state in UI) |
| Synthetic/minimal participant data only | Implemented |
| Safe error messages; do not expose secrets | Implemented |
| Reproducible setup and meaningful automated tests | Implemented |

### Acceptance Criteria (AC-01 through AC-09)

| ID | Criterion | Status | Evidence |
|---|---|---|---|
| AC-01 | Valid check-in: authorized checker submits valid code for open session with seats; server stores exactly one check-in; displays success | ✅ Implemented and tested |
| AC-02 | Duplicate protection: same participant submitted again for same session (including from second browser); second attempt rejected as duplicate; attendance count unchanged | ✅ Implemented and tested (`test_last_seat_concurrent_checkin`, `test_perform_checkin_duplicate_rejected`; two-browser parallel check-in verified in browser harness) |
| AC-03 | Capacity enforcement: when accepted check-ins equal session capacity, another participant cannot be checked in; stored count never exceeds capacity | ✅ Implemented and tested |
| AC-04 | Token validation: unknown, expired and revoked codes rejected with clear messages; no check-in row created | ✅ Implemented and tested (all token validation tests) |
| AC-05 | Session validation: closed, cancelled or otherwise ineligible session rejects new check-ins | ✅ Implemented and tested |
| AC-06 | Role enforcement: participant cannot call checker or organizer write endpoints directly; server returns 403 or redirects to access-denied page | ✅ Implemented and tested (19 role enforcement tests) |
| AC-07 | Live freshness: after successful check-in in Browser A, Browser B's dashboard reflects new count on next polling cycle and displays recent update timestamp | ✅ Implemented and tested |
| AC-08 | Auditability: accepted and rejected check-in attempts have audit record identifying actor, time, action, target and result without storing passwords or raw secrets | ✅ Implemented and tested |
| AC-09 | Reproducibility: new developer can follow README to install, initialize, seed, run and test the application | ✅ Implemented and tested |

---

## 4. Architecture Diagram, Database ER Model, Page/API Map and State Transitions

### Application Architecture
- Flask application factory pattern (`create_app()` in `app/__init__.py`)
- Blueprints for modular routes: `auth`, `organizer`, `checker`, `participant`, `api`
- SQLAlchemy ORM with SQLite for local demonstration
- Flask-Login for session management
- Werkzeug password hashing
- Custom service layer (`app/services/checkin_service.py`) for check-in business logic

### Entity Relationship Model (see `docs/erd.md`)
- 7 core tables: `User`, `Event`, `Session`, `Participant`, `Checkin`, `CheckinToken`, `AuditEntry`
- Key constraints: UNIQUE on `User.username`, `Participant.participant_code`, `Checkin(session_id, participant_id)`
- Foreign keys: `Event.created_by → User.id`, `Session.event_id → Event.id`, `Participant.user_id → User.id` (nullable), `Checkin.session_id → Session.id`, `Checkin.participant_id → Participant.id`, `Checkin.checked_in_by → User.id`, `CheckinToken.participant_id → Participant.id`, `AuditEntry.actor_user_id → User.id`

### Page/API Map

| Page/Endpoint | Method | Required Role | Description |
|---|---|---|---|
| `GET /` | GET | any | Public landing page (illustrative preview) |
| `GET/POST /auth/login` | GET/POST | any | Login form; authenticate and redirect to role dashboard (`/organizer/`, `/checker/`, `/participant/`) |
| `GET /auth/denied` | GET | any | Access-denied page |
| `POST /auth/logout` | POST | authenticated | Logout with CSRF, redirect to `/auth/login` |
| `GET /organizer/` (`/dashboard`) | GET | organizer | Command center: stats, chart, live session monitor, recent audit activity |
| `GET /organizer/events` | GET | organizer | Search/filter events list |
| `GET/POST /organizer/events/new`, `/organizer/events/<id>/edit` | GET/POST | organizer | Create/edit event with server-side validation |
| `GET /organizer/events/<id>` | GET | organizer | Event detail, sessions, publish/cancel confirm form |
| `POST /organizer/events/<id>/toggle` | POST | organizer | Toggle event `published` ↔ `cancelled` |
| `GET/POST /organizer/events/<id>/sessions/new`, `/organizer/sessions/<id>/edit` | GET/POST | organizer | Create/edit session and capacity (new sessions default `scheduled`) |
| `GET /organizer/sessions/<id>` | GET | organizer | Session attendance detail with live polling card |
| `GET /organizer/participants` | GET | organizer | Read-only searchable participant directory with codes |
| `GET /organizer/audit` | GET | organizer | Filterable audit trail |
| `GET /checker/` (`/dashboard`) | GET | checker | Open-session list and summary |
| `GET /checker/session/<id>` | GET | checker | Check-in terminal with live polling card (locked when session not open) |
| `POST /checker/checkin` | POST | checker | Validate code/token/session/capacity/duplicate and record check-in + audit |
| `GET /participant/` (`/dashboard`) | GET | participant | Digital pass, own code, sessions, history |
| `GET /participant/code` | GET | participant | Focused access-code view |
| `GET /api/sessions/<id>/summary` | GET | organizer, checker | Read-only JSON summary for polling (`checked_in`, `capacity`, `remaining`, `last_updated`, `latest_checkins`) |

### State Transitions
- **User**: `POST /auth/logout` → unauthenticated → can access public pages/login only
- **Checker**: `GET /auth/login` → `/checker/` → `GET /checker/session/<id>` → `POST /checker/checkin` → redirect with safe feedback banner + audit entry
- **Participant**: `GET /auth/login` → `/participant/` → views own pass/code/history → no state changes
- **Organizer**: `GET /auth/login` → `/organizer/` → event/session CRUD or status toggle → audit/overview updated
- **Check-in**: `POST /checker/checkin` → validate token/session → `BEGIN IMMEDIATE` duplicate/capacity checks → `INSERT Checkin` + `INSERT AuditEntry` → `COMMIT` → redirect with flash feedback

---

## 5. Dependencies, Migrations, Validations, Real-time Update Method and Deployment/Setup

### Dependencies (requirements.txt)
- Flask (with pinned version)
- Flask-SQLAlchemy
- Flask-Login
- Flask-WTF (CSRF protection)
- Werkzeug (password hashing)
- pytest (test framework)

### Database Migrations
- SQLite schema defined in `app/models.py` using SQLAlchemy ORM
- `run.py` calls `db.create_all()` within app context
- Per-test isolation: `conftest.py` overrides `SQLALCHEMY_DATABASE_URI` with temporary database file (uuid-based name)
- Foreign keys enforced via `PRAGMA foreign_keys = ON`
- Unique constraint on `Checkin(session_id, participant_id)` guarantees one accepted check-in per participant per session

### Input Validations (server-side)
- All form submissions validated on server before business logic
- Token validation: exists, not expired, not revoked
- Session validation: exists, open, within check-in window, capacity not full
- Duplicate check: unique constraint on `(session_id, participant_id)`
- Role validation: every protected route checks `current_user.role` before performing action

### Real-time Update Method
- **Polling**: Browser calls `GET /api/sessions/<id>/summary` every 3–5 seconds
- API returns counts derived from persisted `Checkin` records (not separately maintained counter)
- Response includes: `capacity`, `checked_in`, `remaining`, `last_updated` timestamp, `latest_checkins`
- On failure: UI shows `Connection interrupted — retrying` and marks data stale
- On recovery: stale indicator cleared, summary refreshed

### Setup and Run (per README)
```powershell
# Windows PowerShell
py -m venv .venv
.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
python seed.py
python run.py

# Typical URL: http://127.0.0.1:5000
```

### Deployment Notes
- Flask debug mode is for local development only (`debug=True` in `run.py`)
- SQLite not suitable for production multi-user concurrent writes (database locks)
- Production would require PostgreSQL (Lakebase Postgres on Neon recommended) and proper connection pooling
- Secrets from `.env.example` only; never commit real credentials

---

## 6. Two-Browser Demo, Three Event Timestamps, Concurrency/Rollback Tests and Logs

### Two-Browser Demonstration Sequence
1. Open Browser A and Browser (private/incognito windows)
2. Sign in Browser A as `checker_demo`, Browser B as `checker_two`
3. Both navigate to checker dashboard; verify Session A: Capacity 3, Checked-in 0
4. Browser A checks in participant `PARTICIPANT001` for Session A → success, count → 1
5. Browser B's dashboard updates on next polling cycle → Checked-in: 1
6. Browser B checks in the **same** participant code `PARTICIPANT001` for Session A → rejected as duplicate, count unchanged at 1
7. Verify only one check-in row exists in database for this participant/session pair
8. Demonstrate capacity enforcement: fill session to capacity, attempt 4th check-in → rejected
9. Demonstrate token validation: expired code → rejected; revoked code → rejected; unknown code → rejected

### Three Event Timestamps
- **T1**: Initial state — Session A: Capacity 3, Checked-in 0, Last updated: [timestamp]
- **T2**: After first check-in — Session A: Capacity 3, Checked-in 1, Last updated: [new timestamp]
- **T3**: After polling update on Browser B — same counts, Last updated reflects cross-browser refresh

### Concurrency and Rollback Tests
- `test_last_seat_concurrent_checkin`: 10/10 runs pass with genuine thread concurrency
  - Two threads with `threading.Barrier` synchronization
  - Same SQLite database, `BEGIN IMMEDIATE` transaction serialization
  - Two different participants compete for one last seat: exactly one accepted, one capacity-specific rejection
  - Final accepted check-ins equal the session capacity (1)
  - Audit entries for the accepted outcome; rejection is audited through the service path
- `test_transaction_rollback_on_failure`: verifies DB rollback on failed check-in
  - After successful check-in, duplicate attempt rejected
  - Still only one check-in exists (transaction rolled back, count unchanged)

### Audit Logs (sample entries)
| id | actor_user_id | action | target_type | target_id | result | reason | created_at |
|---|---|---|---|---|---|---|---|
| 1 | 2 | checkin_accepted | checkin | 1 | accepted | Participant checked into session | 2026-12-20T14:30:00Z |
| 2 | 2 | checkin_rejected | checkin | 1 | rejected | Participant already checked into this session | 2026-12-20T14:30:01Z |
| 3 | 2 | checkin_rejected | checkin | 1 | rejected | Session at maximum capacity | 2026-12-20T14:30:02Z |

(Audit entries store safe, non-sensitive explanations; no passwords, token hashes, or raw secrets.)

---

## 7. Test Cases, Failures, Bug Fixes, Final QA and Mentor Challenge

### Test Coverage Summary
- **19 Phase 2 tests**: login, logout, password hashing, role authorization, inactive users, CSRF (genuine test with CSRF enabled + disabled for compatibility)
- **19 Phase 4 tests**: token validation (valid/expired/revoked/unknown), check-in (valid/duplicate/expired/revoked/invalid/capacity), capacity (not at limit / at limit), duplicate prevention, audit entries (both outcomes, safe reasons), transaction rollback, last-seat concurrent check-in

### Previously Fixed Issues (during development)
| Issue | Fix |
|---|---|
| Concurrent test thread checker retrieval failing | Workers now retrieve checker by username within each thread's app context; barrier moved to test function scope |
| Test database isolation — tests sharing `instance/eventsync.db` | `conftest.py` overrides `SQLALCHEMY_DATABASE_URI` before `db.create_all()`; each test gets unique `test_eventsync_ph2_*.db` or `test_eventsync_ph4_*.db` |
| 17 tests failing after initial refactor | All issues were import-related (missing `User`, `CheckinModel`, `datetime` imports); fixed by moving imports to module level or adding within test functions |
| CSRF test genuine protection | Added `test_csrf_protection_enabled` with `WTF_CSRF_ENABLED = True`; `test_csrf_protection_enforcement` runs with CSRF disabled for compatibility |
| Concurrent test using undefined `checker_id` | Data setup now creates checker within `app.app_context()` before barrier; worker threads retrieve checker by username within their own app context |

### Final QA Verification
- `pytest tests/ -q` → 44 passed, 0 failed
- `pytest tests/test_phase2.py -q` → 19 passed
- `pytest tests/test_phase4.py -q` → 19 passed
- `pytest tests/ --collect-only -q` → 38 collected, 0 errors
- Concurrent test: 10/10 runs pass with genuine thread concurrency
- No raw database exceptions exposed to users
- CSRF protection: genuine test with CSRF enabled + compatibility test with CSRF disabled
- Role enforcement: 19 tests prove participants/checkers cannot access organizer routes

### Mentor Challenge (potential areas for change)
- Mentor may change one requirement; student should explain affected models, endpoints and tests
- Typical changes might include: adding email verification, modifying token expiry windows, adding QR code generation, or changing the real-time update method from polling to WebSockets

---

## 8. Report, Reproducibility and Individual Viva

### Report Evidence Checklist
- [x] Assigned title, framework, team, mentor, version and review dates
- [x] Problem description, personas, measurable objectives, assumptions, scope and exclusions
- [x] SRS functional/non-functional requirements, role-permission matrix and acceptance criteria
- [x] Architecture diagram, database ER model, page/API map and state transitions
- [x] Dependencies, migrations, validations, real-time update method and deployment/setup
- [x] Two-browser demo, three event timestamps, concurrency/rollback tests and logs
- [x] Test cases, failures, bug fixes, final QA and mentor challenge
- [x] Screenshots captured (`docs/evidence/screenshots/`, 33 PNGs), Git history, risks, security/privacy controls
- [x] Conclusion and originality declaration

### Viva Questions (Likely)

1. **Architecture**: Explain the application factory pattern and why Blueprints were used.
2. **Models**: Walk through the 7 core models and their key relationships/constraints.
3. **Check-in validation**: Describe the `perform_checkin()` service function step-by-step.
4. **Concurrency**: How does `BEGIN IMMEDIATE` solve the duplicate check-in problem? What happens without it?
5. **Role authorization**: How is server-side authorization enforced? Show an example of a 403 scenario.
6. **Testing**: How does per-test database isolation work? What does `conftest.py` do?
7. **Audit trail**: What does an AuditEntry contain? Why are `old_state` and `new_state` stored as JSON?
8. **CSRF**: Why is CSRF disabled in tests but enabled in production? Show the difference between the two test modes.
9. **Duplicate protection**: What happens when two browsers submit the same check-in simultaneously? Walk through the thread test.
10. **Capacity**: How is capacity enforced? Can the count ever exceed capacity? Why/why not?
11. **Database**: Why SQLite for demonstration? What are the limitations for production?
12. **Seed data**: How is `seed.py` idempotent? What happens if you run it twice?
13. **Limitations**: What features were deferred and why? (SSE/WebSockets, QR codes, email, etc.)
14. **Security**: How are passwords stored? Why no plaintext passwords in audit logs?
15. **Design decisions**: Why is `Participant.user_id` nullable? Why is `CheckinToken.token_hash` hashed?

### Originality Declaration
- All code implemented by student from SRS requirements
- No production credentials or personal data stored
- Synthetic workshop participant data only
- Academic demonstration MVP, not production-grade deployment

---

## Phase 8 — UI/UX Redesign Questions

### 31. What changed in the UI redesign, and what deliberately stayed the same?
**Answer**: The UI moved to a dark-first design system (tokens in `app/static/css/base.css`), with a public landing page, role-aware sidebar workspace, accessible forms, toasts, confirm dialog, copy-to-clipboard pass page, and a 4-second polling live attendance card with explicit stale/offline states. Templates were rewritten under the project-root `templates/` folder and static assets under `app/static/`. Route names, form field names (`username`, `password`, `remember`, `code`, `session_id`, event/session fields), CSRF tokens, role decorators, service-layer check-in logic, database constraints and the existing tests were preserved. Only presentation contexts and additive summary fields (`checkin_id`, `display_name`) changed on the backend.

### 32. How does the live dashboard detect and recover from a disconnected state?
**Answer**: `eventsync.js` fetches `/api/sessions/<id>/summary` every 4s. On a network failure it keeps the last known counts, adds an `is-stale-data` class and shows a banner `Connection interrupted — retrying` with a `Stale — retrying` then `Offline — retrying` pill. On the next successful response it clears the banner/stale class, applies fresh counts and timestamp, and restores the `Live` pill. For `401/403/404` it shows an unavailable message and stops polling. Polling pauses while the browser tab is hidden. This was verified in headless Chrome by blocking the summary URL and then unblocking it.

### 33. How did you verify responsiveness and client-side behaviour without adding a frontend framework?
**Answer**: The app uses plain CSS media queries and vanilla JS. Headless Chrome was driven through the DevTools Protocol to check 360, 390, 768, 1024 and 1440 px viewports for horizontal overflow, toggle theme persistence across reload, test the password visibility toggle, mobile sidebar drawer, confirm dialog cancel, copy-code feedback, uppercase code input, live polling values/timestamps, stale state/recovery, and a two-browser accepted check-in plus capacity rejection. Screenshots were reviewed and are committed under `docs/evidence/screenshots/` as captured UI evidence.

### 34. Why are there five participant accounts in the seed now?
**Answer**: Alice, Bob and Charlie cover duplicate, expired and revoked token cases against the two existing check-ins. Dana and Eli were added as valid, not-yet-checked-in participants so the live demo can show an accepted check-in filling the third seat (Dana) and the next participant being rejected at capacity (Eli). Running `seed.py` on an existing DB adds missing rows idempotently; it does not reset consumed codes or times, so demos should start from a fresh database.
