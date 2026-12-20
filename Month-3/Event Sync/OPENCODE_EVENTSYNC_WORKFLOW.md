# OpenCode Control Pack — EventSync
**Purpose:** Run EventSync with OpenCode using one active agent/model at a time, with deliberate model handoffs when a model reaches its token/context limit.

> Keep `EventSync_MASTER_DEVELOPMENT.md` as the project specification. This file is the OpenCode operating guide and prompt pack. The master specification remains the source of truth for requirements.

---

## 1. Recommended operating model

Use **one active implementation agent at a time**. Do not run multiple coding agents concurrently against the same files.

Recommended roles (these are role descriptions, not necessarily separate OpenCode agents):
- **Lead / Planner:** inspects, plans, chooses the next smallest task, and reviews progress.
- **Builder:** implements only the authorized phase/task.
- **Verifier:** runs tests, checks the SRS, reviews diffs and reports defects.

Since you want one agent/model at a time, the same active agent can perform these roles sequentially. If you switch models, the new model inherits the work through the handoff file described below.

### The critical rule

**The repository is the source of truth for code; `DEV_HANDOFF.md` is the source of truth for current progress.**

Never rely on the previous model's chat history alone. Before switching models, make the current model update `DEV_HANDOFF.md`, then start the next model by asking it to read:
1. `EventSync_MASTER_DEVELOPMENT.md`
2. `DEV_HANDOFF.md`
3. `git status` and the current diff
4. relevant source files and latest test output

Do not ask a fresh model to regenerate the application or restart from Phase 1.

---

## 2. Workspace setup

Place these files at the project root:

```text
your-project/
├── EventSync_MASTER_DEVELOPMENT.md
├── OPENCODE_WORKFLOW.md
├── DEV_HANDOFF.md
├── AGENTS.md
└── ...application files...
```

If the master MD currently lives outside the project, copy it into the project root. Keep its filename exact or update references in `AGENTS.md`.

### Suggested `AGENTS.md`

Create this file at the project root. OpenCode reads project instructions from `AGENTS.md` in supported setups; confirm behavior against the installed OpenCode version.

```md
# EventSync project instructions

Before doing any work, read:
- EventSync_MASTER_DEVELOPMENT.md
- OPENCODE_WORKFLOW.md
- DEV_HANDOFF.md (if it exists)

## Operating mode
- Start in IDLE unless the user gives a specific task.
- Never implement a later phase without explicit user authorization.
- One active coding agent/model at a time. Do not launch parallel coding agents.
- Never overwrite existing work without inspecting it and explaining the change.
- Keep changes small and focused.
- Do not install packages, delete files, reset databases, or run destructive commands without permission.
- Do not invent test results, screenshots, Git history, mentor approval, or completed features.
- After each task, update DEV_HANDOFF.md with actual repository state and verification results.
- If context/token limits are approaching, stop at a safe point and write a complete handoff before ending.

## Engineering constraints
- The assigned project title is EventSync – Live Workshop Check-In.
- The required framework is Flask.
- Follow the SRS and acceptance criteria in EventSync_MASTER_DEVELOPMENT.md.
- Validate on the server; enforce permissions on every protected route.
- Use database constraints and transactions for duplicate check-in protection.
- Attendance totals must be derived from persisted check-in records.
- Use synthetic/minimal data only.
- Never commit secrets. Keep `.env` out of Git and maintain `.env.example`.
- Do not claim a feature works unless it has been verified.
- Run relevant tests after modifications and report failures honestly.

## Completion report
At the end of every task report:
1. what changed;
2. files created/modified;
3. commands run;
4. tests passed/failed/not run;
5. remaining issues;
6. next suggested task;
7. whether DEV_HANDOFF.md is updated.
```

---

## 3. `DEV_HANDOFF.md` template

Create this once at the beginning. Update it after every phase and before every model switch.

```md
# EventSync — Development Handoff

## Current state
- Current phase:
- Current task:
- Status: NOT STARTED / IN PROGRESS / BLOCKED / COMPLETE
- Last updated:
- Active model/agent (optional):

## Project facts
- Framework:
- Python version:
- Database:
- Run command:
- Test command:
- Local URL:

## User-approved scope
- Approved phases:
- Explicitly deferred features:
- Assumptions approved by user:

## Repository state
- Important files:
- Files created:
- Files modified:
- Uncommitted changes:
- Known broken or incomplete areas:

## Implemented requirements
| SRS / AC | Status | Evidence |
|---|---|---|
| FR-01 | Not started | |
| FR-02 | Not started | |
| FR-03 | Not started | |
| FR-04 | Not started | |
| FR-05 | Not started | |
| FR-06 | Not started | |
| FR-07 | Not started | |
| FR-08 | Not started | |

## Latest verification
- Commands run:
- Tests passed:
- Tests failed:
- Tests not run:
- Manual checks actually completed:
- Last known error (exact output):

## Immediate next action
1.
2.
3.

## Do not do
- Do not restart from scratch.
- Do not discard uncommitted work.
- Do not modify unrelated modules.
- Do not claim unverified behavior.
```

Use `Not started`, `In progress`, `Passed`, `Failed`, `Not tested`, or `Blocked` consistently. Do not mark a requirement passed based only on code inspection if it needs runtime evidence.

---

## 4. Model handoff protocol

### Before switching away from the current model

Send:

```text
STOP FEATURE DEVELOPMENT. Prepare a model handoff now.

1. Do not start another feature or refactor.
2. Inspect the current repository state and git diff.
3. Run only the relevant quick verification if safe.
4. Update DEV_HANDOFF.md with:
   - exact current phase and task;
   - files created/modified;
   - what is implemented and what is not;
   - commands and tests actually run, with exact pass/fail status;
   - current errors and unresolved decisions;
   - next smallest safe task;
   - any environment/setup facts the next model needs.
5. Do not discard, reset, stash, or overwrite work.
6. Do not claim the work is complete if it is partial.
7. End with a compact handoff summary and WAIT.
```

### When starting the next model

```text
You are taking over an existing EventSync project. Do not restart or regenerate it.

First read:
1. EventSync_MASTER_DEVELOPMENT.md
2. OPENCODE_WORKFLOW.md
3. DEV_HANDOFF.md

Then inspect:
- current working directory;
- git status and git diff (if Git is initialized);
- files relevant to the current task;
- latest test output or reproduce the reported failure if appropriate.

Do not edit files yet. Summarize:
- current implementation state;
- last verified working state;
- incomplete work and known errors;
- the next smallest task recommended by DEV_HANDOFF.md;
- any conflicts between the handoff and actual repository state.

Wait for my explicit approval before continuing.
```

### If the previous model ran out of tokens unexpectedly

Do not assume the handoff was written. Ask the new model to inspect `git status`, `git diff`, the last changed files and test output. It must reconstruct the state from the repository and clearly mark anything it cannot verify.

---

## 5. Token-efficient development rules

To reduce context consumption and make model switching easier:

- Give the agent **one phase or one bounded task per prompt**.
- Ask it to inspect only relevant files, not repeatedly print the entire repository.
- Do not ask it to explain every line of code during implementation.
- Ask for concise progress summaries and detailed explanations only when needed for viva.
- Prefer targeted tests after each task; run the full suite at QA.
- Do not ask it to regenerate files that already exist.
- Keep long design decisions in the Markdown files, not in chat.
- Ask it to update `DEV_HANDOFF.md` at the end of each task.
- When a model says it is nearing context limits, stop feature work and hand off immediately.
- Do not use multiple agents to edit the same module or shared database schema concurrently.

### Task sizing

A good task should have:
- one clear outcome;
- a small set of files;
- explicit acceptance checks;
- a clear stop condition.

Example: “Implement the check-in service and its unit tests. Do not build the dashboard.”  
Bad example: “Finish the entire backend, frontend, security, testing and documentation.”

---

## 6. OpenCode prompt commands

Use these prompts in the OpenCode chat. Replace bracketed text with your actual request.

### A. Initial inspection — safe, no edits

```text
READ the EventSync master specification and OpenCode workflow files.
Stay in IDLE mode. Inspect the workspace and report the existing project structure,
runtime versions, dependencies, Git state and missing prerequisites.
Do not edit files, install packages or run destructive commands.
Wait for approval.
```

### B. Authorize one phase

```text
AUTHORIZE PHASE [number] ONLY.

Follow the exact phase scope in EventSync_MASTER_DEVELOPMENT.md.
Before editing, state the planned files and acceptance checks.
Implement only this phase. Do not start the next phase.
Run the relevant tests, update DEV_HANDOFF.md and report exact results.
Stop and wait for approval.
```

### C. Continue a partially completed task

```text
Continue only the current task documented in DEV_HANDOFF.md.
Inspect the actual repository and diff first. Preserve all existing work.
Do not repeat completed steps. Finish only the remaining scope, run its tests,
update DEV_HANDOFF.md and stop.
```

### D. Ask for a plan without implementation

```text
PLAN ONLY: [describe feature or mentor change].
Identify affected SRS requirements, files, database models, routes, permissions,
UI, tests and documentation. Give the smallest safe implementation plan.
Do not edit files or run commands that change the project.
Wait for approval.
```

### E. Debug one error

```text
DEBUG ONLY: [paste exact error].
Reproduce or inspect the failure, identify its root cause and propose the smallest fix.
Do not refactor unrelated code. After approval, apply the fix, add a regression test,
run that test and update DEV_HANDOFF.md.
```

### F. Model handoff

Use the exact handoff prompt in Section 4 before changing model.

### G. Final audit

```text
FINAL AUDIT ONLY. Compare the actual application against FR-01 through FR-08
and AC-01 through AC-09 in EventSync_MASTER_DEVELOPMENT.md.
Inspect the code and run the available tests. Do not add features unless needed
to fix a confirmed requirement failure. Produce a PASS / FAIL / NOT TESTED matrix.
Clearly separate automated test evidence from manual demo evidence.
Update DEV_HANDOFF.md and stop.
```

---

## 7. Suggested phase order for the 4–5 hour build

| Phase | Scope | Stop condition |
|---|---|---|
| 0 | Inspect workspace and environment | Plan approved |
| 1 | Flask foundation, schema, seed data | App starts and DB initializes |
| 2 | Login, sessions, roles, CSRF | Auth and permission tests pass |
| 3 | Event/session/participant CRUD | Core records can be managed |
| 4 | Check-in service, validation, capacity, duplicate protection, audit | Critical check-in tests pass |
| 5 | Summary endpoint and polling dashboard | Second browser sees updates |
| 6 | Regression tests and two-browser demo | Evidence matrix completed |
| 7 | README, ERD, report outline, viva prep | Submission package ready |

If time is tight, use a simple UI and polling. Do not drop server-side authorization, database uniqueness, capacity validation, or tests.

---

## 8. Git safety

If Git is already initialized:
- Inspect `git status` before edits.
- Do not reset, clean, rebase, checkout over changes, or force-push.
- Do not automatically commit unless the user asks.
- Before a model switch, record the changed-file list and whether changes are committed.
- A commit can provide a checkpoint, but only create one with user permission.

If Git is not initialized, do not initialize it without asking if the workspace already contains important work. For a new empty project, recommend Git initialization and ask permission.

---

## 9. Recommended first session

1. Put `EventSync_MASTER_DEVELOPMENT.md` in the project root.
2. Add `OPENCODE_WORKFLOW.md` and `AGENTS.md`.
3. Create `DEV_HANDOFF.md` using Section 3.
4. Start OpenCode with your chosen first model.
5. Send **Initial inspection** prompt (Section 6A).
6. Review the agent's plan.
7. Authorize Phase 1 only.
8. At each checkpoint, review the report and approve the next phase.
9. Before model/token switch, run the handoff protocol.
10. Resume with the next model using the takeover prompt.

**Non-negotiable:** no model switch should cause a restart. The next model continues from the actual repository plus `DEV_HANDOFF.md`.
