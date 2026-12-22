# Stranger check

Can a person outside the owner's circle sign up and chat with Omi today?
Checked 2026-12-12 from the code (branch `feature/ask-my-ai`), the docs, and
plain GET requests to the public addresses. No sign-up, no form submit, no
account.

Short answer: probably yes for web chat, but not proven. The site, app and
API all answer. Nobody has signed in as a stranger to prove it, the page they
land on sells a different promise, the live app is an old build, and the test
cannot be counted by `?ref=` tag.

## What answered (GET only)

| Address | Result |
|---|---|
| https://omiryn.com/ and https://www.omiryn.com/ | 200, the landing page, "Meet people who get you." |
| https://app.omiryn.com/ | 200, the web app |
| API used by the live app: `https://omiryn-66496865626.asia-south1.run.app/health` | 200, `pipeline v3`, `memory_contract 3`, `prompt_version v4-6`; took 11 s (cold start) |
| https://api.omiryn.com/ (named in docs) | no DNS record; does not answer. The live app does not use it. |
| https://admin.omiryn.com/ | 302 to a Cloudflare Access login (good: admin is closed) |
| `https://omiryn.com/api/public/leads` (the landing form's target) | 404 |

## What a stranger does, link to first reply

1. **Opens the link.** If it is omiryn.com, they read "Meet people who get
   you", vibe and match cards, and "Matches roll out in waves". Nothing says
   Omi is someone to talk to who remembers things (see `brand.md`).
2. **Maybe leaves an email** in the early access form. The form posts to
   `/api/public/leads` on omiryn.com itself (`apps/landing/public/static/landing.js:155`).
   The landing site has no API, and a GET there returns 404, so the form most
   likely fails and shows an error with a personal Gmail address as the
   fallback. Not proven: a POST was not sent.
3. **Taps "Start talking"** and goes to https://app.omiryn.com/. Any `?ref=`
   on the landing URL is dropped here (`appUrl()` in `landing.js` builds a bare
   `/` link).
4. **Signs in with Google** through Supabase. There is no invite list or
   allow list on web sign-in (only Telegram and WhatsApp have
   `*_ALLOWED_EMAILS`). Not verified: whether the Google sign-in screen is
   published (an app left in Google's "testing" mode lets only listed test
   users in) and whether Supabase allows the app's redirect.
5. **Setup screen:** name, approximate location, 18+ checkbox.
6. **First message to Omi.** The app calls the Cloud Run API in
   asia-south1. With zero minimum instances the first request after a quiet
   spell waited 11 s on `/health`; the first reply may be slow. Daily
   per-user quotas exist.
7. **Coming back.** Web only for a stranger. Telegram and WhatsApp are off by
   default (`TELEGRAM_ENABLED=false`, `WHATSAPP_ENABLED=false` in
   `.env.example`); memory notes say neither is set on the live project.
   WhatsApp also needs Meta business verification, replies only within 24
   hours, and Meta's AI chatbot policy is a ban risk.

## Blockers, most important first

1. **The landing page promises matching, not the chat under test.** Every
   stranger who comes through omiryn.com is told they will meet people. Fix:
   point outreach at app.omiryn.com for now, and change the landing copy and
   OG card to the promise in `brand.md` before sending to strangers.
2. **No way to count users by `?ref=` tag** (details below). Without it the
   test cannot say which channel worked.
3. **The live web app is an old build.** Its bundle does not contain the
   sign-in tracking events added 2026-11-14 (`sign_in_screen_viewed`,
   `sign_in_started`) or the try page (2026-11-18). So the first two steps of
   the Growth page funnel read zero for real visitors, and every web fix since
   mid November is not live. Fix: deploy the current `main` web app (and
   check the API version matches).
4. **Sign-in by a stranger is not proven.** Fix: ask one person outside the
   owner's Google account and devices to sign in on a phone, inside WhatsApp's
   and Instagram's in-app browsers too, and watch for a Google "unverified
   app" or "access blocked" screen.
5. **The landing early access form and landing events go to a missing
   address** (`/api/public/leads` and `/api/public/events` on omiryn.com,
   404). Fix: send them to the API's full address, or route `/api/*` on
   omiryn.com to the API, or remove the form for this test.
6. **No crisis replies.** Outreach targets people who feel alone; the launch
   gate lists crisis replies as open. A self-harm message needs a safe reply
   and helpline before strangers arrive.
7. **No spend alert and no tested backup.** Fifty new users raise model cost;
   nothing alerts on spikes (production plan sections 1b and 5).
8. **Cold start.** 11 s on the first request. Fix: one minimum instance for
   the 30 days, or accept it.
9. **`api.omiryn.com` does not exist** though `docs/gcp-deployment.md` names
   it. Not a blocker for users (the app uses the run.app address); a docs or
   DNS fix.

## The 50-user launch gate (`docs/production-plan.md`)

The gate was written for the matching product. For the chat test, items
marked "not needed for this test" can wait. `TODO: confirm`

| Item | State | Needed for the chat test? |
|---|---|---|
| Signup with 18+ | done | yes |
| Pipeline v3 confirmed on Cloud Run with `GET /health` | **done now**: `/health` returns v3 (2026-12-12). The doc still shows it open. | yes |
| Background memory work caught up on return | done | yes |
| Vibe extraction with proof | done | yes |
| Vibe page: sensitive areas private | open | yes (users will see the Vibe page) |
| Matching, match flow, user-to-user chat | open (built, parked, not live-tested) | not needed for this test |
| Day-3 and day-7 check, still-talking signal | open | not needed (matching only) |
| Report, block, moderation and crisis replies | open | crisis replies yes; the rest only with matching |
| Delete account works in production; AI provider data terms confirmed | open | yes |
| Production hosting, backups, error and spend alerts | open (hosting answers; backups and alerts missing) | yes |
| Activation, match rate and 7-day still-talking events recorded | partial: activation and returns are on the Growth page; match events need matching | activation yes |
| Sign-in, chat, vibe, match and delete tested by hand on a phone | open | yes, without match |

Also open from the plan: the privacy policy re-read and a lawyer's read; the
Ask my AI link must stay off (it is on an unmerged branch, not deployed).

## Can the Growth page count users by `?ref=` tag?

No. Four gaps:

1. Landing: the "Start talking" link drops the query string
   (`apps/landing/public/static/landing.js`, `appUrl()`).
2. Landing events do keep `location.search` in their metadata, but they post
   to omiryn.com, which has no API (404), so they are lost.
3. Web app: public events send `window.location.pathname` only, not the query
   (`apps/web/src/lib/signInTracking.ts`), and the live build does not send
   them at all.
4. Accounts have no source field, and `admin_growth`
   (`src/admin/experience.py:310`) has no split by source.

Suggested fix, smallest first (no code changed here):

- The web app reads `?ref=` on first load, keeps it in local storage, and adds
  it to `sign_in_screen_viewed` and `sign_in_started` metadata and to one
  signed-in app event after setup (add `ref` to
  `_APP_EVENT_METADATA_ALLOWLIST` in `src/api/routes/profile.py`).
- The landing link passes `?ref=` through to the app.
- The Growth page gets a "by ref" table: people who got a reply and people
  active in week two, per tag. Storing ref on the user row would touch
  `src/storage/schema.py`, a risky path that needs a spec and tests first; an
  event is enough for this test.
- Until then: count by hand. Keep the reach queue `status` current and ask
  each new user where they heard of it.

## What could not be verified

- Google sign-in for an outside account (publishing status, redirect URLs).
- Whether the landing form POST really fails (only a GET was sent).
- Which API version the live Cloud Run runs beyond `/health` (the web build
  is older than mid November; the API may be too).
- Whether Telegram or WhatsApp are on in production (docs and notes say no).
- Whether profile photos load (a November note says the old bucket returned
  403; the project is live again since, unchecked).
- Delete account in production, spend limits at DeepInfra, and the Supabase
  production settings.
- Reddit and Fishbowl community rules (pages could not be fetched).
