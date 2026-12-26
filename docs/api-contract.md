# Initial API Contract

This is the first backend surface for the MVP. It is intentionally small.

## Auth

### `POST /auth/start`

Starts login or signup.

```json
{
  "channel": "phone",
  "identifier": "+919999999999"
}
```

### `POST /auth/verify`

Verifies OTP and returns a session.

```json
{
  "identifier": "+919999999999",
  "otp": "123456"
}
```

## Profiles

### `GET /me`

Returns the current user, basic profile, and structured profile status.

### `PATCH /me/profile`

Updates basic profile fields.

```json
{
  "displayName": "Aarav",
  "dateOfBirth": "1997-04-12",
  "gender": "man",
  "city": "Bengaluru",
  "relationshipIntent": "long_term"
}
```

## Agent Onboarding

### `POST /agent/conversations`

Creates an onboarding conversation.

```json
{
  "type": "onboarding"
}
```

### `POST /agent/conversations/{conversationId}/messages`

Adds a user message and returns the agent response.

```json
{
  "message": "I want something serious, but I need time to trust someone."
}
```

Removed on 2026-12-25 (branch `claude/remove-drafts`, not merged), no app called them; they answer
404: `POST /api/agent/conversations/{id}/extract`, `POST /api/agent-submissions/profile`,
`GET`, `PATCH` and `DELETE /api/drafts/{id}`, `POST /api/drafts/{id}/approve` and
`GET /api/admin/drafts`. `GET /api/admin/overview`, `/users` and `/users/{id}` no longer have
`draft_count`, `approved_draft_count`, `open_draft_count`, `approved_profile_user_count`,
`recent_drafts` or `drafts`, and a name, gender or `interested_in` there comes from the profile only.

## Matches

### `GET /matches/suggestions`

Returns curated match suggestions.

### `POST /matches/{matchId}/decision`

Accepts or rejects a suggested match.

```json
{
  "decision": "accept",
  "reason": "Looks compatible"
}
```

## Human Chat

### `GET /chats`

Returns active chats unlocked by mutual match approval.

### `POST /chats/{chatId}/messages`

Sends a human-authored message.

```json
{
  "message": "Hey, I liked that we both care about slow travel."
}
```

## Feedback

### `POST /matches/{matchId}/feedback`

Collects match quality feedback.

```json
{
  "rating": 4,
  "outcome": "good_chat",
  "notes": "Conversation felt natural, but lifestyle may differ."
}
```

## Chat And Privacy Routes (built, October 2026)

The sections above are the first sketch. These routes exist in `src/api/routes` today:

| Route | What it does |
| --- | --- |
| `POST /api/agent/conversations` | Start a chat. `{"temporary": true}` starts a Temporary Chat (never in History, never learned from). |
| `POST /api/agent/conversations/{id}/messages` | Send a message, also while Omi is replying. Optional `reply_to_index` quotes an earlier message; optional `client_id` (up to 64 chars) matches the app's pending bubble and stops a retried send being saved twice. The request that starts a burst stays open and returns the replies; one that joins a burst returns once saved, with the message at `delivery_status: sending`, and its reply arrives on the first request and over realtime. Omi may answer with no new message: the user's message then carries `reaction` (one emoji, also sent on `message.created`) or `no_reply: true`. |
| `POST /api/agent/conversations/{id}/typing` | HTTP backup for the realtime command `{"type": "typing", "scope": "conversation", "scope_id": id, "active": true}`, which a subscribed socket sends about once a second while a reply is pending and which gets no answer. `active: false` means the box was cleared. No effect when nothing is pending. |
| Message `card` (to build, server side) | While hosting a match, one of Omi's messages may carry `card`: `{"kind": "match_ask" \| "match_plan" \| "match_consent" \| "match_checkin", "pair_id", "title"?, "headline"?, "detail"?, "lines"?: [..], "note"?, "actions": [{"id", "label", "reply", "primary"?}], "answered"?: "<action id>"}`. Omi's words stay in `content`; the card holds the facts code gave it (the plan, the number line, the chips). The app renders it under the bubble (`MessageCard`) and shows "You said: <label>" once `answered` is set. Also sent on `message.created`. |
| `POST /api/me/matches/{pair_id}/report` | `{"reason": "uncomfortable" \| "not_who_they_said" \| "spam" \| "other", "note"?, "block": true}`. Records the report for the team (`GET /api/admin/match-reports`), declines the pair and closes its chat, and with `block` (the default) keeps the two out of each other's future candidates in every pool. Returns `{match, status}`; the reporter's card says `blocked` (or `declined` without block). The other person's card says `declined`, and Omi tells them only that it is off. Works on an asked pair too (the same as Not for me). 400 bad reason, 404 not your pair, 409 not open. |
| `PATCH /api/admin/match-reports/{report_id}` | Admin. `{status: "new" \| "looking" \| "done", note?}` records the team's handling of a report; returns `{report}` with `review_status`, `review_note`, `reviewed_by`, `reviewed_at`. 400 on another status, 404 for no such report. Audited (`admin.review_match_report`). |
| `GET /api/admin/links?days=30` | Admin (2026-12-09), audited as `admin.view_links`, 1 to 90 days. "Ask my AI" links, counts and costs only: `totals` (owners with a card and with a link, links made and running, visitors, visitors who asked, questions, answered, fallback, limited, passed on, get own, flagged, inbox open/answered/dismissed, model calls, cost, cost per question), `test` (the six week test's numbers, each with `value`, `of`, `share`, `pass_mark`, `passed`: owners with 3 or more visitor chats, visitors who ask, answers marked wrong, answers not marked wrong, visitors who pass a question on, get-own taps, cost per owner) and `daily`. Never a card line, a question, an answer, a name or a link id. |
| `GET /api/admin/reads?days=30` | Admin. The read of a chat: per day and in total, reads written from uploads and on the try page, failed, cost, tries, tries turned away by a limit, tried reads kept after sign-in, by model, and the two try limits. Counts and costs only. Audited (`admin.view_reads`). |
| `POST /api/me/matches/{pair_id}/block` | The same without a report. |
| `POST /api/me/matches/{pair_id}/end` | Call it off: no report, no block. The pair becomes `declined`, the chat closes for both and stays readable, and the other person hears only that it is off. The two are not matched again. Returns `{"match", "status": "declined"}`; 404 for a stranger's pair, 409 when the match is not open. |
| Card field `number_shared` (not planned now: the in-app chat was chosen on 2026-11-13) | On `GET /api/me/matches` cards: `true` once both people shared their number through Omi (the `match_consent` card or words). The app only shows "numbers shared" on the person's row; sharing itself and "stop" stay in the chat. |
| Send with `card_action` (to build, server side) | `POST .../messages` may add `card_action: {"message_index", "pair_id", "action"}` when the user tapped a card: the `message` is that action's `reply` text, so the host reads words exactly as on WhatsApp; the server sets `answered` on that message's card and treats a tap on a `match_ask` card like `POST /api/me/matches/{pair_id}/answer`. |
| `POST /api/agent/conversations/{id}/messages/deletion-impact` | `{"message_indexes": [...]}`: what deleting them also removes. |
| `POST /api/agent/conversations/{id}/messages/delete` | Delete those messages and what was learned only from them. |
| `DELETE /api/agent/conversations/{id}` | Delete a chat (also how the app ends a Temporary Chat). |
| `PUT /api/agent/conversations/{id}/messages/{index}/reaction` | The user's emoji on one of Omi's messages: `{"emoji": "😂"}`, one emoji, replacing an earlier one. Saved as `user_reaction`, sent to other tabs as `message.user_reaction`. Does not start a reply. 404 on a user's or deleted message, 422 when it is not one emoji. |
| `DELETE /api/agent/conversations/{id}/messages/{index}/reaction` | Take the reaction back. |
| `POST /api/agent/conversations/{id}/messages/{index}/feedback` | Rate one of Omi's replies: `good` or `bad` with `reasons` (`too_much`, `bad_tone`, `wrong_memory`, `not_helpful`). Replaces an earlier rating. Refused in Temporary Chat. |
| `DELETE /api/agent/conversations/{id}/messages/{index}/feedback` | Undo a rating. |
| `POST /api/me/memories/{memory_id}/review` | `{rating: "agree" \| "disagree", reasons?, comment?}`. Returns the memory with `feedback`. `disagree` takes it out of use (`status: "retracted"`) and forgets what was made from its messages, unless it was out of use already. `agree` on an active memory raises its confidence; on one the user rejected with `disagree` it makes it `active` again, with the `allowed_uses` it had. 409 with the reason in `detail`, to show as it is, when it can't come back: chat retracted, replaced or corrected it, its end date passed, its message was deleted, Omi remembers the same or has since learned something else under that label (or, for a how-to-talk one, any newer request), the ratings behind it are gone, or Omi is updating its memories (try again in a minute). `agree` on a `superseded` one changes nothing (200). 404 for no such memory. |
| `GET /api/me/memories` | Each memory also has `repeats`: `yearly:03-12`, `monthly:5`, `weekly:tue,thu`, or null when it does not repeat; and `about`: the names it is about, used to link memories. |
| `POST /api/me/omi/clear` | `{"confirm": "clear"}`: delete every chat and everything Omi learned; account and profile stay. |
| `DELETE /api/me/account-data?confirm=true` | Delete the account's private data. |
| `GET /api/admin/audit` | Admin only: audit rows, optional `user_id`. |
| `GET /api/admin/dashboard?days=14` | Admin only: `kpis` (active today/7d/previous 7d, returning, new users, replies and failed replies, cost today/7d/30d, messages), `daily` (active users, replies, failed, cost, new users per UTC day), `omi` (prompt version, reply model, p50/p95 reply latency, ratings, last error), `health` (memories, jobs, batch failures, open data requests, channels), `recent_users`, `attention` (level, title, detail, route, count). No chat or memory text. |
| `GET /api/admin/people` | Admin only: every user with name, place, joined, last active, replies (total, 7d, failed), spend, chats, memories, profile facts, linked channels. |
| Test accounts in admin | Accounts made by the eval runners (ids starting `ai-user-`, `behavior-eval-`, `thread-eval-` and the other prefixes in `src/admin/queries.py`) are left out of every user count on the Dashboard and Growth. `GET /api/admin/people` still lists them, each with `test: true`, and the Users page shows them only under "Test users". |
| `GET /api/admin/people/{user_id}` | Admin only, audited as `admin.view_user`: profile basics, settings, linked channels, matching, chats (metadata, replies and spend per chat), memory counts by kind, usage with 30 daily points and ratings, and the admin access log for this user. 404 when unknown. |
| `GET /api/admin/costs?days=30` | Admin only: totals, daily calls/failures/tokens/cost/replies, `by_kind`, `by_model`, `reply_latency` (p50, p90, p95, max), `recent_failures`, `recent_calls`. |
| `GET /api/admin/system` | Admin only: runtime flags, jobs by kind and status with failing jobs, memory pipeline counts and failing batches, channel links, eval runs, the latest 30 audit rows. |
| `GET /api/admin/experience?days=7` | Admin only (1 to 30 days): `sign_in` (screen sessions, started, succeeded, failed, abandoned, success rate, time to sign in p50/p90, failures by reason, daily), `pages` (time share, visits, users, typical visit, quick-exit rate), `speed` (p75 and good share of LCP, INP, CLS, FCP, TTFB, overall and per page), `api` (per route: calls, errors, average, p50 and p95 from the histogram, max), `errors` (app errors grouped by code, file and page), `rage_clicks`, `releases`. |
| `GET /api/admin/growth?weeks=8` | Admin only: `returns` (next day, first week, second week, a month later, each with eligible and returned), `cohorts` (people by join week and the share active in each later week), `getting_started` (30-day funnel steps, second-week return, minutes to Omi's first reply), `matching` (pairs reaching proposed, asked, introduced, met, still talking), `by_ref` (per `?ref=` tag from the `setup_completed` event: people, got a reply from Omi, second-week eligible and active). |
| `GET/POST /api/admin/pools` | Admin only: match pools (name, join code, match weekday). |
| `GET /api/admin/pools/{id}` | Admin only: the pool's members with readiness and non-private vibe lines, pairs so far, suggested pairs. A pair is never sent as stored (changed 2026-11-26): `check` is `{version, fit, score, comparable, reasons, difference, icebreaker, meet_fit, chemistry, clash: bool, why_not (only when code wrote it), mutual, views, touchpoints: <count>, style_lines: <count>}`; `plan` is `{place, when, meet_at, plan_set_at, asked_at, answer_by, expired_count, set_by, closed_by, ended_early: {why: "ask_undelivered", user_id, at} \| null (2026-11-28: the ask never reached that person, so the pair became `expired` at once), told: {user: {at, sent, step, failed?, failed_step?, attempts?, gave_up?}}, answers: {user: {answer, at}}, outcomes: [{user_id, outcome, at}]}`; `undelivered` is `{user: {step, why, gave_up}}` for anyone the ask or the introduction did not reach (`why`: no_chat, nothing_written, chat_moved, channel_failed, error). No memory text, no clash note, no answer or outcome note. Every other admin answer that carries a pair has the same shape. |
| `POST /api/admin/pools/{id}/pairs` | Admin only: `{"user_a","user_b"}`; runs the compatibility check, stores the pair as `proposed`. |
| `POST /api/admin/pairs/{id}/introduce` | Admin only: `{"place"?, "when"?, "meet_at"?}` (`meet_at` ISO 8601 with offset). Marks the pair `introduced`, queues Omi's introduction to both in their own chats, a reminder before the meet and check-ins at day 3 and day 30. 409 when the pair is not `proposed`. |
| `PATCH /api/admin/pairs/{id}` | Admin only: `{"status"}`, one of candidate, proposed, asked, introduced, met, no_show, declined, expired, still_talking. |
| `POST /api/admin/pools/{id}/pick` | Admin only: match day. Changed 2026-11-26: it queues the pick and answers 202 `{run}` at once; a background job judges the pairs in passes. While a run for the pool is going the same run comes back. `run`: `{id, pool_id, status: queued \| running \| done \| failed, error, created_by, created_at, updated_at, finished_at, progress: {passes, judged, left, failed_calls}, proposal}`. Nothing reaches a user. |
| `GET /api/admin/pools/{id}/pick` | Admin only, audited as `admin.view_pick` once the run is done or failed (not while it runs): the pool's newest run, or `{run: null}`. Poll it while `status` is queued or running. When done, `proposal` is `{pairs: [{pair_id, user_a, user_b, gaps, status, fit, reasons, difference, meet_fit, chemistry}], group, waiting, busy, dropped: [{pair_id, user_a, user_b, why}], judged, not_taken, errors, not_judged: [{user_a, user_b, why}]}`; the picked pairs are `proposed`. |
| `GET /api/admin/match-reports` | Admin only, audited as `admin.view_match_reports`: reports newest first, `{id, pair_id, reporter_id, reported_id, reason, note, created_at}`. Never the chat. Pairs in `GET /api/admin/pools/{id}` carry `chat: {messages, by_user, first_at, last_at}` once introduced: counts and times only. |
| `POST /api/admin/pairs/{id}/ask` | Admin only: Omi tells both people about each other (first name, reasons, difference) and asks whether to introduce them; 48 hours to answer. 409 unless the pair is proposed. An ask counts as told only when it reached the person; see `undelivered` on the pair. |
| `POST /api/admin/pairs/{id}/resend` | Admin only (2026-11-26): send the ask (pair asked) or the introduction (pair introduced) again to whoever it did not reach. Returns `{queued: [user ids]}`. 404 unknown pair, 409 when everyone was reached or the pair is at another stage. The answer window does not move. Since 2026-11-28 an ask Omi gave up on ends the pair, so this is for introductions (and an ask still inside its three tries). |
| `POST /api/admin/pairs/{id}/plan` | Admin only (2026-11-26): `{"place"?, "when"?, "meet_at"?}` on an introduced pair, also one that came through the ask. Fields left out stay as they are. Omi tells both the plan, the reminder goes out the day before `meet_at` and the first check-in moves to three days after it. Returns the pair. 400 nothing given, `meet_at` without offset or in the past; 404 unknown pair; 409 unless introduced. |
| `GET /api/me/matches` | The user's match cards: `{pair_id, status, name, reasons[{area,text}], difference, icebreaker, plan{place,when}|null, asked_at, answer_by, introduced_at}`. `status`: asked (waiting for you), waiting (you said hi), introduced, met, still_talking, declined, no_show, expired. Only pairs the user has heard about; never the other person's notes or a score. |
| `POST /api/me/matches/{id}/answer` | `{"answer": "accept"|"pass"}`. Both accept: introduced and Omi introduces them in chat. A pass closes it; the other person hears only "not this week". 404 unknown pair, 409 when no longer open. |
| Card field `chat` | On `GET /api/me/matches` cards from `introduced` on: `{open, messages, unread, last_at, last_text, last_mine}`; `null` before the introduction. `last_text` is the newest message cut to 120 characters, for the row in the chat list, and `last_mine` says whose it was. `open` is false once the pair is declined, a no-show or blocked: the history stays readable, nothing new goes in. |
| `GET /api/me/matches/{pair_id}/messages` | The chat between the two people, oldest first: `{messages: [{id, mine, text, created_at, client_id}], has_more, chat}`. No arguments: the newest 50. `before=<id>` pages back, `after=<id>` catches up after a reconnect, `limit` up to 200. Only the two people in the pair; 404 for anyone else and before the introduction. Omi never reads this chat and the operator never sees it. |
| `POST /api/me/matches/{pair_id}/messages` | `{"text" (1 to 2000 chars), "client_id"?}`. 201 `{message}`. A retried send with the same `client_id` is saved once. 409 when the chat is closed, 429 above 30 a minute. Both people get the realtime user event `match.message` with `{pair_id, message_id}` (ids only; fetch with `after`). |
| Reply in a person chat | `POST /api/me/matches/{pair_id}/messages` takes optional `reply_to` (a message id in the same chat; any other id is dropped and the message is sent plain). Every message view has `reply_to: {id, text, mine} \| null`: a short line of the quoted message (its picture kind when it has no words) and whether it was the viewer's. |
| Message fields `image`, `reactions` | Each message in the chat also has `image`: `{id, content_type, width, height}` or `null`, and `reactions`: `{mine, theirs}`, one emoji each or `null`. |
| `POST /api/me/matches/{pair_id}/images?caption=&client_id=` | The request body is the picture's bytes (JPG, PNG, WebP or GIF; not a form), up to 8 MB. A still picture is re-encoded as a JPEG no larger than 2048 px, without its metadata; a moving GIF is kept as it is, up to 4 MB and 300 frames. `caption` up to 500 chars. 201 `{message}`. 409 closed, 413 too big, 415 not a picture, 429 above 6 a minute. Stored encrypted with the chat, never as a public file. |
| `GET /api/me/matches/{pair_id}/media/{media_id}` | The picture's bytes, for the two people only (fetch with the session and show from memory; an `<img src>` cannot carry the sign-in). 404 for anyone else. |
| `POST /api/me/matches/{pair_id}/typing` | `{"active": true\|false}`. Told to the other person only as the realtime user event `match.typing` `{pair_id, active}`; kept nowhere. The app sends it every 2.5 s while writing and the other side forgets it after 6 s. |
| `POST /api/me/matches/{pair_id}/messages/{message_id}/reaction` | `{"emoji": "😂"}` puts or changes this person's one emoji on a message; `null` removes it. Returns `{message}`. Both people get `match.reaction` `{pair_id, message_id}`; fetch that message with `before=<id+1>&limit=1`. 400 unless one emoji, 404 unknown message, 409 closed. |
| `POST /api/me/matches/{pair_id}/read` | Optional `{"upto": <message id>}`; default the newest. Returns `{last_read_id, chat}`. The user's own devices get `match.read`; the other person is not told. |
| `PATCH /api/me/matches/{pair_id}/archive` | `{archived: bool}`. Archives or unarchives the chat for this person only; the other person is not told and messages still arrive. Returns `{archived_at, chat}`; the card's `chat.archived_at` is set while archived. 404 when the user cannot read that chat. Their other devices get `match.updated`. |
| Realtime `match.updated` | User event `{pair_id}` to both people when a pair is blocked, reported or closed: refetch the cards. |
| `GET /api/me/pools`, `POST /api/me/pools/join`, `DELETE /api/me/pools/{id}` | The user's pools and pair statuses (never the reasons), join by code, leave. Since 2026-11-26 `pairs` holds only pairs Omi has told this person about: a candidate or proposed pair is never listed. |
| `GET /api/me/match-readiness` | Whether the user can be matched yet and what is missing, in plain blockers. |
| `GET /api/agent/settings/model` | Reply models on offer (name, strong point), the default and the user's pick. |
| `PUT /api/agent/settings/model` | `{"model": "<id>"}` picks one; `{"model": null}` goes back to the default. |
| `GET /api/channels/telegram` | `available` (on for this account), `connected`, `bot_username`. |
| `POST /api/channels/telegram/link` | A `t.me` link with a one-time code (15 minutes); Start in Telegram connects. 404 when off, 403 when not on the tester list. |
| `DELETE /api/channels/telegram` | Disconnect; Omi says so in the Telegram chat. |
| `GET /api/channels/whatsapp` | `available`, `connected`. |
| `POST /api/channels/whatsapp/link` | A `wa.me` link with "connect <one-time code>" typed in (15 minutes). 404 when off, 403 when not on the tester list. |
| `DELETE /api/channels/whatsapp` | Disconnect; Omi says so in the WhatsApp chat. |
| `GET /api/channels/whatsapp/webhook` | Meta's webhook verification (`hub.verify_token`, echoes `hub.challenge`). |
| `POST /api/channels/whatsapp/webhook` | Meta only, checked by `X-Hub-Signature-256`. Answers 200 at once; messages from a connected number go to the user's WhatsApp chat with Omi. |
| `POST /api/channels/telegram/webhook` | Telegram only, checked by the `X-Telegram-Bot-Api-Secret-Token` header. Messages from a connected chat go to the user's Telegram chat with Omi (`channel: telegram`, hidden from the web list). |
| `POST /api/agent/conversations/{id}/whatsapp-import` | Upload a WhatsApp export (`content`, `user_sender`, `title`). With `style_kind: user_style`, Omi learns from the user's own lines through a hidden chat. |
| `POST /api/agent/conversations/{id}/context-sources` | Upload notes (`source_type: manual_notes` or `llm_profile`); Omi learns from them the same way. |
| `DELETE /api/me/context-sources/{source_id}` | Delete an upload and what Omi learned only from it. |
| `GET /api/me/profile` uploads (`memory_sources`, `style_sources`) | Each read upload also has `digest`: `summary`, `chat_dates`, `topics` (title, started, ended). No quoted lines. |
| `GET /api/me/context-sources/{source_id}/reading` | How far Omi got reading an upload: `state` (`queued`, `reading`, `merging`, `done`, `failed`, or `none` for older uploads), `parts`, `parts_done`, `learned`, `seconds`. The same object is in the upload's `metadata.reading`. Also `read`: where the read of this chat stands (`ready`, `making`, `group_chat`, `too_short` or `null`), so the note in the chat can offer it. |
| `GET /api/me/context-sources/{source_id}/chat-read` | The read of an uploaded two-person chat, or `{"state": "none"}` when it was never made. Ready shape: `{"state": "ready", "version", "me", "them", "counts", "written", "built_at"}`. `counts` is what code counted: `from`, `to`, `span_days`, `days_talked`, `longest_streak_days`, `longest_silence_days`, `longest_silence_from`, `messages`, `busiest_hour`, `busiest_weekday`, `busiest_day`, `first_message` (`who`, `date`, `text`), and for `me` and `them`: `messages`, `words`, `words_per_message`, `starts`, `last_words`, `double_texts`, `reply_median_seconds`, `laughs`, `questions`, `night_messages`, `top_emoji`. `written` is the model's half, checked by code, or `null` when that call failed: `headline`, `you_two`, `roles` (`me`, `them`), `running_jokes` and `keep_coming_back_to` (`[{text, lines}]`), `friction` (`{text, lines}` or `null`), `green_flag`, `roast`. 404 for an upload that is not the caller's. |
| `POST /api/me/context-sources/{source_id}/chat-read` | Make the read and store it with the upload's digest (one model call); returns the stored one when it exists, unless `?again=true`. The read is normally made by the server when the chat is uploaded; while that runs both calls return `{"state": "making"}` and the app checks `GET` again every few seconds. On `GET /api/me/profile` each upload's `digest.read` is `ready`, `making`, `group_chat`, `too_short` or `null`. Other states: `group_chat`, `too_short` (either side under ten messages), `no_chat` (a notes upload). Counts towards `USER_CHAT_READ_MONTHLY_LIMIT` (default 20). Deleted with the upload. |
| `GET /api/me/card?context=work\|personal` | "Ask my AI" card (branch `feature/ask-my-ai`; every card route is 404 unless `SHARE_LINKS_ENABLED=true`). The owner's lines, drafts and approved: `{"context", "lines": [{"id", "context", "text", "source_kind": vibe\|memory\|note\|told\|owner\|answer, "source_id", "status": draft\|approved, "created_at", "approved_at"}], "max_lines": 30, "max_chars": 160}`. Without `context`, both. Lines whose source is gone are deleted first. |
| `POST /api/me/card/draft` | Body `{"context"}`. Since 2026-12-12 Omi writes the card as sections (at most 5, each a title and up to 5 sentences) from the owner's own messages: what they wrote to Omi and their own side of chats they shared with it (not temporary chats, not Omi's replies, not messages under 3 words or with a contact detail). Each sentence is kept only when a second model finds it in those messages and no never topic is in it. Sections are saved as drafts (`source_kind: messages`); Omi's earlier unapproved drafts on that card are replaced, approved lines and the owner's own lines stay. Answers the card plus `added` (the new sections), `skipped` (sentences dropped), `refused` (never topics that kept a sentence off, as labels) and `reason` (`no_messages`, `nothing_found` or `card_full` when nothing was written, else null). 503 when a model step or the never check failed; nothing changes then. Takes 10 to 40 seconds. Counts towards `USER_CARD_DRAFT_MONTHLY_LIMIT` (default 30). Before 2026-12-12 it drafted up to 12 one-line drafts from vibe lines, Omi's notes and memories. |
| `POST /api/me/card/tell` | Body `{"text"}` (1 to 3000 characters): what the owner writes about themselves. Omi turns it into draft lines and sorts each onto the card it fits, Work, Personal or both. Returns `{"added": [lines], "skipped", "refused": [never topics that kept something off, as labels], "full": [cards with no room], "lines": both cards, "max_lines", "max_chars", "max_own_words"}`. Lines have `source_kind: told` and status `draft`. The text is not stored; contact details are taken out before it goes to the model. Counts against the card draft limit. 422 empty or too long, 503 when the model or the never check is down (nothing saved). |
| `POST /api/me/card/gaps` | Body `{"context", "skip"?: [questions already shown, at most 40]}`. Questions this card cannot answer yet, at most 5: first what visitors asked on this card's links and got the fixed "I don't know" line for (not passed-on ones), then what a stranger would likely ask. Returns `{"context", "gaps": [{"text", "asked"}]}`; `asked` is how many unanswered visitor questions it stands for, 0 when it is Omi's guess. The model sees the card's lines and those visitor questions, nothing else about the owner. Nothing is stored. Own monthly limit (`USER_CARD_GAPS_MONTHLY_LIMIT`, 30). 503 when the model is down. |
| `POST /api/me/card/gaps/answer` | Body `{"context", "question" (1 to 160 characters), "answer" (1 to 500)}`. The owner's answer to one gap. Omi writes it as draft lines on that card only (`source_kind: told`). Returns `{"added": [lines], "skipped", "refused": [labels], "full": true or false, "context", "lines": that card, "max_lines", "max_chars", "max_own_words"}`. The answer is not stored; contact details are taken out before the model call. Counts against the card line limit. 422 empty or too long, 503 when the model or the never check is down (nothing saved). |
| Card lines, `proof` | Every line in `lines` (and the `line` of the PATCH route) whose `source_kind` is `vibe`, `note` or `memory` also has `proof`: `[{"kind", "text": the vibe line, note or memory it was written from, "quotes": [{"quote" (at most 200 characters), "conversation_id", "message_index", "sent_at"}]}]`, at most 3 sources and 3 quotes each, newest first. Quotes are the owner's own messages; `conversation_id` and `message_index` say where in chat (either can be null). An empty list means the source is gone. Lines of other kinds have no `proof`. Never part of any public (visitor) response. |
| Card lines, sections | A line whose `source_kind` is `messages` is a section: `text` is its paragraph, and it also has `title` and `sentences`: `[{"text", "own": true when the owner wrote or changed it, "quotes": [{"quote", "conversation_id", "message_index", "sent_at", "shared"?}]}]`, at most 3 quotes a sentence. `shared: true` marks a message from a chat the owner shared with Omi; it has no `conversation_id` (nothing to open). The card routes also return `max_section_chars` (900). On a visitor's path a section is only its approved sentences as plain lines: no title, no quotes. |
| `POST /api/me/card/lines` | Body `{"context", "text", "question_id"?}` (text 1 to 160 characters). The owner's own line, approved at once. 201 `{"line"}`. With `question_id` the line is written from the owner's answer to that passed-on question (`source_kind: answer`, `source_id`: the question); 404 unless that question is the owner's and answered, 409 when it already has a line. 422 with a plain reason when it touches a never topic ("This line touches health. A card cannot hold that."), 409 when the context has 30 lines, 503 when the line could not be checked. Counts towards `USER_CARD_LINE_MONTHLY_LIMIT` (default 300). |
| `PATCH /api/me/card/lines/{id}` | Body `{"text"?, "title"?, "status"?: draft\|approved\|removed}`. Edit, approve, un-approve or remove. A `title` is only for a section: for any other line the answer is 422 "Only a section has a title." (since 2026-12-16). For a section `text` may be up to 900 characters and `title` up to 48; a sentence the owner changes becomes their own words (`own: true`, no quotes), an unchanged one keeps its quotes. A line is checked for never topics on approval and on every edit (422, the old line stays); removing needs no check. 404 for a line that is not the owner's or was removed. 409 when the line changed while the edit was checked (a sentence of it was deleted, or it was edited elsewhere): nothing is saved (since 2026-12-25). |
| `GET /api/me/links` | The owner's links, newest first: `{"links": [{"id", "context", "label", "state": active\|full\|expired\|revoked, "expires_at", "max_questions", "question_count", "revoked_at", "created_at", "path": "/s/<token>" while it runs, else null}], "max_live": 10, "open_questions": n}` (`open_questions`: passed-on questions waiting for an answer). |
| `POST /api/me/links` | Body `{"context", "label"}` (label 1 to 60 characters, never shown to visitors). 201 `{"link"}` with its `path`. Runs 7 days or 100 questions. 409 when the context has no approved line, or 10 links already run. |
| `DELETE /api/me/links/{id}`, `DELETE /api/me/links` | Stop one link, or all: `{"stopped": n}`. 404 for a link that is not the owner's or already stopped. |
| `GET /api/me/links/{id}/sessions` | The owner's log for one link (2026-12-09), newest chat first: `{"sessions": [{"id", "started_at", "last_at", "turns": [{"n" (place in the chat, from 0), "question", "answer", "answered" (true also for a partial answer and for small talk), "partial" (only a part was answered), "can_flag" (it said something about the owner), "reason" (why the card did not answer, or not all of it; never shown to the visitor), "at", "flagged", "passed_on": open\|answered\|dismissed\|null}]}]}`. Nothing about who the visitor is. Also for a link that ended, until its chats are deleted (30 days after the end). 404 for a link that is not the owner's. |
| `POST /api/me/share-answers/flag` | Body `{"link_id", "session_id", "turn", "flagged"?: true}`. The owner marks one answer as wrong, or takes the mark back: `{"flagged"}`. Changes nothing for the visitor. A partial answer can be marked too. 422 for a turn that got the fixed line and for small talk, 404 for a chat or turn that is not the owner's. Counted as `server.share_flagged` / `server.share_unflagged` (link id, no text). |
| `GET /api/me/questions?status=open\|answered\|dismissed` | Questions visitors passed on, newest first: `{"questions": [{"id", "link_id", "link_label", "context", "question", "visitor_name", "status", "answer", "created_at", "answered_at", "card_line_id" (the card line written from the answer, or null), "link_open" (the visitor can still open the link and read an answer)}]}`. Without `status`, all. |
| `POST /api/me/questions/{id}/answer` | Body `{"answer"}` (1 to 500 characters). The owner's own words; that visitor reads them through `/replies`. Goes to no model and on no card. `{"question"}`. 404 when the question is not the owner's or is not open any more. |
| `POST /api/me/questions/{id}/dismiss` | Drop an open question without answering: `{"dismissed": true}`. The visitor is told nothing. 404 as above. |
| `GET /api/public/s/{token}` | No sign-in. `{"name": the owner's first name, "context", "state": open\|full, "max_question_chars": 300}`. Every visitor route gives the same `404 {"detail": "Not found."}` for an unknown, expired or stopped link and while `SHARE_LINKS_ENABLED` is off. 60 requests a minute per visitor across these routes (counted by the keyed mark of the visitor's address, since 2026-12-09; before, by the peer address, which behind a proxy is the same for everyone). |
| `POST /api/public/s/{token}/ask` | Body `{"question"` (1 to 300 characters)`, "session"?, "adult"?}`. The first question sends `adult: true` (the 18+ tick) and gets a `session` id back; later ones send that id. Answers `{"session", "answer", "fallback", "pass_on", "failed"}`. `fallback: true`: the fixed line was given. `pass_on: true`: nothing or only a part was answered, and the page offers to pass the question on; a partial answer ends in the same fixed words whatever the missing part was. `failed: true` (status 200): the model provider was down, `answer` asks the visitor to try again, the turn is not logged, and the question is given back (5 a day for one visitor, 50 a day in all; after that it counts). No answer says why something is missing. Spaces around and between words are folded and characters that cannot be stored are taken out before the length is checked, so spaces alone are a 422 (since 2026-12-25). 422 `{"detail": {"code": "confirm_adult"}}` without a chat and without the tick. 429 with one plain line for every limit. |
| `POST /api/public/s/{token}/pass-on` | Body `{"session", "question", "name"?}`. Sends the owner a question of this chat that got the fallback or a partial answer: 201 `{"passed": true}` (also when it was passed before). 422 for any other text, 429 after 5 in one chat, 404 for a chat that is not this link's. |
| `POST /api/public/s/{token}/get-own` | The visitor tapped "Get your own": 204. A count only (`server.share_get_own` with the link id and the keyed mark). |
| `POST /api/public/s/{token}/replies` | Body `{"session"}` (a GET with the id in the address until 2026-12-25; the id is a key, and addresses are logged). The owner's answers to questions this chat passed on: `{"replies": [{"id", "question", "answer", "answered_at"}]}`. |
| `POST /api/public/chat-read` | No sign-in. Body `{"content": "<the WhatsApp export, up to 1,000,000 characters>", "user_sender": "<the sender's name in the chat>"}`; the `X-Timezone` header sets the days. Reads the chat in memory and stores nothing of it. Answers the same ready shape as the stored read plus `kept` (a seal of the read, good for 24 hours), or `{"state": "group_chat"}` / `{"state": "too_short"}` (no model call, not counted). 400 for a file that is not a WhatsApp export or a name that is not in it. 429 with `{"detail": {"code": "sign_in_to_read", "message"}}` when the address has had its daily reads (`PUBLIC_CHAT_READ_PER_ADDRESS_DAILY`, default 3) or everyone together has (`PUBLIC_CHAT_READ_DAILY_LIMIT`, default 100); 404 when the limit is 0 (turned off). To keep the read after sign-in, send `kept` as `kept_read` on `POST /api/agent/conversations/{id}/whatsapp-import` with the same chat: a seal that is ours, fresh and of that chat is stored as the upload's read instead of writing a new one; any other value is ignored. |
| `GET /api/me/consent` | Whether matching may use the private vibe areas (values, stories, deal-breakers): `private_matching`, `asked` (false means never asked, which counts as no), `at`. Also returned as `consent` in `GET /api/me/vibe`. |
| `PUT /api/me/consent` | `{"private_matching": true|false}`: allow or stop it; takes effect at once. Stored as `_consent` on the vibe card. Matching must check `storage.private_matching_allowed(card)` before using a private area, and never shows or quotes one to the other user. |


| `POST /api/me/feedback/{feedback_id}/screenshot` | One screenshot with the sender's own message, as the request body (JPG, PNG or WebP, up to 8 MB). Re-encoded without metadata, kept encrypted, deleted with the account; sets `metadata.screenshot` on the message. 404 when the message is not theirs or already has one; 413 too big; 415 not a picture. Admins view it at `GET /api/admin/feedback/{feedback_id}/screenshot` (audited). |