# EventSync — Dark UI/UX Transformation (Phase 8)

This document records the visual redesign delivered on branch `feature/ui-ux-redesign` without changing the Flask backend contract, database integrity rules, role authorization, CSRF protection, check-in service or polling API shape (additive JSON fields only).

## Design Direction

- Dark-first "futuristic operations console" for organizer/checker workspaces and an editorial product landing page for the public entry point.
- No frontend framework, bundler, npm dependency or online asset: everything is local CSS/JS/SVG served from `app/static/`.
- Real data only: stat cards, charts, progress rings/bars, activity feeds and audit tables are rendered from persisted records. The landing page product preview is explicitly marked as illustrative sample data.

### Design tokens (`app/static/css/base.css`)

| Token | Value |
|---|---|
| `--bg` / `--bg-2` | `#080B14` / `#0B1120` |
| `--surface` / `--surface-2` | `#111827` / `#1A2035` |
| `--primary` / `--primary-2` | `#8B5CF6` / `#A78BFA` |
| `--cyan` | `#22D3EE` |
| `--success` / `--danger` / `--warning` | `#34D399` / `#F43F5E` / `#F59E0B` |
| `--text` / `--text-2` / `--text-3` | `#F1F5F9` / `#94A3B8` (muted) / further muted |
| `--border` | `#26334A` |
| Display / body / mono | Space Grotesk / Inter / JetBrains Mono with system fallbacks |

Light theme overrides the same tokens under `[data-theme="light"]`.

## Pages and Templates

Active templates live in the project-root `templates/` folder (`create_app()` configures `template_folder='../templates'`).

| Page | Route | Template |
|---|---|---|
| Landing | `GET /` | `templates/landing.html` |
| Login | `GET/POST /auth/login` | `templates/auth/login.html` |
| Access denied | `GET /auth/denied` | `templates/auth/denied.html` |
| 404 | unmatched routes | `templates/errors/404.html` (JSON for `/api/*`) |
| Organizer dashboard | `GET /organizer/` | `templates/organizer/dashboard.html` |
| Events list | `GET /organizer/events` | `templates/organizer/events.html` |
| New / edit event | `GET/POST /organizer/events/new`, `/organizer/events/<id>/edit` | `new_event.html`, `edit_event.html` |
| Event detail | `GET /organizer/events/<id>` | `event_detail.html` |
| New / edit session | `GET/POST /organizer/events/<id>/sessions/new`, `/organizer/sessions/<id>/edit` | `new_session.html`, `edit_session.html` |
| Session detail | `GET /organizer/sessions/<id>` | `session_detail.html` |
| Participants directory | `GET /organizer/participants` | `participants.html` |
| Audit log | `GET /organizer/audit` | `audit.html` |
| Checker dashboard | `GET /checker/` | `templates/checker/dashboard.html` |
| Checker terminal | `GET /checker/session/<id>` | `templates/checker/session_detail.html` |
| Participant workspace | `GET /participant/` | `templates/participant/dashboard.html` |
| Participant access code | `GET /participant/code` | `templates/participant/code.html` |

Shared partials/components:

- `templates/base.html` — document shell, favicon `/static/favicon.svg`, theme pre-paint script, flash toasts, global confirm `<dialog>`.
- `templates/layouts/dashboard.html` — workspace shell (sidebar, topbar, profile dropdown, logout form).
- `templates/partials/_sidebar.html` — role-aware navigation and sidebar footer.
- `templates/partials/_flash.html` — flash messages rendered as dismissible toast cards.
- `templates/_sprite.html` — inline SVG symbol sprite (`i-*` icons, gradients).
- `templates/_macros.html` — `icon`, `csrf_field`, `ring`, status badges, `progress`, `empty_state`.

Legacy files under `app/templates/` are not loaded by the application and were left untouched.

## Client-side Behaviours (`app/static/js/eventsync.js`)

Vanilla JS, progressive enhancement, no inline scripts except the tiny theme pre-paint snippet in `base.html`.

| Feature | Hook(s) | Behaviour |
|---|---|---|
| Theme toggle | `[data-theme-toggle]`, `data-theme` on `<html>` | Toggles dark/light, updates `aria-pressed`, persists in `localStorage` key `eventsync-theme`; dark default when unset. Pre-paint script prevents flash. |
| Sidebar collapse (desktop) / drawer (≤1024px) | `[data-sidebar-toggle]`, `[data-sidebar-open]`, `[data-sidebar-overlay]`, `[data-sidebar-close]` | Collapses sidebar on desktop and stores `eventsync-sidebar-collapsed`; opens off-canvas drawer with overlay on narrow screens; sets `aria-expanded` and `html.nav-open`. |
| Profile dropdown | `[data-dropdown-toggle]`, `#profile-menu` | Opens/closes with click, outside click and `Escape`; `aria-expanded` kept in sync. |
| Password visibility | `[data-password-toggle]` | Switches input `type` between `password` and `text` with accessible label/state. |
| Code input | `[data-uppercase]` | Uppercases typed values as a convenience; the server still validates the exact code. |
| Copy participant code | `[data-copy-target]`, `[data-copy-label]`, `#pass-code` | Uses `navigator.clipboard.writeText` with a `document.execCommand('copy')` selection fallback; shows copied/warning toast and temporary button label; does not fake success if both fail. |
| Toasts | `.toast`, `[data-toast-dismiss]` | Auto-dismiss with timer, manual dismiss button, cleanup after leaving animation. |
| Form submit guard | `data-loading-text` on forms | Prevents duplicate submissions while a POST is in flight by disabling the submit control and restoring on `pageshow`. |
| Confirm dialog | `form[data-confirm]` + `#confirm-dialog` | Uses native `<dialog>` modal when available (fallback `window.confirm`); sets title/message/detail, submits only on explicit confirm. |
| Live attendance polling | `[data-live-summary][data-session-id]` | Polls `/api/sessions/<id>/summary` every 4s (`data-interval`), updates count/capacity/remaining/percent/progress bar/ring dash-offset/latest list/timestamp/status pill; pauses when `document.hidden`; handles failures (see below). |

### Live polling states

| State | Trigger | UI |
|---|---|---|
| Live | Successful summary response | Green `Live` pill, timestamp `HH:MM:SS (local)`, banner hidden, updates applied in place |
| Stale — retrying | First or second failed poll | `Stale — retrying` pill, `.is-stale-data` added |
| Offline — retrying | Repeated network failure | `Offline — retrying` pill, banner visible: `Connection interrupted — retrying. Counts shown may be stale until the next successful refresh.`, last known counts retained |
| Recovered | Next successful poll | Stale class removed, banner hidden, counts/timestamp refreshed, `Live` pill restored |
| Unavailable | `401`, `403` or `404` response | `Unavailable` pill, specific banner text, polling stops to avoid hammering the server |

DOM hooks written by the poller: `[data-live-count]`, `[data-live-capacity]`, `[data-live-remaining]`, `[data-live-pct]`, `[data-live-progress]`, `[data-live-ring-value][data-circ]`, `[data-live-latest]`, `[data-live-updated]`, `[data-live-status]`, `[data-live-status-text]`, `[data-live-banner]`, `[data-live-banner-text]`, `[data-live-full]`.

### Accessibility and motion

- Landmarks (`header`, `nav`, `main`, `aside`, `footer`), skip link in the workspace, labelled inputs (`<label for>`), visible `:focus-visible` outlines.
- Toggles, dropdowns and dialogs expose `aria-expanded`, `aria-pressed`, `aria-controls`, `aria-current`, `aria-label` as appropriate.
- Decorative SVG sprite icons use `aria-hidden`; status text is present in the DOM, not colour-only.
- `@media (prefers-reduced-motion: reduce)` disables animations/transitions for orbs, particles, reveals, progress and toasts.
- No external fonts/scripts; icons are inline SVG so pages work offline.

## Backend Context Changes (presentation-only)

The redesign required view models to match the new templates. No business rule was moved into templates and no validator/authorization check was removed.

- `app/__init__.py` — template/static folder configuration, formatting filters (`fmt_dt`, `fmt_date`, `fmt_time`, `fmt_datetime_input`, `initials`), `current_year`/`project_name` globals, root landing route, HTML/JSON-aware 404 handler.
- `app/organizer/__init__.py` — dashboard/event/session/participant/audit view contexts, search and filter handling, reused existing CRUD routes. Fixed new-event date parsing so server-side validation messages are produced properly for invalid input.
- `app/checker/__init__.py` — terminal context, feedback code classification mapped from service reasons to banners (accepted, duplicate, expired, revoked, unknown, not-open/closed, capacity, invalid form).
- `app/participant/__init__.py` — pass/token-state context, available sessions, personal history, access-code page.
- `app/api/__init__.py` — additive `checkin_id` and `display_name` fields in `latest_checkins`; existing response fields unchanged.
- `seed.py` — participant login users (`participant_demo_01..03`, password = username), participant-to-user linking, and dynamic organizer id instead of hard-coded `1` for `created_by`/`checked_in_by` audit actors. Idempotent behaviour otherwise unchanged.
- `tests/test_phase4.py` — repaired pre-existing file corruption so the existing 19-test suite collects and passes; no assertions were weakened.

## Verification Performed

All commands were run from the project root on Windows PowerShell with `.venv\Scripts\python.exe`.

| Verification | Command / harness | Result |
|---|---|---|
| Automated tests | `.venv\Scripts\python.exe -m pytest tests/ -q` | **38 passed** (19 `test_phase2.py` + 19 `test_phase4.py`) |
| HTTP smoke on isolated DB copy | Test-client script copying `instance/eventsync.db` to a temp file, exercising public, organizer, checker, participant pages, CRUD, check-in outcomes, summary API, CSRF 400s, 404s, role denials | **136/136 checks passed** |
| Public headless Chrome checks | Chrome DevTools Protocol on `http://127.0.0.1:5000`: landing headline `Every event. In sync.`, CTAs `Launch Workspace` / `Explore Features`, sections, dark default, theme toggle/persist across reload, login `Sign In` fields, password visibility toggle, wrong-password flash, overflow at 1440/1024/768/390/360, no JS page errors | **All passed** (after `/favicon.svg` was linked to stop the browser's `/favicon.ico` 404 request) |
| Role pages headless Chrome checks | Organizer dashboard stats + live poll fill + dropdown + theme toggle + confirm dialog cancel; organizer events/new/detail/edit/session/new/edit/participants/audit; checker dashboard/terminal/closed session; participant pass/code/copy feedback/revoked state; mobile drawer open/close; overflow at 1440/1024/768/390/360; code input uppercase; no page JS errors | **All passed** |
| Polling failure/recovery in Chrome | CDP `Network.setBlockedURLs` on `/api/sessions/1/summary`: banner + offline pill + stale data class + retained count; unblock and wait: banner cleared, `Live` restored, timestamp advanced; no unexpected page errors | **All passed (7/7)** |
| Two-browser live check-in and capacity | Two headless Chrome instances on an isolated DB copy: Browser A (`checker_demo`) and Browser B (`checker_two`) both show 2/3; Browser B submits Dana's valid code → accepted, 3/3, full banner, Dana in latest list; Browser A polls to 3/3 and lists Dana with an updated timestamp without reload; Browser B submits Eli's valid code at full capacity → `Session at maximum capacity`; count stays 3 in both, Eli never appears | **All passed (13/13)** |
| Fresh-database seed | `seed.py` against a temporary empty SQLite DB: 5 participants, 8 users, 5 tokens, 2 accepted check-ins, 2 valid unused tokens (Dana/Eli) | Verified |
| Manual visual review | Screenshots inspected for landing dark/light, organizer dashboard dark/light, checker terminal, participant pass | Looked consistent; screenshots committed under `docs/evidence/screenshots/` |

Changed-file smoke details: all seeded routes returned 200, unknown page/API returned HTML/JSON 404, and POSTs without CSRF returned 400.

## Evidence Inventory (`docs/evidence/screenshots/` — committed)

Screenshots are in [`docs/evidence/screenshots/`](evidence/screenshots/):

- `01-landing-dark-1440.png`, `02-landing-dark-390.png`, `03-landing-light-1440.png`
- `04-login-dark-1440.png`, `05-login-dark-390.png`
- `06-organizer-dashboard-1440.png`, `06b-organizer-dashboard-viewport-1440.png`, `07-organizer-dashboard-light-1440.png`, `08-confirm-dialog-1440.png`
- `09-organizer-events-1440.png` through `17-organizer-audit-1440.png` (event/session forms, details, participants, audit)
- `18-organizer-dashboard-390.png`, `19-organizer-drawer-390.png`
- `20-checker-dashboard-1440.png`, `21-checker-terminal-1440.png` (captured during uppercase-input test showing `ABC123`), `22-checker-closed-session-1440.png`, `23-checker-terminal-390.png`
- `24-participant-dashboard-1440.png`, `25-participant-code-1440.png`, `26-participant-dashboard-390.png`
- `27-twobrowser-A-after-live-update-1440.png`, `28-twobrowser-B-after-accepted-and-capacity-1440.png`

`seed.py` was extended with two extra synthetic participants (`Dana Patel` / `participant_demo_04`, `Eli Rivera` / `participant_demo_05`) with valid, unused 24-hour tokens so the seeded demo can show an accepted check-in filling the last seat and a subsequent capacity rejection. Existing seeded rows are untouched; re-running seed on the old DB added Dana and Eli idempotently.

The CDP/smoke scripts used to produce these results are local temporary harnesses and are not part of the repository. The screenshots listed above are committed under `docs/evidence/screenshots/` and referenced in `docs/test-results.md`, `docs/demo-script.md` and `docs/final-report-outline.md` as captured evidence.

## Known UI / Demo Limitations

- Polling not push (no WebSocket/SSE); offline state was verified by blocking network requests in Chrome, not by stopping the Flask server.
- Reduced-motion support is implemented in CSS but was not separately profiled with an OS-level reduced-motion setting.
- Keyboard navigation was implemented via native controls/dialog and focus styles, but a full screen-reader/keyboard walkthrough was not recorded; mark as manual evidence to capture if required.
- The landing page product preview uses illustrative sample data, labelled as such; it is not connected to live session records.
- The seeded valid codes for Dana and Eli are time-limited (24h from seed) and single-use for the open session; once consumed or expired, reseed a fresh database before demoing accepted check-in/capacity again. Use the automated tests for repeatable verification.
- Legacy files remain only under `app/templates/`; the active template folder is root `templates/` and the active static folder is `app/static/`.
