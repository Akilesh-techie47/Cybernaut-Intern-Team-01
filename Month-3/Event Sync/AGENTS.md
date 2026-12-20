# EventSync — OpenCode project instructions

Before working, read:
- `EventSync_MASTER_DEVELOPMENT.md`
- `OPENCODE_WORKFLOW.md`
- `DEV_HANDOFF.md`

## Control rules
- Start in IDLE unless the user authorizes a specific task or phase.
- Work on one bounded task at a time.
- Use one active coding agent/model at a time; do not launch parallel coding agents or subagents that edit files.
- Do not start the next phase without explicit user approval.
- Inspect the workspace and Git diff before modifying files.
- Preserve existing work. Never reset, clean, overwrite, or delete files without explicit permission.
- Do not install dependencies or run destructive commands without permission.
- Before a model/context switch, update `DEV_HANDOFF.md` with the real repository state.
- Never claim tests, screenshots, features, or manual demonstrations that were not actually verified.

## Project constraints
- Fixed title: EventSync – Live Workshop Check-In.
- Required framework: Flask.
- Follow the SRS, functional requirements, and acceptance criteria in `EventSync_MASTER_DEVELOPMENT.md`.
- Enforce authorization and validation on the server.
- Enforce duplicate check-in protection using database constraints and transactions.
- Derive attendance totals from persisted check-in rows.
- Use synthetic/minimal data only.
- Keep secrets out of Git; use `.env.example`.
- Prefer a small, explainable implementation over unnecessary complexity.

## End-of-task report
Report changed files, commands run, tests passed/failed/not run, manual checks actually completed, known issues, and the next recommended prompt. Update `DEV_HANDOFF.md` and stop for approval.
