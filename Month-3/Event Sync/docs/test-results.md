# EventSync — Test Results

## Test Suite Overview

- **Framework**: pytest
- **Test files**: `tests/test_phase2.py` (19 tests), `tests/test_phase4.py` (19 tests), `tests/test_phase9.py` (6 tests)
- **Total**: 44 tests
- **Result**: **44/44 passing**, 0 failed, 0 skipped
- **Database isolation**: per-test unique SQLite file (auto-generated name per test function)
- **Exit code**: `0` (all tests pass)

## Test Files

### `tests/test_phase2.py` — 19 tests

Focus: authentication, login, password hashing, role authorization, CSRF protection.

| # | Test Function | Business Rule Tested | Result |
|---|---|---|---|
| 1 | `test_successful_login_organizer` | Login succeeds for organizer | ✅ Pass |
| 2 | `test_successful_login_checker` | Login succeeds for checker | ✅ Pass |
| 3 | `test_successful_login_participant` | Login succeeds for participant | ✅ Pass |
| 4 | `test_invalid_password` | Login rejected with wrong password | ✅ Pass |
| 5 | `test_inactive_user_login` | Login rejected for inactive user | ✅ Pass |
| 6 | `test_logout_organizer` | Logout clears session | ✅ Pass |
| 7 | `test_logout_participant` | Logout clears session | ✅ Pass |
| 8 | `test_organizer_can_access_organizer_dashboard` | Organizer dashboard accessible | ✅ Pass |
| 9 | `test_checker_denied_organizer_dashboard` | Checker denied organizer dashboard | ✅ Pass |
| 10 | `test_organizer_denied_checker_dashboard` | Organizer denied checker dashboard | ✅ Pass |
| 11 | `test_checker_can_access_checker_dashboard` | Checker dashboard accessible | ✅ Pass |
| 12 | `test_participant_denied_organizer_dashboard` | Participant denied organizer dashboard | ✅ Pass |
| 13 | `test_check_password_correct` | Password hashing verification | ✅ Pass |
| 14 | `test_check_password_wrong` | Password hashing verification | ✅ Pass |
| 15 | `test_form_valid_data` | Login form valid data | ✅ Pass |
| 16 | `test_form_invalid_missing_fields` | Login form invalid missing fields | ✅ Pass |
| 17 | `test_csrf_protection_enabled` | CSRF token rejected on POST | ✅ Pass |
| 18 | `test_role_enforcement_participant_organizer` | Participant cannot access organizer route | ✅ Pass |
| 19 | `test_role_enforcement_checker_organizer` | Checker cannot access organizer route | ✅ Pass |

### `tests/test_phase4.py` — 19 tests

Focus: check-in validation, token security, transactional service, audit logging, concurrency safety.

| # | Test Function | Business Rule Tested | Result |
|---|---|---|---|
| 1 | `test_validate_token_valid` | Valid token accepted | ✅ Pass |
| 2 | `test_validate_token_expired` | Expired token rejected | ✅ Pass |
| 3 | `test_validate_token_revoked` | Revoked token rejected | ✅ Pass |
| 4 | `test_validate_token_invalid` | Unknown token rejected | ✅ Pass |
| 5 | `test_find_existing_checkin_no_duplicate` | First check-in accepted | ✅ Pass |
| 6 | `test_find_existing_checkin_duplicate` | Second check-in same session rejected | ✅ Pass |
| 7 | `test_check_capacity_not_at_limit` | Check-in when seats available | ✅ Pass |
| 8 | `test_check_capacity_at_limit` | Check-in at capacity rejected | ✅ Pass |
| 9 | `test_perform_checkin_valid` | Valid check-in end-to-end | ✅ Pass |
| 10 | `test_perform_checkin_expired_rejected` | Expired code rejected | ✅ Pass |
| 11 | `test_perform_checkin_revoked_rejected` | Revoked code rejected | ✅ Pass |
| 12 | `test_perform_checkin_invalid_token_rejected` | Unknown code rejected | ✅ Pass |
| 13 | `test_perform_checkin_duplicate_rejected` | Duplicate check-in rejected | ✅ Pass |
| 14 | `test_perform_checkin_capacity_rejected` | Full session rejected | ✅ Pass |
| 15 | `test_audit_entries_both_outcomes` | Audit entries for accept + reject | ✅ Pass |
| 16 | `test_audit_reasons_safe_no_sensitive_exposure` | Audit reasons safe (no passwords) | ✅ Pass |
| 17 | `test_transaction_rollback_on_failure` | DB rollback on failed check-in | ✅ Pass |
| 18 | `test_csrf_protection_enforcement` | CSRF handling on check-in endpoint | ✅ Pass |
| 19 | `test_last_seat_concurrent_checkin` | Two participants race for the last seat under real thread concurrency → one accepted, one capacity rejection | ✅ Pass |

## Key Business Rules Verified

| Rule | Corresponding Tests | Evidence |
|---|---|---|
| Valid check-in accepted | AC-01 | `test_perform_checkin_valid`, `test_validate_token_valid` |
| Duplicate protection (same participant/session) | AC-02 | `test_find_existing_checkin_duplicate`, `test_perform_checkin_duplicate_rejected`; concurrent duplicate submissions are guarded by the unique constraint and `BEGIN IMMEDIATE` transaction |
| Capacity enforcement | AC-03 | `test_check_capacity_at_limit`, `test_perform_checkin_capacity_rejected`, `test_last_seat_concurrent_checkin` |
| Token validation (expired, revoked, unknown) | AC-04 | `test_validate_token_expired`, `test_validate_token_revoked`, `test_validate_token_invalid`, `test_perform_checkin_expired_rejected`, `test_perform_checkin_revoked_rejected`, `test_perform_checkin_invalid_token_rejected` |
| Session eligibility (closed/cancelled) | AC-05 | Enforced by `validate_session`; closure rejection is covered by `test_checkin_is_rejected_after_session_closure`, and checker UI lock was verified in the Phase 9 browser pass |
| Role enforcement (participant/checker can't call organizer endpoints) | AC-06 | `test_phase2.py` role authorization tests + `test_role_enforcement_*`; headless Chrome + HTTP smoke verified organizer/checker/participant route and API denials |
| Live freshness (polling updates dashboard) | AC-07 | Browser polling verified in headless Chrome (live summary values, timestamps, blocked-polling stale state and recovery); automated backend summary derivation verified in HTTP smoke; two-browser live count update not automated |
| Auditability (actor, time, action, result) | AC-08 | `test_audit_entries_both_outcomes`, `test_audit_reasons_safe_no_sensitive_exposure` |
| Reproducibility (setup/seed/tests) | AC-09 | `seed.py`, dedicated `--demo-refresh`, `conftest.py`, 44/44 tests pass; fresh demo-DB seed verified locally |

## Collection & Execution Commands

```powershell
# Collect-only (verify no collection blockers)
.venv\Scripts\python.exe -m pytest tests/ --collect-only -q
# → 44 tests collected, 0 errors

# Run full test suite
.venv\Scripts\python.exe -m pytest tests/ -q
# → 44 passed, 0 failed

# Run Phase 2 (authentication and role tests)
.venv\Scripts\python.exe -m pytest tests/test_phase2.py -q
# → 19 passed, 0 failed

# Run Phase 4 (check-in engine and audit)
.venv\Scripts\python.exe -m pytest tests/test_phase4.py -q
# → 19 passed, 0 failed
```

## Known Issues / Notes

- All 44 tests pass on a clean environment with per-test database isolation
- No tests were deleted or weakened; all assertions and coverage preserved
- Per-test database isolation: each test gets a unique `test_eventsync_ph2_*.db` or `test_eventsync_ph4_*.db` file
- The concurrent last-seat test (`test_last_seat_concurrent_checkin`) uses `threading.Barrier` + `BEGIN IMMEDIATE` to guarantee exactly one accepted check-in under genuine thread concurrency
- CSRF protection is enabled by default (`WTF_CSRF_ENABLED = True`); most fixtures disable it for convenience, while dedicated CSRF tests run with protection enabled and verify HTTP 400 without a token (and success with one).
- Lifecycle regression tests verify organizer ownership, allowed transitions, CSRF, closure rejection and same-participant concurrency.

## Phase 9 Regression Tests

`tests/test_phase9.py` adds six isolated-database tests:

| Test | Result |
|---|---|
| Authorized organizer opens and closes a session | ✅ Pass |
| Invalid lifecycle transition rejected | ✅ Pass |
| Non-owner organizer status change denied | ✅ Pass |
| Lifecycle POST without CSRF rejected with 400 | ✅ Pass |
| Check-in rejected after closure; stored rows preserved | ✅ Pass |
| Same participant submitted concurrently; one row accepted | ✅ Pass |

The full command `.venv\Scripts\python.exe -m pytest tests/ -q` returned
**44 passed, 0 failed**.

## Phase 8 UI Verification (browser evidence)

Headless Chrome (via DevTools Protocol) against the locally running Flask server:

- Public pages: landing headline/CTA/sections, dark default, theme toggle + persistence, login fields, password visibility toggle, wrong-password flash, no overflow at 360/390/768/1024/1440, no JS errors — **all passed**.
- Role pages: organizer dashboard/events/event detail/new+edit event/new+edit session/session detail/participants/audit; checker dashboard/terminal (open + closed session); participant pass/code; confirm dialog; theme toggle; dropdown; mobile drawer open/close; uppercase code input; copy feedback; live poll values/timestamps; no overflow at 360/390/768/1024/1440 — **all passed**.
- Polling failure/recovery: blocked `/api/sessions/1/summary` requests → stale/offline banner with retained last-known counts; unblocked → banner cleared and timestamp advanced — **7/7 checks passed**.
- Two-browser check-in: Browser A (`checker_demo`) and Browser B (`checker_two`) on an isolated DB copy; Dana accepted (3/3 full), Browser A updated via polling within 4s without reload, Eli rejected at capacity; counts and latest lists consistent — **13/13 checks passed**.
- Phase 9 lifecycle browser pass on the dedicated demo DB: organizer controls rendered with CSRF fields, close confirmation opened, close transition succeeded, checker terminal locked, reopen transition succeeded, and no page errors — **6/6 checks passed**. Screenshots `29-phase9-organizer-session-lifecycle-open-1440.png`, `30-phase9-close-confirmation-1440.png`, `31-phase9-organizer-session-lifecycle-closed-1440.png`, and `32-phase9-checker-closed-session-1440.png` were captured in the evidence folder and committed with the Phase 9 changes.
- Phase 9 mobile layout pass at 390px: event detail, session detail and edit session rendered without horizontal overflow — **3/3 checks passed**.
- Screenshots are committed under [`docs/evidence/screenshots/`](evidence/screenshots/); see [`docs/ui-redesign.md`](ui-redesign.md) for the inventory.

## Known Issues / Notes

- All 44 tests pass with per-test database isolation
- No existing tests were deleted or weakened; `tests/test_phase4.py` was repaired from pre-existing corruption so the suite collects and runs.
- Per-test database isolation: each test gets a unique `test_eventsync_ph2_*.db` or `test_eventsync_ph4_*.db` file
- The concurrent test (`test_last_seat_concurrent_checkin`) uses `threading.Barrier` + `BEGIN IMMEDIATE` to guarantee exactly one accepted check-in under genuine thread concurrency
- Dedicated automated coverage exists for token states, duplicate, capacity and CSRF; closed/cancelled-session eligibility and live polling are verified in browser/HTTP smoke checks but do not have dedicated pytest functions in `test_phase4.py`.
- Two-browser simultaneous duplicate submission was not repeated manually during Phase 8, but two-browser accepted check-in, live polling update and capacity rejection were verified in headless Chrome (13/13), and the concurrency test exercises the same database transaction path with two threads.
