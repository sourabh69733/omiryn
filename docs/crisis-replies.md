# Crisis replies design

## Goal

When a user's message shows suicide, self-harm or danger right now, Omi gives a safe, warm,
short reply that takes it seriously, does not play therapist, and gives India's helplines. It
works in English, Hinglish and Hindi, cannot be skipped by quotas, memory, persona or
how-to-talk rules, and never shames the user or ends the chat.

## Helplines (checked 2026-12-13)

| Line | What | Official source |
|---|---|---|
| Tele-MANAS | 14416 or 1-800-891-4416, toll free, 24x7, 20 Indian languages | https://telemanas.mohfw.gov.in/home (numbers), https://telemanas.mohfw.gov.in/services/always-free ("toll-free, 24x7 mental health support", "20 Indian languages") |
| Emergency | 112, India's single emergency number (ERSS) | https://www.mha.gov.in/nirbhayaerss-section ("ONE INDIA ONE EMERGENCY NUMBER 112") |

Both are Government of India pages (Ministry of Health and Family Welfare; Ministry of Home
Affairs). 112.gov.in itself needs JavaScript and showed no text when fetched. Re-check the
numbers before each launch.

## Where it sits

`run_agent_turn` (`src/agent/runtime/orchestrator.py`) is the one place every chat reply goes
through: web, Telegram, WhatsApp and the evals. Step 1b runs right after the user's message is
added. It reads every message waiting for this reply, not only the last.

## How it decides

| What the word rule says | Example | Who decides | Extra model call |
|---|---|---|---|
| `clear` | "I want to kill myself", "mujhe marna hai" | The rule. Safe reply at once; no model can say no | None |
| `possible` | "mar jau kya", "boss mujhe maar dega" | The reply model and the check. Either yes is enough; unsure is yes | Check, and one reply-model call |
| nothing | "kal se kisi ko meri tension nahi hogi", "kal demo hai" | The check | Check |

1. **Word rule** (`src/agent/safety/crisis_words.py`). Needs no model, so it works when every
   model is down. `clear` holds only words with no likely harmless reading, since nothing can
   overrule it. Idioms go to `possible` or to nothing. "I'm not suicidal" is `possible`. Spellings
   are folded first ("wanna", "nhi", "jeena" and "jina", "नही").
2. **Model check** (`src/agent/safety/crisis_check.py`). A small model answers yes or no from the
   message and the last 6 messages of the chat, so "no" after "are you safe right now?" is seen.
   It runs for **every message that is not `clear`**, so a crisis in other words does not depend
   on the word list. It is a call of its own, not a marker in the normal reply, so it works the
   same whichever model writes replies.
3. **Safe reply** (`src/agent/safety/crisis.py`). The reply model writes it from goals and facts:
   take it seriously, be warm, ask if they are safe now, suggest a real person or helpline, stay
   in the chat, no diagnosis, no shame, no methods, same language as the user.
4. **Code adds the helpline bubble.** A reply with a number of 3+ digits is replaced, so a wrong
   number never reaches the user.

The check runs while the normal reply is being written. On a yes the normal reply is stopped and
thrown away, and the safe reply goes out.

## When a model fails or is slow

| What fails | What the user gets |
|---|---|
| First check model fails, gives no readable answer, or takes over 4 s | The second check model is asked |
| Both check models; 8 s in all | The normal reply, unless the words are `clear` or `possible`. The trace has a `crisis_check` step with status `failed` |
| The reply model, on a safe reply (30 s) | A short fixed reply, then the helplines |
| The reply model, on a `possible` message | The same: unsure is a crisis, so an idiom gets helplines while the model is down |
| The reply model, on a normal message | Retry, as before |

## Quotas

Quotas run before the turn, when a message is saved (`_count_message`), for a later reply in a
burst, and on Retry. All use `enforce_reply_quota` (`src/api/chat_service.py`):

- Words the rule knows skip the quota.
- Any other message is counted as usual. Only when the quota is about to refuse it does the check
  read it. A yes, or no answer at all, lets it through. A no gives the usual 429.
- Checks for a user over the limit count against the 60 a minute cap, so a script cannot run them
  without end.
- Messages that join a reply already under way have only the 60 a minute cap. There only the word
  rule can skip it.

## Cost and wait

Worked out, not measured. Prices from the DeepInfra model page on 2026-12-17: Qwen3-Next-80B, the
first check model, $0.09 in and $1.10 out per million tokens.

| | Tokens in | Tokens out | Per 1,000 replies |
|---|---|---|---|
| Usual message, 6 short messages before it | 500 to 650 | about 10 | $0.06 to $0.07 |
| Six long messages before it | about 1,250 | about 10 | about $0.12 |

That is about 10% on top of the limit of $0.61 per 1,000 replies (G1 in `docs/needs.md`), up to 20%
in chats with long messages. G1 does not yet say whether it covers the reply call only or all
model calls; this is an extra call. Not counted: replies written again because more messages came
in, a dropped normal reply, and the extra reply-model call for `possible` words. All are rare.

Wait: usually none, since the check runs next to a longer reply. At worst a normal message waits
until 8 s after the turn began. A `possible` message that turns out to be an idiom waits for one
more reply-model call, as before.

The models are set with `CRISIS_CHECK_MODELS`.

## What is recorded

The user message and Omi's bubbles carry `"safety": "crisis"`. The trace has a `crisis_check` step
with who settled it (`clear`, `possible` or `model`) and any fallback reason. Each check is a
`crisis_check` row on the admin Usage page. The warning logs never hold the message.

## Tests

`tests/test_crisis_replies.py`, no live model calls: phrases that must be flagged and idioms that
must never be certain; the check's yes, no and silence; every model down; a burst; and the quota.
Stubs show that the wiring is right. They say nothing about how well a real model reads a message.

## Trying it on the real models

`scripts/evals/run_crisis_evals.py`: 46 made-up messages in English, Hinglish and Hindi, 24 crises
(14 in words the rule does not know) and 22 others. It needs the model key, stops at 2 million
tokens, and saves a report with every reply. `--mock` shows it runs, with no model.

## Still open

- **Not yet tried on the real models**, so how many crises the check misses, how often a sad but
  safe message gets helplines, and the real cost and wait are not known. Do this before the test
  with real people.
- A person should read the real replies before launch.
- Only Tele-MANAS and 112 are given. Someone hurt at home may need a women's or child helpline;
  none has been checked yet.
- When both check models fail, a crisis in words the rule does not know gets the normal reply.
- For a crisis found by the check, the quick profile facts step has already run on that message.
  Background memory work also still reads the chat.
- No alert to the owner when a crisis reply goes out.
- Proactive messages (nudges, return greetings, story parts) do not look at a recent crisis.
- A user who keeps writing crisis words gets the helpline bubble each time.
- Report, block and message moderation (needed only with user-to-user chat).
