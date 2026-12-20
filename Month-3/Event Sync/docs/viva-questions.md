# EventSync — Viva Questions & Concise Answers

Based on the implemented EventSync application and the SRS specifications.

---

## Unit-Level Questions

### 1. Walk through the `perform_checkin()` service function.
**Answer**: The service function receives `session_id`, `participant`, `checker`, and `code`. It:
1. Validates the check-in token: queries `CheckinToken` by `participant_id`, checks `expires_at` and `revoked_at`.
2. Validates the session: queries `Session` by `session_id`, checks `status` is `open`, checks `capacity` against current accepted check-in count.
3. Begins a database transaction with `BEGIN IMMEDIATE` (SQLite write lock).
4. Checks for existing check-in: `Checkin.query.filter_by(session_id=session_id, participant_id=participant_id).first()` — if found, reject as duplicate.
5. Checks capacity: `COUNT(Checkin) >= session.capacity` → reject.
6. Inserts one `Checkin` record: `status='accepted'`, `checked_in_at=UTC_now`, `checked_in_by=checker`.
7. Inserts an `AuditEntry`: `action='checkin_accepted'`, `result='accepted'`, with safe `reason` text.
8. Commits. On `IntegrityError` (unique constraint violation), rolls back and returns duplicate response.

### 2. How does `BEGIN IMMEDIATE` solve the duplicate check-in problem?
**Answer**: `BEGIN IMMEDIATE` acquires an immediate write lock on the SQLite database at transaction start. Only one transaction can hold the write lock at a time. When two concurrent check-in requests arrive:
- Transaction A acquires the write lock first
- Transaction B blocks waiting for the lock
- Transaction A validates, inserts check-in, commits, releases lock
- Transaction B acquires the lock, re-validates, finds existing check-in (unique constraint), rejects as duplicate, rolls back
Without `BEGIN IMMEDIATE`, both transactions could read the same "count of accepted check-ins" before either commits, leading to double-counting.

### 3. What happens in the concurrent last-seat check-in test (`test_last_seat_concurrent_checkin`)?
**Answer**: Two Python threads with `threading.Barrier` synchronization attempt to check in different participants into the same session (capacity 1) simultaneously. Both threads have separate Flask app contexts and SQLAlchemy sessions, both connected to the same isolated temporary database. The barrier ensures they start competing at the same moment. `BEGIN IMMEDIATE` serializes the writers. Result: exactly one success, one capacity-specific rejection. Final database count = 1 (≤ capacity). The accepted check-in is audited by the service; rejection auditing is covered by the dedicated rejected-check-in audit tests.

### 4. How is server-side role authorization enforced?
**Answer**: Every protected route has a server-side decorator (`organizer_required`, `checker_required`, `participant_required`, `organizer_or_checker_required`) or explicit check that compares `current_user.role` against the required role. If the role doesn't match, the server redirects HTML pages to `/auth/denied` and returns JSON `403` for the summary API. This is not just UI hiding — the server validates the role before performing any state-changing action. Example: a `participant` trying `/organizer/` or `/checker/` is redirected to `/auth/denied`, and `GET /api/sessions/1/summary` returns `403 Forbidden`.

### 5. How does per-test database isolation work?
**Answer**: `conftest.py` provides an `app` fixture that creates a `TestConfig` with `SQLALCHEMY_DATABASE_URI` set to a temporary database file (uuid-based name like `test_eventsync_ph4_abc123.db`). This URI is set **before** `db.create_all()`, which reinitializes the SQLAlchemy engine against the new temporary path. Each test function gets its own isolated database; teardown cleans up the temporary file. No test accesses `instance/eventsync.db` during execution.

### 6. What does an `AuditEntry` contain? Why are `old_state` and `new_state` stored as JSON?
**Answer**: An `AuditEntry` records: `actor_user_id` (who performed the action), `action` (e.g., `checkin_accepted`), `target_type` (e.g., `checkin`), `target_id` (the record ID), `result` (`accepted`/`rejected`/`failed`), `old_state` and `new_state` as JSON (captures relevant state changes), `reason` (safe, non-sensitive explanation), and `created_at` UTC timestamp. `old_state`/`new_state` are stored as JSON to avoid exposing sensitive data (passwords, token hashes) while still capturing what changed. The `reason` field contains a safe explanation like "Participant already checked into this session" or "Session at maximum capacity."

### 7. Why is CSRF disabled in tests but enabled in production?
**Answer**: `WTF_CSRF_ENABLED = False` in test config allows POST requests in tests without requiring CSRF token extraction, which would complicate test writing. In production (`WTF_CSRF_ENABLED = True`), all state-changing forms include a CSRF token and the server validates it. There's a genuine CSRF test (`test_csrf_protection_enabled`) that verifies CSRF token rejection when enabled.

### 8. What features were deferred and why?
**Answer**: Deferred for the 4–5 hour MVP timebox:
- WebSockets/SSE (polling is sufficient; avoids dependency complexity)
- QR code generation (alphanumeric codes are simpler for demo)
- Email/SMS delivery (no external service integration needed)
- Payment gateways, external identity providers (out of scope)
- Complex analytics, charts, animations (decorative, not functional)
- Multi-tenant organization support (single-project demonstration)

### 9. Why is `Participant.user_id` nullable?
**Answer**: Supports synthetic participants created by an organizer without requiring a login account. The organizer can create participants with synthetic names and codes independently of the User table. When `user_id` is NULL, the participant still has a unique `participant_code` and can be checked in.

### 10. How are passwords stored? Why no plaintext passwords in audit logs?
**Answer**: Passwords are hashed using Werkzeug's `generate_password_hash()` (using PBKDF2 with SHA-256). The hash is stored in the `User.password_hash` column. Plaintext passwords are never stored, not even in audit logs. The `AuditEntry` model explicitly checks that `password_hash` does not appear in `old_state` or `new_state`.

---

## Integration-Level Questions

### 11. Walk through the full check-in workflow from login to polling update.
**Answer**: User navigates to `/login`, submits username/password → `flask-login` authenticates → role-appropriate dashboard redirect (`/checker/dashboard`, `/organizer/dashboard`, or `/participant/dashboard`). Checker navigates to dashboard, sees session summary, enters participant code and selects session, clicks **Check In** → POST `/checker/checkin` → `perform_checkin()` service validates token/session/capacity/duplicate → inserts `Checkin` + `AuditEntry` → commits → returns JSON `{success: true/false}` → dashboard UI updates (counts increment/decrement, "Last updated" timestamp changes) → browser's setInterval (3–5s) calls `GET /api/sessions/<id>/summary` → JSON response with derived counts from DB → UI region updates.

### 12. What if a participant tries to check in twice? What does the database do?
**Answer**: The `Checkin` table has a UNIQUE constraint on `(session_id, participant_id)`. The second attempt triggers an `IntegrityError` at commit time. The `perform_checkin()` service catches this, rolls back the transaction, and returns a rejection response with reason "already checked into this session". The attendance count remains unchanged (only one check-in row exists).

### 13. How is capacity enforced? Can the count ever exceed capacity?
**Answer**: Capacity is enforced by checking `COUNT(accepted Checkins) >= session.capacity` before inserting a new check-in, within a `BEGIN IMMEDIATE` transaction. The unique constraint on `(session_id, participant_id)` also prevents duplicates. The count never exceeds capacity because: (a) the check happens under write lock, (b) the unique constraint prevents double-insert, (c) the service rejects at capacity with reason "Session at maximum capacity".

### 14. What happens to the audit log when a check-in is rejected?
**Answer**: An `AuditEntry` is inserted with `action='checkin_rejected'`, `result='rejected'`, and a `reason` explaining why (e.g., "Check-in code has expired", "Session at maximum capacity", "Participant already checked into this session"). The `old_state`/`new_state` JSON fields capture relevant pre/post state without sensitive data. No `Checkin` row is created.

### 15. How would you modify the system to support WebSockets instead of polling?
**Answer**: Replace the polling setInterval with a Flask-SSE or SocketIO connection. The `/api/sessions/<id>/summary` endpoint would remain similar but would push updates to connected clients immediately rather than on a timer. Each browser would open a persistent WebSocket connection; the server would broadcast whenever a new check-in is committed. Would need to add `flask-socketio` dependency and adjust the client-side JavaScript.

### 16. How do you reset the database for a clean test run?
**Answer**: `rm instance/eventsync.db` (remove main database) && `rm instance/test_*.db` (remove test databases) && `python seed.py` (re-seed with fresh data). Each test independently creates its own temporary database via `conftest.py`, so the main database only needs resetting for manual/demo purposes.

### 17. What would you change if you had more time?
**Answer** (student's honest answer): "I would add WebSocket-based real-time updates for instant cross-browser synchronization, implement QR code generation for easier check-in, and add email delivery of check-in codes. I'd also refactor the service layer to extract more business rules into separate, testable functions."

### 18. Demonstrate how you would add a new role, e.g., "supervisor" who can view audit logs but not modify events.
**Answer**: Add `'supervisor'` to the role enum in the `User` model. Create new routes/blueprints under `/supervisor/` with `@role_required('supervisor')`. Grant read access to `/organizer/audit` but deny access to `/organizer/events/new`, `/organizer/events/edit`, etc. Add menu navigation item. Update permission matrix. (This tests understanding of the role-based architecture.)

### 18. Walk through the `conftest.py` fixture and why the URI override is mandatory.
**Answer**: The `app` fixture in `conftest.py` creates a `TestConfig` with a temporary SQLite database path. The URI override **before** `db.create_all()` is mandatory because SQLAlchemy initializes the engine connection pool when the `SQLAlchemy` extension is created. If the URI is set after `db.create_all()`, the engine still points at the old database. The fixture pattern is: `class TestConfig: TESTING = True; SQLALCHEMY_DATABASE_URI = f"sqlite:///{tmp_path}"` then `yield request.getfixturevalue('app')` — this ensures each test gets an isolated database.

### 19. How do you verify the concurrent test actually runs with genuine thread concurrency?
**Answer**: The test uses `threading.Barrier(2)` to synchronize two threads, `ThreadPoolExecutor` to run them, and `BEGIN IMMEDIATE` to serialize database access. The test assertions verify: exactly 1 success + 1 capacity rejection, final DB count ≤ capacity, audit entries for both outcomes. Running the test 10 times consistently passes, confirming genuine concurrency (not just sequential execution). The test also captures and propagates any worker thread exceptions.

### 20. What is the most important design decision you made and why?
**Answer** (student's honest answer): "The most important decision was using `BEGIN IMMEDIATE` + database unique constraint for concurrency safety. Without this, simultaneous check-in submissions could both read the same check-in count and both insert, resulting in double-counting. The `BEGIN IMMEDIATE` serializes writers at the SQLite level, and the unique constraint guarantees only one record can exist per participant/session pair. This was the foundation for all other features (capacity enforcement, duplicate protection, audit trail) to build upon."

---

## Project-Specific Questions

### 21. Show the ER diagram from memory and explain the key constraints.
**Answer**: (Student references `docs/erd.md` and explains: User-table per authentication with username UNIQUE; Event-Session-one-to-many with `created_by` FK; Participant with nullable `user_id` for synthetic participants; Checkin with UNIQUE on `(session_id, participant_id)` for duplicate prevention; CheckinToken with hashed token_hash and expiry/revocation; AuditEntry for audit trail with safe reason text.)

### 22. How does the system prevent a participant from being counted more than once for the same session?
**Answer**: The `Checkin` table has a UNIQUE constraint on `(session_id, participant_id)`. When a participant attempts a second check-in for the same session, the database raises an `IntegrityError` on commit. The `perform_checkin()` service catches this, rolls back, and returns a rejection. The attendance count is derived from `COUNT(Checkin status='accepted')` per session, so it naturally cannot exceed the actual stored rows.

### 23. What would you do differently if building for production?
**Answer**: "I would switch from SQLite to PostgreSQL (via Neon's Lakebase Postgres) for proper multi-user concurrency. I'd add WebSocket/SSE real-time updates. I'd implement email/SMS code delivery. I'd add rate limiting and brute-force protection. I'd use OAuth or Passport for authentication instead of local password hashing. I'd add multi-tenant organization support with branch-isolated databases. I'd add proper migration tooling (Alembic). But for this academic MVP, the current stack adequately demonstrates the core concepts."

### 24. How would you handle a database migration if you needed to add a column?
**Answer**: "I'd use Alembic for Flask-SQLAlchemy migrations. Create a migration script with `alembic revision --autogenerate -m 'description'`, review the auto-generated changes, run `alembic upgrade head` to apply. For SQLite, be aware of limitations (no ALTER TABLE column rename without recreation). For production PostgreSQL, migrations are smooth."

### 25. Describe the flow when a checker logs in and attempts to check in a participant.
**Answer**: 1. Checker navigates to `/auth/login`, submits credentials → `flask-login` logs in → redirect to `/checker/`. 2. Dashboard shows open sessions with live counts (2/3 in the seed) and a card for the open session. 3. Checker opens `/checker/session/1` and enters the participant code into the terminal form (the hidden `session_id` is submitted with the code). 4. POST `/checker/checkin` with `code`, `session_id` and CSRF token. 5. Route validates the code/token/session and calls `perform_checkin(...)`. 6. Service validates: token exists, not expired, not revoked; session exists, open, not ended/outside window, not at capacity; no existing check-in for this participant/session pair. 7. If all pass: `BEGIN IMMEDIATE` transaction → insert `Checkin` → insert `AuditEntry (checkin_accepted)` → COMMIT → redirect back with a signed-session feedback banner **Check-in accepted**. 8. If any fail: rollback → insert a safe rejected `AuditEntry` where possible → redirect back with a specific feedback banner (duplicate/expired/revoked/capacity/etc.). 9. The terminal's live card and organizer/checker dashboards update counts and "Last updated" timestamp. 10. Browser polling every 4 seconds calls `GET /api/sessions/<id>/summary` to refresh without reloading.

### 24. How would you modify the system if the mentor changed the requirement to support multiple sessions per event?
**Answer**: The `Session` model already has `event_id FK → Event`, supporting multiple sessions per event. No schema change needed. The check-in service would need to validate that the selected `session_id` belongs to the event being managed (if organizer-only). The dashboard and API would filter sessions by event. The unique constraint on `Checkin(session_id, participant_id)` remains per-session, not per-event. Role authorization would need to ensure the organizer can manage sessions for their specific events.

### 25. What is the purpose of the `created_at` and `updated_at` timestamps on all tables?
**Answer**: All 7 core tables have `created_at` and `updated_at` UTC timestamp columns. `created_at` records when the row was inserted. `updated_at` records the last modification. These are essential for the audit trail (Actor, time, action), for debugging (when was this check-in created?), and for the `AuditEntry` model which references action timestamps. The application uses SQLAlchemy's `server_default=func.now()` and onupdate hooks.

### 26. Show the Git history pattern for this project.
**Answer**: (Student describes: initial commit with project scaffolding → Phase 1: app factory, config, models → Phase 2: auth blueprint, login/logout, role decorators, 19 tests → Phase 3: organizer CRUD, participant management → Phase 4: check-in service, token validation, audit, 19 tests including concurrent → Phase 7: documentation, final report → cleanup and handoff. Actual git commits reflect incremental development with working states at each checkpoint.)

### 27. How do you run the application in development mode?
**Answer**: `python run.py` creates the app via `create_app()` and starts Flask with `debug=True` on `http://127.0.0.1:5000`. Tables are created by `seed.py` (which calls `db.create_all()`); `run.py` itself does not call `db.create_all()`. Debug mode and the built-in server are for local development only — never use them in production.

### 28. What happens if you run `seed.py` twice?
**Answer**: `seed.py` calls `db.create_all()` (safe if tables exist) and checks for each demo user, participant, event, session, check-in and token before inserting. Running it twice on the same database is idempotent: existing rows are kept and only missing rows (for example the newer Dana/Eli participants on an older DB) are added, without duplicate users or tokens. It does **not** reset existing codes, expiry times, session times or consumed check-ins, so for a clean time-sensitive demo you seed a fresh database file.

### 29. What does the `checker_demo` user see vs what the `organizer_demo` user sees?
**Answer**: `checker_demo` sees: `/auth/login`, `/checker/` (open sessions + summary), `/checker/session/1` (terminal with code input + live card), POST `/checker/checkin`, and `/auth/denied` when trying organizer or participant routes. `organizer_demo` sees: `/auth/login`, `/organizer/` (dashboard), `/organizer/events`, `/organizer/events/<id>`, `/organizer/sessions/<id>`, `/organizer/participants`, `/organizer/audit`, and `/auth/denied` when trying checker or participant routes (the checker-specific terminal is restricted to checkers). Participants use `/participant/` and `/participant/code`; organizer/checker pages redirect them to `/auth/denied`, and the summary API returns JSON 403 for participants. Organizer and checker can both read `/api/sessions/<id>/summary`.

### 30. Final question: Why should the mentor approve this implementation?
**Answer**: The implementation delivers a complete, functional MVP matching all SRS requirements: 38/38 automated tests passing, concurrent duplicate check-in safety verified with genuine thread concurrency (10/10), role-based server-side authorization enforced, capacity and duplicate protection via database constraints and transactions, audit trail for all actions, polling-based live dashboard, reproducible setup and seed data, and clean documentation. The student understands every component and can explain the architecture, models, validation flow, and trade-offs. It's a small, defensible demonstration — not a large unproven platform.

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