# Spec: Remove the draft profile routes and the rows they saved

Goal: No profile a model wrote from someone's chats is left in `draft_profiles`, and nothing can write a new one.
Serves: the promise that a delete deletes (docs/specs/2026-12-22-forgetting.md); the user's yes on 2026-12-25
Today: `/extract` writes a dating profile from a chat into `draft_profiles`, without encryption. Deleting the chat leaves it, and `DELETE /api/drafts/{id}` only marks it deleted. No app calls any of these routes. `docs/chatgpt-action-openapi.yaml` describes one of them, but has a placeholder address and no sign-in, so it only ever got a 401; it goes too.
Not in scope: dropping the table, database backups, chats that already have the status `extracted`, the other extraction code (facts, data points, uploads).
How it works:
  - **Routes gone:** `POST /api/agent/conversations/{id}/extract`, `POST /api/agent-submissions/profile`, `GET`, `PATCH`, `DELETE /api/drafts/{id}`, `POST /api/drafts/{id}/approve`, `GET /api/admin/drafts`. They answer 404 like any unknown address.
  - **Code gone:** what only those routes used: the save and the read of a draft, the profile extraction with its prompts and its made-up answer for tests, the models, and the draft parts of the admin overview and user detail. The admin app does not read those fields. An admin name, gender or "interested in" now comes from the profile only.
  - **Rows gone:** the regular cleanup (`purge_expired_records`: when a server starts, then once a day) deletes every row, of every user and status. It goes first and logs its count at once, so a later step that fails does not keep the rows or hide how many went. A cleanup that failed is tried again after 10 minutes, not a day. It is one transaction on this one table, so it does not touch the lock order. It skips a row another transaction holds: two servers that start together do not wait for each other, and it cannot deadlock with a clear or an account delete. A skipped row is being deleted by the one that holds it, or goes with the next run.
  - **The table stays**, and so do the deletes of a clear and an account delete. An old server that still runs during a deploy can read and write it without an error.
    - *A row an old server saves after the new server's cleanup* stays until the next run that works: about a day while a server runs, or the next start.
    - *Rolling back* brings the routes back, for as long as the old version runs. The deleted rows do not come back.
    - With `AGENT_JOBS_ENABLED` off no cleanup runs at all, as before.
  - **Data scripts:** `migrate_sqlite_to_postgres.py` and `assign_legacy_data_to_user.py` leave drafts where they are.
  - *Usage rows* of old extractions stay for the cost pages, as all usage rows do. They hold counts, no text.
  - *Backups* made before the cleanup still hold the rows, until someone deletes them: `scripts/db/db_backup.py` keeps its files for good.
  - *A row without an owner* (only a very old or restored database can have one) stops a production server at its start, as before. `assign_legacy_data_to_user.py` no longer gives drafts an owner, so such a row has to be deleted by hand.
Checks (each is pass or fail):
  1. None of the routes above is there, signed in or not.
  2. The cleanup deletes the drafts of every user in every status, new ones too, and says how many. A second run deletes 0. A row saved after a run goes with the next one.
  3. The cleanup of drafts changes no other table, and holds no other table while it runs. A later step that fails does not bring the drafts back.
  4. The job worker does this when it starts.
  5. A clear and an account delete still delete the user's drafts, and nobody else's.
  6. The admin overview and user detail work with rows in the table, and show nothing from them.
  7. Neither data script reads or changes a draft.
  8. A cleanup that failed is tried again after 10 minutes, and the count of drafts is in the log even then.
  9. On Postgres: cleanups at the same moment as each other, a clear, an account delete and an old server's saves end without a deadlock or an error, and one more run leaves no row (run by hand).
Tests to write first: tests/test_draft_profiles_removed.py for checks 1 to 4 and 6 to 8; tests/test_clear_late_saves.py and tests/test_lock_order.py for checks 3 and 5.
Files to touch:
  - src/api/routes/drafts.py (gone), conversations.py, `__init__.py`; src/api/helpers.py, models.py; src/admin/routes.py, service.py
  - src/agent/outputs/profile_draft/ (gone); src/agent/providers/; src/agent/context_engine/assembly/
  - src/storage/conversations.py, retention.py; src/agent/jobs/worker.py; the two data scripts
Risks: this deletes private data for good, for every user, at the first start after the deploy. No schema change.
