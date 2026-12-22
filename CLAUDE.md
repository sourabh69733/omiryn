# Omiryn

Rules for anyone, person or agent, working in this repo. Keep this file under
100 lines.

## What this is

A personal agent you talk to (Omi): it keeps you company, remembers what
matters to you, helps with small things, and finds you people to talk to.
See `docs/progress.md`.

Stack: Python 3.11+ backend (FastAPI, SQLAlchemy, SQLite locally, Postgres in
production, Anthropic SDK), and four Vite apps in `apps/` (web, admin,
feedback, landing).

## How to run it

- Install: `./scripts/setup.sh` (Python, `.venv`) and `npm install` (apps)
- Run locally: `./scripts/start.sh` (landing :5174, web :5173, API :8001)
- Run one test, on a private test database (the file name must hold "test"):
  `OMIRYN_TEST_DATABASE_URL=sqlite:////tmp/my_test.db .venv/bin/python -m pytest tests/test_x.py -q`
- Run one app's tests: `npm run web:test` (also `admin:test`, `feedback:worker:test`)

## The gate

`scripts/check.sh` is the one gate: lint, types, tests, build.

- While working: `scripts/check.sh --fast`
- Before saying a change is done: `scripts/check.sh` must end with `check: RESULT PASS`
- Never skip, weaken or edit the gate to make it pass. Fix the code.
- The gate uses its own private test database, so it is safe to run while
  another session runs tests.

## Commits

- Small commits of 1 to 4 related files. Each one leaves the repo working.
- One-line subject: `feat(area): ...`, `fix(area): ...`, `docs(area): ...`,
  `chore(area): ...`, `test(area): ...`. See `docs/commits.md`.
- No co-author or author lines in the message.
- The checkout is shared by several sessions: check the branch before you
  work, and do not switch branches, stash or reset other people's changes.

## Building the agent

- No hardcoding: no scripts, fixed questions or canned flows. Give the model
  goals and facts and let it decide.
- Build so any reply model works. Do not tune for one model.
- Never remove old versions (v1, v2, old prompt versions in
  `_archive/agent/behavior_versions` and
  `src/agent/context_engine/prompt_engine/versions/`). No package renames.

## Never touch

- `.env`, `.gcp.env` and any other secrets file: never read, print or edit.
  If a setting is needed, say the line to add and keep `.env.example` updated.
- Generated and local files: `apps/*/dist/`, `node_modules/`, `.venv/`,
  `data/` (local databases), `backups/`
- `package-lock.json`: change it only through npm
- `_archive/`: old code kept on purpose

## Risky paths

A change here needs a spec, tests first, and a security review.

- Login and sessions: `src/security/auth.py`, `src/admin/auth.py`,
  `apps/admin/src/auth.js`, `apps/web/src/lib/api.ts`
- Private data and encryption: `src/security/encryption.py`,
  `scripts/data_ops/encrypt_existing_sensitive_data.py`,
  `src/storage/user_deletion.py`, `src/storage/message_deletion.py`,
  `src/storage/retention.py`, `src/storage/data_requests.py`,
  `src/agent/cognition/background/uploads/`
- Share and public links ("ask my AI"): `src/api/routes/share.py`,
  `src/api/routes/share_public.py`, `src/storage/share.py`, `src/agent/guest/`,
  `apps/web/src/ui/app/share.ts`, `apps/web/src/ui/app/pages/SharePage.tsx`,
  `src/api/routes/public.py`
- Payments: none
- Database changes: `src/storage/schema.py` (tables),
  `src/storage/database.py` (columns added at start), `db/schema.sql`,
  `scripts/db/`, `scripts/data_ops/migrate_sqlite_to_postgres.py`,
  `apps/feedback/migrations/`

## Where docs live

- Past mistakes, read before you start: `docs/lessons.md`
- Keep these updated as work lands: `docs/progress.md`,
  `docs/production-security-checklist.md`, `docs/api-contract.md`,
  `docs/production-plan.md`
- How the agent works today: `docs/diagrams/agent-map.html`
- First architecture plan: `docs/architecture.md`; deploy: `docs/gcp-deployment.md`
