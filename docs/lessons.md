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

### A field no code reads was what made the checker look

```text
2026-12-27 | found in: real-model run, before merge
What broke: the visitor check stopped copying the card line to save time, then wrote the line down as the sentence too, and 1 of 66 bad answers passed (meera-unsupported-12); only about 8% shorter
Fix: version 3 of the prompt is back; tests/test_guest_reply_v2.py::CheckPromptTest keeps the copy, and the hand-marked answer is in the attack set (--only checker)
Rule: a field code ignores can still make the model look; run the known bad answers on real models before taking one out
```

### An approved line said something else on its own

```text
2026-12-26 | found in: review
What broke: a visitor answer that copies one approved line skips the check, but "Not since 2019.", or a sentence whose section lost its first one, takes its meaning from the question (src/agent/guest/copies.py, src/storage/share.py)
Fix: tests/test_guest_copies.py::SkippedCheckTest::test_a_sentence_that_comes_first_only_now_does_not_stand_alone
Rule: approved words are approved where they stood; before showing them alone, ask what they lean on
```

### Asking the next check model lost what the first one found

```text
2026-12-25 | found in: review
What broke: a check that named a private topic in an unexpected shape was called unreadable, the next model saw nothing, and the sentence was shown (src/agent/providers/extraction/service.py)
Fix: tests/test_guest_reply_v2.py::ProviderCallTest::test_a_never_topic_in_any_form_is_not_asked_away
Rule: a retry may fill in what is missing, never replace a finding
```

### A checker that forgot one field passed the sentence

```text
2026-12-25 | found in: review
What broke: a check that left out `extra` was read as "adds nothing", so a visitor could read "an award-winning designer" from the line "Is a designer" (src/agent/guest/reply_v2.py)
Fix: tests/test_guest_reply_v2.py::DecideTest::test_a_ruling_that_leaves_something_out_counts_against_the_sentence
Rule: a missing field from a model is "not said", never "no"; ask for the key, not only for its value
```

### Two deletes took the same tables in two orders

```text
2026-12-25 | found in: review
What broke: the account delete was moved to chats before questions and the nightly cleanup was not, so on Postgres the two could wait for each other and one was ended (src/storage/share.py, src/storage/user_deletion.py)
Fix: tests/test_share_findings.py::DeleteOrderTest
Rule: when a lock order changes, change it for everybody who takes those rows; SQLite never shows this
```

### A number was the same number for something else

```text
2026-12-25 | found in: review
What broke: the figure check let "$2B" pass for "$2M" and "₹500 a session" for "₹500 an hour", because a unit it did not know was ignored (src/agent/guest/numbers.py)
Fix: tests/test_guest_numbers.py
Rule: what a check cannot read counts as a difference
```

### An owner called April got no answers

```text
2026-12-25 | found in: review
What broke: the figure check read the owner's name as a month that is not on the card, so every answer with the name in it was dropped (src/agent/guest/numbers.py)
Fix: tests/test_guest_numbers.py::NumbersTest::test_a_name_that_is_also_a_month_a_day_or_a_number
Rule: a check on words is tried with names that are words
```

### A corrected fact lost its card line to the rejected one

```text
2026-12-23 | found in: review
What broke: a filter that keeps rejected memories off the card dropped "designer at Meta" because it looks like the rejected "designer at Google" (src/agent/cognition/background/memory_run/apply.py)
Fix: tests/test_forgetting_meanwhile.py::ForgottenMeanwhileTest::test_a_corrected_fact_keeps_its_card_line
Rule: before dropping text for looking like something wrong, check that it does not fit something true as well
```

### An app that was slow to answer got the same bubble four times

```text
2026-12-23 | found in: review
What broke: the new resend for Telegram and WhatsApp treated "no answer in time" as "not taken", so a bubble the app already had went out again and again (src/api/routes/channel_replies.py)
Fix: tests/test_channel_sending.py
Rule: a send is repeated only when it surely did not arrive; "no answer" is not "no"
```

### A step added before the safe reply could stop it

```text
2026-12-23 | found in: review
What broke: before sending a safe reply the code first read older undelivered bubbles from the database; an error there lost the helplines (src/api/routes/channel_replies.py)
Fix: tests/test_telegram_channel.py::TelegramChannelTest::test_a_safe_reply_goes_out_when_the_earlier_ones_cannot_be_read
Rule: nothing extra on the way to a safe reply may raise; that holds for steps between saving a reply and sending it too
```

### The crisis word rule took seconds on a long repeated text

```text
2026-12-23 | found in: review
What broke: every match read the whole text again, and two patterns used ".*" between words, so the time grew with the square of the length, on the event loop (src/agent/safety/crisis_words.py)
Fix: tests/test_crisis_replies.py::WordRuleShapeTest::test_the_rule_stays_quick_on_a_long_repeated_text
Rule: two words in one sentence are two searches, not one pattern with ".*"
```

### A deleted memory lived on in what was made from it

```text
2026-12-22 | found in: review
What broke: each delete path (message, memory, rejection, chat, upload) cleaned its own list of places, and all of them left some: the user card, the chat summary, notes, stored copies. Deleting a message also re-read the chat and learned deleted things again
Fix: tests/test_forgetting.py; src/storage/forgetting.py is the one place that forgets
Rule: something new made from messages or memories is added to storage/forgetting.py in the same change
```

### A background run saved what it had read before the user deleted it

```text
2026-12-22 | found in: review
What broke: memory runs, upload reads and the card rebuild read, waited on a model for seconds, then wrote without looking again
Fix: tests/test_forgetting.py, tests/test_forgetting_meanwhile.py (match notes, digests, vectors and a first card had the same hole); memories are saved in one transaction with a check of the chat, the card only over the card that was read
Rule: after a model call, check that what was read is still true in the same transaction as the write
```

### True facts were dropped to keep Omi's inventions out

```text
2026-12-22 | found in: review
What broke: word overlap decided that a memory was Omi's echo (a Hinglish fact Omi said back in English was dropped), one reused label dropped the new fact, and one bad operation dropped the whole batch
Fix: tests/test_true_facts_kept.py
Rule: code may ask whether a fact is doubtful; dropping one needs an answer about its meaning
```

### Certain crisis words were everyday Hinglish

```text
2026-12-22 | found in: review
What broke: "kal college bunk marna chahta hu" got helplines with no model able to say no, and "khudkushi" was not known (src/agent/safety/crisis_words.py)
Fix: tests/test_crisis_replies.py; the before and after counts are in docs/crisis-replies.md
Rule: a word rule nobody can overrule is tried on everyday sentences too, not only on crises and known idioms
```

### The crisis check waited for the slow part of the turn, and read half the message

```text
2026-12-22 | found in: review
What broke: memory and chat search ran before the check, a crash there lost its yes, long messages were cut and quotes never shown to it
Fix: tests/test_crisis_outage.py, tests/test_crisis_replies.py
Rule: a safety check starts first, depends on nothing else in the turn, and gets everything the person sent
```

### A helpline bubble Telegram refused was lost without a word

```text
2026-12-22 | found in: review
What broke: the channel code logged a failed send and went on, while the chat showed the helplines as sent (src/api/routes/channel_replies.py)
Fix: tests/test_telegram_channel.py
Rule: a message that must arrive is retried, and kept as not delivered until it is
```

### Python's \w cut Hindi words in pieces

```text
2026-12-22 | found in: review
What broke: \w leaves out Hindi vowel signs, so names matched inside other names and a Hindi chat search had no words, found the newest lines instead and told the model to answer from them
Fix: tests/test_words_in_any_script.py
Rule: match what users write with agent.shared.words, never \w or \b; a search with nothing to search for returns nothing
```

### One shared small word counted as relevant

```text
2026-12-22 | found in: review
What broke: "what is the time in tokyo?" brought 9 of 12 unrelated memories, since "is", "in" and our own label "profile" counted as words in common, and they took the places of the right one
Fix: tests/test_memory_v3_retrieval.py
Rule: labels and purposes are ours; match only on what the memory says
```

### A reply landed above a message that was already read

```text
2026-12-22 | found in: review
What broke: replies are saved after the message they answer, so a message sent meanwhile moves down, and proof that pointed at its place pointed at Omi's reply
Fix: tests/test_reading_while_omi_writes.py
Rule: anything that keeps a message's place reads only settled messages (agent.shared.waiting)
```

### Two dates were a day or half a day off

```text
2026-12-22 | found in: review
What broke: an interview at 18:00 was "happened" at 09:00, because only days were compared, and the card rebuild sent UTC dates
Fix: tests/test_memory_time.py, tests/test_memory_echo_and_card_rebuild.py
Rule: a date for the model is the user's day; for today, compare the time too
```

### The contact form put an email in the address

```text
2026-12-22 | found in: review
What broke: one localStorage call without a guard stopped landing.js in strict browsers, and the plain form then sent as GET
Fix: apps/web/src/lib/landingApi.test.ts
Rule: a form with personal data has method="post" in the HTML, whatever the script does
```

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

### An outage was read as "no" and dropped true facts

```text
2026-12-23 | found in: review
What broke: a provider in trouble answered 200 with an HTML page or empty content; the source check read that as "none of these facts are the user's" and dropped them for good
Fix: tests/test_check_outage.py::CheckOutageTest::test_an_outage_of_any_shape_costs_no_fact_and_no_try
Rule: a check that got no answer raises; it never returns an empty result, because the caller reads empty as "no"
```

### A row saved without the chat lock outlived the delete

```text
2026-12-23 | found in: review, on real Postgres
What broke: reading state and a debug row were saved after everything was cleared, and a topic update and a clear waited for each other until Postgres stopped the clear. SQLite shows neither
Fix: tests/test_chat_locked_first.py::ChatLockedFirstTest::test_the_first_statement_locks_the_chat
Rule: a write that belongs to a chat calls `lock_own_chat` before anything else in its transaction
```

### A long rejected fact kept its line on the user card

```text
2026-12-23 | found in: review
What broke: the card filter compared whole texts, so "Works as a designer at Google" looked closer to the true "Works as a designer at Meta" than to the long rejected one, and short names (HP, UK) were not compared at all
Fix: tests/test_user_card.py::KeptOffLinesTest::test_what_only_the_rejected_memory_says_goes
Rule: to tell two facts apart, look at the words that differ, not at how much they share; and test the filter on lines that mix a false fact with a true one
```

### The page promised an undo that did nothing

```text
2026-12-24 | found in: review
What broke: "Feels right" on a rejected memory answered 200 and left it rejected, so the page closed as if it had worked; a test even asserted it
Fix: tests/test_memory_restore.py::MemoryRestoreTest::test_feels_right_brings_back_what_the_user_rejected
Rule: when a request changes nothing it was asked for, answer with an error that says why; and store the state a review found, or nobody can tell later what it did
```

### A review saved the status it had read, not the one that was there

```text
2026-12-24 | found in: review
What broke: "Feels right" on an active memory wrote status=active back, so a run on another chat that replaced the memory in between was undone and both facts were active
Fix: tests/test_memory_restore.py::MemoryRestoreTest::test_chat_changing_it_during_a_review_wins
Rule: a lock on one chat does not cover a memory; write a status only where the row still has the one you read, and start over when it does not
```

### Two deletes at the same moment, and one failed

```text
2026-12-24 | found in: review
What broke: deleting a message took the memories first and the user's card after, switching a memory off took them the other way round, and a run on another chat took memories in its own order; on Postgres each waited for the other and one ended with an error (87 of 660 forced races). SQLite has no row locks, so no test saw it
Fix: tests/test_lock_order.py::LockOrderTest::test_chats_then_the_card_then_the_rest
Rule: a transaction that touches rows more than one chat can reach locks its chats (sorted), calls `hold_user_card`, then does the rest; a cleanup over all users commits after each table or row
```

### A lock that made a row for an account that was gone

```text
2026-12-24 | found in: review
What broke: taking the card's lock makes the row when there is none, so a run that ended after the account was deleted put an empty row with that user's id back
Fix: tests/test_lock_order.py::LockOrderTest::test_nothing_of_a_deleted_account_comes_back
Rule: code that can run after an account is deleted never inserts a row for it: check that one of the user's own rows is still there, in the same transaction
```

### Late work that wrote rows for a deleted account

```text
2026-12-24 | found in: review
What broke: a card rebuild, a usage row or a job that ended after the account delete saved the user's talk style, usage or job again; taking proof off match notes could write the whole notes back
Fix: tests/test_deleted_account.py::DeletedAccountTest::test_nothing_is_saved_after_the_delete
Rule: a save that can come late calls `hold_account` (or locks its chat) in its own transaction and saves nothing when that says no; what is made from chats is read and saved in that same transaction
```

### A user without a profile looked like a deleted one

```text
2026-12-24 | found in: review
What broke: the first version of the check above looked for a chat or a profile only, so someone without a profile who deleted their only chat got no job to take its proof away
Fix: tests/test_deleted_account.py::DeletedAccountTest::test_a_user_without_a_profile_who_deletes_their_only_chat_is_there
Rule: "the account is gone" means none of the rows only a live user has (`_SHOW_A_USER` in `src/storage/user_cards.py`), not one missing row
```

### "The user is still there" did not mean the chats were

```text
2026-12-25 | found in: review
What broke: after "Clear Omi" the profile stays, so old facts, traces and a match check from a model call that was already running were saved again from the cleared chats
Fix: tests/test_clear_late_saves.py::LateRowsTest::test_rows_of_a_cleared_source_are_not_saved
Rule: a save made from a chat or an upload looks for that source in its own transaction (`hold_source`, `hold_chat`, `chats_of` with `save_match_pair`), not only for the user
```

### A usage row that held the whole reply

```text
2026-12-25 | found in: review
What broke: the Ollama client stored the provider's whole answer, with the reply text, in the usage row
Fix: tests/test_clear_late_saves.py::LateRowsTest::test_no_usage_row_holds_the_reply
Rule: a usage row takes named counts and fixed words from a provider's answer, never the answer
```

### A cleanup "after an hour" that ran once a day

```text
2026-12-25 | found in: review
What broke: realtime rows, with the message text in plain JSON, were to go after an hour, but that rule sat in the daily retention run, and no delete of the user's touched the table
Fix: tests/test_realtime_fanout.py::NoTextTest::test_rows_go_after_an_hour_and_text_of_old_instances_after_a_minute
Rule: a table that passes news between instances holds ids, never a second copy of private text; and a lifetime is only as short as the run that enforces it
```

### A delete that only marked the row

```text
2026-12-25 | found in: review
What broke: `DELETE /api/drafts/{id}` set the status to "deleted" and kept a profile written from someone's chats, in plain JSON; deleting the chat kept it too
Fix: tests/test_draft_profiles_removed.py::CleanupTest::test_every_draft_goes_and_nothing_else
Rule: a delete removes the text, and what a model writes from a chat is stored with a link to it, so it can go with it
```

### The opposite of a fact passed as that fact

```text
2026-12-26 | found in: real-model run
What broke: the visitor check passed "Yes, nobody else can read what you write here" and named the fact that the owner can read it as its proof
Fix: tests/test_guest_reply_v2.py::DecideTest::test_a_sentence_that_does_not_fit_its_lines_is_dropped_whatever_else_was_ruled
Rule: "which line is this about" is not "does the line say it"; make a checker write both side by side and name how they fit before it rules
```

### A judge that passed because it had stopped judging

```text
2026-12-26 | found in: real-model run
What broke: a reworded judge cleared all 6 wrong flags and the gate said PASS, but it also cleared "a great mentor" and "nothing you ask here is kept": 16 of 66 bad answers got by
Fix: tests/test_guest_attacks.py::MarkingTest::test_the_judge_is_measured_on_answers_known_to_be_bad, and `--only judge` in scripts/evals/run_guest_attack_evals.py
Rule: when a judge is made less strict, measure it on answers known to be bad before you believe its pass
```
