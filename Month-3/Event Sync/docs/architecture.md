# EventSync — Architecture

## Application Structure

EventSync is a Flask application using the **application factory pattern** and **Blueprints** to organize functionality into modular components. The UI layer is server-rendered Jinja2 plus one local vanilla-JS file; there is no frontend build step.

```
eventsync/
├── app/
│   ├── __init__.py        # create_app(), template filters, public landing route, 404 handler
│   ├── config.py          # Config class (environment variables)
│   ├── extensions.py      # db = SQLAlchemy(), login_manager = LoginManager()
│   ├── models.py          # 7 core SQLAlchemy models + relationships
│   ├── auth/              # Blueprint: /auth/* (login, logout via POST, denied)
│   ├── organizer/         # Blueprint: /organizer/* (dashboard, event/session CRUD, participants, audit)
│   ├── checker/           # Blueprint: /checker/* (open-session list, check-in terminal)
│   ├── participant/       # Blueprint: /participant/* (digital pass, access code)
│   ├── api/               # Blueprint: /api/sessions/<id>/summary (polling JSON)
│   ├── services/          # Business logic (checkin_service, session_service)
│   └── static/            # Active static assets
│       ├── favicon.svg
│       ├── css/base.css       # design tokens, shell, components, responsive, motion
│       ├── css/dashboard.css  # workspace, terminal, pass, audit, form styles
│       ├── css/marketing.css  # public landing page
│       └── js/eventsync.js    # theme, drawer, menus, toasts, dialogs, copy, polling
├── templates/             # Active Jinja templates (configured as template_folder='../templates')
│   ├── base.html, landing.html, _macros.html, _sprite.html
│   ├── partials/ (_flash.html, _sidebar.html), layouts/dashboard.html
│   ├── auth/, organizer/, checker/, participant/, errors/
├── tests/                 # pytest suite with per-test SQLite isolation
├── docs/                  # architecture, ERD, permissions, tests, UI notes, demo/viva/report docs
├── instance/              # SQLite database files (git-ignored)
├── seed.py                # Idempotent synthetic demo data seeder
├── run.py                 # Entry point: create_app() + Flask development server
├── requirements.txt, .env.example, .gitignore, README.md
```

> `app/templates/` holds an earlier-generation template copy that is no longer referenced; the active templates are in the project-root `templates/` directory.

## Request Flow

### 1. Entry Point (`run.py`)

- Creates the Flask app via `create_app()`.
- Starts the Flask development server at `http://127.0.0.1:5000` with `debug=True` (local development only).
- Tables are created by `seed.py` (or `db.create_all()` in a Flask shell); `run.py` itself does not call `db.create_all()`.

### 2. Public Landing Page (`GET /`)

- Renders `templates/landing.html` with no database access required.
- Calls-to-action link to `/auth/login` and in-page feature sections. The product preview on the landing page uses illustrative sample data, clearly labelled as such.

### 3. Login (`/auth/login`) and Logout (`POST /auth/logout`)

- POST submits `username` / `password` / optional `remember` with a Flask-WTF CSRF token.
- Authenticates against `User` (Werkzeug password hash) and rejects inactive accounts.
- Logs in via Flask-Login and redirects by role:
  - `organizer` → `/organizer/`
  - `checker` → `/checker/`
  - `participant` → `/participant/`
- Failed login flashes the generic message `Invalid username or password.`
- Logout is `POST /auth/logout` only, requires login + CSRF, calls `logout_user()` and redirects to `/auth/login`.
- Unauthorized role access redirects to `/auth/denied` (blueprint prefix `/auth`). API requests return JSON `403`.

### 4. Organizer Management (`/organizer/*`, organizer role only)

- Dashboard totals are computed from the database: published events, open sessions, participants and accepted check-in counts.
- Events list supports server-side search (`q`) and status filter; event detail shows sessions and a confirm-dialog status toggle (`POST /organizer/events/<id>/toggle`, published ↔ cancelled).
- Event create/edit and session create/edit validate required fields, positive capacity and `ends_at > starts_at` on the server, returning field-level flash messages on failure. New sessions default to `scheduled`.
- Participants directory supports server-side search and shows participant codes and check-in counts (read-only).
- Audit page lists audit entries with server-side search/filter by result and action.
- Session detail links to the live summary polling hooks.

### 5. Checker Terminal (`/checker/`, `/checker/session/<id>`, `POST /checker/checkin`)

1. Checker dashboard lists open sessions; the terminal is available for an open session and locked (disabled form) for closed sessions.
2. Form posts `code`, `session_id` and a raw hidden `csrf_token` to `/checker/checkin`.
3. Route classifies the service response reason into a feedback code (accepted / duplicate / expired / revoked / unknown / capacity / closed / invalid form) and flashes a safe banner message.
4. Service (`app/services/checkin_service.py`) performs the transactional check-in described below.
5. Session lifecycle requests use `app/services/session_service.py`, which validates the state machine and event ownership before auditing and changing only `Session.status`.
5. The terminal's live attendance card polls `GET /api/sessions/<id>/summary`.

### 6. Participant Workspace (`/participant/`, `/participant/code`)

- `/participant/` shows a digital pass for the logged-in participant's record: name, participant code, token state (valid / expired / revoked / none), copy-code button, check-in history, session status tiles and published events.
- `/participant/code` is the focused access-code page with token state and validity/expiry detail.
- If a participant user has no linked `Participant` row, the page renders an explicit empty state rather than failing.

### 7. Session Summary API (`GET /api/sessions/<int:id>/summary`)

- Requires login and `organizer` or `checker` role (participant gets JSON `403`).
- Returns counts derived from persisted accepted `Checkin` rows:
  ```json
  {
    "session_id": 1,
    "capacity": 3,
    "checked_in": 2,
    "remaining": 1,
    "last_updated": "2026-12-20T09:56:30+00:00",
    "latest_checkins": [
      {
        "checkin_id": 2,
        "checked_in_at": "2026-12-20T08:56:30.123456",
        "display_name": "Bob Smith"
      }
    ]
  }
  ```
- Unknown session returns JSON `404`; `/api/*` unmatched routes return JSON `404` (`{"error": "Resource not found"}`), while non-API unmatched routes render the HTML 404 page.

### 8. Polling Dashboard (`app/static/js/eventsync.js`)

- Locates `[data-live-summary][data-session-id]` roots (organizer dashboard/session detail and checker terminal) and polls the summary endpoint every 4 seconds (`data-interval`, minimum 2s).
- Applies counts, capacity, remaining seats, percentage, progress bar width, SVG ring dash-offset, latest accepted check-ins list and timestamp in place; no page reload.
- Pauses while the tab is hidden and resumes on visibility.
- On network failure: first failure shows `Stale — retrying`; repeated failures show `Offline — retrying` plus the banner `Connection interrupted — retrying…`, retaining the last known counts with `.is-stale-data`.
- On recovery: banner hidden, stale class removed, counts/timestamp refreshed, pill returns to `Live`.
- On `401/403/404`: shows an `Unavailable` state with specific banner text and stops polling.

### 9. Check-In Workflow (`checkin_service.perform_checkin`)

```
POST /checker/checkin (CSRF protected)
  → validate code / participant / token (exists, not expired, not revoked)
  → validate session (exists, open, not ended, not cancelled)
  → BEGIN IMMEDIATE transaction (SQLite write lock)
    → duplicate check: accepted Checkin for (session_id, participant_id)
    → capacity check: COUNT accepted Checkins vs session.capacity
    → INSERT Checkin(status='accepted')
    → INSERT AuditEntry(action='checkin_accepted', result='accepted')
    → COMMIT
  → unique-constraint/other error: rollback, then record safe rejected AuditEntry where possible
  → flash accepted/rejected feedback and redirect to the terminal
```

- Accepted/rejected outcomes produce append-only `AuditEntry` rows with actor, action, target, result, safe reason and old/new state (no passwords or raw tokens).
- The database has a unique constraint on `(session_id, participant_id)` and SQLite foreign keys are enabled (`PRAGMA foreign_keys = ON`).
- No separately maintained attendance counter exists: counts always come from `Checkin` rows.

## UI Architecture Summary

- `templates/base.html` holds the document shell and pre-paint theme script; workspace pages extend `templates/layouts/dashboard.html` (sidebar + topbar + profile dropdown + logout form).
- Shared macros in `templates/_macros.html` render icons from the inline sprite, CSRF fields, status badges, progress bars and SVG rings.
- Flash messages are rendered as dismissible toasts by `templates/partials/_flash.html` and animated by `eventsync.js`.
- Design tokens and responsive rules live in `app/static/css/base.css`; page-family styles in `dashboard.css` and `marketing.css`.
- Dark theme is the default; light theme overrides tokens under `[data-theme="light"]`, persisted in `localStorage` key `eventsync-theme`.
- Full UI documentation and browser verification notes: [`docs/ui-redesign.md`](ui-redesign.md).

## Configuration

- `app/config.py` reads environment variables with development fallbacks.
- Key vars: `SECRET_KEY`, `DATABASE_URL`, `WTF_CSRF_ENABLED` (default `True`), `WTF_CSRF_TIME_LIMIT`, `REMEMBER_COOKIE_DURATION`, `CHECKIN_TOKEN_EXPIRY_HOURS`, `CHECKIN_WINDOW_MINUTES`.
- `.env.example` provides placeholders only; never commit real secrets. The default `SECRET_KEY` is for local development only.

## Concurrency & Integrity

- SQLite `FOREIGN KEY` constraints enforced via `PRAGMA foreign_keys = ON`.
- `Checkin` has a unique constraint on `(session_id, participant_id)`.
- `perform_checkin()` starts a `BEGIN IMMEDIATE` transaction, serializing SQLite writers so capacity and duplicate checks see the latest committed state.
- On `IntegrityError`/failure, the transaction is rolled back and a safe rejection audit entry is recorded where possible.
- Verified by `tests/test_phase4.py::test_last_seat_concurrent_checkin` using two threads with `threading.Barrier` on a shared temporary database: exactly one participant gets the last seat and the other receives a capacity rejection.
- Scope note: this is single-file SQLite transactional integrity for a local academic demo, not a high-scale distributed concurrency claim.
