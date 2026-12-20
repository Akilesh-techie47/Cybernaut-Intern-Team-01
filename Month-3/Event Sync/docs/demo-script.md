# EventSync — Demo Script (3–5 minutes)

## Objective

Demonstrate EventSync's core workflows in the redesigned dark workspace: role-based access, live check-in validation, duplicate/capacity protection, two-browser polling updates (with stale/disconnected handling), and the audit trail.

## Preconditions

- Server running at `http://127.0.0.1:5000` with the dedicated demo DB:
  `.venv\Scripts\python.exe seed.py --demo-refresh`, then set
  `DATABASE_URL` to `sqlite:///D:/Cybernaut intern/Mini project 2 (month - 3)/instance/eventsync_demo.db` before `.venv\Scripts\python.exe run.py`.
- The refresh is isolated to `instance/eventsync_demo.db`; the current application DB is not reset. Tokens and session times are relative to refresh time; codes are random and printed by the command.
- Two browsers or private windows (Browser A and Browser B).
- For the current local seeded DB (substitute the codes printed by your own `seed.py` run):

| Participant | Login | Code | Token state | Checked in to Intro to Python? |
|---|---|---|---|---|
| Alice Johnson | `participant_demo_01` | `ECZM4JHP` | Valid (already used) | Yes |
| Bob Smith | `participant_demo_02` | `7RKZ14W5` | Expired | Yes |
| Charlie Brown | `participant_demo_03` | `891PVTQK` | Revoked | No |
| Dana Patel | `participant_demo_04` | `MPY1UOMJ` | Valid, unused | No |
| Eli Rivera | `participant_demo_05` | `MNLOSG7W` | Valid, unused | No |

All passwords equal the username (development-only demo accounts).

---

## Script Steps

### Step 1 — Landing page and theme (≈25 sec)

1. Open `http://127.0.0.1:5000/` in Browser A.
2. Point out the dark landing page headline **“Every event. In sync.”**, the **Launch Workspace** and **Explore Features** calls-to-action, and the labelled illustrative product preview.
3. Toggle the theme button in the header (dark ↔ light); reload and show the choice persisted.

### Step 2 — Role-based login (≈30 sec)

1. **Browser A:** `Launch Workspace` → log in as `checker_demo` / `checker_demo`; lands on the Checker Operations dashboard (`/checker/`).
2. **Browser B:** log in as `checker_two` / `checker_two`; lands on `/checker/`.
3. Both dashboards list **Intro to Python** as the only open session. Mention that checker accounts are redirected to `/auth/denied` from organizer routes, and participants get a `403` JSON response from the summary API.

### Step 3 — Open the live terminal in both browsers (≈20 sec)

1. In both browsers click **Intro to Python** to open `/checker/session/1`.
2. Point out the live attendance card in each browser: **Checked in 2, Capacity 3, Remaining 1, 67% filled**, with `Live` pill, `Last updated: HH:MM:SS (local)` and polling every 4s.

### Step 4 — Accepted check-in fills the last seat (≈35 sec)

1. In **Browser B**, type **Dana's code** into *Verify participant code* and click **Verify & check in**.
2. Observe the green banner: **Check-in accepted** — the participant is checked in and counted.
3. Browser B's live card updates to **3 / 3, Remaining 0, 100%** and shows the **Session at maximum capacity** notice; **Dana Patel** appears first in *Latest accepted check-ins*.

### Step 5 — Live update in Browser A via polling (≈25 sec)

1. Without reloading, watch Browser A update within the next polling cycle (≤4s): **Checked in 3, Remaining 0, 100% filled**, capacity notice visible, **Dana Patel** at the top of latest check-ins, and a new **Last updated** timestamp.
2. This demonstrates the live summary endpoint + browser polling (FR-04).

### Step 6 — Capacity rejection (≈25 sec)

1. In **Browser B**, enter **Eli's code** and submit.
2. Observe the red banner: **Session at maximum capacity** — no check-in record was created.
3. Both browsers remain at **3 / 3**; Eli does not appear in latest accepted check-ins. Audit log records the rejected attempt.

### Step 7 — Duplicate, expired, revoked and unknown codes (≈30 sec)

1. In **Browser B**, submit **Alice's code** (valid token, but Alice already has an accepted check-in for this session) → amber **Duplicate check-in blocked** banner; count stays 3.
2. Submit **Bob's code** → **Code expired** banner (no check-in).
3. Submit **Charlie's code** → **Code revoked** banner.
4. Submit an invented code such as `NOPE0000` → **Unknown participant code** banner.
5. Point out the count never changed for rejected attempts.

### Step 8 — Disconnected/stale state (≈25 sec, optional if network can be paused)

1. Stop the Flask server or block requests to `/api/sessions/1/summary` in browser devtools.
2. After failed polls, the live card shows the **Connection interrupted — retrying** banner and `Stale — retrying` / `Offline — retrying` pill while keeping the last known counts.
3. Restore the server/network: banner clears, balance returns to `Live`, and `Last updated` advances.
4. (This state was verified headlessly with Chrome request blocking; see `docs/ui-redesign.md`.)

### Step 9 — Organizer workspace and audit trail (≈40 sec)

1. Open a third private window and log in as `organizer_demo` / `organizer_demo` → `/organizer/`.
2. Point out the dashboard stat cards (published events, open sessions, participants, accepted check-ins), the 7-day accepted check-in chart, session occupancy ring/bar, live session monitor with 4s polling, and recent audit activity.
3. Open **Audit Log** (`/organizer/audit`): show accepted and rejected entries for the demo actions, including actor `checker_two`, action, target, result and safe reason; filter by result.
4. Open **Events & Sessions** (`/organizer/events`) → **Python Workshop 2026** → **Intro to Python**. Show the current `Open` status and use **Close session**. Confirm the dialog, then show the checker terminal is locked and existing attendance is unchanged. Return to the organizer detail and use **Reopen session** to restore the live demo. The event detail and closed **Advanced Python** session demonstrate the other lifecycle state.

### Step 10 — Participant digital pass (≈30 sec)

1. In a private window log in as `participant_demo_04` / `participant_demo_04` (Dana) → `/participant/`.
2. Show the digital pass with Dana's code, `Valid` badge, **Copy code** button, attendance history now including **Intro to Python** (checked in by `checker_two`), and available sessions showing **Checked in**.
3. Click **Copy code** and paste somewhere to prove it copies; `/participant/code` shows the focused access-code view.
4. Optionally log in as `participant_demo_02` (Bob) to show the **Expired** state and as `participant_demo_03` (Charlie) to show the **Revoked** state.

---

## Demonstration Summary

- ✅ Server-side validation rejects duplicate, expired, revoked, unknown and over-capacity check-ins.
- ✅ Unique constraint + `BEGIN IMMEDIATE` transaction protect attendance counts.
- ✅ Two-browser live polling updates counts/timestamps without reload; stale state retains last counts and recovers.
- ✅ Role-based redirects/denials protect organizer, checker, participant and API routes.
- ✅ Audit trail captures accepted and rejected attempts with safe reasons.
- ✅ 44/44 automated tests pass (19 Phase 2 + 19 Phase 4 + 6 Phase 9); lifecycle, CSRF, closure safety and concurrent duplicate regression coverage are included.

---

## Post-Demo

- Inspect the audit log at `http://127.0.0.1:5000/organizer/audit`.
- Re-run tests: `.venv\Scripts\python.exe -m pytest tests/ -q` → 44 passed.
- Screenshots are committed in `docs/evidence/screenshots/` (33 PNGs; Phase 9 lifecycle inventory is in `docs/test-results.md`).

## Reset the Demo Database

1. Stop the Flask server.
2. Back up or remove `instance/eventsync.db` (and optionally old test DBs — `.gitignore` already excludes `instance/`).
3. Run `.venv\Scripts\python.exe seed.py --demo-refresh`; record the newly printed participant codes.
4. Set `DATABASE_URL` to the dedicated demo SQLite URI and restart `.venv\Scripts\python.exe run.py`.

> The normal `seed.py` remains idempotent against the configured application DB. The explicit `--demo-refresh` command recreates only the dedicated synthetic demo DB.

Phase 9 lifecycle screenshots are stored in
`docs/evidence/screenshots/29-phase9-organizer-session-lifecycle-open-1440.png`,
`30-phase9-close-confirmation-1440.png`,
`31-phase9-organizer-session-lifecycle-closed-1440.png`, and
`32-phase9-checker-closed-session-1440.png`.
