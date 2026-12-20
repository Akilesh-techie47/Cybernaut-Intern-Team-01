# EventSync — Permission Matrix

## Role-Based Access Control

Server-side authorization is enforced on every protected route and API endpoint. Hiding a navigation link or button is not authorization — decorators validate the session user's role before any handler or state change runs.

| Action / Capability | Participant | Checker | Organizer |
|---|---:|---:|---:|
| View public landing / login / denied page | ✅ | ✅ | ✅ |
| Log in / log out (POST, CSRF) | ✅ | ✅ | ✅ |
| View published events / sessions | ✅ (own workspace) | ✅ (open sessions) | ✅ (all) |
| View own participant code & pass | ✅ | ❌ | ✅ (participants directory, read-only) |
| Submit a check-in (`/checker/checkin`) | ❌ | ✅ | ❌ |
| View live attendance summary / polling card | ❌ (own history only) | ✅ | ✅ |
| Create / edit events and toggle published↔cancelled | ❌ | ❌ | ✅ |
| Create / edit sessions and set capacity | ❌ | ❌ | ✅ |
| Change session lifecycle status | ❌ | ❌ | ✅ (owned event only; CSRF-protected POST) |
| Search/filter participants directory | ❌ | ❌ | ✅ (read-only) |
| View audit history / filter audit entries | ❌ | ❌ | ✅ |
| Manage users / roles | ❌ | ❌ | ❌ (no UI; seeded accounts only) |

Notes based on the current implementation:

- **Organizer cannot open checker routes** (`/checker/`, `/checker/session/<id>`, `POST /checker/checkin`): the existing checker role decorator restricts them to `checker`. Organizers view live attendance via `/organizer/sessions/<id>`, `/organizer/` and the summary API.
- **Participants** use `/participant/` and `/participant/code`; they cannot access organizer or checker pages or the summary API.
- **Participant management** is a read-only searchable directory at `/organizer/participants` (seeded participants and codes); there are no participant create/edit/delete routes.

## Per-Route Authorization Summary

| Route / Endpoint | Required Role | Denied Behavior |
|---|---|---|
| `GET /` | any (public) | — |
| `GET/POST /auth/login` | any (including unauthenticated) | shows form + generic invalid-credentials flash on failure |
| `POST /auth/logout` | authenticated | redirected to login; GET not allowed (405) |
| `GET /auth/denied` | any | access-denied page |
| `GET /organizer/`, `/organizer/dashboard` | `organizer` | redirect to `/auth/denied` |
| `GET /organizer/events`, `/organizer/events/new`, `/organizer/events/<id>`, `/organizer/events/<id>/edit` | `organizer` | redirect to `/auth/denied` |
| `POST /organizer/events/new`, `/organizer/events/<id>/edit`, `/organizer/events/<id>/toggle`, `/organizer/events/<id>/sessions/new`, `/organizer/sessions/<id>/edit`, `/organizer/sessions/<id>/status` | `organizer` + CSRF | redirect to `/auth/denied` / CSRF 400 |
| `GET /organizer/sessions/<id>`, `/organizer/participants`, `/organizer/audit` | `organizer` | redirect to `/auth/denied` |
| `GET /checker/`, `/checker/dashboard`, `/checker/session/<id>` | `checker` | redirect to `/auth/denied` |
| `POST /checker/checkin` | `checker` + CSRF | redirect to `/auth/denied` / CSRF 400 |
| `GET /participant/`, `/participant/dashboard`, `/participant/code` | `participant` | redirect to `/auth/denied` |
| `GET /api/sessions/<id>/summary` | `organizer` or `checker` | JSON `403` for logged-in other roles; unknown session JSON `404` |
| Any unmatched `/api/*` | — | JSON `404 {"error": "Resource not found"}` |
| Any other unmatched route | — | HTML 404 page |

Unauthenticated requests to protected pages are redirected to `/auth/login` by Flask-Login.

## Authorization Implementation

- **Decorators**: `organizer_required` (`app/organizer/__init__.py`), `checker_required` (`app/checker/__init__.py`), `participant_required` (`app/participant/__init__.py`), `organizer_or_checker_required` (`app/api/__init__.py`).
- **Logic**: compares `current_user.role` against allowed roles; mismatch redirects to `auth.denied` for HTML routes or returns JSON `403 Forbidden` for the summary API.
- **All state-changing routes use POST** with Flask-WTF CSRF tokens (`WTF_CSRF_ENABLED = True` by default; only test fixtures that explicitly disable it do so, and dedicated CSRF tests run with it enabled).
- **Server-side validation**: every form route validates required fields, positive capacity, chronological order, uniqueness and ownership/role rules before committing; HTML5/JS hints are convenience only.
- **Session lifecycle**: `app/services/session_service.py` validates allowed transitions and event ownership, records accepted/rejected audit entries, and preserves historical check-ins. Cancelled sessions are terminal; closed sessions may be reopened when still eligible.
- **Role storage**: `User.role` string validated in the model/seed as `'organizer'`, `'checker'` or `'participant'`.
- **Rate/scope note**: organizer and checker decorators are applied after Flask-Login's `@login_required`, so unauthenticated users are redirected rather than shown an error.

## UI State (Role-Aware)

- Sidebar navigation shows only links the current role can use; still, every route enforces authorization on the server.
- Denied browser navigation renders `templates/auth/denied.html` with a link back to the user's own workspace; denied API calls return JSON.
- Empty states are rendered for no matching events/participants/audit entries, no check-ins yet, and participant users without a linked participant row.
