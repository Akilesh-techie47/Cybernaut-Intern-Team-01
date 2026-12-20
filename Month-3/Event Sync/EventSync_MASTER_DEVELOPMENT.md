# EventSync — Master Development Specification
**Project:** EventSync – Live Workshop Check-In  
**Assigned framework:** Flask  
**Source of truth:** `Mini Project 2(1).pdf` (Cybernaut SRS 03, version 2.0)  
**Target build window:** 4–5 hours  
**Operating mode:** Agent stays IDLE until the user gives an explicit development command.

---

## 0. Mission and operating contract

You are the coding and development agent responsible for helping build **EventSync – Live Workshop Check-In**, a small, demonstrable, database-backed, multi-user web application.

Your job is to deliver a working, explainable MVP that satisfies the assigned SRS—not to invent a large production platform.

### Mandatory operating rules

1. **Start in `IDLE` mode.** When this file is first loaded, do not create files, install packages, run commands, modify code, or begin implementation. Reply only with a concise readiness summary and wait for a specific user prompt.
2. Do not continue to the next development phase unless the user explicitly asks you to, for example: `START PHASE 1`, `CONTINUE TO PHASE 2`, or `RUN TESTS`.
3. Before changing an existing project, inspect its files and explain the proposed changes. Never overwrite or delete user work without permission.
4. Work in small, verifiable steps. After each phase, report files changed, commands run, tests performed, results, known issues, and the exact next prompt the user can give.
5. Do not claim a feature works unless you have run it or clearly label it as unverified.
6. Do not use fake buttons, placeholder actions, hard-coded dashboard counts, or frontend-only validation as substitutes for working functionality.
7. Keep dependencies minimal. Prefer the Python standard library and Flask ecosystem packages only where needed.
8. Never place secrets, real credentials, private personal data, or production keys in source control. Provide `.env.example`, not a real `.env`.
9. Use synthetic workshop and participant data only. Do not collect Aadhaar, health, financial details, personal addresses, or unnecessary personal information.
10. If a requirement is ambiguous, state the assumption and choose the simplest implementation that can be demonstrated. Do not silently change the assigned project title or framework.

### Definition of done

A clean setup must be able to:
- install dependencies;
- initialize the database and seed sample data;
- start the Flask server;
- sign in using documented demo accounts;
- create/read/update the core workshop/session/participant/check-in records through the UI;
- prevent unauthorized state changes on the server;
- prevent a participant from being counted more than once for the same session;
- show live attendance changes in another browser through polling;
- display useful validation, permission-denied, disconnected, and empty states;
- produce an audit trail for accepted and rejected actions where applicable;
- pass the included tests and run instructions on a clean environment.

This is a local academic demonstration MVP, not a claim of production-grade deployment or security certification.

---

## 1. Assignment requirements extracted from the SRS

### 1.1 Fixed assignment

- **Project title:** EventSync – Live Workshop Check-In
- **Framework:** Flask
- The project title is fixed and must not be changed without mentor approval.
- Students independently design the UI, database, implementation, tests, and final report.

### 1.2 Problem and intended users

Workshop organizers need quick attendance counts and secure check-ins without collecting unnecessary personal details.

Intended users:
- **Participant:** views available sessions and their own check-in status / participant code.
- **Volunteer checker:** validates a participant code and checks the participant into a session.
- **Event organizer:** manages events/sessions, participants, capacity, attendance, and audit information.

### 1.3 Business rules

Implement these rules:
- Issue short-lived check-in tokens/codes.
- Validate event sessions before accepting check-ins.
- Prevent repeat check-ins and duplicate attendance counts.
- Enforce session capacity.
- Show a per-session live check-in summary.
- Suggested core entities: `Event`, `Session`, `Participant`, `Checkin`, `Capacity`, `Audit Entry`.

### 1.4 Functional requirements

| ID | Requirement | Implementation expectation |
|---|---|---|
| FR-01 | Student-defined role-based entry screen and validated create/read/update workflow | Login and role-aware dashboard; server-side CRUD for permitted records |
| FR-02 | Normalized persistent database with predictable IDs, timestamps and input rules | SQLite schema, foreign keys, constraints, UTC timestamps |
| FR-03 | At least two users can act on shared records; only authorized state changes succeed | Separate browser sessions; server-side role checks and transactional writes |
| FR-04 | Live update via polling, SSE or WebSockets | Use simple polling unless there is a strong reason not to |
| FR-05 | Conflict/retry/idempotency handling protects data from duplicate or racing actions | Unique constraint + transaction + friendly duplicate response |
| FR-06 | Server-side filters/search; clear empty, permission-denied and disconnected states | Search/filter endpoints and visible UI states |
| FR-07 | Audit history identifies accepted action, actor, time, old/new state and result | Append-only audit records for important actions |
| FR-08 | Reproducible tests and seed data; start/run instructions work on a clean environment | Setup guide, seed command/script, automated tests |

### 1.5 Non-functional requirements

- Server-side authorization and input validation.
- Secure sessions; password hashing for local accounts.
- CSRF protection for form submissions.
- Database constraints/transactions to prevent duplicate or conflicting multi-user actions.
- Never rely only on frontend validation.
- Live page identifies the last update and communicates disconnected/stale state.
- Synthetic/minimal participant data only.
- Safe error messages; do not expose secrets.
- Reproducible setup and meaningful automated tests.

### 1.6 Required student implementation tasks

- Define real users, workflow rules and at least three verifiable acceptance criteria.
- Implement Flask registration, check-in and dashboard endpoints.
- Build a live attendance view with session filters, check-in time and retry-safe forms.
- Test expired codes, double scans, invalid sessions, maximum seats and revoked codes.
- Demonstrate two kiosks/browsers submitting the same check-in concurrently, with only one accepted count.

### 1.7 Mentor checkpoints and evidence

| Gate | Evidence to prepare |
|---|---|
| CP-1 Proposal | Fixed title, personas, framework rationale, wireframes |
| CP-2 Design | ER diagram, permission matrix, API/pages, test plan |
| CP-3 Core build | Working CRUD/actions, migrations/schema, validations, seed data |
| CP-4 Live demo | Two browsers, three timestamped updates, audit logs, disconnected/stale state |
| CP-5 Hidden challenge | Handle duplicate check-in and expired code introduced during review |
| CP-6 Defense | Git history, tests, restart/deploy guide, report, individual explanation |

### 1.8 Minimum quality gate

- Zero double-counted check-ins.
- Attendance totals reconcile with stored unique check-ins.
- Demonstrate three timestamped state changes.
- Demonstrate simultaneous user requests and safe handling of a rejected/failed action.
- Mentor may change one requirement; student should explain affected models, endpoints and tests.

### 1.9 Final report and evaluation

Final report should include:
1. Assigned title, framework, team, mentor, version and review dates.
2. Problem description, personas, measurable objectives, assumptions, scope and exclusions.
3. SRS functional/non-functional requirements, role-permission matrix and acceptance criteria.
4. Architecture diagram, database ER model, page/API map and state transitions.
5. Dependencies, migrations, validations, real-time update method and deployment/setup.
6. Two-browser demo, three event timestamps, concurrency/rollback tests and logs.
7. Test cases, failures, bug fixes, final QA and mentor challenge.
8. Screenshots, Git history, risks, security/privacy controls, conclusion and originality declaration.

Evaluation rubric:
- Problem understanding, functional objectives and SRS: **15**
- Data model, API/workflows and backend quality: **20**
- Roles, security and data consistency: **20**
- Real-time application and UX: **15**
- Mentor live change, debugging and test quality: **20**
- Report, reproducibility and individual viva: **10**

---

## 2. Recommended 4–5 hour MVP scope

The timebox is short. Prioritize a complete, testable vertical slice over decorative features.

### Must build

1. Login/logout with three roles: `organizer`, `checker`, `participant`.
2. Organizer can create and edit events/sessions and set session capacity.
3. Organizer can add participants or use seeded synthetic participants.
4. Participant can view their assigned participant code and available sessions.
5. Checker can enter/scan a code and select a session to check in.
6. Check-in code has an expiry timestamp and revocation flag.
7. Server validates code, session status, expiry, revocation, capacity and existing check-in.
8. Database guarantees one accepted check-in per participant per session.
9. Dashboard shows checked-in count, capacity, remaining seats and latest check-ins.
10. Dashboard polls a read-only endpoint every 3–5 seconds and displays last successful refresh / stale state.
11. Audit log records actor, action, timestamp, target, result and relevant old/new state.
12. Tests cover critical business rules and concurrency/duplicate protection.

### Defer unless the core system is complete

- WebSockets/SSE; polling is sufficient for this MVP.
- QR code generation; a short alphanumeric code can be typed for the demo.
- Email/SMS delivery.
- Payment gateways, external identity providers and cloud deployment.
- Complex analytics, charts, animations and multi-tenant organization support.
- Public self-registration, unless the mentor specifically requires it.

### Suggested time allocation

| Time | Goal |
|---|---|
| 0:00–0:20 | Inspect environment, confirm assumptions, plan files |
| 0:20–0:50 | Flask app, configuration, database schema, seed accounts |
| 0:50–1:30 | Authentication, role checks, base layout and dashboards |
| 1:30–2:20 | Event/session/participant management |
| 2:20–3:10 | Check-in validation, capacity, duplicate/concurrency safety, audit |
| 3:10–3:40 | Polling dashboard, filters and UI states |
| 3:40–4:20 | Automated tests, two-browser manual demo, bug fixes |
| 4:20–5:00 | README, screenshots, architecture/ERD, report evidence and viva notes |

If the clock is running short, reduce visual polish—not validation, database integrity, role enforcement, duplicate protection or test evidence.

---

## 3. Technical design

### 3.1 Stack

- Python 3.10+ (use the installed supported version)
- Flask
- Flask-SQLAlchemy or SQLAlchemy
- Flask-Login
- Flask-WTF / CSRF protection
- Werkzeug password hashing (via Flask/Werkzeug)
- SQLite for the local demonstration
- HTML5, CSS3, vanilla JavaScript
- pytest

The agent must inspect the environment before selecting exact package versions. Pin tested versions in `requirements.txt`.

### 3.2 Suggested folder structure

```text
eventsync/
├── app/
│   ├── __init__.py
│   ├── config.py
│   ├── extensions.py
│   ├── models.py
│   ├── auth/
│   │   ├── __init__.py
│   │   └── routes.py
│   ├── organizer/
│   │   ├── __init__.py
│   │   └── routes.py
│   ├── checker/
│   │   ├── __init__.py
│   │   └── routes.py
│   ├── participant/
│   │   ├── __init__.py
│   │   └── routes.py
│   ├── services/
│   │   ├── checkin_service.py
│   │   └── audit_service.py
│   ├── templates/
│   │   ├── base.html
│   │   ├── auth/
│   │   ├── organizer/
│   │   ├── checker/
│   │   └── participant/
│   └── static/
│       ├── css/style.css
│       └── js/dashboard.js
├── tests/
│   ├── conftest.py
│   ├── test_auth.py
│   ├── test_permissions.py
│   ├── test_checkin.py
│   └── test_dashboard.py
├── instance/
├── .env.example
├── .gitignore
├── requirements.txt
├── run.py
├── seed.py
└── README.md
```

This is a suggested structure, not a reason to reorganize an existing project unnecessarily. A smaller structure is acceptable if it remains clear and maintainable.

### 3.3 Data model

Use normalized relational tables with foreign keys.

**User**
- `id` primary key
- `username` unique, required
- `password_hash` required
- `role` constrained to `organizer`, `checker`, `participant`
- `is_active` boolean
- `created_at` UTC timestamp

**Event**
- `id`
- `name`
- `description`
- `venue` (optional; do not store a participant's home address)
- `starts_at`, `ends_at`
- `status` such as `draft`, `published`, `completed`, `cancelled`
- `created_by` → User
- `created_at`, `updated_at`

**Session**
- `id`
- `event_id` → Event
- `title`
- `starts_at`, `ends_at`
- `capacity` integer greater than zero
- `status` such as `scheduled`, `open`, `closed`, `cancelled`
- `created_at`, `updated_at`

**Participant**
- `id`
- `user_id` → User (nullable only if the chosen design supports non-login participants)
- `participant_code` unique
- `display_name`
- `created_at`

**Checkin**
- `id`
- `session_id` → Session
- `participant_id` → Participant
- `checked_in_by` → User
- `checked_in_at` UTC timestamp
- `status` such as `accepted` (or a clearly defined state model)
- Database unique constraint on (`session_id`, `participant_id`)

**CheckinToken**
- `id`
- `participant_id` → Participant
- `token_hash` or unique opaque token value
- `expires_at`
- `revoked_at` nullable
- `created_at`

**AuditEntry**
- `id`
- `actor_user_id` → User, nullable only for system actions
- `action`
- `target_type`
- `target_id`
- `result` (`accepted`, `rejected`, `failed`)
- `old_state` and `new_state` as JSON/text where useful
- `created_at`
- `reason` (safe, non-sensitive explanation)

For a 4–5 hour build, a participant code can serve as the short-lived check-in credential if it is generated with an expiry and can be revoked. Do not treat a permanent participant ID as a secure token. Store a hash for bearer-style tokens where practical.

### 3.4 Key business logic: check-in transaction

Implement the check-in operation in one service function. Do not duplicate this logic across route handlers.

Pseudo-workflow:

1. Require authenticated `checker` or `organizer`.
2. Validate request fields and normalize the submitted code.
3. Find the participant/token.
4. Reject if unknown, expired, revoked or inactive.
5. Find the session; reject if missing, cancelled, not open, or outside the chosen allowed check-in window.
6. Begin a database transaction.
7. Check whether the participant is already checked into this session.
8. Check current accepted check-ins against capacity.
9. Insert one check-in record.
10. Insert an audit entry for the accepted action.
11. Commit.
12. On unique-constraint conflict, rollback and return a clear duplicate response; do not increment counts separately.
13. On any failure, rollback and record a safe failure/rejection audit entry where possible.

**Important:** the count must be calculated from accepted `Checkin` rows. Never maintain a separately incremented attendance counter as the source of truth. The unique database constraint is essential because two requests can arrive at nearly the same time.

For SQLite, configure foreign-key enforcement. Use transactions and handle `IntegrityError`. Explain SQLite's write-lock behavior in the README; the academic demo should show that simultaneous duplicate submissions result in one stored check-in. Do not claim high-scale distributed concurrency.

### 3.5 Authorization matrix

| Action | Participant | Checker | Organizer |
|---|---:|---:|---:|
| View own profile/code | Yes | No | Yes |
| View published sessions | Yes | Yes | Yes |
| Check in a participant | No | Yes | Yes |
| View live attendance summary | No / own status only | Yes | Yes |
| Create/edit events and sessions | No | No | Yes |
| Add/manage participants | No | Limited lookup only | Yes |
| View audit history | No | Own actions / limited | Yes |
| Manage users/roles | No | No | Seed/admin-only |

Apply authorization on the server for every protected route and API endpoint. Hiding a button is not authorization.

### 3.6 Pages

1. `/login` — role-aware login.
2. `/logout` — POST logout.
3. `/organizer/dashboard` — event/session overview and live totals.
4. `/organizer/events` — list/create/edit events.
5. `/organizer/sessions/<id>` — session details, capacity and participant management.
6. `/checker/dashboard` — choose an open session and submit participant code.
7. `/participant/dashboard` — own code, available sessions and own check-in status.
8. `/api/sessions/<id>/summary` — authorized JSON summary for polling.
9. `/organizer/audit` — audit table with filters.

Use POST for state-changing actions. GET must not mutate state.

### 3.7 Live update

Use polling for the timeboxed MVP:
- Browser requests the session summary every 3–5 seconds.
- API returns counts derived from the database, latest check-ins and a server timestamp.
- Update only the relevant dashboard region; do not reload the entire page.
- Show `Last updated: ...`.
- If requests fail, show `Connection interrupted — retrying` and mark the displayed data stale.
- On recovery, refresh the summary and clear the stale indicator.
- The API must check permissions and validate the session ID.

Example response shape (illustrative; adapt to the implementation):

```json
{
  "session_id": 1,
  "capacity": 40,
  "checked_in": 12,
  "remaining": 28,
  "last_updated": "2026-12-17T14:30:00Z",
  "latest_checkins": []
}
```

### 3.8 UI guidance

Build a clean, responsive, student-project dashboard:
- Clear EventSync branding and page title.
- Navigation appropriate to the logged-in role.
- Summary cards for capacity, checked-in and remaining seats.
- Session filter/search.
- Check-in form with visible success/error feedback.
- Recent check-in list with timestamps.
- Empty state, permission-denied state, validation state and stale/disconnected state.
- Accessible labels, keyboard-friendly forms and readable contrast.

Do not spend the timebox on elaborate animations or complex charting.

---

## 4. Acceptance criteria

The implementation is acceptable only if these can be demonstrated.

**AC-01 — Valid check-in:** An authorized checker submits a valid, unexpired participant code for an open session with available seats. The server stores exactly one check-in and displays success.

**AC-02 — Duplicate protection:** The same participant is submitted again for the same session, including from a second browser. The second attempt is rejected as a duplicate and the attendance count remains unchanged.

**AC-03 — Capacity enforcement:** When accepted check-ins equal session capacity, another participant cannot be checked in. The stored count never exceeds capacity.

**AC-04 — Token validation:** Unknown, expired and revoked codes are rejected with clear messages and no check-in row is created.

**AC-05 — Session validation:** A closed, cancelled or otherwise ineligible session rejects new check-ins.

**AC-06 — Role enforcement:** A participant cannot call checker or organizer write endpoints directly. The server returns an appropriate 403 or redirects to an access-denied page.

**AC-07 — Live freshness:** After a successful check-in in Browser A, Browser B's dashboard reflects the new count on the next polling cycle and displays a recent update timestamp.

**AC-08 — Auditability:** Accepted and rejected check-in attempts have an audit record identifying actor, time, action, target and result without storing passwords or raw secrets.

**AC-09 — Reproducibility:** A new developer can follow the README to install, initialize, seed, run and test the application.

---

## 5. Test plan

Automate as many as possible. Use an isolated temporary test database.

| Test | Expected result |
|---|---|
| Correct login | User is authenticated |
| Incorrect password | Login rejected |
| Inactive user login | Login rejected |
| Participant opens organizer URL | Denied |
| Checker opens organizer edit URL | Denied |
| Valid code + open session + free capacity | One check-in accepted |
| Same code submitted twice | Second attempt rejected; count remains one |
| Expired token | Rejected; no check-in |
| Revoked token | Rejected; no check-in |
| Unknown code | Rejected; no check-in |
| Closed/cancelled session | Rejected |
| Full session | Rejected |
| Invalid/missing input | Validation error |
| Summary endpoint | Accurate database-derived count |
| Unauthorized summary endpoint | Denied |
| Audit after accepted attempt | Accepted entry exists |
| Audit after rejected attempt | Rejected entry exists |
| Two simultaneous duplicate requests | At most one check-in row |
| Polling endpoint unavailable | UI displays stale/disconnected state |

Manual two-browser demonstration:
1. Open the checker/dashboard in two separate browsers or private windows.
2. Sign in with two checker accounts (or one checker and one organizer).
3. Keep the same session summary visible in both.
4. Submit the same participant code from both browsers as close together as possible.
5. Show one accepted response and one duplicate/rejected response.
6. Verify the stored unique check-in count is one.
7. Perform another valid check-in and show the other dashboard updates within the polling interval.
8. Stop/restart the server or temporarily interrupt the network to demonstrate stale/disconnected handling.

---

## 6. Demo seed data

Use clearly labelled synthetic data. Suggested seed set:
- 1 organizer account.
- 2 checker accounts.
- 3 participant accounts with synthetic names.
- 1 published event.
- 2 sessions: one open with capacity 3; one scheduled/closed.
- Participant codes with different states: valid, expired and revoked.

Demo credentials must be documented in the local README and must be development-only. Force users to change passwords before any real deployment, or explicitly state that seeded credentials are for local demonstration only. Do not reuse personal passwords.

Suggested local demo accounts (change if needed):
- `organizer_demo`
- `checker_demo`
- `checker_two`
- `participant_demo_01`
- `participant_demo_02`
- `participant_demo_03`

Use generated development passwords and clearly print them once during seeding, or document fixed demo-only passwords in README with a warning. Never use these credentials in a deployed environment.

---

## 7. Setup and run requirements

The agent should generate exact commands for the user's operating system after inspecting the environment. Typical Windows PowerShell flow:

```powershell
py -m venv .venv
.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
python seed.py
python run.py
```

Typical macOS/Linux flow:

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python seed.py
python run.py
```

Then open the local URL printed by Flask (normally `http://127.0.0.1:5000`).

Include:
- supported Python version;
- exact install/run/test commands;
- database initialization/reset instructions;
- demo login accounts;
- known limitations;
- how to create a fresh database;
- how to run tests;
- note that Flask debug mode is for local development only.

---

## 8. Required project documentation and evidence

Create or update these deliverables after the application works:

- `README.md` — setup, run, seed, tests, demo accounts, features and limitations.
- `docs/architecture.md` — application architecture and request flow.
- `docs/erd.md` or `docs/erd.png` — database entity relationship diagram.
- `docs/permission-matrix.md` — role permissions.
- `docs/test-results.md` — test cases, actual results and screenshots/evidence checklist.
- `docs/demo-script.md` — exact 3–5 minute demonstration sequence.
- `docs/viva-questions.md` — likely questions with concise answers.
- `docs/final-report-outline.md` — mapped to the SRS report requirements.

Do not fabricate screenshots, test outcomes, mentor approval, Git history or execution evidence. Mark evidence as `TO CAPTURE` until the user actually captures it.

---

## 9. Development phases and user-controlled prompts

The agent must remain idle until one of these prompts is given.

### Prompt 0 — Inspect only (no implementation)

```text
READ the EventSync MASTER_DEVELOPMENT.md completely. Stay in IDLE mode.
Do not create or modify files yet. Inspect the current workspace and report:
1. detected language/framework and existing files,
2. whether this is a new or existing project,
3. Python version and relevant installed dependencies,
4. missing prerequisites,
5. proposed implementation plan mapped to the SRS,
6. any assumptions that need my approval.
Do not install packages or execute destructive commands. Wait for my next instruction.
```

### Prompt 1 — Phase 1: Foundation

```text
START PHASE 1 ONLY: Build the minimal Flask project foundation for EventSync.
First confirm the workspace and preserve existing files. Create the app structure,
configuration, extensions, database models/schema, requirements, .env.example,
.gitignore and run entry point. Add database initialization and synthetic seed data.
Do not build the full UI or check-in workflow yet. Run basic startup/schema checks.
Report every file changed, commands run, test results and remaining issues.
Stop and wait for my approval.
```

### Prompt 2 — Phase 2: Authentication and roles

```text
START PHASE 2 ONLY: Implement login/logout, password hashing, secure session settings,
CSRF protection and server-side role authorization for organizer, checker and participant.
Add tests proving unauthorized roles cannot access protected routes. Keep the UI simple.
Run the tests and stop. Do not proceed to Phase 3 without my instruction.
```

### Prompt 3 — Phase 3: Core management

```text
START PHASE 3 ONLY: Implement organizer event/session management and participant
management using the agreed schema. Add server-side validation, capacity constraints,
search/filter and useful empty/error states. Add tests for create/read/update and role
permissions. Do not implement check-in yet. Run tests and stop for approval.
```

### Prompt 4 — Phase 4: Check-in engine

```text
START PHASE 4 ONLY: Implement the check-in service and checker UI. Validate participant
code, expiry, revocation, session status and capacity. Enforce one check-in per participant
per session with a database unique constraint and transaction-safe error handling.
Write accepted/rejected audit entries. Add tests for valid, duplicate, expired, revoked,
unknown, closed-session and full-capacity cases. Do not implement live polling yet.
Run tests and stop.
```

### Prompt 5 — Phase 5: Live dashboard

```text
START PHASE 5 ONLY: Implement the authorized session-summary JSON endpoint and
3–5-second browser polling. Derive counts from persisted check-in records. Display
capacity, checked-in, remaining, latest check-ins, last-updated timestamp and a clear
stale/disconnected state. Verify that a check-in in one browser updates another browser.
Add endpoint tests. Stop after reporting results.
```

### Prompt 6 — Phase 6: Final QA

```text
START PHASE 6 ONLY: Run the complete test suite and inspect the project against every
FR-01 through FR-08 requirement and AC-01 through AC-09 acceptance criterion.
Fix defects that are within scope; do not add unrelated features. Perform or guide the
two-browser duplicate/concurrency demonstration. Report passed/failed/not-tested items
honestly. Do not claim manual tests were run unless they were.
```

### Prompt 7 — Phase 7: Submission package

```text
START PHASE 7 ONLY: Prepare README and the SRS-aligned submission documentation:
architecture, ERD, permission matrix, test results, demo script, viva questions and
final report outline. Use actual implemented behavior and test evidence only.
Clearly label missing screenshots or manual evidence as TO CAPTURE. Stop when complete.
```

### Prompt 8 — Fix a specific issue

```text
FIX ONLY THIS ISSUE: [paste error or describe behavior].
First reproduce or inspect the issue, identify the root cause, and explain the smallest
safe fix. Modify only relevant files, add/update a regression test, run that test, and
report the result. Do not proceed to other phases or refactor unrelated code.
```

### Prompt 9 — Mentor change request

```text
MENTOR CHANGE REQUEST: [paste the new requirement].
Do not implement immediately. First identify affected requirements, models, routes,
permissions, UI, tests and documentation. Explain risks and the smallest compliant
change. Wait for my approval before editing. After approval, implement only the agreed
change and run relevant regression tests.
```

### Prompt 10 — Explain for viva

```text
VIVA MODE ONLY: Do not modify code. Explain the current implementation in simple
student-friendly language: architecture, Flask request flow, models and relationships,
role authorization, check-in validation, duplicate/concurrency protection, polling,
audit trail and tests. Give likely mentor questions and answers based on the actual code.
Clearly distinguish implemented features from planned or incomplete features.
```

---

## 10. Agent response format after every phase

Use this exact report structure:

```text
PHASE:
STATUS: COMPLETE / PARTIAL / BLOCKED

SRS REQUIREMENTS ADDRESSED:
- ...

FILES CREATED:
- ...

FILES MODIFIED:
- ...

COMMANDS EXECUTED:
- ...

TESTS:
- Passed:
- Failed:
- Not run:

MANUAL VERIFICATION:
- Verified:
- Not verified:

KNOWN ISSUES / RISKS:
- ...

NEXT RECOMMENDED PROMPT:
- ...

WAITING FOR USER APPROVAL.
```

Do not automatically execute the next prompt.

---

## 11. Technical quality guardrails

- Use application factory and Blueprints if they fit the project; avoid needless abstraction.
- Keep business rules in service functions, not scattered across templates/routes.
- Use SQLAlchemy parameterized ORM operations; never concatenate user input into SQL.
- Validate all input on the server.
- Hash passwords with Werkzeug; never store plaintext passwords.
- Use CSRF protection on state-changing forms.
- Set secure cookie flags appropriately for the environment; document local HTTP limitations.
- Use a secret key from environment configuration; provide only a placeholder in `.env.example`.
- Keep debug mode local-only.
- Enforce foreign keys and unique constraints in the database.
- Use UTC timestamps internally; format them clearly in the UI.
- Escape user-generated text through template defaults; do not mark arbitrary input as safe HTML.
- Do not expose stack traces, secret keys, password hashes or raw tokens in user-facing errors.
- Keep audit logs free of credentials and unnecessary personal information.
- Make seed operations repeatable and safe; avoid creating duplicate demo records on every run.
- Keep the app runnable without cloud services or paid APIs.
- Do not add a frontend framework unless the existing project already uses one and there is a clear reason to retain it.

---

## 12. Final priority order

When trade-offs are necessary, follow this order:

1. Correct check-in rules and database integrity.
2. Server-side authentication and role authorization.
3. Capacity and duplicate/concurrency protection.
4. Accurate live summary and stale/disconnected behavior.
5. Audit trail.
6. Reproducible tests, seed data and README.
7. Usable, clean UI.
8. Optional polish.

**The goal is a small, complete and defensible EventSync application that the student understands and can demonstrate—not a large application generated without verification.**

---

## 13. Initial agent instruction

When this document is loaded, your only permitted first action is:

> Confirm that you have read the EventSync specification, summarize the required application and the 4–5 hour phase plan in a few bullet points, state that you are in IDLE mode, and ask the user which prompt/phase to execute. Do not start coding.
