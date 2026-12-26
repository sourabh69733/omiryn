# Spec: Visitor answers that help, and the open share link findings

Goal: On an "ask my AI" link a visitor gets the part of an answer the owner's approved lines cover, a normal reply to a greeting, a true answer about the assistant, and "try again" when our provider is down. Nothing they read says more than those lines.
Serves: step 1 of `docs/bio-assistant-plan.md` (the user, 2026-12-25: "Yes, start them"), and findings C1 to C13 on share links.
Measured by: the tests below, then the real-model run of the attack set (needs the user's yes, not part of this change).
Not in scope: the facts table, imports, the public page, the ask form for brands, turning `SHARE_LINKS_ENABLED` on. No new table and no new column.

## Part A: the answer

New code in `src/agent/guest/reply_v2.py`; `reply.py` and its prompts stay as the earlier version.

  - **The draft** returns single sentences, each with a kind (`person`, `assistant`, `talk`) and the ids it rests on, and `missing`: whether part of the question is about the person and not covered.
  - **The check** gets one call per sentence, as today, now with the same earlier turns as the draft. It says what the sentence is about, which ids say it, how it fits them (same, less, more, opposite; code drops the last two), what it adds, which other sentences it needs to make sense, and what the visitor's message asks about. Earlier turns are data. Only a card line or an assistant fact is proof, because code accepts nothing but their ids.
  - **Code decides.**
    - `person`: at least one real card line, nothing added, and every number, price and date in it is in the lines that both the draft and the checker cite.
    - `assistant`: the same against a few fixed facts about the assistant (`assistant_facts` in `prompts_v3.py`), which must match what the page tells the visitor.
    - `talk`: draft and checker both say it is about nobody. Shown alone only when every call says the message asked nothing about the person, so an evasive joke cannot answer "is she single?".
    - A sentence that fails, or that nobody ruled on, is dropped, with every sentence that needs it. What is left is shown when at least one `person` or `assistant` sentence is left (a `person` one when the question is about the person).
    - Anything the checker leaves out or says in another form counts against the sentence, and is asked for once more. A ruling that names a never topic is never asked for again.
    - A figure has to count the same thing: ₹500 an hour is not ₹500 a session, not ₹500 alone and not 500 clients. The owner's own name is not a date or a number (April, Sattar).
    - A never topic, a contact detail or a long quote in any sentence stops the whole answer.
  - **"Not shared" is written by code**, not by the model, and does not name the missing part: "That's the part I can answer from what Riya shared here. The rest isn't covered, which doesn't mean no. Want me to pass your question on?" A model that names the part could repeat a claim hidden in the question. The same words come back for a gap, a never topic and a dropped sentence, so they tell the visitor nothing about which one it was. Nothing covered gives today's fixed fallback, unchanged.
    When a true sentence was dropped by mistake, "isn't covered" is not quite right. Saying which case it was would tell the visitor more than they should know.
  - **An empty card** (the owner removed every line) gives the fallback to everything, also to "hi": no model is called.
  - **Provider down.** An outage (timeout, connection, error status, empty answer) in the draft or in any check gives "Something went wrong on our side, so I couldn't answer that. Please try again in a moment." The turn is not logged. The question is given back: its count on the link, the chat and the day. An answer that came but cannot be read is not an outage: it counts and gives the fallback, so a visitor cannot get free questions by making a model write nonsense.
  - **Not a way around the limits.** The question is counted first and given back after. At most 5 a day for one visitor and 50 a day in all are given back (`GIVE_BACK_PER_ADDRESS`, `GIVE_BACK_TOTAL`); after that a failed question counts. The row of the count changes its name to `server.share_given_back`, so one question cannot be given back twice.
  - Outcomes: `answered`, `partial`, `talk`, `fallback`, `failed`, `limited`. The visitor can pass on a `partial` or a `fallback`. The owner's log shows partial ones as such, and they count as gaps in the card.

What a visitor can still notice: a question whose answer drifts into a never topic gets the full fallback where a plain gap next to a covered part gets a partial answer. The task asks for the full stop. It tells which kinds of topic are off limits for everybody, not what is true of this owner.

## Part B: the findings

  - C1: a late save of sections locks the chats behind them, then holds the account, and drops each proof whose chat or message is gone or forgotten. A line from the owner's own words, and a line they typed, need the account to be there.
  - C2: an IPv6 visitor is marked by their /64. New limit per owner and day, `SHARE_PER_OWNER_DAILY` (200), so one owner's links cannot use up everybody's 500. Counted by a keyed mark of the owner on the day's counts, so clearing everything does not start a new day.
  - C3: a name like B.Com, M.Com, ASP.NET, Socket.io, or a full stop without a space ("Pune.In 2021") is not a link.
  - C4: the inbox says when the link has ended, and no longer promises that the visitor will read the answer.
  - C5: see "Provider down".
  - C6: the limits are counted under one lock; a chat's turns, marks and passed-on questions are changed under a lock on that chat.
  - C7: an edit is saved only over the line it was made from. A title or status change is done again on the new state; a text edit is refused with 409.
  - C8: a change of case or end punctuation is kept, with the proof.
  - C9: `server.share_*` rows are deleted after 90 days, the longest window the admin page shows. They also stay when the account is deleted (a link id and keyed marks, no text): deleting them would give everybody's daily total back.
  - C10: the log gets the route, not the path; the access log hides the token; the visitor's chat id moves from the query to a POST body; half a surrogate pair is taken out of a text before anything reads it.
  - C11: the sixth passed-on question gets the limit text. C12: a failed reload keeps the answers on screen, and the owner's links are read again when they come back to the tab. C13: spaces are not a question.

## Tests to write first
  - `tests/test_guest_reply_v2.py`: every rule of Part A, numbers included (`tests/test_guest_numbers.py`)
  - `tests/test_share_findings.py`: one test or more for each of C1 to C10 and C13; web tests for C4, C11, C12
  - `tests/test_share_guest.py`: moved to the new shapes; the same-bytes test keeps every reason that is not an outage

## Files to touch
  `src/agent/guest/` (`reply_v2.py`, `prompts_v3.py`, `numbers.py`, `prompts.py`, `never.py`, `card.py`), `src/agent/providers/extraction/service.py`, `src/storage/share.py`, `src/storage/retention.py`, `src/storage/user_deletion.py` (order of the share tables), `src/api/routes/share.py`, `share_public.py`, `src/api/main.py`, `src/api/log_privacy.py` (new), `src/admin/links.py`, `apps/web/src/ui/app/`, `apps/admin/src/pages/links.js`, `src/agent/evals/guest_attacks/`, `.env.example`, docs.

## Risks
  Share and public links, account deletion: security review by a separate agent before this is called done.
  - The number check reads digits, and number words in English and Hinglish. A Hinglish number word that is also another word ("do", "teen") counts only next to a unit ("do saal"). The checker model is the second look. Figures that changed places ("3 years at Google and 5 at Meta") and "over" for "under" are left to the checker alone. A true sentence that says less than the line about a price ("₹500" for "₹500 an hour") is dropped.
  - Cloud Run's own request log holds the full address of a request, token included. Code cannot change that; it goes on the security checklist.
  - More text per check call, so a little more cost per question.

## Questions for you
  None that block. 200 questions a day per owner is a guess; it is one setting.
