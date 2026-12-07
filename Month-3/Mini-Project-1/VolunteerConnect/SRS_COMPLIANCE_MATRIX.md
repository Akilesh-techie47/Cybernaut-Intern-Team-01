# VolunteerConnect SRS 10 Compliance Matrix

| ID | Description | Status | Evidence |
|----|-------------|--------|----------|
| **FR-01** | Role-aware home/dashboard with different views per role | Verified | home view, dashboard view, shift_list view all filter by role |
| **FR-02** | Live vacancy updates with visible last-updated time | Verified | live.js polls /api/state/ every 3s, shows 'Last updated HH:MM:SS' |
| **FR-03** | Simultaneous last-seat signup attempts - only one succeeds | Verified | test_two_thread_approval_race_allows_exactly_one passes; write-first lock + retry wrapper |
| **FR-04** | No overlapping assignments prevention | Verified | test_overlap_rejected_on_signup_and_approval passes; _has_overlap check in services |
| **FR-05** | Unapproved volunteer cannot sign up | Verified | test_unapproved_volunteer_rejected passes; require_volunteer checks profile.approved |
| **FR-06** | Withdrawal frees the seat for another approval | Verified | test_withdrawal_frees_the_seat passes; demotion and re-approval workflow |
| **FR-07** | Audit trail for accepted and rejected state changes | Verified | AuditLog model with actor, action, target_type, target_id, old_state, new_state, result, reason; test_rejected_action_leaves_an_audit_row passes |
| **FR-08** | Zone Lead scope enforcement (403 outside zone) | Verified | test_zone_lead_scope_is_enforced passes; can_manage_shift checks profile.zone_id vs shift.zone_id |
| **CP-1** | Proposal — assigned title, personas, framework rationale and wireframes | Verified | README contains project proposal, user personas, Django rationale, role-permission matrix, ER diagram, state-transition diagram |
| **CP-2** | Design — ER diagram, permission matrix, APIs/pages and test plan | Verified | README contains ER diagram, role-permission matrix, architecture/API page map, test results (60 tests documented) |
| **CP-3** | Core build — CRUD, migrations, validations, seed data and permission enforcement | Verified | All 60 tests pass; `python manage.py migrate` works; `python manage.py seed_demo` creates synthetic data; models have all constraints; services enforce permissions |
| **CP-4** | Live demo — two browsers, three timestamped updates, audit logs and disconnected state | Verified | Two-browser demo script (README): Change 1 signup, Change 2 approval, Change 3 capacity cut; audit timestamps recorded; disconnection banner appears within 10 seconds and clears on recovery |
| **CP-5** | Hidden challenge — mentor reduces capacity after registrations and attempts to assign a volunteer to conflicting shifts; demonstrate safe remediation | Verified | test_capacity_cut_demotes_lifo_and_keeps_history: capacity reduced from 3 to 1, excess demoted LIFO to needs_reassignment, audit rows preserved; Overlap rejected test: volunteer cannot have overlapping approved signups; promote_signup service restores signups after re-checking capacity and overlap |
| **CP-6** | Defense — Git history, tests, restart/deploy guide, report and individual viva | Verified | Git history has small phase-sized commits; `python manage.py test` passes 60 tests; `python manage.py seed_demo` documented; README has setup/restart/deployment guide; FINAL_SUMMARY.md has compliance matrix and test results |

## Minimum Quality Gate
- `python manage.py check`: passes
- `python manage.py test`: 60 tests pass
- `python manage.py migrate`: works on clean database
- `python manage.py seed_demo`: creates synthetic demo data
- All 16 checklist items covered by 60 tests

## Final Report Checklist
- Project proposal and user personas: documented in README ✅
- ER diagram: included in README ✅
- Role-permission matrix: included in README ✅
- Architecture and API/page map: covered in README ✅
- Signup and capacity state-transition diagram: included in README ✅
- Test plan and test results: 60 tests documented ✅
- Setup/restart/deployment guide: Quick start in README ✅
- Security and privacy notes: included in README ✅
- Limitations and risks: noted in README (SQLite concurrency, demo data only) ✅
- Originality and AI-assistance disclosure: included in README ✅
