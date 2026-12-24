"""A reply lands right after the message it answered, above anything sent while Omi wrote. What was
learned from a message must still point at that message afterwards."""

from __future__ import annotations

import os
import unittest
from datetime import UTC, datetime, timedelta
from unittest.mock import AsyncMock, patch

from fastapi import BackgroundTasks

from agent.cognition.background.idle import MEMORY_FLUSH_JOB, run_memory_flush_job
from agent.memory_engine.engine import pending_data_point_messages
from agent.memory_engine.processing.service import get_processing_state
from agent.runtime.orchestrator import AgentTurnResult
from agent.shared.waiting import is_waiting
from api.chat_service import commit_reply, draft_reply_to_unanswered, mark_unanswered_failed
from security.auth import CurrentUser
from storage import get_agent_job, get_conversation, list_agent_memories, reset_db, save_conversation

USER = CurrentUser(id="writing-user", email="w@example.com", display_name="W")
CHAT = "chat"
JOB = {"conversation_id": CHAT, "user_id": USER.id}
RUN = "agent.cognition.background.memory_run.service.analyze_background_cognition"


def _message(text: str, status: str, age: timedelta = timedelta()) -> dict:
    return {"role": "user", "content": text, "created_at": (datetime.now(UTC) - age).isoformat(), "delivery_status": status}


def _learn_every_line(prompt: str, **_: object) -> dict:
    lines = {text: index for index, text in _read_lines(prompt)}
    return {
        "decision": "propose" if lines else "no_change",
        "operations": [
            {
                "operation": "add", "memory_kind": "semantic", "purposes": ["profile"], "key": f"k.{index}", "value": text, "statement": text,
                "sensitivity": "standard", "confidence": 0.9, "importance": 0.5, "evidence_message_indexes": [index],
            }
            for text, index in lines.items()
        ],
        "thread_operation": {"operation": "none"},
        "handoff": {"summary": "", "active_people": [], "active_topics": [], "unresolved_references": []},
    }


def _read_lines(prompt: str) -> list[tuple[int, str]]:
    import json

    return [
        (item["message_index"], item["content"])
        for item in json.loads(prompt)["messages"]
        if item["role"] == "user" and item["scope"] == "new"
    ]


class ReadingWhileOmiWritesTest(unittest.IsolatedAsyncioTestCase):
    def setUp(self) -> None:
        reset_db()
        env = patch.dict(os.environ, {"AGENT_PIPELINE_VERSION": "v3", "MEMORY_EMBEDDING_MODEL": "off"})
        env.start()
        self.addCleanup(env.stop)

    def _save(self, *messages: dict) -> None:
        save_conversation({"id": CHAT, "status": "active", "messages": list(messages)}, USER.id)

    async def _flush(self) -> dict:
        with patch(RUN, AsyncMock(side_effect=_learn_every_line)):
            return await run_memory_flush_job(JOB)

    async def test_proof_still_points_at_its_message_after_the_reply_lands(self) -> None:
        self._save(_message("I live in Pune.", "sending"))

        async def turn(**kwargs) -> AgentTurnResult:
            # While Omi writes, a second message comes in and a due flush runs.
            stored = get_conversation(CHAT, USER.id)["messages"]
            self._save(*stored, _message("I play the guitar.", "sending"))
            await self._flush()
            said = {"role": "user", "content": kwargs["user_text"]}
            return AgentTurnResult(messages=[*kwargs["messages"], said, {"role": "assistant", "content": "Nice city!"}], quality_valid=True)

        with patch("api.chat_service.run_agent_turn", turn), patch("api.chat_service._run_agent_turn_callable", lambda: turn):
            draft = await draft_reply_to_unanswered(USER, CHAT)
        await commit_reply(USER, draft, BackgroundTasks())
        await self._flush()

        messages = get_conversation(CHAT, USER.id)["messages"]
        self.assertEqual([m["content"] for m in messages], ["I live in Pune.", "Nice city!", "I play the guitar."])
        memories = list_agent_memories(USER.id)
        self.assertEqual([m["statement"] for m in memories], ["I live in Pune."])
        for memory in memories:
            for proof in memory["evidence"]:
                self.assertEqual(messages[proof["message_index"]]["content"], memory["statement"])
        self.assertLess(get_processing_state(CHAT, USER.id).processed_through_message_index, 2)

    async def test_a_message_that_waits_is_read_later_also_when_the_reply_fails(self) -> None:
        self._save(_message("I live in Pune.", "sending"))
        self.assertEqual((await self._flush())["status"], "no_pending_messages")
        self.assertEqual(get_agent_job(f"{MEMORY_FLUSH_JOB}:{USER.id}:{CHAT}")["status"], "pending")

        await mark_unanswered_failed(USER, CHAT)
        await self._flush()
        self.assertEqual([m["statement"] for m in list_agent_memories(USER.id)], ["I live in Pune."])

    def test_only_a_reply_that_may_still_come_is_waited_for(self) -> None:
        self.assertTrue(is_waiting(_message("hi", "sending")))
        self.assertFalse(is_waiting(_message("hi", "read")))
        self.assertFalse(is_waiting(_message("hi", "failed")))
        self.assertFalse(is_waiting(_message("hi", "sending", timedelta(hours=1))))  # lost in a crash

    def test_profile_facts_wait_too(self) -> None:
        messages = [_message("I live in Pune.", "read"), _message("I play the guitar.", "sending")]
        pending = pending_data_point_messages(conversation_id=CHAT, user_id=USER.id, messages=messages)
        self.assertEqual([message["message_index"] for message in pending], [0])


if __name__ == "__main__":
    unittest.main()
