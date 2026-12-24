"""Whatever saves something of a chat locks the chat first, as every delete does. So a clear or a
deletion waits for it or it finds no chat, and the two never wait for each other."""

from __future__ import annotations

import os
import unittest
from datetime import date
from unittest.mock import AsyncMock, patch

from sqlalchemy import event, func, select
from sqlalchemy.sql import Insert, Select, Update

from agent.cognition.background.memory_run import service as run_service
from agent.cognition.background.memory_run.service import run_background_cognition
from storage import delete_conversation_messages, get_conversation, list_agent_memories, reset_db, schema
from storage.chat_lock import lock_own_chat
from storage.conversation_threads import _save_conversation_state
from storage.conversations import delete_conversation
from storage.database import ENGINE
from storage.memories import ChatChangedError, apply_agent_memory_operation_batch, create_agent_memory, update_agent_memory_allowed_uses
from storage.memory_processing import claim_memory_processing_batch, record_check_outage, record_memory_batch_failure, save_memory_processing_state
from storage.profile_facts import save_data_point_extraction_debug
from storage.thread_applications import apply_thread_operation_once
from storage.user_deletion import clear_omi_data, delete_user_private_data
from tests.test_forgetting import CHAT, USER, _add, _answer, _chat

RUN = "agent.cognition.background.memory_run.service.analyze_background_cognition"
DEBUG = {"user_id": USER, "source_kind": "agent_conversation", "source_id": CHAT, "decision": "x", "candidate": {"fact": "Has a dog"}}
THREAD = {
    "id": "t1", "user_id": USER, "created_in_conversation_id": CHAT, "last_conversation_id": CHAT, "title": "Dog", "summary": "s", "origin": "user", "last_message_index": 0,
}
WRITERS = {
    "state": lambda: save_memory_processing_state(
        {"conversation_id": CHAT, "user_id": USER, "processed_through_message_index": 0, "handoff": {"summary": "Has a dog"}}, expected_version=0
    ),
    "lease": lambda: claim_memory_processing_batch(CHAT, USER, "b", expected_processed_index=-1, lease_seconds=5),
    "failure": lambda: record_memory_batch_failure("b", CHAT, USER, "broken"),
    "debug row": lambda: save_data_point_extraction_debug(DEBUG, only_with_chat=True),
    "topic": lambda: apply_thread_operation_once(
        {"user_id": USER, "conversation_id": CHAT, "batch_key": "b", "operation_fingerprint": "f", "operation": {"operation": "create", "thread": THREAD}}
    ),
    "chat state": lambda: _save_conversation_state(
        {"conversation_id": CHAT, "user_id": USER, "state_through_message_index": 0, "user_need": "unknown"}, expected_version=0
    ),
    "one memory": lambda: create_agent_memory(
        {
            "user_id": USER, "kind": "semantic", "purposes": ["profile"], "key": "dog", "value": "Has a dog", "statement": "Has a dog", "confidence": 0.9,
            "evidence": [{"conversation_id": CHAT, "message_index": 0, "exact_quote": "I adopted a dog", "observed_at": "2026-12-20T10:00:00+00:00"}],
        }
    ),
    "waiting": lambda: record_check_outage(CHAT, USER, date(2026, 12, 24)),
    "memories": lambda: apply_agent_memory_operation_batch({"user_id": USER, "conversation_id": CHAT, "batch_key": "b", "operations": []}),
}
CLEARS = {
    "clear": lambda: clear_omi_data(USER),
    "account": lambda: delete_user_private_data(USER),
    "chat": lambda: delete_conversation(CHAT, USER),
}


def _left() -> dict[str, int]:
    """Rows of this user by table, without the ones that hold nothing of a chat."""
    with ENGINE.begin() as connection:
        found = {
            table.name: connection.execute(select(func.count()).select_from(table).where(table.c.user_id == USER)).scalar()
            for table in schema.metadata.sorted_tables
            if "user_id" in table.c
        }
    return {name: count for name, count in found.items() if count and name not in {"agent_user_cards", "agent_jobs", "agent_usage_events"}}


class ChatLockedFirstTest(unittest.IsolatedAsyncioTestCase):
    def setUp(self) -> None:
        env = patch.dict(os.environ, {"AGENT_PIPELINE_VERSION": "v3", "MEMORY_EMBEDDING_MODEL": "off", "MEMORY_BACKGROUND_V2_ENABLED": "true"})
        env.start()
        self.addCleanup(env.stop)
        reset_db()
        _chat([{"role": "user", "content": "I adopted a dog"}])

    def test_the_first_statement_locks_the_chat(self) -> None:
        for name, write in WRITERS.items():
            with self.subTest(name):
                reset_db()
                _chat([{"role": "user", "content": "I adopted a dog"}])
                seen: list = []

                def note(connection, statement, *_: object) -> None:
                    seen.append(statement)

                event.listen(ENGINE, "before_execute", note)
                try:
                    write()
                finally:
                    event.remove(ENGINE, "before_execute", note)
                self.assertIsInstance(seen[0], Select)
                self.assertEqual([table.name for table in seen[0].get_final_froms()], ["agent_conversations"])
                self.assertIsNotNone(seen[0]._for_update_arg)

    def test_nothing_is_written_for_a_chat_that_is_gone(self) -> None:
        for gone, clear in CLEARS.items():
            for name, write in WRITERS.items():
                with self.subTest(gone=gone, write=name):
                    reset_db()
                    _chat([{"role": "user", "content": "I adopted a dog"}])
                    clear()
                    if name in {"debug row", "failure", "waiting"}:
                        self.assertFalse(write())
                    else:
                        with self.assertRaises(ValueError):
                            write()
                    self.assertEqual(_left(), {})

    def test_a_memory_from_a_message_deleted_meanwhile_is_not_saved(self) -> None:
        delete_conversation_messages(USER, CHAT, [0])
        with self.assertRaises(ChatChangedError):
            WRITERS["one memory"]()
        self.assertEqual(list_agent_memories(USER), [])

    def test_switching_a_memory_off_takes_the_card_first_like_every_forget(self) -> None:
        memory = WRITERS["one memory"]()["id"]
        written: list[str] = []

        def note(connection, statement, *_: object) -> None:
            if isinstance(statement, (Update, Insert)):
                written.append(statement.table.name)

        event.listen(ENGINE, "before_execute", note)
        try:
            update_agent_memory_allowed_uses(memory, USER, ["matching"])
        finally:
            event.remove(ENGINE, "before_execute", note)
        self.assertEqual((written[0], written[-1]), ("agent_user_cards", "agent_memories"))

    def test_switching_off_a_memory_deleted_meanwhile_finds_nothing(self) -> None:
        memory = WRITERS["one memory"]()["id"]

        def delete(connection, owner_id: str) -> None:
            connection.execute(schema.agent_memories.delete())

        with patch("storage.memories.clear_user_card", delete):
            self.assertIsNone(update_agent_memory_allowed_uses(memory, USER, ["matching"]))

    def test_only_the_owner_can_lock_a_chat(self) -> None:
        with ENGINE.begin() as connection:
            lock_own_chat(connection, CHAT, USER)
            with self.assertRaises(ValueError):
                lock_own_chat(connection, CHAT, "someone-else")

    async def test_everything_cleared_at_any_step_of_a_run_leaves_nothing(self) -> None:
        answer = _answer(_add("dog", "Has a dog", 0), conversation_summary="They adopted a dog.", user_card="Has a dog.")
        for step in ("without_companion_echoes", "_apply_memories", "_apply_extras", "save_processing_state", "save_cognition_debug_once"):
            for how, clear in CLEARS.items():
                for after in (False, True):
                    with self.subTest(step=step, how=how, after=after):
                        reset_db()
                        _chat([{"role": "user", "content": "I adopted a dog"}])
                        real = getattr(run_service, step)

                        def cleared(*args: object, **kwargs: object) -> object:
                            if not after:
                                clear()
                                return real(*args, **kwargs)
                            result = real(*args, **kwargs)
                            clear()
                            return result

                        with patch(RUN, AsyncMock(return_value=answer)), patch.object(run_service, step, cleared):
                            await run_background_cognition(CHAT, USER, get_conversation(CHAT, USER)["messages"])
                        self.assertEqual(_left(), {})


if __name__ == "__main__":
    unittest.main()
