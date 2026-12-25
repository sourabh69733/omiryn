# Spec: No chat text in the realtime events table

Goal: What a user deletes is not left in `realtime_events`, and an event that is still waiting does not bring it back. Rows never hold readable chat text, and they go after about an hour.
Serves: the promise that a delete deletes (docs/specs/2026-12-22-forgetting.md)
Today: `message.created` rows hold the whole message as plain JSON, and `message.user_reaction` rows the emoji. No delete touches the table. The cleanup was meant to run after an hour but sits in the daily retention run, so text stayed for up to about 25 hours.
Not in scope: a schema change, the 15 s and 1 s polls, chats with a match (their events hold ids only), what the app shows after a delete made in another tab.
How it works:
  - **A row says where, not what.** For an event about a message (`message.created`, `message.user_reaction`) the row holds the chat id, the message's position, the event's id and time. The instance that reads it loads the message from the chat, with the owner check every read has, just before it pushes. So the encrypted chat stays the only copy, and a message, chat or account that is gone has nothing to load: nothing is pushed.
  - *Why not encrypt the row, or delete rows on a delete?* Then there are two copies to keep in step in every way to delete, and a row read a moment before the delete would still be pushed. Deleting rows would also add a table to the lock order.
  - Sockets on the instance that saved the message still get it from memory. That text never reaches the table.
  - The message is loaded only when a socket on this instance has that chat open. No transaction is open while it is pushed.
  - What is pushed is the message as the chat has it at that moment, built by the same code as on the instance that saved it (`message_created_event`). If a reply was put above a message meanwhile, the position holds the newer message; the events of that save set the rest. When that save was made on the reading instance itself, its events can come before the push of an older view, and the tab then shows the older view until the chat is opened again. That could happen before too, and more easily: then the text was as old as the row.
  - A load that fails is tried once more. When that fails too, the socket gets the stored row, and the app fetches what it does not have yet, with the limits in the next point.
  - **During a deploy** old and new instances share the table.
    - *An old instance reads a new row* and pushes it as it is. So a row about a message has the type `realtime.connected`, with the chat as its scope and no sequence: the app already answers that event by fetching what it does not have yet from the chat. A nudge, story part or reply at the end of the chat shows at once. With a `message.created` row without text the app would count the message as received and never show it. The tab that sent a message gets the reply with its own request, as always. The app fetches only what comes after the last position it knows, and one fetch at a time. So another tab whose socket is still on an old instance can miss a reaction or a "read" mark; when a reply is put above a newer message it misses the reply and shows the newer message twice; and a message saved while a fetch is running shows with the next event. Opening the chat again sets all of it right.
    - *A new instance reads an old row* and uses only its position: it loads the message like for a new row and never pushes the text in the row.
    - *Rows of old instances hold text* until the last old instance stops. The new cleanup removes those once they are a minute old, so within about 6 minutes. A reader that was held up for longer than a minute loses them.
    - *Rolling back* brings the old rows with text and the daily cleanup back, for as long as the old version runs.
  - **Cleanup:** each instance deletes rows older than an hour when it starts and every 5 minutes, next to the reader. It skips rows another instance is deleting. The daily retention run does the same, for a server with the fan-out switched off. With no instance running nothing is cleaned; the next start does it.
  - *What stays for up to about 65 minutes while an instance runs:* the chat id, message position, "typing" and vibe step names, pair and message ids of match chats, and the user id of match events. Also after an account delete. No text, name or emoji.
  - *Not covered:* a message deleted in the few milliseconds between the load and the push still arrives, as it does on the instance that saved it. The push goes to all sockets of the chat at once, so a slow phone does not make that longer for the others; it can itself still receive what was already on its way. Holding the chat while pushing would let one slow phone block it.
Checks (each is pass or fail):
  1. No row holds the text, the quoted text, the emoji or the page link of a message, for a reply, a user message, a nudge and a reaction.
  2. A message saved on one instance reaches a socket on another with the same event as on the first: id, type, sequence, time, content and order. Also in a temporary chat.
  3. An event that waits while its message, its chat, everything or the account is deleted pushes nothing of it. The other events still arrive.
  4. A reaction arrives on another instance, also its removal. Typing, vibe and match events arrive as before.
  5. A row of an old instance is loaded from the chat too; its text is never pushed.
  6. A row about a message has the type `realtime.connected`, the chat as scope and no sequence.
  7. The chat is not loaded when no socket here has it open, and never for someone who does not own it.
  8. A load that fails once is tried again. A chat that cannot be loaded does not stop the events after it, and the app is told to fetch. A socket that takes nothing does not hold up the others in the chat.
  9. Rows older than an hour go at the start and every 5 minutes; rows with text of old instances after a minute; newer rows stay.
  10. On Postgres with LISTEN: events arrive without waiting for the poll; deletes and clears racing with delivery never let a push start from a deleted message, and none ends in a deadlock; old and new instances work side by side (run by hand).
Tests to write first: tests/test_realtime_fanout.py for checks 1 to 9; tests/test_proactive_messaging.py and tests/test_realtime_gateway.py run as they are.
Files to touch:
  - src/realtime/contracts.py: `message_created_event`, `user_reaction_event`
  - src/realtime/fanout.py: what a row holds, loading, cleanup; src/realtime/hub.py: whose sockets are in a chat
  - src/storage/realtime_events.py, src/storage/retention.py: the cleanup
  - src/api/chat_service.py, src/agent/proactive/service.py: use the shared events
Risks: private data. No schema change. One more chat read for each message on an instance that has the chat open, so delivery between instances is measured before and after.
