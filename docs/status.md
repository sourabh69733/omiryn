# Status

Updated: 2026-12-17

Only the manager edits this file. One line per item. Longer detail goes in
its own doc, linked from the item.

## Now
- Crisis reply fix and the About and How it works pages: worker local_41fd9f43 is on it, in its own new worktree. You approved a small real-model try on 2026-12-17 (the app loads the main `.env`, made-up messages, under about $1).
- Growth stage 1 fixes (crisis replies with India helplines, count people by `?ref=` tag, landing sells the chat): 3 commits on `claude/growth-stage1-fixes-101d0c` in its own worktree. Checked on 2026-12-16 merged with `feature/ask-my-ai`: no conflicts, full gate passes, link tags and the landing home page look good; not ready to merge, because the crisis word rule misses common phrases ("marne ka mann kar raha hai", "I don't wanna live anymore", "मुझे मरना है") and treats idioms ("boss mujhe maar dega", "I cut myself shaving") as a certain crisis.
- [vision.md](vision.md) and [needs.md](needs.md) signed off by the owner on 2026-12-15; targets and rules for the 30-day test are in [growth/aim.md](growth/aim.md). Committed on `feature/ask-my-ai`; that branch is now on GitHub.
- Working branch is `feature/ask-my-ai` (124 commits ahead of `main`); the one gate passed on 2026-12-15.

## Next
- Fix the crisis rule on the growth stage 1 branch and try it with the real reply model; change the About and How it works pages, which still sell matching; then merge it into `feature/ask-my-ai`.
- Deploy: the live server runs 3 November code; after it, the env settings and scripts in [progress.md](progress.md) section 6.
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
- GCP cost: you asked on 2026-12-17 to stop paying while there are no users. The database `omiryn-postgres` is almost all of it, and only stopping it saves very little. Suggested: make and test a backup, then delete that database. Billing off for the whole project `omiryn` would also hit DealDost, which keeps its data, sign-in and secrets there. Either way the live app stops working until the backup is restored, so the deploy and the 30-day test wait.
- Crisis reply fix: may the two unfinished edits in the old growth worktree be undone once the new work is in? Not urgent.
- Go-ahead to deploy, and which GCP project (old `omiryn` is live; new `omiryn-513607` needs the payment you declined).
- Ask my AI: privacy wording, lawyer review, and a try on your phone inside Instagram and WhatsApp.
- 30-day test: which [stranger check](growth/stranger-check.md) blockers must be fixed before it starts, and what to do if 8 or more return but fewer than 5 say "very disappointed" (the rules don't cover it).
- Vision: four smaller lines in [vision.md](vision.md) still say `TODO: confirm`.
- `docs/growth/reach-queue.md` is not committed: it names real Blind posters (handle, employer, link to their post). Keep it local, or have those parts removed first.
- Set up the `hello@omiryn.com` mailbox.
- Privacy wording for the second reply provider before it is turned on.
- Archive finished or stale sessions: every Omiryn session below except this manager is idle; the ones marked done or stale can go.

## Sessions
- local_afa210a7: Omiryn manager (this session, started by Brain): keeps this note, working.
- local_41fd9f43: crisis reply fix and two landing pages, working in a new worktree you approved on 2026-12-17, cut from the growth stage 1 branch.
- local_ef1ddfd9: growth stage 1 fixes in worktree `claude/growth-stage1-fixes-101d0c`, idle; checked, needs fixes.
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
