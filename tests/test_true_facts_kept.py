"""A true fact is not lost because of a label, a target that is gone, or a check that is down."""

from __future__ import annotations

import json
import os
import unittest
from unittest.mock import AsyncMock, patch

from agent.cognition.background.memory_run.service import run_background_cognition
from agent.memory_engine.processing.service import get_processing_state
from agent.providers import AgentProviderError, check_memory_source
from storage import create_agent_memory, forget_memory, list_agent_memories, reset_db, save_conversation

USER = "true-facts-user"
CHAT = "chat"
RUN = "agent.cognition.background.memory_run.service.analyze_background_cognition"
COMPARE = "agent.providers.compare_memories"
SOURCE = "agent.providers.check_memory_source"


def _saved(key: str, statement: str) -> str:
    save_conversation({"id": "old", "status": "active", "messages": [{"role": "user", "content": statement}]}, USER)
    return create_agent_memory(
        {
            "user_id": USER, "kind": "semantic", "purposes": ["profile"], "key": key, "value": statement, "statement": statement,
            "confidence": 0.9, "importance": 0.8,
            "evidence": [{"conversation_id": "old", "message_index": 0, "exact_quote": statement, "observed_at": "2026-12-01T10:00:00+00:00"}],
        }
    )["id"]


def _add(key: str, statement: str, index: int = 0, **fields) -> dict:
    return {
        "operation": "add", "memory_kind": "semantic", "purposes": ["profile"], "key": key, "value": statement, "statement": statement,
        "sensitivity": "standard", "confidence": 0.9, "importance": 0.5, "evidence_message_indexes": [index], **fields,
    }


def _active() -> list[str]:
    return sorted(memory["statement"] for memory in list_agent_memories(USER) if memory["status"] == "active")


class TrueFactsKeptTest(unittest.IsolatedAsyncioTestCase):
    def setUp(self) -> None:
        reset_db()
        env = patch.dict(os.environ, {"AGENT_PIPELINE_VERSION": "v3", "MEMORY_EMBEDDING_MODEL": "off"})
        env.start()
        self.addCleanup(env.stop)

    async def _run(self, messages: list[str], *operations: dict, before_answer=None) -> dict:
        stored = [{"role": "assistant" if text.startswith("Omi: ") else "user", "content": text.removeprefix("Omi: ")} for text in messages]
        save_conversation({"id": CHAT, "status": "active", "messages": stored}, USER)

        async def model(*_: object, **__: object) -> dict:
            if before_answer:
                before_answer()
            return {
                "decision": "propose", "operations": list(operations), "thread_operation": {"operation": "none"},
                "handoff": {"summary": "", "active_people": [], "active_topics": [], "unresolved_references": []},
            }

        with patch(RUN, side_effect=model):
            return await run_background_cognition(CHAT, USER, stored)

    async def test_a_new_fact_under_a_label_in_use(self) -> None:
        cases = {
            "both": ["Close college friend is Arjun.", "Close friend is Riya."],
            "same": ["Close friend is Riya."],
            "replaces": ["Close college friend is Arjun."],
            None: ["Close college friend is Arjun.", "Close friend is Riya."],  # no readable answer: keep both
        }
        for answer, expected in cases.items():
            with self.subTest(answer=answer):
                reset_db()
                _saved("friend.close", "Close friend is Riya.")
                with patch(COMPARE, AsyncMock(return_value={"pairs": {"p0": answer}} if answer else {})) as compare:
                    await self._run(["my college friend Arjun came over"], _add("friend.close", "Close college friend is Arjun."))
                pair = json.loads(compare.await_args.args[0])["pairs"][0]
                self.assertEqual((pair["saved"]["fact"], pair["new"]["fact"]), ("Close friend is Riya.", "Close college friend is Arjun."))
                self.assertEqual(_active(), expected)

    async def test_both_are_kept_when_nobody_can_compare_them(self) -> None:
        _saved("friend.close", "Close friend is Riya.")
        with patch(COMPARE, AsyncMock(side_effect=AgentProviderError("down"))):
            await self._run(["my college friend Arjun came over"], _add("friend.close", "Close college friend is Arjun."))
        self.assertEqual(_active(), ["Close college friend is Arjun.", "Close friend is Riya."])

    async def test_a_replacement_whose_label_is_in_use_does_not_lose_the_batch(self) -> None:
        _saved("home.city", "Lives in Pune.")
        area = _saved("home.area", "Lives near Baner.")
        result = await self._run(
            ["I shifted to Mumbai, and I got a dog called Bruno"],
            _add("pet.dog", "Has a dog called Bruno."),
            {**_add("home.city", "Lives in Mumbai."), "operation": "supersede", "target_memory_id": area},
        )
        self.assertEqual(result["errors"], [])
        self.assertEqual(_active(), ["Has a dog called Bruno.", "Lives in Mumbai.", "Lives in Pune."])

    async def test_a_target_deleted_meanwhile_costs_only_its_own_operation(self) -> None:
        old = _saved("home.area", "Lives near Baner.")
        await self._run(
            ["I shifted to Mumbai, and I got a dog called Bruno"],
            _add("pet.dog", "Has a dog called Bruno."),
            {**_add("home.city", "Lives in Mumbai."), "operation": "supersede", "target_memory_id": old},
            before_answer=lambda: forget_memory(old, USER),
        )
        self.assertEqual(_active(), ["Has a dog called Bruno.", "Lives in Mumbai."])

    async def test_a_source_check_that_is_down_neither_saves_nor_loses(self) -> None:
        messages = ["meri behen ki shaadi hai agle mahine", "Omi: Your sister's wedding is next month!"]
        fact = _add("sister.wedding", "Sister's wedding is next month.")
        for _ in range(4):  # more often than a batch may fail on its content before it is skipped
            with patch(SOURCE, AsyncMock(side_effect=AgentProviderError("down"))):
                await self._run(messages, fact)
        self.assertEqual((_active(), get_processing_state(CHAT, USER)), ([], None))
        with patch(SOURCE, AsyncMock(return_value={"from_user": ["f0"]})):
            await self._run(messages, fact)
        self.assertEqual(_active(), ["Sister's wedding is next month."])

    async def test_the_second_check_model_answers_when_the_first_does_not(self) -> None:
        answers = [AgentProviderError("busy"), {"from_user": ["f0"]}]
        with (
            patch("agent.providers.extraction.service._upload_call", AsyncMock(side_effect=answers)),
            patch("agent.providers.extraction.service.request_check_models", return_value=["one", "two"]),
        ):
            self.assertEqual(await check_memory_source("{}", conversation_id=CHAT), {"from_user": ["f0"]})


if __name__ == "__main__":
    unittest.main()
