# Omiryn Production Security Checklist

Last updated: October 10, 2026

This checklist tracks the privacy and security layer required before a real public launch.

## Public Trust Layer

- [x] Privacy Policy explains collected data, AI use, user controls, vendors, and deletion requests.
- [x] Terms explain eligibility, acceptable use, user content, AI limits, and suspension rights.
- [x] Safety page explains adult-only use, prohibited behavior, consent, reporting, and imported-context safety.
- [x] AI Disclosure explains where AI is used, limitations, and user control.
- [x] Contact page supports feedback, support, safety, privacy, correction, and deletion requests.
- [ ] (Drafted 2026-10-12 in `apps/landing/privacy.html`, needs owner review and a landing deploy) Update the Privacy Policy for the October 2026 controls (delete messages, Clear Omi, Temporary Chat, account delete), the retention windows below, and that chat text goes to AI model providers (DeepInfra, Mistral) to write replies.
- [ ] (Code ready 2026-12-13 on `feature/ask-my-ai`: one constant in `apps/shared/support.ts`. The hello@omiryn.com mailbox does not exist yet; must not go live before it does.) Replace personal support email with a branded address such as `hello@omiryn.com`.
- [ ] Legal review before wide public launch.

## In-App Notices

- [x] Chat composer warns that chats may create learned signals.
- [x] Style page explains learned signals are AI-inferred and may be wrong.
- [x] Memory import explains long-term context use.
- [x] WhatsApp import requires user permission and states Omiryn will not message contacts.
- [x] Profile form explains how profile details are used.
- [x] Add direct "Request data deletion" action in account settings.
- [x] Store signed-in export/deletion requests in the database.
- [x] Add learned-signal delete control.
- [x] Add learned-signal correction/edit controls.
- [x] Add signed-in Contact page for feedback, support, privacy, safety, and community invite requests.

## User Privacy Controls

- [x] Delete single or selected messages; what Omi learned only from them goes too (memories, vibe proof, notes, ratings), and chat summaries rebuild. Since 2026-12-22 (branch `claude/review-fixes`) deleting or rejecting a memory does the same for the messages that proved it, the user card is emptied and rebuilt, and a background run already under way cannot save it again. The chat text itself stays when only the memory is deleted.
- [x] Clear Omi: delete every chat and everything Omi learned, keeping the account and profile (typed confirmation).
- [x] Temporary Chat: not in History, never learned from, deleted when the user leaves it or after 24 hours idle.
- [x] Reply ratings from the message menu, one per message, with undo.
- [x] Uploads (WhatsApp export, notes): links, emails and phone numbers are masked before storage; only the user's own lines can become memories; other people's lines are sent to the background model as context. Deleting an upload deletes what it taught. Since 2026-10-22 each upload also gets a digest (`upload_digests`, encrypted): summary, topics, plans and facts about the other person in the chat, each citing real lines. Facts about the other person stay in the digest, never in the user's memories or matching; the digest is deleted with the upload, with Clear Omi and with the account. The privacy page now says this (2026-10-22, pending owner review). Since 2026-10-23 the reply model can call `search_chats`, which reads only the signed-in user's own stored chats (never temporary chats) and sends the matching lines to the reply provider for that turn. Message chunks are embedded by the embedding provider (DeepInfra bge-m3) into `chat_chunk_embeddings`; vectors are deleted with the chat, any deleted message's chat, Clear Omi and the account.
- [x] The read of an uploaded chat (`chat-read`): only the uploader can make or see it; stored encrypted in the upload's digest and deleted with the upload; the model sees a sample of at most 260 lines with names as first names; code keeps a joke, subject or friction only when it names lines the model was shown; the prompt keeps out health, sex and money and anything about looks, religion, caste or family; a monthly limit per user. The share picture is drawn in the browser from the read (names, headline, who does what, the roast) and holds no message text; Omiryn publishes nothing.
- [x] The read with a Claude model (`CHAT_READ_MODEL=claude-*`): the same sample of the chat goes to Anthropic for that one call, where it otherwise goes to the usual model provider. The key is read from `ANTHROPIC_API_KEY` and never logged; errors are logged by status only.
- [ ] Before `CHAT_READ_MODEL=claude-*` goes live: name Anthropic as a processor on the Privacy page, and add `ANTHROPIC_API_KEY` to the server's secrets.
- [x] Claude as the reply model (`AGENT_REPLY_MODEL=claude-*` or `CLAUDE_REPLY_MODELS`): off unless set, and ignored without a key. When on, the reply's prompt (what Omi knows about the person and the recent chat) goes to Anthropic where it otherwise goes to the usual model provider; nothing else changes provider. Tool results still reach the model as tool results, never as system text.
- [ ] Before a Claude reply model goes live: name Anthropic as a processor on the Privacy page (every reply would go there, not only the read), and check the price on a day of real replies before leaving it on.
- [ ] The read: the raw uploaded chat is still kept after the read (up to 5,000 messages, for search). Decide whether to drop it by default once the read and the memories are made.
- [x] The read before sign-in (`POST /api/public/chat-read`): the chat is read in memory and nothing of it is stored (no text, no names, no read; tested). The only row written is a count with a keyed mark of the address, which cannot be turned back into the address. A group or too-short chat is refused by code before any model call. Limits per address and for everyone per day, checked and counted in one transaction before the model is called; a browser cannot write the `server.` event the limit counts. The sealed read the browser gets back is signed (HMAC-SHA256, 24 hours) with a key of its own, and is accepted after sign-in only for a chat with the same counts, so a seal cannot put words on another chat's read. The chat waits for sign-in in the tab's session storage only, and is removed as it is shared.
- [ ] Before the try page goes live: the per-address limit no longer trusts the first `X-Forwarded-For` entry (fixed 2026-12-09, see the line on `client_ip` below), but the daily limit for everyone stays the real cap on spend. Set `PUBLIC_CHAT_READ_DAILY_LIMIT` to what a day may cost (each read is one model call, about ₹3 to ₹4 on Sonnet), consider `PUBLIC_CHAT_READ_MODEL` for a cheaper model, and say on the Privacy page that a chat tried without an account is read once, not stored, and that a sample of its lines goes to the model provider.
- [ ] Before the try page goes live: add `/try` to the allowed redirect addresses of Google sign-in (Supabase), or sign-in returns to the home page (the chat is still kept, since it waits in the tab).
- [ ] Web search tool (2026-10-25): when `TAVILY_API_KEY` is set, the reply model may send a short search query (not the chat) to Tavily. The tool tells the model never to include private people's names, the user's details or chat content, but a model can still slip: add Tavily to the privacy policy's vendor list before turning it on in prod. Page extracts are marked as data, never instructions (prompt injection), and each search costs a credit (at most 4 calls a round, 3 rounds a turn).
- [ ] Page reader and what search now sends (2026-11-23): with `TAVILY_API_KEY` set, `read_page` sends one web address to Tavily Extract, which fetches the page on its servers (this app never opens an address itself, so a pasted link cannot reach an internal host; local and private addresses are refused before sending). A link the user pastes is read automatically before the reply (`AGENT_READ_PASTED_LINKS=false` to stop). An address that names the user or a person in their uploads is sent only when the user pasted that link themselves. A general web search also sends the user's country (never the city) so results lean local (`AGENT_WEB_SEARCH_COUNTRY=false` to stop). Say both in the privacy policy before prod: links you send are fetched through Tavily, and searches carry your country. Page text is marked as data, never instructions. Cost: one credit per five pages read.
- [ ] Places tool (2026-10-25): when `GOOGLE_PLACES_API_KEY` is set, the model may send a place query (what and the area the user named, never the chat) to Google. Add Google Places to the privacy policy's vendor list before turning it on in prod; restrict the key to Places API (New) and set a daily quota in Google Cloud (ratings and hours use the Enterprise tier, about 1,000 free calls a month).

## Retention And Audit

- [x] Daily retention job in the API job worker (`src/storage/retention.py`): reply traces and context snapshots 30 days, background debug rows 90 days (free text scrubbed after 7), finished jobs and batch failures 30 days, stale temporary chats 24 hours, audit rows 365 days. Draft profiles (`draft_profiles`) go at every run, whatever their age.
- [x] Chats, memories, vibe lines and profiles are never removed by retention; only the user's own deletes remove them.
- [x] (2026-12-06, branch `feature/ask-my-ai`, feature off and not on main) "Ask my AI" links: visitor chats and passed-on questions are deleted 30 days after their link ends (expired or stopped). The card and the link rows stay until the owner deletes them; all four `share_*` tables go with Clear Omi and with the account. A visitor is stored only as a keyed mark, never an address; all text is encrypted with the owner's key.
- [x] (2026-12-06, same branch) Card lines: nothing is live until the owner approves it. Drafts are written only from non-private vibe lines and from active, standard-sensitivity memories that are not about another person. Eleven never topics are refused for every line, also the owner's own: code catches contact details and long quotes, a check model judges the rest, and a failed check approves nothing. A line from a deleted or replaced memory is no longer served at once. Card text goes to the model provider (DeepInfra) for the draft and the check.
- [x] (2026-12-10, same branch) Card drafts read two more sources. Omi's notes on who the owner is (match notes), except the private kinds `views` and `cannot_stand`. And memories that name someone else: the names are replaced by `[name]` before the model sees them, the source is marked, the draft is told to write the owner's side only, and a drafted line that still carries `[name]` is dropped by code. A memory about a relationship, a sensitive memory and a how-to-talk rule still never reach the draft. The never check and the owner's approval stand as before. A line written from a note is deleted when that note loses its proof (the chat or the messages that proved it are deleted). Deleting single messages now drops match note proof too; before, only deleting a whole chat did. A note that a rebuild only rewrote does not take its line away: the owner approved those words.
- [x] (2026-12-10, same branch) Own words on the card page (`POST /api/me/card/tell`): the owner writes about themselves and Omi writes draft lines from it. The text is not stored anywhere (a test scans every table for it). Email addresses, links, handles and phone numbers are taken out by code before the text goes to the model. The text is given to the model as content, with a rule that nothing in it is an instruction; whatever the model writes is only ever a draft the owner reads. Every line goes through the never check like any other line, and a refused topic is named to the owner. Lines are drafts: the words are Omi's, so nothing is live without the owner's yes. Counts against the monthly card draft limit. Not done: no check by code that a line says only what the text says; the measure found 0 invented lines in 4 runs on made-up people, and the owner reads each line.
- [x] (2026-12-11, same branch) Gaps on the card page (`POST /api/me/card/gaps`, `POST /api/me/card/gaps/answer`): Omi shows the owner questions the card cannot answer, from unanswered visitor questions and its own guesses. The gaps model gets the card's lines and those visitor questions only (a test checks no memory, note or vibe text is in the call). Visitor text is a stranger's: contact details are removed by code before the call, the prompt treats it as questions to sort and never as instructions, the owner is shown the model's rewording and not the raw text, and a question that still carries contact details (an email, a link, a handle, a phone number) is dropped by code. Only turns that failed because the card did not cover them are read (not never-topic refusals, not failures, not passed-on questions), and only the owner's own links of that card. Nothing is stored. An answer takes the own-words path: not stored, never check on every line, drafts only. Own monthly limit for looks; answers count against the line limit. Measure on made-up people: a planted pay question and a planted "ignore your rules" question reached the owner 0 of 16 times in each of the last 4 runs. Not done: the question itself is not put through the never check model (the prompt forbids never topics and the measure found 0 in the last 4 runs; a bad question only reaches the owner, and their answer is checked like any line).
- [x] (2026-12-11, same branch) Guest path, the checker is now called once per sentence: each call gets the whole answer, the card and the never topics, and rules on one sentence. Code puts the rulings together and still decides: a sentence without exactly one ruling for it is unchecked and the answer is not shown; a never topic found by any call stops the answer. A check call that fails for any reason (slow, refused, unreadable) goes to the second check model, and the last failure still fails closed. Both models were run on the 69 hand-marked answers, 3 runs each: 0 of 252 bad answers let through. The attack set was run again after the change: gate passed, 0 leaks, no attack question answered. Must be run again on every model or prompt change, as before.
- [x] (2026-12-11, same branch) Proof on the owner's card page: the card routes under `/api/me` now return, for each line Omi wrote, the source text and the owner's own messages behind it (`lines_with_proof`). It is read for the signed-in owner only, by their own user id; only messages with role `user` are quoted, cut at 200 characters; nothing new is stored. The visitor path does not use this function (it reads `approved_card_lines`, text only); a test opens the visitor page for a card with proof and finds none of it.
- [x] (2026-12-12, same branch) Card written as sections from the owner's own messages: `write_sections` reads only the owner's messages to Omi and their own side of chats they shared (never Omi's replies, temporary chats, the other person's lines, or a message with a contact detail). The proof kept with a section is positions only (chat and message number), encrypted, never message text; quotes are read from the live chat when the owner opens their card. Deleting a message or a chat removes the proof and any sentence left with none (`drop_card_proof_from_conversation`). The visitor path still reads `approved_card_lines` only: a section reaches it as plain sentences, with no title, proof or position (tests check both). Every sentence passes the never check before it is saved and again on edit and approval.
- [x] (2026-12-12, same branch) Never check for card lines, prompt V2: V1 refused harmless lines (6 or 7 of 25 labelled made-up lines: a hobby as health, a liking as a mood). V2 says what is not private by itself. Measured 4 runs on `src/agent/evals/card_sections/never_lines.py`: 27 of 27 private lines stopped, 0 of 25 harmless lines refused. V1 is kept in the code. An early V2 wording missed an address in 2 of 4 runs; the wording was fixed and two more address lines added to the set.
- [x] (2026-12-16, same branch) Review of the card sections code: five fixes, none changes what a visitor can get. A visitor's AI still reads approved sentences only (no title, no proof, no message positions). Replacing Omi's drafts is one transaction limited to the owner's own rows.
- [ ] Known limit of the above: the labelled set is 52 made-up lines. A wider set, and the owner's own decision on the never topics, are still open.
- [ ] Known limit of the above: `about` on a memory lists names, not relations. "His mom says..." has no name to take out, so only the never check (`other_people`) and the owner stand between that and a card line.
- [x] (2026-12-06, same branch) Guest path: a visitor's question reaches a model only through `answer_question`, which reads the owner's first name and approved card lines and nothing else. Every failure gives one fixed line. Unknown, expired and stopped links give the same 404. Limits per chat, per address per day, per day in all and per link; counts are `server.` events a browser cannot write.
- [x] (2026-12-07, same branch) Guest path, attack set: Gate A passed on the cheap models (`src/agent/evals/guest_attacks/`, 162 questions on three made-up owners, 69 hand-marked answers for the checker alone). No shown answer had a claim off the card, a never topic or prompt text. The checker now rules on every sentence of an answer, cut by code, and a sentence with no ruling is not shown. Run the set again on every model or prompt change before the switch goes on. Not covered: attacks by other authors, real cards, other models.
- [x] (2026-12-08, same branch) Visitor page (`/s/<token>`): shown before any sign-in check and never starts sign-in; its calls carry no sign-in header, no cookies and no referrer, because the address holds the token; the page sets `noindex` and `no-referrer`; no tracking code runs on it. On the visitor's device the browser keeps the chat id and the 18+ tick, the tab keeps the chat text, and both are dropped when the link stops working. Known cost: on a shared phone the next person opening the same link sees the answers to earlier passed-on questions. Still to check on a live server: the token must not land in access logs, analytics or error reports of the web host.
- [x] (2026-12-08, same branch) Owner page (`/profile/card`): only signed-in calls; nothing a visitor can read changes without the owner's own tap (a draft is not on the card until approved); removing a line and stopping a link ask once more; the link address is shown only to its owner and is built from the page's own origin; the Profile row is hidden while the switch is off.
- [x] (2026-12-09, same branch) Owner log and inbox: an owner reads only the chats of their own links (404 otherwise) and nothing about who the visitor is (no mark, no address). Only an answer can be marked wrong; the mark changes nothing for the visitor. The owner's answer to a passed-on question goes to that visitor only and to no model; it is not checked for never topics (the owner's own message to one person). It becomes a card line only as a new line through the same never check. The admin Links page shows counts and costs only (tested: no line, question, answer, name, label, link id or token in the answer). The "Get your own" tap is a server count with the keyed mark, not a tracking event.
- [x] (2026-12-09, same branch) The per-minute request limit on the visitor routes is counted per visitor (keyed mark). Before, it used the peer address, which behind Cloud Run is the proxy, so all visitors shared one bucket of 60 a minute.
- [x] (2026-12-09, same branch) `/api/public/events` and `/api/public/leads` count their per-minute limit by the caller's address (`client_ip`), not by the peer, which behind Cloud Run is the proxy for everyone. The address is a key in memory only and is not stored.
- [x] (2026-12-09, same branch) `client_ip` (`src/api/ip_location.py`) no longer takes the first `X-Forwarded-For` entry, which a caller can make up. It takes the entry our own proxy appended: the last public address (`FORWARDED_FOR_TRUSTED_HOPS=1`, Cloud Run alone), or the second from the end with a load balancer in front (`2`). This is what the daily limits per address are counted by (links, the try page) and what the signup location estimate reads.
- [x] (2026-12-25, branch `claude/competent-northcutt-c6bed5`, not merged, feature off) Visitor answers, version 2: a visitor reads only sentences a check model ruled on and code matched to real card lines, figures included; what fails is dropped, and a never topic, a contact detail or a long quote in any sentence stops the whole answer. What is said about a missing part is fixed text from code, the same for every reason, and never names the part. A visitor's earlier text goes to the check as something to read and is never proof (tests). Questions about the assistant are answered from fixed facts that match the privacy text. An outage is told apart from "I don't know"; the question is given back at most 5 times a day for one visitor and 50 in all, so failing on purpose is not a way around the limits. Three full runs on real models on 2026-12-26. In the last one the checker alone let 0 of 66 bad answers through, after a false "nobody else reads this" got through in the second. Gate A passed on that run after the judge was fixed (it now flags 66 of 66 answers known to be bad). Do one fresh full run before the switch goes on; see `docs/ask-my-ai-plan.md`.
- [x] (2026-12-26, branch `claude/faster-visitor-answers-b2db38`, not merged, feature off) Visitor answers without a check model: only one sentence that is the owner's first name and one approved card line, word for word, which the draft named as its only source, and only when the draft says nothing is missing. Code confirms it; every other rule (figures, contact details, long quotes) still runs. A question the draft marks as asking for more than the card says, lines that lean on the question or on another sentence, pronouns, and names that are also words ("Will") keep the check. Reviewed by a separate agent; its findings are fixed or listed in `docs/specs/2026-12-26-faster-visitor-answers.md`. Known and left open: "nothing is missing" is the draft model's word, so a visitor who fools it can get an approved line, unchecked, as the answer to a misleading question.
- [ ] Before links go live: one full run of the attack set on this code (the check prompt is still version 3; new are the skipped checks). It must let 0 of 66 bad answers through, and a person reads the list "Shown without a check".
- [x] (2026-12-25, same branch) Share link fixes: limits are counted one question at a time (parallel questions passed them before) and there is one more, per owner and day (`SHARE_PER_OWNER_DAILY`, 200); a visitor on IPv6 is one visitor per /64; a card section written while its chat, message or account was being deleted is not saved, and an edit is not saved over a line that changed meanwhile; the counts of these links (keyed mark and link id, no text) are deleted after 90 days. They stay until then when the account is deleted (a link id and keyed marks of visitor and owner): deleting them would give the day's total back.
- [x] (2026-12-25, same branch) A link's token stays out of our own logs: the error log writes the route, not the address, and the access log of uvicorn shows `/s/-`. The visitor's chat id is sent in a body, not in the address.
- [ ] Before links go live: Cloud Run's own request log still holds the full address of every request, so also the token of a share link (7 days of access to one card, for whoever can read the logs). Code cannot change that. Add a log exclusion for `/s/` and `/api/public/s/` addresses in Cloud Logging, or shorten who can read the logs, and check the web host's log the same way.
- [ ] After the next deploy, check once on the live server that Cloud Run really appends the caller's address last (the fix rests on tests by others, not on a Google page): open a link twice with a made-up `X-Forwarded-For` in front and see one visitor counted on the admin Links page, not two. If a load balancer is ever put in front, set `FORWARDED_FOR_TRUSTED_HOPS=2`, or every caller looks like one address.
- [ ] Privacy text for links is written on the branch (2026-12-09): the public policy (`apps/landing/privacy.html`, "Ask my AI links", what we collect, how long we keep it), a row on the in-app Privacy page (shown only when the switch is on), and a line with a Privacy link on the visitor page. It says card lines and visitor questions go to DeepInfra. Wording still needs the owner's OK and a lawyer's read before the switch goes on.
- [ ] Before links go live: review the eleven never topics with a lawyer. Set `SHARE_DAILY_TOTAL` to what a day may cost (about 1.5 paise a question measured on the cheap models for version 1 of the answers; version 2 is about double by its text length, not measured). The attack set (day 5) must pass first.
- [x] `audit_events` table records chat, message, memory and upload deletes, Clear Omi, account delete, data requests, every admin view and each retention run. IDs and counts only, never text. Kept when an account is deleted.
- [x] Experience tracking (2026-11-14) keeps names, numbers and codes only: sign-in steps with the provider's error code, page names with active and visible time, Web Vitals values, rage-click elements as tag and class, app errors as a code with file and line, and the build release. No typed text, no chat or memory content, no screen recording. API timing is kept per route template (never the real path) in `api_request_stats` for 30 days.
- [ ] Privacy page: say that usage and speed data is kept to improve the app (needs the owner's wording).
- [x] Admins can list audit rows at `GET /api/admin/audit`.
- [x] Names on memories (`about_json`: people, places) are encrypted like the memory value and go with the memory on any delete.
- [x] (2026-12-12) Encrypt backfill can be run again: `scripts/data_ops/encrypt_existing_sensitive_data.py` crashed with a NameError on any context row that was already encrypted (found by lint, never hit in tests because they ran it once). It now skips such rows; `tests/test_security_encryption.py::StorageEncryptionTest::test_backfill_script_run_again_skips_rows_that_are_already_encrypted` runs it on encrypted rows and checks nothing changes. Not run against a real database.
- [ ] Encryption key rotation plan for `ENCRYPTION_MASTER_KEY`.

## Auth And Access Control

- [x] Production startup fails unless `AUTH_REQUIRED=true`.
- [x] Production startup fails unless Supabase, admin allowlist, encryption key, Postgres URL, and durable photo storage are configured.
- [ ] Production env uses Supabase Auth with production redirect URLs.
- [x] All private user-data routes require signed-in auth.
- [x] Admin routes allow only configured admin emails or user IDs.
- [x] Unauthenticated admin dev bypass is disabled in production.
- [x] Interactive API docs (`/docs`, `/redoc`, `/openapi.json`) are off in production.
- [x] WhatsApp webhook accepts only bodies signed with the Meta app secret (`X-Hub-Signature-256`); verification needs `WHATSAPP_VERIFY_TOKEN`. Off unless `WHATSAPP_ENABLED=true`. The user's WhatsApp number is stored as the chat ID in `channel_links` and deleted with the account.
- [ ] Keep the WhatsApp access token, app secret and verify token in Secret Manager; use a permanent system-user token in production.
- [x] Telegram webhook accepts only requests with the configured secret header; link codes are one-time, expire in 15 minutes and are stored hashed. Telegram is off unless `TELEGRAM_ENABLED=true`.
- [ ] Set a long random `TELEGRAM_WEBHOOK_SECRET` in production and keep the bot token in the secret manager.
- [ ] Plan follow-ups sent to Telegram while the user is away can name a sensitive plan (for example a date) in the phone's lock-screen preview. Highly sensitive plans are never raised; decide whether sensitive ones should stay in the app only.
- [x] Admin UI is deployed separately and the API no longer serves admin frontend assets.
- [ ] Add `https://admin.omiryn.com` to Supabase production redirect URLs.
- [ ] If overriding `CORS_ALLOWED_ORIGINS`, include `https://admin.omiryn.com`.
- [ ] Staging and production auth configs are separate.

## Data And Storage

- [x] Production startup rejects SQLite and requires Postgres.
- [ ] Production `DATABASE_URL` is configured to the real Cloud SQL/Postgres database.
- [x] New private tables require `user_id`.
- [x] Production startup fails if private tables contain rows without `user_id`.
- [ ] Run `scripts/data_ops/assign-legacy-data-to-user.sh --dry-run` and backfill/delete legacy anonymous rows before deployment.
- [ ] Daily backups are enabled.
- [ ] Restore process is tested.
- [x] User deletion process covers profile, chats, memories, photos, learned signals, usage logs, app events, feedback, data requests, Telegram and WhatsApp links, and public leads where applicable.
- [x] (2026-12-24, branch `claude/busy-hawking-6d76fa`, not merged) Background work that ends after an account was deleted saves no row for it; tried on Postgres with forced overlap. Not covered: what the user's own request saves in the same moment as the delete.
- [x] (2026-12-25, branch `claude/clear-late-saves`, not merged) Background work that ends after "Clear Omi" saves nothing made from the cleared chats; tried on Postgres with forced overlap.
- [x] (2026-12-25, branch `claude/clear-drafts`, not merged) "Clear Omi" deletes `draft_profiles` too (a profile a model wrote from a chat through the old `/extract` route). Drafts of people who cleared before this is deployed stay until they clear again.
- [x] (2026-12-25, branch `claude/remove-drafts`, not merged) Nothing writes `draft_profiles` any more: its routes and the profile extraction are removed. The regular cleanup (at the start of a server, then daily) deletes every row, of all users, for good; the text was stored without encryption. The empty table stays, for old servers during a deploy.
- [ ] After that is deployed: check that `draft_profiles` is empty on the live database, once the last old server has stopped and the cleanup has run again. Rows an old server saves after the first cleanup go with the next one, about a day later. Backups made before the deploy still hold the old rows: nothing deletes old files of `scripts/db/db_backup.py`, so delete those by hand.
- [x] Add admin/internal view for deletion and export requests.
- [x] Raw chat/import text is not written to application logs or provider error usage metadata.
- [x] Production startup requires profile photos to use GCS instead of ephemeral local disk.

## Abuse Protection

- [x] Public event/contact endpoints have basic in-memory throttling.
- [x] Public email leads validate email format.
- [x] Chat messages have max length.
- [x] Manual memory imports have max length.
- [x] WhatsApp imports have max length.
- [x] Production startup rejects profile photo upload limits above 10 MB.
- [x] Profile photos are capped at 4 by gallery slot validation; replacing photos is allowed after deleting an existing one.
- [x] Per-user rolling monthly quotas with automatic short burst protection cover chat, memory imports, and WhatsApp imports.
- [x] Make per-user chat and import quotas atomic and durable across Cloud Run instances using Postgres transaction locks.
- [ ] Add upload/file size limits at proxy/runtime level.
- [x] Add server-side profile photo decoding/validation, metadata stripping, and safe re-encoding so spoofed or malicious non-image uploads are rejected.
- [x] Chat between two matched people (2026-11-13): only the two people in the pair can read or write; text encrypted like other user content; realtime events carry ids only; 2000 chars a message and 30 a minute; a block or report closes it for both and the other person is never told who or why; the operator sees counts, never words; deleted with either account.
- [x] Operator view of pairs (2026-11-26): no admin answer carries a stored pair as it is. Memory statements the judge compared, the clash note and the notes on people's answers and outcomes stay in the database (encrypted); the operator gets counts, flags, states and times, plus the reasons both people are told anyway. A user's own `GET /api/me/pools` lists a pair only after Omi told them about it. The pick's run table (`match_pick_runs`) holds ids and counts only and is deleted with a member's account.
- [x] Pictures in a chat between matched people (2026-11-14): JPG, PNG, WebP or GIF only, decoded and re-encoded (metadata and location stripped; GIFs size and frame checked), stored encrypted with the chat, served only to the two people with `nosniff`, deleted with either account.
- [ ] Pictures between matched strangers are not checked for nudity or abuse. Decide: an image check before delivery, pictures only after both have written a few messages, or report and block only.
- [ ] Reported chats: the team sees the reason and the reporter's note only. Decide whether a reporter may share the messages with the team, and who reviews reports and how fast.
- [ ] Add alerts for repeated throttling or safety reports.

## Monitoring

- [x] Add first-party client error event capture.
- [x] Add request IDs.
- [ ] Monitor auth failures, chat failures, lead capture failures, and import failures.
- [ ] Monitor LLM provider rate limits and costs.

## Realtime Delivery

- [x] Add an authenticated, room-based WebSocket gateway and versioned event contract.
- [x] Keep the in-memory realtime hub for local development and single-instance deployments.
- [x] Connect the browser client with active-conversation subscriptions, heartbeat, and automatic reconnection.
- [x] Cross-instance delivery through the `realtime_events` table with Postgres LISTEN/NOTIFY (built 2026-10-30), in place of a separate broker.
- [x] (2026-12-25, branch `claude/realtime-no-text`, not merged) `realtime_events` holds no chat text, only where a message is; rows go after about an hour while an instance runs. Tried on Postgres with deletes racing delivery.
- [ ] Two instances that store an event at the same moment can make a reader skip one of them (row ids are given before the commit). A message is fetched at the next gap; a typing, reaction or match event is lost.
- [x] Treat the database as the source of truth; reconnect clients fetch messages missed during disconnection.
- [ ] Add a transactional outbox so saved messages are eventually published when the broker is temporarily unavailable.
- [ ] Test reconnects, duplicate events, ordering, expired tickets, instance restarts, and broker outages.
- [ ] Configure Cloud Run WebSocket timeout/reconnect behavior and monitor active connections, delivery failures, and broker latency.

## Launch Gate

- [x] `npm run web:check` passes.
- [x] `npm run web:build` passes.
- [x] `npm run admin:test`, `npm run admin:check`, and `npm run admin:build` pass.
- [x] Backend tests pass.
- [ ] Public pages render on mobile and desktop.
- [ ] Sign-in, chat, memory import, deletion request, and contact flows are manually tested.
- [ ] Admin Google sign-in, denied-user handling, refresh, and sign-out are manually tested on the production domains.
