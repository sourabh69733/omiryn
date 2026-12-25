# Omiryn production plan

Last updated 10 October 2026. What Omiryn needs to run end to end as a real product, and where each piece stands. [progress.md](progress.md) is the map of the agent and app; this page is the launch list.

Security and infra details live in [production-security-checklist.md](production-security-checklist.md) and [gcp-deployment.md](gcp-deployment.md); this page links to them instead of repeating them. [mvp-roadmap.md](mvp-roadmap.md) is from the dating era and is replaced by this page.

Status: **Done**, **Partial**, **Missing**.

## 1. Core loop

The product works only when all eight steps work for two real users.

| # | Step | Status | What is left | Done when |
|---|---|---|---|---|
| 1 | Signup | Done | Nothing for launch. | A new user reaches Omi's first message in under 60 s; 18+ cannot be skipped. |
| 2 | Talk to Omi | Partial | Confirm Cloud Run runs pipeline v3 (`GET /health`; code and scripts now default to it); friends-first memories; find why the user card and self-notes are empty; run the companion vibe evals with the real model. | Testers chat 10+ minutes on their own; replies never read like a template. |
| 3 | Vibe extraction | Done | Backfill `--reset`; embedding per vibe line for matching. A failed proof check saves nothing, so lines from that batch are lost; retry the check through the job table. | Grounding evals pass with the real model; every line has proof. |
| 4 | Vibe page | Partial | Opt-in consent for using private areas (beliefs, stories, deal-breakers) in matching. Removed lines stay gone and private areas are marked: done. | The user removes a wrong line and it stays gone until new proof. |
| 5 | Matching | Missing | Candidate pool (city, age band, recently active), minimum vibe ("Ready to match"), pair score (humor fit, values same or accepted, deal-breaker clashes, interests, energy), AI-written reasons. Score only proof-checked lines said on 2+ days; values and beliefs only with consent (section 4). | Real friend pairs score higher than random pairs; reasons read true to both people. |
| 6 | Match flow | Missing | Match card (first name, photo if given, 2 or 3 "you'd click on" reasons, one accepted difference), accept or pass, chat opens only on both accepting, a few matches a day, expiry. | Two test users get matched, both accept, the chat opens for both. |
| 7 | User-to-user chat | Missing | Realtime 1:1 chat (reuse the Omi realtime layer), Omi icebreaker, notifications, report and block. | Two users chat on phones, get notified, and can block each other. |
| 8 | Feedback loop | Missing | "Still talking?" at day 3 and 7; automatic day-7 still-talking signal; outcomes fed back into matching. | The 7-day still-talking rate shows on a dashboard. |

## 1b. Agent runtime in production

How the agent's background work and models behave on Cloud Run. Details: [progress.md](progress.md) section 3.

| Item | Status | Notes |
|---|---|---|
| Background work keeps running | Partial | The job worker (memory flush, story parts) and the proactive loop (return greetings, promise follow-ups, nudges) run inside the API process, which only gets CPU while a request is open (0 minimum instances). Proactive messages mostly go to online users, whose open connection keeps CPU on. Plan follow-ups on Telegram go to users who are away, so they only go out while some request keeps the instance awake; the same Cloud Scheduler job would fix that. Memory work missed while a user was away is caught up when they come back: every chat with unprocessed messages gets a flush queued on connect. Left: a user who never returns keeps their last messages unprocessed; a free Cloud Scheduler job calling a "run due jobs" endpoint would close that. |
| Proactive messages are durable | Missing | Return greetings and promise follow-ups are in-process timers and a loop, not rows in the job table, so a restart drops them. Move them onto the job table. |
| Model roles | Done | Replies: Llama 3.3 70B with a Llama 3.1 70B fallback after 25 s. Background cognition: same model, 180 s timeout, retried through jobs. Vibe proof check: DeepSeek V3.2 (`VIBE_VERIFY_MODEL`). How-to-talk reply check: Qwen3 235B (`REQUEST_CHECK_MODEL`); `AGENT_REQUEST_CHECK=auto` runs it only when a code fact says the draft could break a request (saved requests, a question after one already answered or brushed off, a constraint phrase in the session), `always` on every reply, `false` off. Uploads: Qwen3-Next 80B (`MEMORY_UPLOAD_MODEL`), parts in parallel. Chat search: bge-m3 vectors per 4-message chunk; after deploy run `scripts/index_chat_embeddings.py --apply` once to backfill existing chats. Web search tool: set `TAVILY_API_KEY` to turn it on (after Tavily is in the privacy policy). Places tool: set `GOOGLE_PLACES_API_KEY` (restricted to Places API (New), daily quota set) after Google Places is in the privacy policy. |
| Provider outages | Partial | DeepInfra 502s and timeouts happen. Replies fall back and show Retry; background batches retry. No alert yet when the provider is failing. |
| Cost per active user | Missing | Each chat costs the reply, a background call every few messages, the proof check and embeddings. Track spend per active user and alert on spikes. |
| Agent eval gate | Missing | Before a prompt or model change: real-model memory and vibe evals (`run_memory_evals.py --scenario-tag vibe`) and the companion evals (`run_behavior_evals.py --scenario-set companion_v2`, two judge models from different families). Unit tests in CI. |
| Config visible | Done | `GET /health` returns the pipeline version, memory contract and prompt version. |

## 2. Growth and cold start

| Item | Status | Notes |
|---|---|---|
| Landing site | Done | `apps/landing`. 2026-12-13: the home page now sells the chat under test (someone to text any time, remembers, small helps); match, vibe and early access sections and the form are gone, share image left out until a new one is made (`omiryn-og.png` still reads "Meet people who get you"). 2026-12-19: no page promises places, matching, Telegram or WhatsApp as working now, and the contact form and page counts go to the API's own address (`data-api-origin`). Not deployed; send one test message from the live contact page after the deploy. |
| Vibe check by link | Missing | A friend opens a link, chats with Omi about 2 minutes with no login, both get a result card. Sign-in only after the result. The friend's chat is used for the score and then deleted. |
| Shareable result card | Missing | Image for WhatsApp and Instagram. |
| Ask my AI link | Built, off | Branch `feature/ask-my-ai` (2026-12-09), not merged or deployed. An owner shares a link; a visitor with no account asks an AI that answers only from card lines the owner approved. To go live: merge, deploy server and web (four new tables are created on start), set `SHARE_LINKS_ENABLED=1` on the server. Before that: your OK on the privacy wording, a lawyer's read, a try on a real phone inside Instagram and WhatsApp, and the attack set run again on the live model. Plan: `docs/ask-my-ai-plan.md`. |
| Omiryn inside ChatGPT (later) | Missing | An Omiryn app via OpenAI's Apps SDK (an MCP server with tools like `build_vibe`, `show_my_vibe`, `find_matches`, plus match cards in the chat). The same server works as a Claude connector. With the user's OK, what ChatGPT knows becomes first impressions that Omi confirms in chat before matching. OpenAI controls listing. An earlier attempt (a ChatGPT action that sent profiles in) was never set up and was removed on 2026-12-25. |
| Chat on Discord | Missing | Planned: needs an always-on bot worker (Discord's Gateway) and an Omiryn server; reuses the Telegram channel layer. See progress.md section 6. |
| Chat on WhatsApp | Partial | v1 built on the Cloud API: same flow as Telegram. Needs Meta business verification and a real number for users; replies only within 24 hours; Meta's AI chatbot policy is a ban risk. |
| Chat on Telegram | Partial | v1 built: connect from Profile; its own chat (not shown in the web app), same memories and vibe. Off by default; test with 10-20 users before WhatsApp. Story parts and nudges still web only. |
| Omi as host in match chats | Missing | Icebreaker, then leaves once the talk flows. Part of step 7. |
| Chat upload | Partial | A server-side WhatsApp export parser already exists (`src/ingestion/whatsapp.py`, speaking-style import). For a vibe check it needs: in-browser cleaning (names, numbers, links), in-memory processing, text deleted, only the result kept. Low expected use; build after the core loop. |

## 3. Safety

| Item | Status | Notes |
|---|---|---|
| Adults only | Done | 18+ at signup. |
| Rate limits and AI quotas | Done | Durable per-user quotas and burst protection. |
| Report and block | Missing | Required on every match card and user-to-user chat. |
| Message moderation | Missing | Abuse, sexual content, scams and contact-sharing pressure in user-to-user chat. |
| Crisis replies | Built, tried on the real models with made-up messages; a person must read the replies | 2026-12-13: Tele-MANAS 14416 / 1-800-891-4416 and 112 added by code, before memory, persona and quotas; English, Hinglish, Hindi. 2026-12-17: the word rule knows more phrases and no longer calls idioms certain; a small model reads every other message, so a crisis said in other words is seen; the quota asks it before refusing. Tests in `tests/test_crisis_replies.py`. 2026-12-18: 1 of 79 made-up crises missed, when both check models timed out. Since then the reply model stands in for the check, and a message nobody could check gets a general helpline note (`tests/test_crisis_outage.py`); with Gemma as the stand-in, 0 of 59 made-up crises were missed. Open: no alert to the owner, proactive messages do not check a recent crisis. See [the spec](crisis-replies.md). |
| Fake and duplicate accounts | Missing | One account per person, basic checks before matching. |
| Safety alerts | Missing | Alerts for repeated reports and throttling (also in the security checklist). |

## 4. Privacy and legal

| Item | Status | Notes |
|---|---|---|
| Privacy, Terms, Safety, AI disclosure, Contact pages | Partial | Copy should be re-read against the friends-first product before launch. The Privacy page does not yet mention delete messages, Clear Omi, Temporary Chat or the retention windows. |
| Delete account and data | Done | Covers profile, chats, memories, photos, signals, logs. |
| Delete messages, Clear Omi, Temporary Chat | Done | Message ⋯ menu and select mode; Clear Omi keeps the account; Temporary Chat is never learned from. |
| Retention and audit log | Done | Daily cleanup of debug rows, finished jobs and stale temporary chats; `audit_events` for deletes, data requests and admin views. Windows in the security checklist. |
| Data export | Partial | Requests are stored; the export file itself is not generated. |
| Consent for sensitive vibe data (DPDP Act) | Missing | Values and beliefs are used for matching only with clear consent, never shown to matches. |
| AI provider data terms | Missing | Confirm DeepInfra and the vibe check model do not store or train on API data, and say so on the Privacy page. |
| Branded support email, legal review | Missing | From the security checklist. |

## 5. Infra and ops

See [gcp-deployment.md](gcp-deployment.md) and the security checklist for the full list.

| Item | Status | Notes |
|---|---|---|
| Cloud Run, Postgres, GCS photos, secrets | Partial | Terraform and scripts exist; production `DATABASE_URL` and Supabase production redirects are not confirmed. |
| Backups and a tested restore | Missing | |
| Pipeline v3 in production | Partial | Code and deploy scripts default to v3; confirm the live Cloud Run setting with `GET /health`. |
| Background work on Cloud Run | Partial | Caught up when the user returns (section 1b); optional scheduled worker for users who never return. |
| Realtime across instances | Missing | Redis Pub/Sub before running more than one instance. |
| Error and cost monitoring | Partial | Client errors and request IDs exist; no alerts for chat failures, provider rate limits or spend. |
| Model fallback | Done | Llama 3.1 70B after a 25 s timeout. |
| CI and one-step deploy | Missing | Tests and build on every push. |

## 6. Metrics

| Metric | Status | Notes |
|---|---|---|
| Activation (first real chat with Omi) | Built | Admin Growth page (2026-11-14): getting-started funnel from the sign-in screen to Omi's first reply and coming back, and time to first reply. |
| Match rate (both accept) | Missing | Needs step 6. |
| 7-day still-talking rate | Missing | Needs steps 7 and 8. The main success number. |
| Dashboard for the three numbers | Built | Admin Growth page (2026-11-14): return rates and return by join week, the getting-started funnel, and the matching funnel to still talking. Real numbers need real users. |

## 7. UI polish

Tracked in [progress.md](progress.md) under "UI next": one design system for app and landing, profile cleanup, chat header, limit messages, mobile pass, empty and error states.

## Launch gate (first 50 users)

Ship when all of these are done; everything else can follow.

- [x] Signup with 18+ (step 1)
- [ ] Pipeline v3 confirmed on Cloud Run with `GET /health` (step 2; code and scripts done)
- [x] Background memory work caught up when users return (section 1b)
- [x] Vibe extraction with proof (step 3)
- [ ] Vibe page: sensitive areas private (removed lines stay removed: done) (step 4)
- [ ] Matching, match flow and user-to-user chat (steps 5 to 7)
- [ ] Day-3 and day-7 check and the still-talking signal (step 8)
- [x] Crisis replies (2026-12-13; see section 3 for what is still open)
- [ ] Report, block and moderation
- [ ] Delete account works in production; AI provider data terms confirmed
- [ ] Production hosting, backups, error and spend alerts
- [ ] Activation, match rate and 7-day still-talking events recorded
- [ ] Sign-in, chat, vibe, match and delete flows tested by hand on a phone
