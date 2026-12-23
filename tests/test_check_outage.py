"""An outage of a check model is never read as its answer, whatever shape the outage has."""

from __future__ import annotations

import json
import os
import unittest
from datetime import date, timedelta
from unittest.mock import AsyncMock, patch

import httpx

from agent.cognition.background.memory_run import service as run_service
from agent.cognition.background.memory_run.service import run_background_cognition
from agent.memory_engine.processing.service import get_processing_state
from agent.providers import check_memory_source
from agent.providers.extraction import service as extraction
from agent.providers.gateway.embeddings import provider_embeddings
from agent.providers.gateway.router import provider_chat
from agent.providers.shared.errors import AgentProviderTruncationError, NoReadableAnswerError, ProviderResponseError
from agent.providers.shared.json_utils import _parse_json_object
from agent.shared.clock import utc_now
from storage import get_conversation, get_user_card, list_agent_memories, reset_db
from storage.memory_processing import record_check_outage
from tests.test_forgetting import CHAT, USER, _add, _answer, _chat

RUN = "agent.cognition.background.memory_run.service.analyze_background_cognition"
SISTER = "Sister lives in Nagpur, works as a doctor"
DOG = "Has a dog"


def _said(content: object, finish: str = "stop") -> httpx.Response:
    return httpx.Response(200, json={"choices": [{"message": {"content": content}, "finish_reason": finish}], "usage": {}})


OUTAGES = {
    "503": lambda: httpx.Response(503, text="down"),
    "429": lambda: httpx.Response(429, json={"error": {"message": "busy"}}),
    "200 with HTML": lambda: httpx.Response(200, text="<html>Service temporarily unavailable</html>"),
    "200 with nothing": lambda: httpx.Response(200, text=""),
    "200 with an error": lambda: httpx.Response(200, json={"error": {"message": "overloaded"}}),
    "200 with a list": lambda: httpx.Response(200, json=[]),
    "200 with no choices": lambda: httpx.Response(200, json={"choices": []}),
    "200 with no message": lambda: httpx.Response(200, json={"choices": [{"finish_reason": "stop"}]}),
    "200 broken off": lambda: _said('{"from_user": [', "error"),
    "200 with empty content": lambda: _said(""),
    "200 with no content": lambda: _said(None),
}
UNREADABLE = {
    "plain text": lambda: _said("sorry I cannot"),
    "broken JSON": lambda: _said('{"from_user": ["f0"'),
    "bad JSON": lambda: _said('{"from_user": [f0]}'),
    "another field": lambda: _said('{"answer": "yes"}'),
    "not a list": lambda: _said('{"from_user": null}'),
    "ids nobody asked about": lambda: _said('{"from_user": ["sister"]}'),
    "cut off": lambda: _said('{"from_user": ["f0"', "length"),
}
TURN = [
    {"role": "user", "content": "meri behen Nagpur mein rehti hai, I have a dog"},
    {"role": "assistant", "content": "Your sister lives in Nagpur, works as a doctor, lovely"},
]
YES, NO = (lambda: _said('{"from_user": ["f0"]}')), (lambda: _said('{"from_user": []}'))


class CheckOutageTest(unittest.IsolatedAsyncioTestCase):
    def setUp(self) -> None:
        reset_db()
        env = patch.dict(
            os.environ,
            {
                "AGENT_PIPELINE_VERSION": "v3",
                "MEMORY_EMBEDDING_MODEL": "off",
                "MEMORY_BACKGROUND_V2_ENABLED": "true",
                "AGENT_PROVIDER": "deepinfra",
                "DEEPINFRA_API_KEY": "fake",
                "DEEPINFRA_API_TOKEN": "fake",
                "AGENT_PROVIDER_RETRIES": "0",
                "REQUEST_CHECK_MODEL": "first",
                "REQUEST_CHECK_SECOND_MODEL": "second",
            },
        )
        env.start()
        self.addCleanup(env.stop)

    def _provider(self, first, second):
        real = httpx.AsyncClient

        def handler(request: httpx.Request) -> httpx.Response:
            return (first if json.loads(request.content)["model"] == "first" else second)()

        def client(*args: object, **kwargs: object) -> httpx.AsyncClient:
            return real(*args, **{**kwargs, "transport": httpx.MockTransport(handler)})

        return patch.object(httpx, "AsyncClient", client)

    async def _on_day(self, day: int, first, second, **parts: object) -> dict:
        with patch.object(run_service, "utc_now", return_value=utc_now() + timedelta(days=day)):
            return await self._read(first, second, **parts)

    async def _read(self, first, second, *, said_at: int = 0, **parts: object) -> dict:
        """One run over a chat with one fact in doubt (Omi's words) and one that never was."""
        answer = _answer(_add("sister", SISTER, said_at), _add("dog", DOG, said_at), **parts)
        with patch(RUN, AsyncMock(return_value=answer)), self._provider(first, second):
            return await run_background_cognition(CHAT, USER, get_conversation(CHAT, USER)["messages"])

    def _start(self) -> None:
        reset_db()
        _chat(TURN)

    def _saved(self) -> list[str]:
        return sorted(memory["statement"] for memory in list_agent_memories(USER))

    async def test_an_outage_of_any_shape_costs_no_fact_and_no_try(self) -> None:
        pairs = [(name, down, down) for name, down in OUTAGES.items()]
        for name in ("429", "200 with HTML", "200 with empty content"):
            down = OUTAGES[name]
            pairs += [(f"{name}, then unreadable", down, UNREADABLE["plain text"]), (f"unreadable, then {name}", UNREADABLE["plain text"], down)]
        for name, first, second in pairs:
            with self.subTest(name):
                self._start()
                for _ in range(3):  # as often as a batch may fail on its content
                    result = await self._read(first, second)
                    self.assertNotIn("failed_attempts", result)
                    self.assertEqual((self._saved(), get_processing_state(CHAT, USER)), ([], None))
                await self._read(YES, YES)
                self.assertEqual(self._saved(), [DOG, SISTER])

    async def test_a_check_that_never_comes_back_does_not_stop_the_chat_for_good(self) -> None:
        retired = lambda: httpx.Response(404, json={"error": {"message": "no such model"}})  # noqa: E731
        for name, first, second in (
            ("retired and unreadable", retired, UNREADABLE["plain text"]),
            ("always empty", OUTAGES["200 with empty content"], OUTAGES["200 with empty content"]),
        ):
            with self.subTest(name):
                self._start()
                for day in range(3):
                    result = await self._on_day(day, first, second)
                    self.assertEqual((self._saved(), "failed_attempts" in result), ([], False))
                await self._on_day(3, first, second)
                self.assertEqual(self._saved(), [DOG])
                self.assertEqual(get_processing_state(CHAT, USER).processed_through_message_index, 1)
                # Still gone: what comes next does not wait all over again.
                _chat([*TURN, *TURN])
                await self._on_day(3, first, second, said_at=2)
                self.assertEqual(get_processing_state(CHAT, USER).processed_through_message_index, 3)

    async def test_short_outages_far_apart_are_not_one_long_one(self) -> None:
        self._start()
        for day in (0, 9, 20):
            for _ in range(5):
                await self._on_day(day, OUTAGES["503"], OUTAGES["503"])
        self.assertEqual(self._saved(), [])
        # A check that answers, even unreadably, ends the outage.
        await self._on_day(21, UNREADABLE["plain text"], UNREADABLE["plain text"])
        for day in (22, 23, 24):
            await self._on_day(day, OUTAGES["503"], OUTAGES["503"])
        self.assertEqual(self._saved(), [])
        await self._read(YES, YES)
        self.assertEqual(self._saved(), [DOG, SISTER])
        self.assertEqual(record_check_outage(CHAT, USER, date(2027, 1, 1)), 1)

    async def test_a_topic_without_the_list_is_an_answer(self) -> None:
        self._start()
        topic = {"operation": "create", "title": "Dog", "summary": "Has a dog", "evidence_message_indexes": [0], "confidence": 0.9}
        with patch(RUN, AsyncMock(return_value=_answer(decision="propose", operations=None, thread_operation=topic))):
            result = await run_background_cognition(CHAT, USER, get_conversation(CHAT, USER)["messages"])
        self.assertNotIn("failed_attempts", result)

    async def test_what_is_not_the_users_does_not_reach_the_card_either(self) -> None:
        for name, model, runs in (("no", NO, 1), ("unreadable", UNREADABLE["plain text"], 3)):
            with self.subTest(name):
                self._start()
                for _ in range(runs):
                    await self._read(model, model, user_card="Has a dog.\nSister works as a doctor in Nagpur.")
                self.assertEqual(get_user_card(USER), "Has a dog.")

    async def test_a_main_answer_without_operations_costs_no_fact(self) -> None:
        for raw in ({}, {"error": {"message": "overloaded"}}, {"answer": "ok"}, {"decision": "propose", "operations": None}, _answer(decision="propose", operations=None)):
            with self.subTest(raw):
                self._start()
                with patch(RUN, AsyncMock(return_value=raw)):
                    result = await run_background_cognition(CHAT, USER, get_conversation(CHAT, USER)["messages"])
                self.assertEqual((result["failed_attempts"], get_processing_state(CHAT, USER)), (1, None))
                await self._read(YES, YES)
                self.assertEqual(self._saved(), [DOG, SISTER])

    async def test_answers_nobody_can_read_cost_at_most_the_fact_in_doubt(self) -> None:
        for name, unreadable in UNREADABLE.items():
            with self.subTest(name):
                self._start()
                for attempt in (1, 2):
                    self.assertEqual((await self._read(unreadable, unreadable))["failed_attempts"], attempt)
                    self.assertEqual((self._saved(), get_processing_state(CHAT, USER)), ([], None))
                result = await self._read(unreadable, unreadable)
                self.assertEqual((result["status"], self._saved()), ("live_applied", [DOG]))
                self.assertEqual(get_processing_state(CHAT, USER).processed_through_message_index, 1)

    async def test_an_answer_in_time_still_saves_the_fact_in_doubt(self) -> None:
        self._start()
        for _ in range(2):
            await self._read(UNREADABLE["plain text"], UNREADABLE["plain text"])
        await self._read(UNREADABLE["plain text"], YES)
        self.assertEqual(self._saved(), [DOG, SISTER])

    async def test_a_readable_no_still_drops_what_omi_made_up(self) -> None:
        for first, second in ((NO, YES), (OUTAGES["200 with HTML"], NO), (UNREADABLE["plain text"], NO)):
            self._start()
            await self._read(first, second)
            self.assertEqual(self._saved(), [DOG])

    async def test_the_gateway_names_an_answer_that_is_not_one(self) -> None:
        async def ask() -> str:
            return await provider_chat(provider="deepinfra", system_prompt="s", messages=[{"role": "user", "content": "x"}], model="first")

        for name in ("200 with HTML", "200 with nothing", "200 with an error", "200 with a list", "200 with no choices", "200 with no message", "200 broken off", "503"):
            with self.subTest(name), self._provider(OUTAGES[name], OUTAGES[name]):
                with self.assertRaises(ProviderResponseError):
                    await ask()
                if name != "503":
                    with self.assertRaises(ProviderResponseError):
                        await provider_embeddings(provider="deepinfra", model="first", inputs=["x"])

    async def test_the_parser_tells_nothing_from_something_unreadable(self) -> None:
        for content in ("", "  \n", None):
            with self.assertRaises(ProviderResponseError):
                _parse_json_object(content)
        for content in ("no", "{", '{"a": }', "```json\nno\n```"):
            with self.assertRaises(NoReadableAnswerError):
                _parse_json_object(content)
        self.assertEqual(_parse_json_object('```json\n{"a": 1}\n```'), {"a": 1})

    async def test_a_reply_check_asks_the_next_model_when_the_first_answers_with_a_page(self) -> None:
        with self._provider(OUTAGES["200 with HTML"], lambda: _said('{"promises": ["later"]}')):
            self.assertEqual(await extraction.check_reply_promises("{}", conversation_id=CHAT), {"promises": ["later"]})

    async def test_a_cut_off_answer_is_unreadable_and_not_an_outage(self) -> None:
        with patch.object(extraction, "_upload_call", side_effect=AgentProviderTruncationError("length")), self.assertRaises(NoReadableAnswerError):
            await check_memory_source("{}", conversation_id=CHAT)


if __name__ == "__main__":
    unittest.main()
