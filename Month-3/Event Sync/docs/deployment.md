# EventSync — Production Deployment Guide

Target platform: **Render** (Free/Starter Web Service) with a Linux runtime.
The same `wsgi.py` entry point works on any Gunicorn-capable host.

> Status: preparation only. Nothing in this document has been deployed, and no
> cloud resources have been created. Commands below are the verified, exact
> steps to use when deployment is authorized.

---

## 1. Configuration modes

EventSync selects its configuration from the `EVENTSYNC_ENV` environment
variable:

| Mode | Value | Behavior |
|---|---|---|
| Local development | `development` (default) | Flask debug server via `run.py`, permissive local cookies |
| Automated testing | `testing` | pytest fixtures; isolated temp databases |
| Production | `production` | `wsgi.py` + Gunicorn; hardened cookies; strict env validation |

Production **fails fast** (exit code 1, no partial startup) when:

- `SECRET_KEY` is missing or shorter than 32 characters, or
- `DATABASE_URL` is missing.

No development secret or implicit database path is ever substituted.

## 2. Required environment variables (production)

| Variable | Required | Example / notes |
|---|---|---|
| `EVENTSYNC_ENV` | yes | `production` |
| `SECRET_KEY` | yes | ≥ 32 random characters, e.g. `python -c "import secrets; print(secrets.token_urlsafe(48))"` |
| `DATABASE_URL` | yes | Persistent SQLite URI, e.g. `sqlite:////var/data/eventsync.db` (absolute path on the persistent disk). On Render Free (ephemeral), `sqlite:////tmp/eventsync.db` keeps the demo usable until restart — see §9. |
| `EVENTSYNC_ORGANIZER_USERNAME` | optional | First organizer login (default `organizer`); only used by `provision_organizer.py` |
| `EVENTSYNC_ORGANIZER_PASSWORD` | for provisioning | ≥ 12 characters; supplied once via the host's secret env UI; never logged or committed |
| `EVENTSYNC_REVIEW_DEMO` | for review demo only | Must equal `enable`; without it `provision_review_demo.py` refuses to run (§9) |
| `EVENTSYNC_REVIEW_DEMO_PASSWORD` | for review demo only | ≥ 12 characters; the shared password for all synthetic review accounts; stored only in the host's secret env UI, never logged or committed |

Never place real values in `.env`, source control, or issue trackers. Render
stores them as encrypted secret environment variables.

## 3. Render service settings

| Setting | Value |
|---|---|
| Runtime | Python 3 (3.10+, verified on 3.13) |
| Build command | `pip install -r requirements.txt` |
| Start command (with review demo) | `python provision_review_demo.py && gunicorn "wsgi:app" --bind 0.0.0.0:$PORT --workers 2 --threads 4 --timeout 60 --access-logfile -` |
| Start command (no review demo) | `gunicorn "wsgi:app" --bind 0.0.0.0:$PORT --workers 2 --threads 4 --timeout 60 --access-logfile -` |
| Health check path | `/healthz` (returns `{"status":"ok","service":"eventsync"}` with HTTP 200) |
| Environment | Secret env vars from §2 (plus §9 review-demo vars when enabled) |

Notes:

- `wsgi.py` defaults `EVENTSYNC_ENV` to `production`; with the env vars set it
  uses `ProductionConfig` (debug off, testing off, `SESSION_COOKIE_SECURE`,
  `SESSION_COOKIE_HTTPONLY`, `SESSION_COOKIE_SAMESITE=Lax`, CSRF on).
- Gunicorn is Linux-only; the local Windows dev flow uses `run.py` (see README).
- Do **not** run `run.py` or the Flask dev server as the public entry point.

## 4. Persistent database storage (SQLite)

Render's filesystem is **ephemeral** — a SQLite file on the default disk is
lost on every deploy/restart. Two supported options:

1. **Persistent Disk (recommended for this project):** attach a Render
   Persistent Disk (e.g. mount path `/var/data`), then set
   `DATABASE_URL=sqlite:////var/data/eventsync.db`. The disk survives
   deploys; the database file is yours to back up.
2. **External database:** out of scope for this phase (SQLite retained by
   design; see limitations below).

### Initialization (once, after first deploy)

Run in the Render shell (or any one-off process with the same env):

```bash
python init_db.py          # creates schema only; never seeds, never drops
python provision_organizer.py   # creates the first organizer from env credentials
```

`init_db.py` is idempotent and additive (`db.create_all()`); it never resets
or deletes an existing database. `provision_organizer.py` never overwrites an
existing account and never prints the password.

### Backups and restoration

- **Backup:** copy the SQLite file (stop writes first, or use
  `sqlite3 eventsync.db ".backup backup.db"` for a hot copy). On Render,
  download the persistent-disk file or script periodic copies to object
  storage.
- **Restore:** stop the service, replace the database file at
  `DATABASE_URL`'s path with the backup, restart. Verify with
  `/healthz` and the smoke checklist (§7).
- **Recommended cadence:** daily during active events; always before a
  deploy that touches the database.

### Single-instance and concurrency limitations (must be documented)

- SQLite is a **single-file, single-writer** database. `BEGIN IMMEDIATE` +
  unique constraints make concurrent check-ins safe at demo scale, but this
  is **not** a high-scale distributed system.
- Run **one service instance**. Multiple Render service instances or
  horizontal scaling with a shared file DB is unsupported (no reliable shared
  locking across hosts).
- Gunicorn workers serialize writes through SQLite's lock; under heavy write
  contention some requests may see `database is locked` and should retry.
  For real multi-region scale, migrate to PostgreSQL (explicitly out of scope
  for this phase).

## 5. HTTPS

Render terminates TLS automatically for `*.onrender.com` and custom domains.
With `SESSION_COOKIE_SECURE=True`, session cookies are only sent over HTTPS —
so the service **must** be served over HTTPS (Render does this by default).
Force HTTPS if using a custom domain via Render's redirect setting.

## 6. Rollback procedure

1. Identify the last known-good commit on `feature/ui-ux-redesign` (or the
   release branch) — e.g. via `git log --oneline`.
2. In Render: **Manual Deploy → Deploy to previous commit** (or point the
   service at the earlier commit/branch).
3. If the rollback crosses a schema change: restore the database backup taken
   before the failed deploy (§4) — schema changes in this project are
   additive (`create_all`), so old code generally reads new schemas safely,
   but a backup removes doubt.
4. Re-run the smoke checklist (§7).

## 7. Post-deployment smoke test checklist

1. `GET /healthz` → 200 `{"status":"ok","service":"eventsync"}`.
2. `GET /` → landing page renders (dark theme).
3. `GET /auth/login` → login form renders; CSRF token present in HTML.
4. Log in with the provisioned organizer → organizer dashboard loads.
5. Create a test event + session; open the session; check in a synthetic
   participant via a checker account; confirm the count updates via polling.
6. Confirm duplicate check-in is rejected; confirm audit entries appear.
7. Confirm HTTPS only (no plain-HTTP session cookie leakage) and that a
   forced server error returns the branded 500 page with **no traceback**.
8. Verify the database file still exists on the persistent disk after a
   restart (Render: restart the service, re-check counts).

## 8. Verified pre-deployment status (this repository)

- 61/61 automated tests pass (44 baseline + 12 hardening + 5 review-demo tests).
- `pip-audit`: no known vulnerabilities in the installed dependency set.
- Production startup without required env vars fails safely (exit 1).
- Demo seeding (`seed.py`, `--demo-refresh`) is refused when
  `EVENTSYNC_ENV=production`.
- Local development and isolated demonstration flows unaffected.

## 9. Review demo provisioning (explicitly enabled)

`seed.py` stays blocked in production. For the online internship review,
`provision_review_demo.py` provisions a synthetic, idempotent fixture and is
the **only** production-path seeding mechanism. It refuses to run unless
`EVENTSYNC_REVIEW_DEMO=enable` is set, and reads all demo passwords from
`EVENTSYNC_REVIEW_DEMO_PASSWORD` (≥ 12 chars) — passwords are never printed,
logged, or committed.

### Render setup

1. Environment (secret env vars): `EVENTSYNC_REVIEW_DEMO=enable` and
   `EVENTSYNC_REVIEW_DEMO_PASSWORD=<strong secret>`.
2. Start command:
   `python provision_review_demo.py && gunicorn "wsgi:app" --bind 0.0.0.0:$PORT --workers 2 --threads 4 --timeout 60 --access-logfile -`
3. Deploy/restart. Because Render Free's filesystem is ephemeral, the script
   re-runs on every start and recreates the full fixture (schema included,
   via additive `db.create_all()`) in the empty database. Against a
   persistent database it is a no-op for existing rows — it never deletes,
   resets, overwrites, or re-passwords anything.

### Provisioned scenario (synthetic data only)

- Event: **Review Demo Workshop 2026** (published)
- Open session: **Intro to Python**, capacity 3, with 2 accepted check-ins
  (Alice + Bob) → **exactly 1 seat remaining**
- Closed session: **Advanced Python** (rejects check-ins)

| Role | Username | Password | Notes |
|---|---|---|---|
| Organizer | `review_organizer` | `EVENTSYNC_REVIEW_DEMO_PASSWORD` | Full workspace + Participants directory |
| Checker | `review_checker` | `EVENTSYNC_REVIEW_DEMO_PASSWORD` | Check-in terminal |
| Participant | `review_participant_01` | same | Alice Johnson — code `RVWDUP01`, valid + **already checked in** (duplicate demo) |
| Participant | `review_participant_02` | same | Bob Smith — code `RVWEXP01`, **expired** token |
| Participant | `review_participant_03` | same | Charlie Brown — code `RVWREV01`, **revoked** token |
| Participant | `review_participant_04` | same | Dana Patel — code `RVWNEW01`, valid, unused (fills the last seat) |
| Participant | `review_participant_05` | same | Eli Rivera — code `RVWCAP01`, valid, unused (capacity rejection) |

Demo codes are synthetic and fixed so the script is idempotent; an invented
code (e.g. `NOPE0000`) demonstrates the unknown-code rejection.

### Retrieving participant codes

- Organizer login → **Participants** (`/organizer/participants`) lists every
  code with its token state (valid/expired/revoked).
- Each participant login shows their own code on the digital pass.
- Re-running `python provision_review_demo.py` in the Render shell (idempotent)
  prints the full username/code summary again. Passwords are never printed.

### Review demonstration sequence (≈4 minutes)

1. Sign in as `review_checker` → **Intro to Python** terminal (2/3, 1 seat left).
2. Submit `RVWNEW01` (Dana) → **accepted**, count 3/3, full-session notice;
   the second browser/dashboard updates via 4s polling.
3. Submit `RVWCAP01` (Eli) → **capacity rejection**; count stays 3/3.
4. Submit `RVWDUP01` (Alice) → **duplicate blocked**; `RVWEXP01` → **expired**;
   `RVWREV01` → **revoked**; `NOPE0000` → **unknown code**. Counts never change.
5. Sign in as `review_organizer` → session detail → **Close session**
   (confirmation dialog) → checker terminal locks; **Reopen session** restores it.
6. **Audit log** shows every accepted/rejected attempt with actor, time and safe reason.

### Production login page

In production the login page hides the local demo-credential note, the
`seed.py` footer and the demo username placeholder (`SHOW_DEMO_HINTS=False`),
so reviewers never see misleading local credentials. Development/testing keeps
the hints.
