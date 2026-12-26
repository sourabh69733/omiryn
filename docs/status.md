# Status

Updated: 2026-12-26

Only the manager edits this file. One line per item. Longer detail goes in
its own doc, linked from the item.

## Now
- Better "ask my AI" answers and the 13 share link findings (step 1 of the bio plan, your yes, 2026-12-25): built in local_b641e0ba on branch `claude/competent-northcutt-c6bed5` at 0bde265b. Checked by the manager on 2026-12-25: full gate passes on `main` plus the change (2,391 tests); 19 of 20 made-up wrong figures caught and 0 of 20 true sentences refused; in my own Postgres races 444 rounds gave no deadlock, lost answer or leftover (the old code lost answers and left questions of deleted chats); 10 questions at once never pass a limit of 4 (old code: all 10). All 13 findings fixed. That check was of 0bde265b; the branch then changed (prompts, check rules, time of day in the number check; now 5a072a38) after real-model runs you approved in that session on 2026-12-25 and 26. The new part had its own security review (one medium, one low, both fixed) and was checked again by the manager on 2026-12-26: full gate passes on `main` plus the change (2,393 tests), same results in my figure tests, no change in storage code since the races. Merged into local `main` on 2026-12-26 (your yes, 62d1a5a7), the same code the gate passed on. Not pushed, not deployed; links stay off. Real models, run 3: 132 answers shown, 0 of 66 bad hand-marked answers let through, 1 of 117 covered questions got "I don't know", 8 of 49 good hand-marked answers stopped. Gate A has not passed: the judge model flagged 6 answers, which look like judge mistakes. All runs together cost about $0.52. Not tested: a real phone, the live server. Known and left: two figures swapped inside one line are caught only by the check model; link counts without text stay up to 90 days after an account is deleted; a question costs about double, near 3 paise (estimate).
- Old draft profile routes (`/extract`, `/api/drafts`; no app calls them) removed, and the regular cleanup deletes every row they saved, which hold text without encryption (your yes, 2026-12-25): built in local_f59a6f7c on branch `claude/remove-drafts` at 74eb8646. Checked by the manager on 2026-12-25: full gate passes on `main` plus the change (2,307 tests); in my own Postgres races with cleanups, a clear, an account delete and an old server's saves, 360 rounds gave no error or deadlock and one more cleanup left no draft. Merged into local `main` on 2026-12-25 (your yes, 793c723b), the same code the gate passed on. Pushed on 2026-12-25 (not by this manager), not deployed. The first server start after the deploy deletes all live drafts for good. After the deploy: check `draft_profiles` is empty about a day later (needs `AGENT_JOBS_ENABLED` on), and delete old database backups by hand.
- Message text in the live-events table (`realtime_events`): it was stored without encryption for up to about a day, and no delete removed it. Fixed in local_f59a6f7c on branch `claude/realtime-no-text` at 26421d22: rows only say where a message is. Checked by the manager on 2026-12-25: full gate passes on `main` plus the fix (2,306 tests); in my own races with two servers on Postgres the old code left text in 1,920 of 2,400 rows, the fixed code in none of 3,600; a deleted message was pushed at most 0.7 ms after the delete (old code: up to 526 ms). Merged into local `main` on 2026-12-25 (your yes, b327b64c), the same code the gate passed on. Pushed on 2026-12-25, not deployed. Known and left: chat ids and positions stay for about an hour; during a deploy, rows from the old server still hold text for a few minutes.
- "Clear Omi" now also deletes draft profiles from the old `/extract` route: built in local_f59a6f7c on branch `claude/clear-drafts` at 92301d93 (your yes there, 2026-12-25). Checked by the manager on 2026-12-25: full gate passes on `main` plus the fix (2,292 tests); in my own Postgres races the old code kept the drafts after every clear, the fixed code none in 311 races, with no deadlock. Merged into local `main` on 2026-12-25 (your yes, a595ede7), the same code the gate passed on. Pushed on 2026-12-25, not deployed. Known and left: people who cleared before the deploy keep old drafts until they clear again.
- "Clear Omi" gap (a model call already running at a clear could still save some things from the cleared chats): fixed in local_f59a6f7c on branch `claude/clear-late-saves` at 07e0cf75. Checked by the manager on 2026-12-25: full gate passes on `main` plus the fix (2,289 tests); in my own Postgres races the old code left rows behind 90 times in 139 races, the fixed code none in 550, with no deadlock; a chat started right after a clear works as normal. Merged into local `main` on 2026-12-25 (your yes, 47ee2202), the same code the gate passed on. Pushed on 2026-12-25, not deployed. Known and left: match pairs saved before a clear stay, and one judged but never proposed can be used for up to a week.
- Rows left after an account is deleted (a background job that ends late could still save one): fixed in local_f59a6f7c on branch `claude/busy-hawking-6d76fa` at 7fac8101. Checked by the manager on 2026-12-24: full gate passes on `main` plus the fix (2,268 tests); in my own Postgres races with late saves the old code left 41 rows in 100 races, the fixed code none in 362, with no deadlock. Merged into local `main` on 2026-12-24 (your yes, 573e16dc), the same code the gate passed on. Pushed on 2026-12-25, not deployed.
- Database deadlock on Postgres when a message or memory is deleted while another change runs (the delete fails): fixed in local_41fd9f43 on branch `claude/forget-lock-order` at 9049e6f8. Checked by the manager on 2026-12-24: full gate passes on `main` plus the fix; in my own races on Postgres 16 the old code deadlocked in 22 of 352, the fixed code in 0 of 708, and nothing deleted was left behind. Merged into local `main` on 2026-12-24 (your yes, 06f9f66b), the same code the gate passed on. Pushed on 2026-12-24, not deployed.
- "Bring it back" on a rejected memory now really restores it, or says why it can't. Built in local_41fd9f43, checked by the manager (full gate passes, 2,223 tests; restore tried through the real API), merged into local `main` on 2026-12-24 (your yes, ce589f63), the same code the gate passed on. Pushed on 2026-12-24, not deployed. Not tested: real models, the final page wording in a browser. Known and left: it refuses when Omi has since learned another fact under the same label, even if both are true.
- Merged on 2026-12-22 (your yes): `feature/ask-my-ai` into local `main` as `b9eeb696`, the same code the full gate passed on (2,060 tests). Not pushed, not deployed.
- Review and testing, 2026-12-22: share links, memory, replies and crisis read by three reviewers; top findings re-run by the manager, two of them in the running app. 44 findings: 4 serious (all memory), the rest medium or low. Nothing private reaches a link visitor. Not tested: real models, Postgres, the live server.
- Fixes from that review (your yes, 2026-12-22), done in local_41fd9f43 on branch `claude/review-fixes` at db2069db. Checked by the manager on 2026-12-24: full gate passes on a copy of this branch plus the fixes (2,186 tests), the review's probes come out right except the known repeat below, no crisis test message lost its flag, a provider outage no longer loses facts, and 24 of 24 of my own card cases are right. Merged on 2026-12-24 (your yes) into `feature/ask-my-ai` (b6742503) and local `main` (fd70feb7), the same code the gate passed on. Pushed on 2026-12-24 (not by this manager), not deployed. Not tested: real models, real Telegram and WhatsApp; Postgres only for the locking. Known and left: a crash between two saves can repeat a memory; the card filter compares words, so a rejected fact in quite different words can stay. The 13 share link findings were fixed later, see the "ask my AI" answers line.
- Creator idea (yours, 2026-12-22): a link in bio with a personal agent for creators. Research done on Opus 5.5: `reports/creator-agent-link-research-2026-12-22.md` (local only), notes in `research_notes/Creator agent link/` (not committed). Verdict: test first and narrower, as "check this brand ask for me" for Indian creators with 10K to 500K followers; don't build a general bio-link agent, since Linktree, Beacons and SuperProfile shipped inbox sorting in the last three months. Checked by me: seven key sources re-opened, six claims hold, and the two I flagged (Meta AI Studio, and where the 15% comes from) are corrected in the report. No interviews were done. You decided on 2026-12-22 to build it as a creator bio page plus an assistant, not a link agent. Technical plan written: `docs/creator-bio-plan.md` (not committed), about 19 working days on top of the ask my AI code. Nothing is built; no worker started until you OK the plan.
- [brand.md](growth/brand.md) short description: reworded to match the new landing pages and confirmed by you. Merged into `feature/ask-my-ai` on 2026-12-20 (21e0614f), full gate passes after the merge.
- Home page example: every example has the person writing first and Omi remembering in its reply; no line says Omi follows up or reminds. Merged into `feature/ask-my-ai` on 2026-12-20 (3915b3eb), full gate passes after the merge (2,060 Python tests). Not deployed.
- 30-day test: the owner chose to run it on 2026-12-19 (GCP stays on). Not started: day 1 is the deploy, which still needs a yes.
- Landing fixes (no more "a place to eat nearby"; the contact form and page counts post to the API's own address) and the stand-in results: merged into `feature/ask-my-ai` on 2026-12-19 (5aee93b3), full gate passes after the merge (2,060 Python tests). Not deployed. The live form can only be tried after the deploy.
- Reply fixes (no egging on self-harm jokes, fitting crisis advice, readable Hindi, safety page, prompt v4.8 as the default) and the crisis timeout fix (a stand-in model, then a general helpline note when nobody could check a message): merged into `feature/ask-my-ai` on 2026-12-18 (f094f183), full gate passes after the merge (2,056 Python tests). Not deployed. Stand-in tried on the real model on 2026-12-18, both checks forced to fail: 0 of 59 made-up crises missed, 1 of 83 false alarms, $0.16; I checked the raw reports. Details and what is still open: [crisis-replies.md](crisis-replies.md).
- Crisis replies, `?ref=` counts and the chat-first landing pages: merged into `feature/ask-my-ai` on 2026-12-17 (7855efc4), full gate passes after the merge. Not pushed or deployed. Real-model try on 121 made-up messages: 3 of 61 crises missed at first sight, 0 after tuning on those same messages, 9 of 60 false alarms.
- [vision.md](vision.md) and [needs.md](needs.md) signed off by the owner on 2026-12-15; targets and rules for the 30-day test are in [growth/aim.md](growth/aim.md). Committed on `feature/ask-my-ai`; that branch is now on GitHub.
- Working branch is `main` since 2026-12-24 (you switched the shared folder); it holds everything from `feature/ask-my-ai`.

## Next
- With two servers running, a live event is now and then skipped (5 of 480 chats with the old code, 3 of 720 with the new, in my races). A missed message shows with the next one or when the chat is opened again. Older than the fix above.
- Flaky test: `test_a_message_after_the_last_restart_still_gets_a_reply` (`tests/test_message_bursts.py`) needs messages 0.1 s apart, so it can fail the gate on a busy Mac. Make it not depend on timing.
- Crisis check, worth a second run: on the same 142 made-up messages Gemma (the reply model) gave 1 false alarm and the small check model 12, with no crisis missed by either. Gemma as the main check costs about $0.05 more per 1,000 messages. One run each, so not proven yet.
- Deploy: the live API runs `52593c5b` from 2026-12-06 (an earlier note here said 3 November, which was wrong); the websites are older. Steps: [deploy-checklist.md](deploy-checklist.md).
- Stranger test after the deploy: sign up as an outsider, first reply, `?ref=` counts ([stranger-check.md](growth/stranger-check.md)).
- Privacy: run `scripts/data_ops/scrub_debug_text.py --apply` on prod after a backup.

## Blocked
- 30-day test and outreach: start the day the new build goes live, so they wait on the deploy go-ahead.
- Ask my AI link test (built, switch off, [plan](ask-my-ai-plan.md)): waits on the deploy and on privacy wording.
- Support email `hello@omiryn.com`: code ready, the mailbox is not live.
- Reply backup on a second provider: built, off; that provider sees the chat, privacy wording not checked.
- Matching: built, judge says yes to all 6 made-up people, not validated; parked.
- Android app on `mobile/android` (own worktree): not merged or pushed; iOS parked.

## Need you
- "Ask my AI" answers: Gate A has to pass before links are switched on, and its judge model wrongly flags true answers. Fix the judge, give it bad answers it must catch, and judge the 132 saved answers again (about ₹2 to ₹5)?
- Before links are switched on: two privacy page lines are slightly off now (partly answered questions can be shown to the owner too; a question that failed in an outage is not in the log), and Cloud Run's own request log keeps full link addresses until a log exclusion is set.
- Bio page and assistant plan (`docs/bio-assistant-plan.md`, local only, 2026-12-25; takes over from `docs/creator-bio-plan.md`): first group decided: creators (you, 2026-12-25). Step 1 (better answers and the 13 share link findings, also needed by "ask my AI"): merged on 2026-12-26, see Now. Still your calls: third person or first person, a separate domain for public pages, which 12 creators to ask about their last 30 days of messages (step 0, no code), and whether this or the 30-day test goes first.
- Outreach drafts in `docs/growth/reach-queue.md` (local only): about 12 post drafts still say Omi follows up or checks in on plans and finds places nearby. Have them reworded too, before any post goes out?
- Privacy and Terms: the worker changed their wording (places, introductions, Telegram and WhatsApp "may not be available to you yet") and dated both December 19, 2026. Legal text, so read it.
- Safety page: it still has a Consent section about "deeper connection" and meeting in person. Keep it, or reword it?
- The GitHub repo is public. Should it be private? Everything pushed to `main` and `feature/ask-my-ai` since `52593c5b`, up to the push of 2026-12-25 18:33 (`d86699b8`), was scanned: no keys, passwords, outreach names, phone numbers, home folder paths or real chats found. Your Gmail is in it, and was public before. These planning notes are public too. The first push came from the Sync button in VSCodium, which sends whatever is committed; the four after it were not made by this manager either.
- Read the real crisis replies before real users see them (`.claude/worktrees/crisis-replies-fix/reports/evals/2026-12-17/194034__crisis.md`, local only).
- Old growth worktree: may its two unfinished edits be undone? The finished work is merged.
- Go-ahead to deploy to the old `omiryn` project (it is the live one), after the landing fixes are merged and the branch is in `main`.
- Before the deploy: check `.gcp.env` holds every setting the live service needs, since the script replaces them all.
- Spending: set a limit at DeepInfra, and allow a budget alert on the GCP project. Read on 2026-12-19: no monitoring alerts exist; daily backups succeed, but a restore was never tested.
- Someone outside your Google account to sign in on a phone right after the deploy, then delete the account again.
- Ask my AI: privacy wording, lawyer review, and a try on your phone inside Instagram and WhatsApp.
- 30-day test rule: what to do if 8 or more return but fewer than 5 say "very disappointed" (the rules don't cover it). Must be set before day 1.
- 30-day test: my split of the [stranger check](growth/stranger-check.md) blockers. Must be done: new pages and app live, outside sign-in, crisis replies, spend limit, delete account. Can wait: slow first reply after a quiet spell (11 s), the `api.omiryn.com` address, matching. OK?
- Vision: four smaller lines in [vision.md](vision.md) still say `TODO: confirm`.
- `docs/growth/reach-queue.md` is not committed: it names real Blind posters (handle, employer, link to their post). Keep it local, or have those parts removed first.
- Set up the `hello@omiryn.com` mailbox before the deploy: omiryn.com has no mail record at all (checked 2026-12-19), so mail bounces, and the contact page shows that address when the form fails.
- Privacy wording for the second reply provider before it is turned on.
- Archive finished or stale sessions: every Omiryn session below except this manager is idle; the ones marked done or stale can go.

## Sessions
- local_afa210a7: Omiryn manager (this session, started by Brain): keeps this note, working.
- local_b641e0ba: better "ask my AI" answers and share link findings, idle; merged, waits for your answer on the judge.
- local_f59a6f7c: done; its account delete, "Clear Omi", draft profile and live-events text fixes are all merged. Old draft routes removed, merged too.
- local_41fd9f43: deadlock fix, "Bring it back" and the review fixes, idle; done and merged.
- local_d3979f54: research on the creator link idea, idle; done and checked.
- local_ef1ddfd9: growth stage 1 fixes, idle; done and merged.
- local_ea433c53: vision, needs and roadmap, waiting on you to continue `/devkit:roadmap`. Until it is done, only this session edits `docs/roadmap.md`, `docs/architecture.md` and `docs/needs.md`.
- local_9767fc3e: growth stage 1 brand, aim, reach (`docs/growth/`), idle.
- local_00f61453: agent architecture review, Ask my AI card fixes committed on 2026-12-16; not checked by this manager.
- local_00cf9726: matching backend fixes (commits of 2026-12-13), idle; done.
- local_6ea83bdd: two features through /devkit:feature (support email, reply backup), idle; done.
- local_2cac6d2c: weekly problem map (2026-12-14), unread; done.
- local_3cdc42e8: devkit gate and rules files, idle; done.
- local_38f0ffb3: UI/UX, PR 7 merged, idle; done.
- local_37b82456: ECC explainer video, idle; stale.
- local_07a792dc: "RO" (pinned), idle; unknown, yours.
- local_c6870985: weekly problem map (2026-12-07), idle; stale.
- local_5d270663: weekly problem map (2026-11-30), idle; stale.
- local_8a11e961: weekly problem map (2026-11-23), idle; stale.
- local_e450eab6: weekly problem map (2026-11-16), idle; stale.
- local_531ae500: weekly problem map (2026-11-12), idle; stale.
- local_5e42aa5c: admin portal sync and redesign, idle since 2026-12-06; stale.
- local_b29fbec1: model capabilities comparison, PR merged, idle; done.
- local_ffbd8530: "Talk to my Omi" feature, idle since 2026-11-24; stale.
- local_87d1be46: personal AI agents research, idle since 2026-11-16; done.
- local_b40d8791: Android and iOS app planning, idle since 2026-11-15; stale.
