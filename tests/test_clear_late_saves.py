"""Work that was running when the user cleared everything saves nothing made from the cleared chats
(docs/specs/2026-12-22-forgetting.md, checks 20 to 24). The profile stays after a clear, and someone
can sign up again with the same id, so each save looks for the chat or upload it was made from."""

from __future__ import annotations

import asyncio
import json
import os
import unittest
from collections.abc import Callable
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

import httpx
from fastapi import HTTPException

from agent.cognition.background.vibe.backfill import backfill_user_vibe, recheck_user_vibe
from agent.matching.compatibility import MatchCheck
from agent.matching.mutual import MutualPair, MutualResult
from agent.matching.pick import pick_pool
from agent.matching.pool import propose_pair
from agent.matching.style import rebuild_user_style
from agent.memory_engine.data_points.extraction import service as extraction
from agent.memory_engine.engine import capture_deep_profile_facts_from_conversation, capture_profile_facts_from_user_message
from agent.providers import extract_profile
from agent.providers.gateway.clients import _ollama_chat
from agent.tools.loop import ToolCall, run_calls
from agent.tools.registry import ToolContext
from api.routes.conversations import extract_agent_conversation
from security.auth import CurrentUser
from storage import (
    clear_omi_data,
    create_match_pool,
    delete_conversation,
    delete_user_private_data,
    get_draft,
    get_match_pair,
    get_vibe_card,
    join_match_pool,
    list_agent_behavior_rules,
    list_agent_usage_events,
    list_data_point_extraction_debug,
    list_match_pairs,
    list_profile_facts,
    reset_db,
    save_agent_context_snapshot,
    save_agent_trace,
    save_agent_trace_step,
    save_context_source,
    save_data_point_extraction_debug,
    save_draft,
    save_match_pair,
    save_setup_basics,
    set_match_pair_plan,
    set_user_card,
    update_vibe_card,
    upsert_agent_behavior_rule,
    upsert_profile_fact,
)
from storage.context_sources import delete_user_context_source
from storage.user_cards import read_user_card
from tests.test_deleted_account import OTHER, SECOND, _proof, _rows_of, _usage
from tests.test_forgetting import CHAT, SMOKING, USER, _chat

UPLOAD = "upload-1"
NEW = "chat-after-the-clear"


def _again() -> None:
    """Deleted the account and signed up again with the same id."""
    delete_user_private_data(USER)
    save_setup_basics(USER, "Asha")
    _chat(SMOKING, NEW)


def _cleared_and_went_on() -> None:
    clear_omi_data(USER)
    _chat(SMOKING, NEW)


GONE: dict[str, Callable[[], object]] = {
    "cleared": lambda: clear_omi_data(USER),
    "cleared and went on": _cleared_and_went_on,
    "signed up again": _again,
}


def _fact(source: str | None, **values: object) -> dict:
    return {
        "user_id": USER, "category": "life", "key": "smokes", "label": "Smokes", "value": {"detail": "yes"}, "confidence": 0.9,
        "source_kind": "x", "source_id": source, **values,
    }


def _rule(source: str) -> dict:
    return {"user_id": USER, "category": "tone", "key": "short", "rule_text": "Keep it short", "source_kind": "x", "source_id": source}


def _debug(source: str) -> dict:
    return {"user_id": USER, "source_kind": "x", "source_id": source, "decision": "x", "candidate": {"fact": "Smokes"}}


def _turn(chat: str) -> dict:
    return {"user_id": USER, "conversation_id": chat}


def _saves(source: str) -> dict[str, Callable[[], object]]:
    return {
        "fact": lambda: upsert_profile_fact(_fact(source)),
        "rule": lambda: upsert_agent_behavior_rule(_rule(source)),
        "debug row": lambda: save_data_point_extraction_debug(_debug(source)),
    }


def _chat_saves(chat: str) -> dict[str, Callable[[], object]]:
    return {
        **_saves(chat),
        "trace": lambda: save_agent_trace({**_turn(chat), "turn_index": 1}),
        "trace step": lambda: save_agent_trace_step({**_turn(chat), "trace_id": "t", "step_index": 1, "step_name": "model_call", "metadata": {"chat_search": "smoking"}}),
        "snapshot": lambda: save_agent_context_snapshot({**_turn(chat), "message_index": 1}),
    }


class ClearCase(unittest.TestCase):
    def setUp(self) -> None:
        env = patch.dict(os.environ, {"AGENT_PIPELINE_VERSION": "v3", "MEMORY_EMBEDDING_MODEL": "off"})
        env.start()
        self.addCleanup(env.stop)
        self._start()

    def _start(self) -> None:
        reset_db()
        for user_id, name in ((USER, "Asha"), (OTHER, "Bina")):
            save_setup_basics(user_id, name)
        _chat(SMOKING)
        _chat(SMOKING, SECOND)
        _chat(SMOKING, "others-chat", OTHER)
        save_context_source({"id": UPLOAD, "user_id": USER, "conversation_id": CHAT, "source_type": "whatsapp_chat", "title": "Chat", "content": "Asha: I smoke"})

    def _learned(self) -> list[object]:
        return [*list_profile_facts(USER), *list_agent_behavior_rules(USER), *list_data_point_extraction_debug(user_id=USER)]


class LateRowsTest(ClearCase):
    def test_rows_of_a_cleared_source_are_not_saved(self) -> None:
        saves = {**_chat_saves(CHAT), **{f"{name} of an upload": save for name, save in _saves(UPLOAD).items()}}
        for how, gone in GONE.items():
            for name, save in saves.items():
                with self.subTest(name, how=how):
                    self._start()
                    gone()
                    before = _rows_of(USER)
                    self.assertIsNone(save())
                    self.assertEqual(set(_rows_of(USER)) - set(before) - {"agent_user_cards"}, set())

    def test_the_same_rows_are_saved_while_the_source_is_there(self) -> None:
        for name, save in {**_chat_saves(CHAT), **{f"{name} of an upload": save for name, save in _saves(UPLOAD).items()}}.items():
            with self.subTest(name):
                self._start()
                self.assertIsNotNone(save())

    def test_someone_elses_source_is_no_source(self) -> None:
        for name, save in _chat_saves("others-chat").items():
            with self.subTest(name):
                self.assertIsNone(save())

    def test_a_deleted_chat_or_upload_takes_its_late_rows_with_it(self) -> None:
        delete_user_context_source(UPLOAD, USER)
        delete_conversation(CHAT, USER)
        for save in (*_chat_saves(CHAT).values(), *_saves(UPLOAD).values()):
            self.assertIsNone(save())
        self.assertEqual(self._learned(), [])

    def test_a_chat_started_after_the_clear_is_a_source(self) -> None:
        for how, gone in GONE.items():
            with self.subTest(how):
                self._start()
                gone()
                _chat(SMOKING, NEW)
                for name, save in _chat_saves(NEW).items():
                    self.assertIsNotNone(save(), name)
                self.assertGreater(rebuild_user_style(USER)["message_count"], 0)
                self.assertTrue(set_user_card(USER, "Smokes.", over=read_user_card(USER)))

    def test_a_usage_row_stays_for_the_cost(self) -> None:
        clear_omi_data(USER)
        _usage(conversation_id=CHAT, prompt_tokens=5)
        self.assertEqual([row["prompt_tokens"] for row in list_agent_usage_events(user_id=USER)], [5])

    def test_no_usage_row_holds_the_reply(self) -> None:
        def answer(_: httpx.Request) -> httpx.Response:
            return httpx.Response(200, json={"model": "m", "message": {"role": "assistant", "content": "You smoke a pack a day."}, "prompt_eval_count": 3, "eval_count": 4, "done_reason": "stop"})

        real = httpx.AsyncClient
        with patch("agent.providers.gateway.clients.httpx.AsyncClient", lambda **_: real(transport=httpx.MockTransport(answer))):
            asyncio.run(_ollama_chat("system", [{"role": "user", "content": "hi"}], conversation_id=CHAT, request_kind="k"))
        [row] = list_agent_usage_events(user_id=USER)
        self.assertNotIn("pack", json.dumps(row, default=str))
        self.assertEqual((row["prompt_tokens"], row["completion_tokens"]), (3, 4))


class DraftProfileTest(ClearCase):
    def test_a_clear_deletes_the_users_drafts_only(self) -> None:
        for status in ("draft", "approved", "deleted"):
            save_draft({"id": status, "status": status, "submission": {"summary": "Smokes a pack a day"}}, USER)
        save_draft({"id": "theirs", "status": "draft", "submission": {}}, OTHER)
        clear_omi_data(USER)
        self.assertNotIn("draft_profiles", _rows_of(USER))
        self.assertIsNotNone(get_draft("theirs", OTHER))

    def test_a_draft_of_a_chat_that_is_gone_is_not_saved(self) -> None:
        user = CurrentUser(id=USER, email="a@example.com", display_name="Asha")
        for how, gone in {"still there": None, "deleted": lambda: delete_conversation(CHAT, USER), **GONE}.items():

            async def written(*args: object, gone=gone, **values: object) -> dict:
                profile = await extract_profile(*args, **values)
                if gone:
                    gone()
                return profile

            with (
                self.subTest(how),
                patch.dict(os.environ, {"AGENT_PROVIDER": "mock"}),
                patch("api.routes.conversations.extract_profile", written),
                patch("api.routes.conversations.request_flush_now") as flush,
            ):
                self._start()
                if gone is None:
                    draft = asyncio.run(extract_agent_conversation(CHAT, user))
                    self.assertIsNotNone(get_draft(draft["draft_id"], USER))
                    continue
                with self.assertRaises(HTTPException) as refused:
                    asyncio.run(extract_agent_conversation(CHAT, user))
                self.assertEqual(refused.exception.status_code, 409)
                self.assertNotIn("draft_profiles", _rows_of(USER))
                flush.assert_not_called()


class LateExtractionTest(ClearCase):
    """The real paths, with everything cleared while the model answers."""

    FOUND = {"user_id": USER, "category": "life", "key": "smokes", "label": "Smokes", "value": {"detail": "yes"}, "confidence": 0.9, "source_kind": "agent_deep_memory", "source_id": CHAT}
    MESSAGES = [{"role": "user", "content": "I smoke a pack a day", "message_index": 0}]

    def _run(self, work: Callable[[], object], gone: Callable[[], object] | None, *, found: bool = True) -> None:
        async def facts(*_: object, **__: object) -> list[dict]:
            if gone:
                gone()
            return [self.FOUND] if found else []

        async def reviews(candidates: list[dict], **values: object) -> list[dict]:
            if gone:
                gone()
            source = values["source_id"]
            return [{"candidate_key": "smokes", "decision": "keep", "candidate": {"label": "Smokes"}, "review": {}, "point": _fact(str(source))}]

        async def candidates(*_: object, **__: object) -> dict:
            if gone:
                gone()
            return {}

        with (
            patch("agent.memory_engine.engine.extract_deep_profile_facts", facts),
            patch.object(extraction, "extract_deep_profile_facts", facts),
            patch.object(extraction, "review_data_point_candidates", reviews),
            patch.object(extraction, "extract_llm_data_point_candidates", candidates),
            patch.object(extraction, "normalize_llm_data_points", lambda *_: [_fact(UPLOAD)]),
            patch.object(extraction, "extract_whatsapp_data_point_candidates", lambda *_, **__: [{"key": "smokes"}]),
            patch.object(extraction, "_whatsapp_data_point_prompt", lambda *_: "chat"),
            patch.object(extraction, "should_run_llm_data_point_extraction", lambda: True),
            patch.object(extraction, "should_run_hybrid_data_point_review", lambda: True),
        ):
            asyncio.run(work())

    def _paths(self) -> dict[str, tuple[str | None, Callable[[], object], bool]]:
        upload = {"user_id": USER, "source_id": UPLOAD, "import_id": "import-1", "title": "Chat", "conversation_id": CHAT}
        memory = SimpleNamespace(metadata={"selected_sender": "Asha"}, messages=[])

        def deep() -> object:
            return capture_deep_profile_facts_from_conversation(CHAT, USER, self.MESSAGES, None)

        return {
            "deep facts": ("deep", deep, True),
            "deep facts, none found": ("deep", deep, False),
            "hybrid chat": ("hybrid", deep, True),
            "hybrid chat, none found": ("hybrid", deep, False),
            "hybrid upload": (None, lambda: extraction.capture_hybrid_whatsapp_data_points(memory, **upload), True),
            "llm upload": (None, lambda: extraction.capture_llm_whatsapp_data_points(memory, **upload), True),
        }

    def test_nothing_is_learned_from_what_was_cleared(self) -> None:
        for name, (mode, work, found) in self._paths().items():
            policy = SimpleNamespace(background_mode=mode, immediate_rules=True)
            for how, gone in {"still there": None, **GONE}.items():
                with self.subTest(name, how=how), patch("agent.memory_engine.engine.data_point_capture_policy", lambda policy=policy: policy):
                    self._start()
                    self._run(work, gone, found=found)
                    self.assertEqual(bool(self._learned()), gone is None)

    def test_rules_read_from_a_message(self) -> None:
        policy = SimpleNamespace(background_mode=None, immediate_rules=True)
        for how, gone in {"still there": None, **GONE}.items():
            with (
                self.subTest(how),
                patch.dict(os.environ, {"AGENT_PIPELINE_VERSION": "v1"}),
                patch("agent.memory_engine.engine.data_point_capture_policy", lambda: policy),
                patch("agent.memory_engine.engine.extract_profile_facts_from_message", lambda *_: [_fact(CHAT)]),
                patch("agent.memory_engine.engine.extract_agent_behavior_rules_from_message", lambda **_: [_rule(CHAT)]),
            ):
                self._start()
                if gone:
                    gone()
                capture_profile_facts_from_user_message(CHAT, USER, "I smoke", 0, True)
                self.assertEqual(len(self._learned()), 2 if gone is None else 0)

    def test_the_vibe_scripts_say_when_nothing_was_written(self) -> None:
        line = {"humor": {"text": "Dry", "evidence": [_proof()]}}
        for gone, expected in ((None, ("written", "rechecked")), (lambda: clear_omi_data(USER), ("changed_meanwhile", "changed_meanwhile"))):

            async def proven(*_: object, gone=gone, **__: object) -> dict:
                if gone:
                    gone()
                return line

            with (
                self.subTest(expected),
                patch("agent.cognition.background.vibe.backfill.analyze_vibe_backfill", AsyncMock(return_value={})),
                patch("agent.cognition.background.vibe.backfill.validate_vibe_updates", lambda *_, **__: line),
                patch("agent.cognition.background.vibe.backfill.verify_vibe_updates", proven),
            ):
                self._start()
                self.assertEqual(asyncio.run(backfill_user_vibe(USER, apply=True))["status"], expected[0])
                self._start()
                update_vibe_card(USER, {**line, "values": {"text": "Kind", "evidence": [_proof(SECOND)]}})
                self.assertEqual(asyncio.run(recheck_user_vibe(USER, apply=True))["status"], expected[1])
                self.assertEqual(bool(get_vibe_card(USER)["areas"]), gone is None)


    def test_a_line_rejected_during_the_check_stays_gone(self) -> None:
        async def proven(*_: object, **__: object) -> dict:
            update_vibe_card(USER, {}, reject=("humor",))
            return {"humor": {"text": "Dry", "evidence": [_proof()]}}

        update_vibe_card(USER, {"humor": {"text": "Dry", "evidence": [_proof()]}, "values": {"text": "Kind", "evidence": [_proof(SECOND)]}})
        with patch("agent.cognition.background.vibe.backfill.verify_vibe_updates", proven):
            result = asyncio.run(recheck_user_vibe(USER, apply=True))
        self.assertEqual((result["status"], result["kept"], result["dropped"]), ("rechecked", {}, ["values"]))
        self.assertEqual(get_vibe_card(USER)["areas"], {})


class LateMatchTest(ClearCase):
    def _start(self) -> None:
        super()._start()
        self.pool = create_match_pool("Baner")
        for user_id in (USER, OTHER, "third", "fourth"):
            if user_id in {"third", "fourth"}:
                save_setup_basics(user_id, user_id)
                _chat(SMOKING, f"{user_id}-chat", user_id)
            join_match_pool(user_id, self.pool["join_code"])

    def _pairs(self) -> list[set[str]]:
        return [{pair["user_a"], pair["user_b"]} for pair in list_match_pairs(self.pool["id"])]

    def test_a_check_of_someone_who_cleared_is_not_saved(self) -> None:
        from storage import chats_of

        for how, gone in GONE.items():
            for pair in ((USER, OTHER), (OTHER, USER)):
                with self.subTest(how, pair=pair):
                    self._start()
                    chats = chats_of(pair)
                    gone()
                    self.assertIsNone(save_match_pair(self.pool["id"], *pair, {"fit": "yes"}, chats=chats))
                    self.assertEqual(self._pairs(), [])

    def test_the_look_at_someones_chats_waits_for_a_clear_under_way(self) -> None:
        """On SQLite the clear is run where the look would have waited for it."""
        from storage import chats_of, match_pools
        from storage.user_cards import hold_account

        def late(connection, user_id: str) -> bool:
            if user_id == USER:
                _cleared_and_went_on()
            return hold_account(connection, user_id)

        with patch.object(match_pools, "hold_account", late):
            self.assertEqual(chats_of((USER,)), {USER: frozenset({NEW})})

    def test_someone_who_was_not_ready_is_not_listed_as_waiting(self) -> None:
        async def judged(*_: object, **__: object) -> MatchCheck:
            clear_omi_data(USER)
            return MatchCheck("yes", 50, ("humor",), [{"source": "area:humor", "text": "r"}])

        with (
            patch("agent.matching.choose.judge_version", return_value=2),
            patch("agent.matching.readiness.match_readiness", lambda user_id: SimpleNamespace(ready=user_id != USER, facts_known={})),
            patch("agent.matching.compatibility.check_compatibility", judged),
        ):
            self.assertNotIn(USER, asyncio.run(pick_pool(self.pool["id"])).waiting)

    def test_one_deleted_chat_of_several_does_not_stop_it(self) -> None:
        from storage import chats_of

        chats = chats_of((USER, OTHER))
        delete_conversation(CHAT, USER)
        self.assertIsNotNone(save_match_pair(self.pool["id"], USER, OTHER, {"fit": "yes"}, chats=chats))

    def test_a_match_from_what_was_written_after_the_clear(self) -> None:
        from storage import chats_of

        clear_omi_data(USER)
        _chat(SMOKING, NEW)
        self.assertIsNotNone(save_match_pair(self.pool["id"], USER, OTHER, {"fit": "yes"}, chats=chats_of((USER, OTHER))))

    def test_a_pair_the_operator_asks_for(self) -> None:
        for version in (2, 3):
            for how, gone in {"still there": None, **GONE}.items():

                async def judged(*_: object, gone=gone, version=version, **__: object) -> object:
                    if gone:
                        gone()
                    return {"fit": "yes"} if version == 3 else MatchCheck("yes", 50, ("humor",))

                with (
                    self.subTest(how, version=version),
                    patch("agent.matching.choose.judge_version", return_value=version),
                    patch("agent.matching.pool.check_compatibility", judged),
                    patch("agent.matching.mutual.check_two", judged),
                    patch("agent.matching.notes.rebuild_due", return_value=False),
                ):
                    self._start()
                    if gone is None:
                        self.assertIsNotNone(asyncio.run(propose_pair(self.pool["id"], USER, OTHER)))
                    else:
                        with self.assertRaises(ValueError):
                            asyncio.run(propose_pair(self.pool["id"], USER, OTHER))
                        self.assertEqual(self._pairs(), [])

    def test_a_pick_goes_on_without_the_one_who_cleared(self) -> None:
        for how, gone in GONE.items():
            for when in ("before their first pair", "after their first pair"):
                calls: list[set[str]] = []

                async def judged(a: str, b: str, gone=gone, when=when, calls=calls, **_: object) -> MatchCheck:
                    calls.append({a, b})
                    if len([pair for pair in calls if USER in pair]) == (1 if when.startswith("before") else 2) and USER in {a, b}:
                        gone()
                    return MatchCheck("yes", 50, ("humor",), [{"source": "area:humor", "text": "r"}])

                with (
                    self.subTest(how, when=when),
                    patch("agent.matching.choose.judge_version", return_value=2),
                    patch("agent.matching.readiness.match_readiness", lambda _: SimpleNamespace(ready=True, facts_known={})),
                    patch("agent.matching.compatibility.check_compatibility", judged),
                ):
                    self._start()
                    proposal = asyncio.run(pick_pool(self.pool["id"]))
                    self.assertEqual([USER in pair.users for pair in proposal.pairs], [False])
                    self.assertNotIn(USER, proposal.group)
                    self.assertEqual(USER in proposal.waiting, how != "signed up again")
                    proposed = [pair for pair in list_match_pairs(self.pool["id"]) if pair["status"] == "proposed"]
                    self.assertEqual([USER in {pair["user_a"], pair["user_b"]} for pair in proposed], [False])

    def test_a_two_sided_pick_goes_on_without_the_one_who_cleared(self) -> None:
        for how, gone in GONE.items():

            async def ranked(*_: object, gone=gone, **__: object) -> MutualResult:
                gone()
                return MutualResult(pairs=[MutualPair(USER, OTHER, "both_best", {"fit": "yes"}), MutualPair("third", "fourth", "both_best", {"fit": "yes"})])

            with (
                self.subTest(how),
                patch("agent.matching.choose.judge_version", return_value=3),
                patch("agent.matching.notes.rebuild_due", return_value=False),
                patch("agent.matching.notes.match_notes_readiness", return_value={"ready": True}),
                patch("agent.matching.mutual.mutual_pick", ranked),
            ):
                self._start()
                proposal = asyncio.run(pick_pool(self.pool["id"]))
                self.assertEqual(self._pairs(), [{"third", "fourth"}])
                self.assertEqual(set(proposal.waiting), {OTHER} if how == "signed up again" else {USER, OTHER})

    def test_what_a_reply_records_about_an_introduction(self) -> None:
        context = ToolContext(USER, CHAT)
        for tool, status, arguments in (
            ("answer_match", "asked", {"answer": "accept", "note": "sounds fun"}),
            ("answer_match", "asked", {"answer": "pass", "note": "I smoke too much"}),
            ("record_match_outcome", "introduced", {"outcome": "met", "note": "we smoked"}),
        ):
            for how, gone in {"still there": None, "cleared": GONE["cleared"], "cleared and went on": GONE["cleared and went on"]}.items():
                with self.subTest(tool, how=how, arguments=arguments):
                    self._start()
                    pair = save_match_pair(self.pool["id"], USER, OTHER, {"fit": "yes"})
                    plan = {"told": {USER: {"sent": True}, OTHER: {"sent": True}}, "answers": {}, "answer_by": "2099-01-01T00:00:00+00:00"}
                    set_match_pair_plan(pair["id"], plan, status=status)
                    if gone:
                        gone()
                    [result] = asyncio.run(run_calls([ToolCall(tool, {"pair_id": pair["id"], **arguments})], context))
                    after = get_match_pair(pair["id"])
                    if gone is None:
                        self.assertIn(arguments["note"], json.dumps(after["plan"]))
                    else:
                        self.assertEqual((after["plan"], after["status"]), (plan, status))
                        self.assertEqual((result.trace["ok"], result.trace["error"]), (False, "gone"))

    def test_the_buttons_need_no_chat(self) -> None:
        from agent.matching.asking import record_answer

        pair = save_match_pair(self.pool["id"], USER, OTHER, {"fit": "yes"})
        set_match_pair_plan(pair["id"], {"told": {}, "answers": {}}, status="asked")
        clear_omi_data(USER)
        self.assertTrue(record_answer(pair["id"], USER, "accept")["ok"])


del ClearCase

if __name__ == "__main__":
    unittest.main()
