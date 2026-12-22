# Needs

## Needs

```text
N1: Nobody to talk to after work and on weekends
Who: freshers, about 21 to 25, who moved alone to a new city for their first job in the last six months and live away from family
Pain: evenings and weekends with nobody to talk to; colleagues are colleagues and family is far (docs/growth/brand.md, written by us, not in a user's words)
Evidence: six public Blind posts from 2023 to 2025 about being lonely in a new city, one saying "office, gym, groceries, repeat" (docs/growth/reach-queue.md, drafts 8 to 13); no Omiryn user has said it yet ("No real user stories yet.", docs/growth/brand.md)
Target number: share of new users active in their second week (days 7 to 13), unknown, goal 8 of 50 by 30 days after the new build goes live (date not set until the deploy)
Measured by: "week_two" return rate in _return_rates (src/admin/experience.py:385), shown on the admin Growth page; "active" also counts just opening the app, outreach users cannot be told apart from others (no ?ref= split), and the live web app is an old build (docs/growth/stranger-check.md)
Status: open
Readings: none yet
```

```text
N2: Plans and dates slip with nobody to remind or follow up
Who: the same group as N1
Pain: things to remember with no one to remind you (docs/growth/brand.md, written by us, not in a user's words)
Evidence: guess: docs/progress.md section 1 lists "birthdays, meetings, outing plans" as a main job, but no user or public post in the repo names this pain
Target number: share of plan follow-ups the user answers, unknown, goal not set
Measured by: cannot measure yet: add an event when a plan follow-up is sent and a count of follow-ups the user answers within 24 hours; followed_up_at on agent_memories (src/storage/schema.py:186) is set even when the model skips, so it does not count follow-ups sent
Status: open
Readings: none yet
```

```text
N3: Does not know the new city yet
Who: the same group as N1
Pain: no one to "ask where the good chai is" (docs/problem.md, now replaced, written by us, not in a user's words)
Evidence: guess: docs/problem.md (replaced) and docs/progress.md section 1 ("places and maps, what to watch"); no user evidence in the repo
Target number: share of users active in a week who use find_places or web_search at least once that week, unknown, goal not set
Measured by: cannot measure yet: tool calls go into the turn trace (src/agent/runtime/orchestrator.py:238), but nothing counts them by user; add a count by tool and user on the admin Usage or Growth page
Status: open
Readings: none yet
```

```text
N4: No friends in the new city
Who: people in the N1 group who want new people to talk to in their city (TODO: confirm)
Pain: no friends in the city; meetups and friend apps offer strangers who often do not show up (docs/growth/brand.md option 3, docs/problem.md, both written by us)
Evidence: guess: one public Blind post, summed up in docs/growth/reach-queue.md draft 13 as "lonely after work and on weekends, only flatmates to ask"; the matching judge was only run on six seeded people (docs/matching-design.md), not on real users
Target number: share of introduced pairs still talking at day 30, unknown, goal not set (later, not part of the current goal)
Measured by: match_pairs.status "still_talking" in _matching_funnel (src/admin/experience.py:449), set from what users tell Omi at the day-3 and day-30 check-ins; the status is not tied to day 30 exactly
Status: draft
Readings: none yet
```

## Guardrails

G1: model cost per Omi reply must stay near $0.61 per 1,000 replies (what it covers, the reply call only or all model calls: not set), measured by "Cost per reply" on the admin Usage page, all model calls divided by Omi replies (apps/admin/src/pages/usage.js:46)
G2: failed Omi replies must stay under a limit (not set), measured by failed chat_reply rows in agent_usage_events (failed_7d, src/admin/insights.py:138)
G3: typical Omi reply time must stay under a limit (not set), measured by latency_ms on successful chat_reply rows (src/admin/insights.py:216)
G4: self-harm or danger messages without a safe reply and helpline must stay at 0, measured by nothing yet, how to count them: not set (crisis replies are missing, docs/production-plan.md section 3)

## Owner to-do (added 2026-12-15)

Ticked ones were answered at the sign-off on 2026-12-15. The rest are still open and do not block the 30-day test, except where a line says so.

- [x] What is the 12-month goal, and by what date? Example: a number of people active in week two, or people who say "very disappointed". Answer: set after the 30-day test, from its real numbers.
- [x] Is the audience freshers who moved for their first job, or tech college students? Answer: freshers, 21 to 25, Pune first. Students are the fallback.
- [x] Are the aim.md numbers (50 start chatting, 8 active in week two, 5 "very disappointed") yours? When does the 30-day test start? Answer: yes, as drafted. It starts the day the new build goes live, before any outreach.
- [x] The "very disappointed" count has no event in the code. Count it by hand from calls, or add a one-question survey in the app? Answer: by hand on the calls.
- [x] Ask my AI is aimed at mentors and flat hunters, not the vision's audience. Add it as its own need with its own "Who", or keep it outside the vision as a separate test? Answer: a separate test, outside the vision.
- [x] Is finding people (N4) part of the 12-month goal, or later, once there are enough users in one city? Answer: later. N4 stays a draft until then.
- [ ] For N2, is "follow-ups the user answers" the right number, or track replies rated "wrong_memory" (agent_message_feedback.reason)?
- [ ] What are the limits for failed replies (G2) and reply time (G3), and how should crisis replies (G4) be counted once they exist?
- [ ] N1 cannot be read honestly until the current web app is deployed and `?ref=` is counted (docs/growth/stranger-check.md, blockers 2 and 3). Should those come before any outreach? Partly answered: the new build goes live before any outreach. Still open: must the `?ref=` count be in that build?
- [x] Are dating-style matches in or out for N4? Answer: not in the current goal.
- [ ] Does the $0.61 per 1,000 replies limit (G1) cover only the reply call, or all model calls per reply?

## Sign-off

Signed off: Sourabh, 2026-12-15
