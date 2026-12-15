# Aim: Omiryn

What this product must prove in the next 30 days, set before outreach starts.
Do not change the target or the rules after the start date; if they were
wrong, write that in the verdict.

## Promise under test

Moved to a new city for work? Omi is someone to text any time, in Hinglish or
English, who remembers your life and helps with the small stuff.
(From `brand.md`. The people-finding promise is not under test: it needs many
users in one place.)

## Audience

Freshers, about 21 to 25, who moved alone to a new city (Pune first) for their
first job in the last six months, living in a PG, flat share or co-living.
Confirmed by the owner on 2026-12-15.

Test for "is this person in it": moved for work in the last six months, lives
away from family, first or second job.

Why this reading: the old niche in `docs/problem.md` (moved alone, knows
nobody, Pune first), the career-by-life-stage focus in progress 7ze, and the
Hinglish work. The earlier internal choice was "tech college students"
(`docs/progress.md` section 1, before 10 November); that is the main
fallback if freshers are hard to reach.

## Where they gather

- The owner's own college batch and juniors' WhatsApp groups (final year and
  just graduated).
- Company fresher cohort and office team groups the owner or friends are in.
- PG, flat-share and co-living WhatsApp groups in Pune (Hinjewadi, Kharadi,
  Baner, Wakad, Viman Nagar) known through the owner's network.
- College Discord servers (progress section 6: students use Discord more than
  Telegram).
- Reddit: r/pune, r/bangalore, r/developersIndia (rules not checked yet).
- Blind and Fishbowl city channels, where people post about new-city loneliness.

Full list with rules and drafts: `reach-queue.md`.

## Activation event

**Got a reply from Omi, then came back on another day.**

Both are on the admin Growth page (`apps/admin/src/pages/growth.js`, data from
`GET /api/admin/growth`, computed in `admin_growth` in
`src/admin/experience.py:310`):

- "Got a reply from Omi" is a step of the Getting started funnel
  (`_getting_started`, `src/admin/experience.py:422`, line 435): the person's
  first successful `chat_reply` in `agent_usage_events`.
- The day-7 return is the "Active in their second week" rate (key
  `week_two`, days 7 to 13 after first activity, `_return_rates`,
  `src/admin/experience.py:380`). "Came back within a week" (`first_week`,
  days 1 to 7) is the earlier read.

Notes on the numbers:

- "Active" means opened the app, sent a message, or got a reply. Opening the
  app counts, so the rate is a little kinder than "chatted again".
- The page counts every real user, not only people from outreach. Test
  accounts are left out by id prefix; the owner's friends and family are not.
  Keep a list of who is outreach and who is not.
- The page cannot split by `?ref=` tag today (see `stranger-check.md`).

## 30-day target

- Real users reached by hand: 50 people who start chatting (got a reply from Omi)
- Conversations (calls or live onboardings): 10
- Activated users: 8 active in their second week (`week_two`)
- Very disappointed: 5 people answer "very disappointed" to "How would you feel
  if you could no longer use Omi?" Asked by hand on the calls.
- Paying users or firm commitments: not part of this test.

## Rules

- Keep: 8 or more of the 50 active in their second week, and 5 or more say
  "very disappointed". Move to stage 2 with this promise and audience.
- Change: 4 to 7 come back, or one clear group (for example students, not
  freshers, or one city) comes back far more than the rest. Run a new 30 days
  with that narrower audience or a changed promise.
- Pivot or stop: 3 or fewer come back in week two, or feedback stays polite
  and vague with nobody "very disappointed". Stop pushing the companion
  promise; write the verdict and pick the next product or promise.
- If 50 people cannot be reached in 30 days, the verdict is about reach, not
  the product. Say so in the verdict.

## Dates

- Start: the day the new build goes live, before any outreach. The date is not
  set until the deploy.
- Open: this line used to say "only after the stranger check blockers are
  fixed". The owner has not said which of them must be fixed first
  (`stranger-check.md`).
- Last day to join and be counted fully: about day 17, because the second week
  ends 13 days after a person's first activity.
- Verdict: start + 30 days
