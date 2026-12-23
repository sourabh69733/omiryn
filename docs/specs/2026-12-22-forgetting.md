# Spec: What a user deletes or rejects stays gone

Goal: When a user deletes a memory, a message or a chat, or says a memory is not true, everything made from it goes too, and no later background run brings it back.
Serves: review findings M1, M2, M6 and M7 (2026-12-22)
Measured by: the tests below.
Not in scope: restoring a rejected memory ("Bring it back", a product choice), the share card's own rules, the visible chat text after a memory is deleted (the user deleted the memory, not the message).

How it works:
  - **The mark.** Deleting or rejecting a memory puts `forgotten_at` on the messages that proved it and on Omi's replies to them (up to the next user message). The text stays in the chat and in the recent history of a reply. Everything that learns from or searches old chats reads a marked message as an empty place, the way it reads a deleted one.
  - **Read again, learn once.** The chat summary, session log and topics cannot be edited line by line, so the chat is read again. The state row stays with cursor -1, a new version and `facts_through` (kept in the handoff JSON, no schema change): how far facts were already learned. Messages up to there are read for the summary and topics only. No memory, card, vibe line, note or question comes from them.
  - **The card.** Any forget empties the user card in the same transaction and marks it as not rebuilt. A rebuild from the memories that are left is queued. The background run still reads rejected and switched-off memories, so it does not learn them again, but marked `keep_off_card`. The merge of an upload reads switched-off ones with the same mark and never sees rejected ones; the rebuild sees neither. On the run and upload paths code also drops a card line that says what such a memory says: one that holds a name (a person, a place, a company, also a short one like HP) only the kept-off memory has, whatever else the line says; one that holds all its longer words; or one that is closer to it than to every memory in use. A line that names something true instead, or that a memory in use on the same subject explains at least as well, stays. The rebuild does not read such lines from the old card and drops them from the new one. A memory the source check left out (Omi said it, or nobody could tell) is kept off the card the same way. It compares words, so a rejected fact put in quite other words can still pass until the next rebuild.
  - **A run or rebuild under way.** Memories are saved only when the chat, read inside the same transaction under the row lock, still says what the model was shown. The card is written only over the card that was read at the start. If something was forgotten meanwhile, the run ends as `chat_changed`, removes what it wrote from the forgotten messages, and is queued again. It is not counted as a failure. The same holds for match notes, an upload's digest, the read of an upload and search vectors: each is saved only while the messages it was made from are still there.
  - **The read of an uploaded chat** quotes the chat, so it goes when something in that chat is forgotten. The user can make a new one.
  - **The chat is locked first.** Every write that belongs to a chat (reading state, lease, failure count, debug row, topic, memory) locks the chat's row before anything else, the way every delete does. So a delete waits for the write or the write finds no chat, and the two cannot wait for each other. A memory is saved only while the messages that prove it are still there. Not yet covered: uploaded sources, ratings, traces and context snapshots.
  - **An outage is not an answer.** A check model that cannot be reached, or whose provider answers 200 with HTML, an empty body, no choices, empty content or an answer broken off, may know later: the batch waits, no try is used up, nothing is dropped. It waits three days at most (`CHECK_OUTAGE_LIMIT`), counted from the chat's last progress: a retired model or a text the provider refuses would otherwise stop the chat for good. Then only the memories in doubt are dropped. When every model did answer and none could be read, that is a try. On the last try only the memories in doubt are dropped and the rest of the batch is saved.
  - **Proof that could not be dropped.** Vibe lines, match notes and share-card sentences lose their proof after the delete is saved. If that fails, a `forget_proof` job does it again.
Checks (each is pass or fail):
  1. After deleting a memory, rejecting it, deleting its message, deleting its chat, or switching off "In chats", the card a reply reads no longer holds it, and a rebuild is queued.
  2. A card written by a rebuild or run that began before the forget is not saved.
  3. A message deleted while the model reads it leaves no memory, card line, note, question or vibe line. The next run saves the rest.
  4. A deleted or rejected memory does not return when another message of the chat is deleted, for a chat with or without the mark (memories deleted before this change have none).
  5. After a message is deleted the summary is rebuilt from what is left, and messages that were never read are still learned from.
  6. Deleting a memory also removes open questions about it, Omi's notes, vibe proof, match-note proof and card-section proof that came from those messages, and stored copies of the text (operation log, debug rows, search vectors). Other memories proved by the same message stay.
  7. A deleted how-to-talk memory is not saved again from the same message on the next turn, and a rejected rating memory is not made again from the same ratings.
  8. An uploaded chat is read again for its digest without the forgotten messages, and gives no facts a second time.
  9. Match notes, a digest, a chat read or a vector made before the forget is not saved after it.
  10. An outage of the source check, in any shape, costs no fact and no try for three days, and after that at most the facts in doubt; answers nobody can read cost at most the facts in doubt.
  11. A state row, debug row or topic saved while everything is cleared is not left behind, and the clear does not fail.
  12. A user cannot forget another user's memory or change another user's chat.
Tests to write first: tests/test_forgetting.py, one test per check; tests/test_forgetting_meanwhile.py for what the security review found; tests/test_check_outage.py and tests/test_chat_locked_first.py for checks 10 and 11.
Files to touch:
  - src/storage/forgetting.py (new): the one place that forgets, used by the message, memory, review and chat paths
  - src/storage/message_deletion.py, memory_reviews.py, conversations.py, memory_processing.py, user_cards.py, memories.py
  - src/agent/shared/forgotten.py (new) and everything that learns from or searches old messages
  - src/agent/cognition/background/ (memory_run, uploads, cards, idle)
  - src/api/routes/memories.py, conversations.py, context.py
Risks: `message_deletion.py` and `uploads/` are risky paths, so the diff gets a security review by someone who did not write it. Reading a chat again costs background model calls (message deletion already did this). Forgetting too much is possible: a vibe line or note proved only by a marked message goes, even if it says something else.
Questions for you:
  1. Should a vibe line go when a memory from the same message is deleted? Built as yes, the same rule as deleting the message, because the line can say the same thing.
