# EventSync – Live Workshop Check-In

A small, database-backed, multi-user Flask application for live workshop attendance check-in.

- **Organizers** create and edit events and sessions, manage capacity, and review live attendance and the audit trail.
- **Checkers** validate a participant's short-lived code and check them into an open session.
- **Participants** view their own digital pass, available sessions and personal check-in history.

Attendance totals are always derived from persisted accepted `Checkin` rows. Duplicate check-ins, capacity races and invalid codes are rejected on the server and enforced with database constraints and transactions.

The UI is a dark-first, responsive workspace with a public landing page, light/dark theme switching, accessible forms, toasts and a polling-based live attendance dashboard.

---

## Tech Stack

- Python 3.10+ (the current environment was verified on Python 3 with the packages below)
- Flask 3.1.3, Flask-SQLAlchemy 3.1.1, Flask-Login 0.6.3, Flask-WTF 1.3.0, Werkzeug 3.1.9
- SQLite (file: `instance/eventsync.db`)
- Jinja2 templates, plain CSS and vanilla JavaScript (no frontend build step, no CDN assets)
- pytest 9.2.0

`requirements.txt` lists the dependency constraints. No packages are installed automatically by the app.

---

## Setup & Run

### 1. Create a virtual environment

**Windows PowerShell (verified here):**

```powershell
python -m venv .venv
.venv\Scripts\Activate.ps1
```

**macOS / Linux:**

```bash
python3 -m venv .venv
source .venv/bin/activate
```

> If PowerShell blocks activation, run `Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass` for the current terminal, or call `.venv\Scripts\python.exe` directly as shown below.

### 2. Install dependencies

For local development and testing (includes the pinned runtime plus pytest):

```powershell
.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
```

`requirements.txt` is the pinned production runtime (it also lists Gunicorn,
which is Linux-only and unused on this Windows dev machine). Production
deployment uses `requirements.txt` — see [docs/deployment.md](docs/deployment.md).

### 3. Initialize the database and seed synthetic demo data

```powershell
.venv\Scripts\python.exe seed.py
```

`seed.py` creates the tables if needed and seeds an idempotent demo data set. On a **fresh** database it prints the generated participant codes once.

The normal `seed.py` command preserves existing application rows and does not
refresh consumed tokens or timestamps. Do not delete or reset
`instance/eventsync.db` for a normal demo.

For a reproducible, isolated demonstration, explicitly refresh the dedicated
synthetic database instead:

```powershell
.venv\Scripts\python.exe seed.py --demo-refresh
$env:DATABASE_URL = "sqlite:///D:/Cybernaut intern/Mini project 2 (month - 3)/instance/eventsync_demo.db"
.venv\Scripts\python.exe run.py
```

`--demo-refresh` recreates only `instance/eventsync_demo.db`; it never targets
the current application database. The demo database is git-ignored and
contains development-only synthetic credentials.

> **Time-bound demo data:** tokens and session times are created relative to the moment `seed.py` runs. Alice's token expires 24 hours after seeding; Bob's token is already expired; Charlie's token is revoked. Re-run `seed.py` against a fresh database before a live demo.

### 4. Start the Flask development server

```powershell
.venv\Scripts\python.exe run.py
```

Open <http://127.0.0.1:5000>.

`run.py` is the local development entry point; debug mode is controlled by the
`EVENTSYNC_ENV`-selected configuration (development by default). Do not use the
development server or seeded credentials in production.

### 5. Modes at a glance

| Purpose | Command / entry point | Config |
|---|---|---|
| Local development | `python run.py` | `DevelopmentConfig` (debug on) |
| Isolated demonstration | `python seed.py --demo-refresh` + `DATABASE_URL` → `instance/eventsync_demo.db`, then `python run.py` | `DevelopmentConfig`, dedicated demo DB |
| Automated testing | `python -m pytest tests/ -q` | per-test isolated temp DBs |
| Production deployment | `gunicorn "wsgi:app"` (Render etc.) | `ProductionConfig` — see [docs/deployment.md](docs/deployment.md) |

Production startup requires `SECRET_KEY` (≥ 32 chars) and `DATABASE_URL` from
the environment and fails fast otherwise; `SESSION_COOKIE_SECURE/HTTPONLY` and
`SameSite=Lax` are enforced; demo seeding is refused when
`EVENTSYNC_ENV=production`. First-run provisioning uses `init_db.py` and
`provision_organizer.py` (credentials come from the environment and are never
logged).

---

## Demo Accounts (development-only)

Passwords are development-only and must never be reused in a real deployment.

| Role | Username | Password | Notes |
|---|---|---|---|
| Organizer | `organizer_demo` | `organizer_demo` | Events, sessions, participants, audit log |
| Checker | `checker_demo` | `checker_demo` | Check-in terminal |
| Checker 2 | `checker_two` | `checker_two` | Second checker for concurrent/browser demos |
| Participant | `participant_demo_01` | `participant_demo_01` | Alice Johnson |
| Participant | `participant_demo_02` | `participant_demo_02` | Bob Smith |
| Participant | `participant_demo_03` | `participant_demo_03` | Charlie Brown |
| Participant | `participant_demo_04` | `participant_demo_04` | Dana Patel (unused valid code) |
| Participant | `participant_demo_05` | `participant_demo_05` | Eli Rivera (unused valid code) |

Login redirects each role to its own workspace. A denied role is redirected to `/auth/denied`; the JSON summary API returns `403` for unauthorized roles.

---

## Seed Data

`seed.py` creates:

- 1 organizer, 2 checkers and 5 participant login accounts (synthetic names only).
- 1 published event: **Python Workshop 2026** (`Conference Room A, Tech College`).
- 2 sessions:
  - **Intro to Python** — `open`, capacity 3, starts 1 hour and ends 3 hours after seeding.
  - **Advanced Python** — `closed`, capacity 10 (rejects check-ins).
- 2 accepted check-ins in Intro to Python (Alice Johnson, Bob Smith) with audit entries.
- 1 check-in token per participant:
  - Alice: valid for 24 hours; already checked in (duplicate protection demo).
  - Bob: expired; already checked in.
  - Charlie: revoked; not checked in.
  - Dana: valid for 24 hours; not yet checked in (accepted check-in demo — fills the third and final seat).
  - Eli: valid for 24 hours; not yet checked in (capacity-rejection demo after Dana fills the session).

Participant codes are random 8-character uppercase alphanumeric strings printed by `seed.py` the first time each participant is created. They are shown in the participant workspace, the participant **Access Code** page, and the organizer **Participants** directory.

Latest local seeded database (for reference only — a new fresh seed will generate different codes):

| Participant | Login | Participant code | Token state | Checked in? |
|---|---|---|---|---|
| Alice Johnson | `participant_demo_01` | `ECZM4JHP` | Valid (24h from seed) | Yes, Intro to Python |
| Bob Smith | `participant_demo_02` | `7RKZ14W5` | Expired | Yes, Intro to Python |
| Charlie Brown | `participant_demo_03` | `891PVTQK` | Revoked | No |
| Dana Patel | `participant_demo_04` | `MPY1UOMJ` | Valid (24h from seed) | No |
| Eli Rivera | `participant_demo_05` | `MNLOSG7W` | Valid (24h from seed) | No |

**Two-browser live demo flow (on a fresh seed):**

1. Log in as `checker_demo` in Browser A and `checker_two` in Browser B; open **Intro to Python** (Session 1) in both. Both show checked-in 2 / capacity 3 / remaining 1.
2. In Browser B submit **Dana's code** → `Check-in accepted`, count becomes 3/3, full-session notice appears, Dana appears in latest check-ins.
3. Within the 4-second polling interval, Browser A updates to 3/3 and lists Dana without a page reload, with a new `Last updated` timestamp.
4. In Browser B submit **Eli's code** → `Session at maximum capacity`; count stays 3 and Eli is not added.
5. Re-submitting Alice's code yields `Duplicate check-in blocked`; Bob's code yields `Code expired`; Charlie's code yields `Code revoked`; an invented code yields `Unknown participant code`.

On an already-seeded database, `python seed.py` is idempotent and will add Dana/Eli if they are missing without deleting existing rows; it does **not** reset existing token/session timestamps.

---

## Running Tests

```powershell
.venv\Scripts\python.exe -m pytest tests/ -q
```

Latest result: **44 passed, 0 failed** (19 in `tests/test_phase2.py`, 19 in `tests/test_phase4.py`, 6 in `tests/test_phase9.py`). Tests use isolated temporary SQLite databases per test; they do not touch `instance/eventsync.db`.

```powershell
# Individual suites
.venv\Scripts\python.exe -m pytest tests/test_phase2.py -q   # 19 passed
.venv\Scripts\python.exe -m pytest tests/test_phase4.py -q   # 19 passed
```

---

## What You Can Do

| Area | Routes | Behaviour |
|---|---|---|
| Landing | `GET /` | Public dark/light landing page ("Every event. In sync.") with product overview; sample dashboard preview is illustrative, not live data |
| Auth | `GET/POST /auth/login`, `POST /auth/logout`, `GET /auth/denied` | Session login with hashed passwords, CSRF-protected forms, role-aware redirect |
| Organizer | `/organizer/`, `/organizer/events`, `/organizer/events/new`, `/organizer/events/<id>`, `/organizer/events/<id>/edit`, `/organizer/events/<id>/sessions/new`, `/organizer/sessions/<id>`, `/organizer/sessions/<id>/edit`, `POST /organizer/sessions/<id>/status`, `/organizer/participants`, `/organizer/audit` | Dashboard totals, event search/filter, event/session create + edit, validated session lifecycle controls, event status toggle, participant directory, audit log filters |
| Checker | `/checker/`, `/checker/session/<id>`, `POST /checker/checkin` | Open-session list, check-in terminal with explicit accepted/rejected feedback and live attendance card |
| Participant | `/participant/`, `/participant/code` | Digital pass with own code, copy button, token state, available sessions, check-in history |
| API | `GET /api/sessions/<id>/summary` | Authorized (organizer/checker) read-only JSON summary derived from persisted check-ins, polled every 4 seconds |

All mutating actions use `POST` with CSRF tokens. Role checks are enforced server-side on every route and API endpoint.

---

## UI / UX Highlights

- **Dark-first design system** with tokens for background, surfaces, violet/cyan accents, semantic success/error/warning colours, typography (Space Grotesk / Inter / JetBrains Mono with system fallbacks, no external font downloads) and spacing.
- **Theme switch** in the top bar (in workspace pages) and public header: toggles `data-theme="dark|light"`, persists in `localStorage` under `eventsync-theme`, applied before first paint to avoid flashing. Dark is the default.
- **Responsive shell**: fixed sidebar collapses to an off-canvas drawer with overlay on narrow screens; verified with no horizontal page overflow at 360, 390, 768, 1024 and 1440 px viewports.
- **Components**: stat cards, progress rings/bars, status badges, timeline/recent activity lists, empty states, skeleton-free server-rendered data, flash toasts with auto-dismiss, confirm modal (`<dialog>`) for destructive/status actions, copy-to-clipboard button with fallback selection, password visibility toggle, uppercase code input hinting, profile dropdown.
- **Accessibility & motion**: semantic landmarks, labelled inputs, visible focus styles, `aria-*` states on toggles/menus/dialogs, keyboard-operable controls, and `prefers-reduced-motion` support that disables animations/transitions.
- **Live polling**: pages with `[data-live-summary]` fetch `/api/sessions/<id>/summary` every 4s, update counts/remaining/progress/latest check-ins/last-updated timestamp in place, pause while the tab is hidden, show a stale/offline banner and `Offline — retrying` pill on network failure while retaining last known counts, and clear the banner on recovery. `401/403/404` mark live updates unavailable and stop polling.
- **No fake actions**: check-in success/failure is always decided by the server; landing page preview data is clearly illustrative; copy-code uses the Clipboard API with a selection fallback.

Design details and verification evidence are recorded in [`docs/ui-redesign.md`](docs/ui-redesign.md).

---

## Project Structure

```text
eventsync/
├── app/
│   ├── __init__.py        # application factory, template filters, root landing route, 404 handler
│   ├── config.py          # configuration (env-driven)
│   ├── extensions.py      # SQLAlchemy, LoginManager
│   ├── models.py          # User, Event, Session, Participant, Checkin, CheckinToken, AuditEntry
│   ├── auth/              # login/logout/denied blueprint + forms
│   ├── organizer/         # organizer CRUD + dashboard + audit blueprint
│   ├── checker/           # check-in terminal + check-in POST blueprint
│   ├── participant/       # participant pass/code blueprint
│   ├── api/               # GET /api/sessions/<id>/summary
│   ├── services/          # checkin_service.py, session_service.py
│   └── static/
│       ├── favicon.svg
│       ├── css/base.css       # tokens, shell, components, responsive, motion
│       ├── css/dashboard.css  # workspace, terminal, pass, audit, forms
│       ├── css/marketing.css  # landing page
│       └── js/eventsync.js    # theme, drawers, toasts, dialogs, copy, polling
├── templates/             # active Jinja templates (root-level directory)
│   ├── base.html, landing.html, _sprite.html, _macros.html
│   ├── partials/ (_flash.html, _sidebar.html), layouts/dashboard.html
│   ├── auth/, organizer/, checker/, participant/, errors/
├── tests/
│   ├── conftest.py
│   ├── test_phase2.py     # 19 tests: auth, hashing, roles, CSRF
│   ├── test_phase4.py     # 19 tests: token/session validation, capacity, duplicates, audit, concurrency, CSRF
│   ├── test_phase9.py     # 6 tests: session lifecycle, closure safety, concurrent duplicates
│   └── test_phase11.py    # 12 tests: production config, seeding guard, DB preservation, health, error safety
├── docs/                  # architecture, ERD, permission matrix, tests, demo script, viva notes, UI notes, deployment
├── instance/              # SQLite databases (git-ignored)
├── seed.py, run.py, wsgi.py, init_db.py, provision_organizer.py
├── requirements.txt, requirements-dev.txt, .env.example, .gitignore
└── README.md
```

> `app/templates/` contains an earlier-generation copy of templates that is not loaded by the app; the active template folder is the project-root `templates/` and the active static folder is `app/static/` (see `app/__init__.py`).

---

## Configuration & Security Notes

- Copy configuration values from `.env.example` into your environment as needed; never commit a real `.env` or production secret. In development/testing, `SECRET_KEY` falls back to a local value in `config.py`; **production mode never does** — it requires a strong `SECRET_KEY` and explicit `DATABASE_URL` and refuses to start without them.
- CSRF protection is enabled by default (`WTF_CSRF_ENABLED = True`). Only test fixtures that explicitly disable it do so; dedicated CSRF tests run with protection enabled and assert a `400` when the token is missing.
- Passwords are stored as Werkzeug hashes; check-in tokens store a hash of the participant code.
- SQLite foreign keys are enabled; `Checkin` has a unique constraint on `(session_id, participant_id)`; capacity and duplicate checks run inside a `BEGIN IMMEDIATE` transaction.
- Audit entries record actor, action, target, result, safe reason and old/new state without passwords or raw tokens.
- Development cookies use local HTTP defaults. Production (`ProductionConfig`) enables `SESSION_COOKIE_SECURE`, `SESSION_COOKIE_HTTPONLY` and `SameSite=Lax` for HTTPS deployments.
- Unhandled server errors return a branded 500 page (or JSON for `/api/*`) with no traceback or internal details; the full error is logged server-side.
- Demo seeding (`seed.py`, `--demo-refresh`) is refused when `EVENTSYNC_ENV=production`; first organizer accounts are provisioned via `provision_organizer.py` using environment-supplied credentials that are never logged.

---

## Latest Verification

| Check | Result |
|---|---|
| `pytest tests/ -q` | **56 passed** (0 failed) |
| `pytest tests/test_phase2.py -q` | 19 passed |
| `pytest tests/test_phase4.py -q` | 19 passed |
| `pytest tests/test_phase9.py -q` | 6 passed |
| `pytest tests/test_phase11.py -q` | 12 passed (production config, seeding guard, DB preservation, health, error safety) |
| `pip-audit` (installed dependency set) | **No known vulnerabilities found** |
| Production startup without required env vars | Fails safely, exit 1, no partial startup |
| `seed.py` / `--demo-refresh` under `EVENTSYNC_ENV=production` | Refused, exit 1, no database created |
| HTTP smoke suite against an isolated DB copy (test client) | **136/136 checks passed** — includes accepted, duplicate, expired, revoked, unknown, closed-session and capacity outcomes, all pages, role denials, CRUD and CSRF 400s |
| **Two-browser live update and capacity** | Two headless Chrome instances against an isolated DB copy (`checker_demo` / `checker_two`): Browser B accepts Dana filling the last seat; Browser A polls to 3/3 and lists Dana; Browser B rejects Eli at capacity; Browser A stays 3/3 | **13/13 checks passed** |
| Headless Chrome public-page checks (landing, login, 360–1440 overflow, theme toggle/persistence, password toggle, invalid-login flash) | Single Chrome instance | **All passed** |
| Headless Chrome role pages (organizer, checker, participant; live polling data; drawer; confirm dialog; copy; uppercase code input; 360–1440 overflow; no JS errors) | Single Chrome instance | **All passed** |
| Headless Chrome blocked-polling stale state and recovery | **All passed** |

Headless Chrome screenshots captured during the checks above are stored under [`docs/evidence/screenshots/`](docs/evidence/screenshots/) (33 PNG files; Phase 8 and Phase 9 evidence are committed on `feature/ui-ux-redesign`).

---

## Known Limitations

- **Seed idempotency:** re-running `seed.py` on an existing database does not refresh token expiry, session times or participant codes for rows that already exist; reseed a fresh database before a time-sensitive demo. If you need new random codes, use a fresh database.
- **Session lifecycle:** organizers can transition `scheduled → open/cancelled`, `open → closed/cancelled`, and `closed → open/cancelled`. Cancelled sessions are terminal. Opening an ended session or changing a session owned by another organizer is rejected server-side.
- **Accepted check-in demo requires unused tokens:** Dana and Eli are seeded with valid unused tokens so the happy path and capacity rejection can be demonstrated until those tokens expire or are consumed. Once consumed, reseed on a fresh database. Automated tests do not depend on seeded rows.
- **Polling, not push:** live updates use 4-second polling (`GET /api/sessions/<id>/summary`), not WebSockets/SSE.
- **No QR scanning or email/SMS:** alphanumeric codes are typed; there is no QR generation, scanner integration or code delivery.
- **Code lookup is exact and case-sensitive** in the service layer; the terminal input uppercases typed characters as a convenience, but pasted/lowercase values must match the issued uppercase code.
- **SQLite concurrency scope:** `BEGIN IMMEDIATE` + unique constraints protect single-file SQLite demonstration workloads; this is not a claim of high-scale distributed concurrency.
- **Production scope:** SQLite is single-instance only; hosting requires persistent storage (e.g. a Render Persistent Disk) or the database is lost on restart. Gunicorn is Linux-only. Full details and the verified deployment procedure are in [docs/deployment.md](docs/deployment.md).
- **Demo credentials** are development-only; the Flask debug server is for local use only.
- **Unused legacy templates:** an earlier-generation template copy remains in `app/templates/`; it is not referenced by the running app and was left untouched.
- **Screenshot evidence scope:** the committed screenshots under `docs/evidence/screenshots/` were captured with headless Chrome during the Phase 8 checks; they document UI states, not exhaustive manual walkthroughs.

---

## Documentation

- [`docs/architecture.md`](docs/architecture.md) — application structure, request flow, transactions
- [`docs/erd.md`](docs/erd.md) — database entity relationships
- [`docs/permission-matrix.md`](docs/permission-matrix.md) — role permissions
- [`docs/ui-redesign.md`](docs/ui-redesign.md) — design system, pages, interactions and browser verification
- [`docs/evidence/screenshots/`](docs/evidence/screenshots/) — 29 headless Chrome screenshots captured during Phase 8 verification
- [`docs/test-results.md`](docs/test-results.md) — automated test results and evidence checklist
- [`docs/demo-script.md`](docs/demo-script.md) — demonstration sequence
- [`docs/viva-questions.md`](docs/viva-questions.md) — likely viva questions and answers
- [`docs/final-report-outline.md`](docs/final-report-outline.md) — SRS-mapped report outline
- [`docs/deployment.md`](docs/deployment.md) — production deployment guide (Render, Gunicorn, env vars, persistent SQLite, rollback, smoke checklist)
