# Deploy checklist

Written 2026-12-18. A plan: nothing here has been run. Pushing, merging and
deploying each need the owner's yes first.

Choose first: deploy for the 30-day test, or pause GCP to save money
([gcp-pause-plan.md](gcp-pause-plan.md)). Pausing deletes the database the app
needs, so don't do both at once.

## What is live now (read on 2026-12-18)

| Part | Live version | Behind `feature/ask-my-ai` |
|---|---|---|
| API (Cloud Run `omiryn`, revision `omiryn-00046-hks`) | `52593c5b`, deployed 2026-12-06, prompt v4-6 | 147 commits, no crisis replies |
| Landing (`omiryn.com`) | Still "Meet people who get you" | New chat-first page not live |
| Web app (`app.omiryn.com`) | Old build, does not send `?ref=` tags | Yes |

`release/web` and `release/landing` are both at 2026-11-11 (`ccc3a2ef`).
Confirm in Cloudflare whether the sites build from those branches.

## Before

1. The reply fixes on `claude/crisis-replies-fix` are checked and merged.
2. `scripts/check.sh` ends with `check: RESULT PASS` on the commit to deploy.
3. Push `feature/ask-my-ai`, then merge it into `main`.
4. A person has read the real crisis replies.
5. Back up the database: `gcloud sql backups create --instance=omiryn-postgres`.
6. Owner checks `.gcp.env`. The deploy script replaces every Cloud Run setting,
   so anything missing there is lost. On purpose:
   - `AGENT_BEHAVIOR_VERSION` is not set. `progress.md` section 6 says to set
     `v4-1`. Don't: it would bring back an old prompt.
   - Ask my AI stays off. The deploy script doesn't pass `SHARE_LINKS_ENABLED`,
     and it is off by default.
7. Decide on web search and places. They need `TAVILY_API_KEY` and
   `GOOGLE_PLACES_API_KEY`, which the live service doesn't have and the deploy
   script doesn't pass. Without them Omi can't look up "a place to eat nearby",
   which the new How it works page offers. Add them to the script (small code
   change) or soften that line.
8. Deploy from a clean copy of the commit, not the main folder. The build
   uploads every file git doesn't ignore, so `docs/growth/reach-queue.md` (real
   people's names) would go to Google's build storage.

## Deploy, in this order

1. API: `scripts/gcp/gcp-deploy.sh`. It sends all traffic to the new version at
   once. Four new `share_*` tables are added at start; no existing data changes.
2. Web app, then landing. The landing page passes the tag to the app, and the
   app sends it to the API, so the API goes first.

## Check

1. `/health` answers and shows the new prompt version.
2. Sign in and chat on a phone, with a Google account that isn't the owner's.
3. Send one made-up crisis message: the safe reply and helplines appear.
4. Open `omiryn.com/?ref=test-01`, sign up, and find `test-01` in Admin > Growth.
5. No new errors in `scripts/gcp/gcp-logs.sh`.

## Roll back

    gcloud run services update-traffic omiryn --region asia-south1 --to-revisions omiryn-00046-hks=100

The old version can run on the new database, since tables are only added.
Websites: roll back to the previous version in Cloudflare.

## After

- Dry run first, then `--apply` with the owner's yes:
  `scripts/data_ops/scrub_debug_text.py` (cannot be undone, needs the backup).
- `scripts/backfill_vibe_cards.py` and `scripts/reprocess_memories.py` call paid
  models. Dry run first and see if any chats still need them.
- Set a budget alert on the GCP project. There is none that we know of.
