# Lessons

Every bug found in review, CI or production gets one entry here, newest first.
Each entry ends in a fix that stays: a test, or a one-line rule.

Keep the file small:

- A lesson that became a test can be cut down to one line.
- A lesson that keeps coming back moves into `CLAUDE.md` as a rule.

## Entry format

```text
<YYYY-MM-DD> | found in: <review | CI | production>
What broke: <one line: what went wrong, and where>
Fix: <the test that now catches it, with its path, or "none">
Rule: <a one-line rule, or "none needed">
```

## Entries

### Editing one sentence of a section took the proof off the others

```text
2026-12-16 | found in: review
What broke: change_line (src/agent/guest/card.py) cut an edited section at every full stop, so an untouched sentence with a full stop inside ("e.g.", "B.Tech.") no longer matched and was saved as the owner's own words with no proof
Fix: tests/test_share_card.py::SectionsTest::test_editing_one_sentence_keeps_the_proof_of_a_sentence_with_a_full_stop_inside
Rule: to find what a person left unchanged, look for the old text whole; do not cut both sides by a rule and compare the pieces
```

### A repeat check compared a sentence with a whole paragraph

```text
2026-12-16 | found in: review
What broke: write_sections (src/agent/guest/card.py) checked a new sentence against the text of known lines, but a section's text is its whole paragraph, so "Write again" could repeat a sentence the owner had approved
Fix: tests/test_share_card.py::SectionsTest::test_writing_again_does_not_repeat_a_sentence_of_an_approved_section
Rule: when a row starts holding several items, every check that compared rows must compare items
```

### Old drafts were deleted before the new ones were safely saved

```text
2026-12-16 | found in: review
What broke: write_sections deleted Omi's old drafts and then added each new section in its own transaction, so a failed save left the owner with fewer drafts while the page said nothing had changed
Fix: tests/test_share_card.py::SectionsTest::test_a_failure_while_saving_keeps_the_old_drafts (storage.replace_omi_drafts does it in one step)
Rule: replace means delete and insert in one transaction
```

### Two small ones from the same review

```text
2026-12-16 | found in: review
What broke: a title sent for a normal card line answered 200 and changed nothing; and when every sentence was left out for a private topic the page said no proof was found
Fix: tests/test_share_card.py::SectionsTest::test_a_title_is_only_for_a_section; apps/web/src/ui/app/card.test.ts (draftNote with refused topics)
Rule: a request that cannot do what it asks is refused with the reason; a note names the real cause
```

### A must-arrive message let an exception through, so nothing was marked

```text
2026-12-13 | found in: review
What broke: tell_step (src/agent/matching/hosting.py) handled a refused send but not a raised error, so a reply model outage failed the ask job with nothing on the pair; it sat "asked" for 48 hours and then counted as a lapse
Fix: tests/test_match_hosting.py::test_a_model_error_is_retried_marked_and_ends_the_ask
Rule: a step that records "did it arrive" catches every error, records it, and lets the retry logic decide
```

### A job filed under whoever clicked ran twice for one pool

```text
2026-12-13 | found in: review
What broke: the pick job's dedupe key held the admin's id, so two admins clicking Pick queued two jobs for one run (src/agent/matching/pick_job.py)
Fix: tests/test_match_pick_job.py::test_two_admins_clicking_pick_share_one_run_and_one_job
Rule: a job's key names the thing it works on, not the person who started it
```

### A plan with only an exact time was never told

```text
2026-12-13 | found in: review
What broke: the plan job and the introduction only spoke of a plan with a place or a time in words; a plan with only meet_at was skipped, yet the reminder still went out about "the place you agreed" (src/agent/matching/hosting.py)
Fix: tests/test_match_asking.py::test_a_plan_with_only_an_exact_time_is_told_and_reminded_without_a_made_up_place
Rule: the model is told plainly what is not set, never given a stand-in it can repeat as fact
```

### A late ask after the other person said no was never followed up

```text
2026-12-13 | found in: review
What broke: if B passed while A's ask was being written, A got the ask and never heard it was off (src/agent/matching/asking.py)
Fix: tests/test_match_hosting.py::test_an_ask_written_while_the_other_says_no_is_followed_by_not_this_week
Rule: after a message goes out, read the state again and act on any change made meanwhile
```

### Admin pick polling: wrong pool, no end, an audit row per poll

```text
2026-12-13 | found in: review
What broke: a pick result showed on whichever pool was open when it finished, the poll never stopped on a stuck run, and each poll wrote an audit row (apps/admin/src/pages/pools.js, src/admin/match_routes.py)
Fix: apps/admin/src/pools.test.js::"pollPick stops when the page is left, and gives up on a run that does not move"; tests/test_match_pick_job.py::test_polling_while_it_runs_writes_no_audit_rows_and_the_result_writes_one
Rule: a poll loop has a way out (page left, no progress) and keeps its result with what it was about
```

### Landing support email had no test of the built page

```text
2026-12-13 | found in: review
What broke: the only test of the landing support email looked for a word in vite.config.js, so the plugin could be dev-only or dropped and the live contact page would show %SUPPORT_EMAIL% (apps/landing/vite.config.js)
Fix: apps/web/src/lib/landingSupportEmail.test.ts::"the landing build fills the support email in contact.html"
Rule: a build-time change is tested on the built output, not by searching the config text
```

### Encrypt backfill crashed on rows already encrypted

```text
2026-12-12 | found in: CI
What broke: the backfill used a name imported only inside another function, so it crashed on any row that was already encrypted and could not be run twice (scripts/data_ops/encrypt_existing_sensitive_data.py)
Fix: tests/test_security_encryption.py::StorageEncryptionTest::test_backfill_script_run_again_skips_rows_that_are_already_encrypted
Rule: none needed (the lint stage catches an undefined name)
```

### Calendar tests failed once the real date moved on

```text
2026-12-12 | found in: CI
What broke: two tests passed a fixed "now" but the saved memory took the real date as its start, so a weekly habit was "not begun yet" (tests/test_memory_dates.py)
Fix: the two tests now set valid_from; none in code, the code was right
Rule: a test with a fixed "now" must also fix every date the code reads from the saved row
```
