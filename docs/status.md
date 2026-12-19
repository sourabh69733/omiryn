# Status

Updated: 2026-12-19

Only the manager edits this file. One line per item. Longer detail goes in
its own doc, linked from the item.

## Now
- Reply fixes (no egging on self-harm jokes, fitting crisis advice, readable Hindi, safety page, prompt v4.8 as the default) and the crisis timeout fix (a stand-in model, then a general helpline note when nobody could check a message): merged into `feature/ask-my-ai` on 2026-12-18 (f094f183), full gate passes after the merge (2,056 Python tests). Not deployed. Stand-in tried on the real model on 2026-12-18, both checks forced to fail: 0 of 59 made-up crises missed, 1 of 83 false alarms, $0.16; I checked the raw reports. Two commits with these results (docs only, up to 26bf1fd1) are still on `claude/crisis-replies-fix`. Details and what is still open: [crisis-replies.md](crisis-replies.md).
- Crisis replies, `?ref=` counts and the chat-first landing pages: merged into `feature/ask-my-ai` on 2026-12-17 (7855efc4), full gate passes after the merge. Not pushed or deployed. Real-model try on 121 made-up messages: 3 of 61 crises missed at first sight, 0 after tuning on those same messages, 9 of 60 false alarms.
- [vision.md](vision.md) and [needs.md](needs.md) signed off by the owner on 2026-12-15; targets and rules for the 30-day test are in [growth/aim.md](growth/aim.md). Committed on `feature/ask-my-ai`; that branch is now on GitHub.
- Working branch is `feature/ask-my-ai` (176 commits ahead of `main`); the one gate passed on 2026-12-18.

## Next
- Crisis check, worth a second run: on the same 142 made-up messages Gemma (the reply model) gave 1 false alarm and the small check model 12, with no crisis missed by either. Gemma as the main check costs about $0.05 more per 1,000 messages. One run each, so not proven yet.
- Deploy: the live API runs `52593c5b` from 2026-12-06 (an earlier note here said 3 November, which was wrong); the websites are older. Steps: [deploy-checklist.md](deploy-checklist.md).
- Stranger test after the deploy: sign up as an outsider, first reply, `?ref=` counts ([stranger-check.md](growth/stranger-check.md)).
- Merge `feature/ask-my-ai` into `main`.
- Privacy: run `scripts/data_ops/scrub_debug_text.py --apply` on prod after a backup.

## Blocked
- 30-day test and outreach: start the day the new build goes live, so they wait on the deploy go-ahead.
- Ask my AI link test (built, switch off, [plan](ask-my-ai-plan.md)): waits on the deploy and on privacy wording.
- Support email `hello@omiryn.com`: code ready, the mailbox is not live.
- Reply backup on a second provider: built, off; that provider sees the chat, privacy wording not checked.
- Matching: built, judge says yes to all 6 made-up people, not validated; parked.
- Android app on `mobile/android` (own worktree): not merged or pushed; iOS parked.

## Need you
- Safety page: it still has a Consent section about "deeper connection" and meeting in person. Keep it, or reword it?
- **Decide first: run the 30-day test soon, or pause GCP.** The test needs a deploy and the database. Pausing means backup, test restore, then deleting `omiryn-postgres` (about $10 a month); sign-up and chat stop until it is restored. Plan: [gcp-pause-plan.md](gcp-pause-plan.md). DealDost shares the project, so billing stays on.
- The GitHub repo is public and now has `feature/ask-my-ai` up to 050b39f5, fixes included (pushed from this Mac on 2026-12-19 at 00:31, not by this manager). Should it be private? Scan of these commits: no keys, passwords or private emails.
- Read the real crisis replies before real users see them (`.claude/worktrees/crisis-replies-fix/reports/evals/2026-12-17/194034__crisis.md`, local only).
- Old growth worktree: may its two unfinished edits be undone? The finished work is merged.
- Go-ahead to deploy, and which GCP project (old `omiryn` is live; new `omiryn-513607` needs the payment you declined). Web search and places have no keys on the live service: add them, or soften the "place to eat nearby" line.
- Ask my AI: privacy wording, lawyer review, and a try on your phone inside Instagram and WhatsApp.
- 30-day test: which [stranger check](growth/stranger-check.md) blockers must be fixed before it starts, and what to do if 8 or more return but fewer than 5 say "very disappointed" (the rules don't cover it).
- Vision: four smaller lines in [vision.md](vision.md) still say `TODO: confirm`.
- `docs/growth/reach-queue.md` is not committed: it names real Blind posters (handle, employer, link to their post). Keep it local, or have those parts removed first.
- Set up the `hello@omiryn.com` mailbox.
- Privacy wording for the second reply provider before it is turned on.
- Archive finished or stale sessions: every Omiryn session below except this manager is idle; the ones marked done or stale can go.

## Sessions
- local_afa210a7: Omiryn manager (this session, started by Brain): keeps this note, working.
- local_41fd9f43: reply fixes, crisis timeout fix and the real-model try, idle; done, code merged, two docs commits left to merge.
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
