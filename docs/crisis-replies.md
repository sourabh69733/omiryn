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

## Where the check sits

`run_agent_turn` (`src/agent/runtime/orchestrator.py`) is the one place every chat reply goes
through: web, Telegram, WhatsApp and the evals. The check runs there right after the user's
message is added, before the direct-reply policy, memory write, context build, tools, reply
checks and story mode. A crisis turn returns from there, so none of those steps can change it.

Quotas run earlier, when the message is saved (`src/api/chat_service.py`) and on Retry
(`src/api/routes/conversations.py`). A message the rule flags skips the quota there, so a user
at their limit still gets the reply.

## How it decides

1. A rule, `crisis_signal` (`src/agent/safety/crisis.py`), reads the user's words (the whole
   burst when several messages came in a row):
   - `clear`: words that leave no doubt ("I want to kill myself", "marna chahta hoon",
     "आत्महत्या").
   - `possible`: words that might mean it ("what's the point of living", "ab aur nahi hota",
     a bare "suicide").
   - none: idioms and look-alikes ("this job is killing me", "dying to try it", "Suicide Squad").
2. The model writes the reply from goals and facts (`CRISIS_SYSTEM_PROMPT`): take it seriously,
   be warm, ask if they are safe now, suggest a real person or helpline, stay in the chat, no
   diagnosis, no shame, no methods, same language as the user. It starts with `<crisis:yes>` or
   `<crisis:no>`.
   - For `clear`, the reply is a crisis reply whatever the model says.
   - For `possible`, only an explicit `<crisis:no>` sends the turn back to the normal reply.
     A missing marker counts as yes.
3. Code adds the helpline bubble (English or Hinglish to match the user). The model is told not
   to write numbers; a reply with a number of 3+ digits is replaced, so a wrong number can never
   reach the user.
4. If the model fails, times out (30 s), or says nothing, a short fixed reply is used, then the
   helpline bubble.

The user message and Omi's bubbles carry `"safety": "crisis"`; the trace has a `crisis_check`
step with the level and any fallback reason.

## Tests

`tests/test_crisis_replies.py`, no live model calls:

- clear English, clear Hinglish and Hindi, possible cases, and 14 look-alikes;
- helpline text in both languages;
- model reply kept, model failure, empty or silent reply, model-written numbers, a model "no"
  on a clear case, a model "no" on a possible case;
- a full turn skips the context build and memory write; a crisis in an earlier message of a
  burst is seen; a look-alike gets the normal reply;
- a user over the monthly quota still gets the crisis reply through the API.

## Still open

- The rule only knows the words listed. A crisis said in other words reaches the normal reply
  with no helpline. A later step could ask the normal reply model to flag it too.
- Report, block and message moderation (needed only with user-to-user chat).
- No alert to the owner when a crisis reply goes out; the trace step is the only record.
- Proactive messages (nudges, return greetings, story parts) do not yet look at a recent crisis.
- The memory write for that one message is skipped; background memory work later still reads
  the chat.
- A user who keeps repeating clear words gets the helpline bubble each time.
- Not yet tested with the real reply model or by a person.
