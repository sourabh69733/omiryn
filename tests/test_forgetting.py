"""What a user deletes or rejects is gone everywhere it was derived, and does not come back.

The checks are numbered as in docs/specs/2026-12-22-forgetting.md.
"""

from __future__ import annotations

import json
import os
import unittest
from unittest.mock import AsyncMock, patch

from fastapi.testclient import TestClient

from agent.cognition.background.cards.rebuild import rebuild_user_card
from agent.cognition.background.idle import run_memory_flush_job
from agent.cognition.background.memory_run.apply import apply_self_notes
from agent.cognition.background.memory_run.service import run_background_cognition
from agent.context_engine.sources.user_card import user_card_sources
from agent.feedback.rating_memory import sync_rating_memories
from agent.matching.notes import own_messages
from agent.memory_engine.memories.talk_requests import save_talk_requests
from agent.memory_engine.processing.service import get_processing_state
from agent.memory_engine.search.chat_search import load_chats
from api.main import app
from security.auth import CurrentUser, require_user
from storage import (
    add_open_questions,
    add_self_notes,
    create_agent_memory,
    delete_agent_memory,
    delete_conversation,
    delete_conversation_messages,
    forget_memory,
    get_agent_job,
    get_conversation,
    get_upload_digest,
    get_user_card,
    get_vibe_card,
    list_active_self_notes,
    list_agent_memories,
    list_conversations,
    list_open_questions,
    replace_agent_message_feedback,
    reset_db,
    review_agent_memory,
    save_conversation,
    save_upload_digest,
    set_user_card,
    update_vibe_card,
)

USER = "forgetting-user"
OTHER = "someone-else"
CHAT = "chat"
RUN = "agent.cognition.background.memory_run.service.analyze_background_cognition"
REBUILD = "agent.cognition.background.cards.rebuild.rebuild_user_card_text"
SMOKING = [
    {"role": "user", "content": "I smoke a pack a day"},
    {"role": "assistant", "content": "A pack a day is a lot. Want to cut down?"},
    {"role": "user", "content": "lol anyway, I adopted a dog"},
    {"role": "assistant", "content": "What is the dog called?"},
]


def _chat(messages: list[dict], chat: str = CHAT, user: str = USER, **fields) -> list[dict]:
    stored = [{"created_at": f"2026-12-20T10:{index:02d}:00+00:00", **message} for index, message in enumerate(messages)]
    save_conversation({"id": chat, "status": "active", "messages": stored, **fields}, user)
    return stored


def _memory(key: str, statement: str, index: int = 0, *, chat: str = CHAT, user: str = USER, **fields) -> str:
    return create_agent_memory(
        {
            "user_id": user,
            "kind": "semantic",
            "purposes": ["profile"],
            "key": key,
            "value": statement,
            "statement": statement,
            "confidence": 0.9,
            "importance": 0.8,
            "evidence": [{"conversation_id": chat, "message_index": index, "exact_quote": statement, "observed_at": "2026-12-20T10:00:00+00:00"}],
            **fields,
        }
    )["id"]


def _add(key: str, statement: str, index: int) -> dict:
    return {
        "operation": "add", "memory_kind": "semantic", "purposes": ["profile"], "key": key, "value": statement, "statement": statement,
        "sensitivity": "standard", "confidence": 0.9, "importance": 0.5, "evidence_message_indexes": [index],
    }


def _answer(*operations: dict, **parts) -> dict:
    return {
        "decision": "propose" if operations else "no_change",
        "operations": list(operations),
        "thread_operation": {"operation": "none"},
        "handoff": {"summary": "", "active_people": [], "active_topics": [], "unresolved_references": []},
        **parts,
    }


def _active(user: str = USER) -> list[str]:
    return sorted(memory["statement"] for memory in list_agent_memories(user) if memory["status"] == "active")


class ForgettingTest(unittest.IsolatedAsyncioTestCase):
    def setUp(self) -> None:
        reset_db()
        env = patch.dict(os.environ, {"AGENT_PIPELINE_VERSION": "v3", "MEMORY_EMBEDDING_MODEL": "off", "MEMORY_BACKGROUND_V2_ENABLED": "true"})
        env.start()
        self.addCleanup(env.stop)

    async def _run(self, answer, chat: str = CHAT) -> dict:
        """One background run on the stored chat. `answer` is what the model writes, or a function
        of what it was shown (which can change things while it "thinks")."""
        self.shown: list[dict] = []

        async def model(prompt: str, **_: object) -> dict:
            self.shown.append(json.loads(prompt))
            return answer(self.shown[-1]) if callable(answer) else answer

        with patch(RUN, side_effect=model):
            return await run_background_cognition(chat, USER, get_conversation(chat, USER)["messages"])

    def _shown_text(self) -> str:
        return json.dumps([shown["messages"] for shown in self.shown], ensure_ascii=False)

    # 1. The card.
    def test_every_way_to_forget_takes_the_fact_out_of_the_card(self) -> None:
        ways = {
            "delete the memory": lambda memory: forget_memory(memory, USER),
            "say it is not true": lambda memory: review_agent_memory(memory, USER, "disagree"),
            "delete the message": lambda _: delete_conversation_messages(USER, CHAT, [0]),
            "delete the chat": lambda _: delete_conversation(CHAT, USER),
        }
        for way, forget in ways.items():
            with self.subTest(way):
                reset_db()
                _chat(SMOKING)
                memory = _memory("smoking", "Smokes daily.")
                set_user_card(USER, "Smokes daily.", rebuilt=True)
                forget(memory)
                self.assertEqual(user_card_sources(USER), [])
                self.assertEqual(_active(), [])

    def test_the_routes_queue_a_new_card_and_a_new_reading(self) -> None:
        app.dependency_overrides[require_user] = lambda: CurrentUser(id=USER, email="f@example.com", display_name="F")
        self.addCleanup(app.dependency_overrides.clear)
        client = TestClient(app)
        requests = {
            "delete": lambda memory: client.delete(f"/api/me/memories/{memory}"),
            "reject": lambda memory: client.post(f"/api/me/memories/{memory}/review", json={"rating": "disagree"}),
            "switch off": lambda memory: client.patch(f"/api/me/memories/{memory}/permissions", json={"allowed_uses": ["matching"]}),
            "delete message": lambda _: client.post(f"/api/agent/conversations/{CHAT}/messages/delete", json={"message_indexes": [0]}),
            "delete chat": lambda _: client.delete(f"/api/agent/conversations/{CHAT}"),
        }
        for name, request in requests.items():
            with self.subTest(name):
                reset_db()
                _chat(SMOKING)
                _chat([{"role": "user", "content": "I live in Pune"}], "other")
                _memory("home", "Lives in Pune.", chat="other")
                memory = _memory("smoking", "Smokes daily.")
                set_user_card(USER, "Smokes daily.", rebuilt=True)
                self.assertEqual(request(memory).status_code, 200)
                self.assertIsNone(get_user_card(USER))
                self.assertIsNotNone(get_agent_job(f"card_rebuild:{USER}:user-card"))
                self.assertEqual(get_agent_job(f"memory_flush:{USER}:{CHAT}") is not None, name in {"delete", "reject", "delete message"})

    def test_a_chat_nothing_was_learned_from_leaves_the_card_alone(self) -> None:
        _chat(SMOKING, "temporary", temporary=True)
        set_user_card(USER, "Lives in Pune.")
        delete_conversation("temporary", USER)
        self.assertEqual(get_user_card(USER), "Lives in Pune.")

    # 2. A card written from what was known before.
    async def test_a_rebuild_that_began_before_does_not_bring_it_back(self) -> None:
        _chat(SMOKING)
        _memory("dog", "Has a dog.", 2)
        memory = _memory("smoking", "Smokes daily.")

        async def writer(*_: object, **__: object) -> dict:
            forget_memory(memory, USER)
            return {"user_card": "Smokes daily.\nHas a dog."}

        with patch(REBUILD, side_effect=writer):
            result = await rebuild_user_card(USER)
        self.assertEqual(result["status"], "card_changed")
        self.assertIsNone(get_user_card(USER))
        self.assertIsNotNone(get_agent_job(f"card_rebuild:{USER}:user-card"))

    async def test_a_rebuild_never_writes_over_a_run_and_waits_for_one(self) -> None:
        _chat([{"role": "user", "content": "I moved to Mumbai"}])
        _memory("home", "Lives in Pune.")
        set_user_card(USER, "Lives in Pune.")

        async def writer(*_: object, **__: object) -> dict:
            self.during = await self._run(_answer(user_card="Lives in Mumbai."))
            return {"user_card": "Lives in Pune."}

        with patch(REBUILD, side_effect=writer):
            await rebuild_user_card(USER)
        self.assertEqual(self.during["status"], "already_processing")

    async def test_a_run_on_another_chat_does_not_bring_the_card_line_back(self) -> None:
        _chat(SMOKING)
        _chat([{"role": "user", "content": "I started running this week"}], "second")
        memory = _memory("smoking", "Smokes daily.")

        def model(_: dict) -> dict:
            forget_memory(memory, USER)
            return _answer(_add("running", "Runs.", 0), user_card="Smokes daily.\nRuns.")

        await self._run(model, "second")
        self.assertEqual(_active(), ["Runs."])
        self.assertIsNone(get_user_card(USER))

    # 3. A message deleted while the model reads it.
    async def test_a_message_deleted_during_the_run_leaves_nothing(self) -> None:
        for already_read in (False, True):
            with self.subTest(already_read=already_read):
                reset_db()
                first = [{"role": "user", "content": "hello there my friend"}, {"role": "assistant", "content": "hey"}]
                _chat(first)
                if already_read:
                    await self._run(_answer())
                _chat([*first, {"role": "user", "content": "I am in therapy since May"}, {"role": "assistant", "content": "Good on you."}])

                def model(_: dict) -> dict:
                    delete_conversation_messages(USER, CHAT, [2])
                    return _answer(
                        _add("therapy", "Is in therapy since May.", 2),
                        user_card="In therapy since May.",
                        self_notes=[{"operation": "add", "kind": "promise", "text": "Ask how therapy goes.", "message_index": 3}],
                        open_questions=[{"operation": "add", "text": "How is therapy?", "message_index": 2, "about_memory_ids": []}],
                    )

                result = await self._run(model)
                self.assertEqual(result["status"], "chat_changed")
                self.assertEqual((_active(), get_user_card(USER)), ([], None))
                self.assertEqual((list_active_self_notes(USER), list_open_questions(USER)), ([], []))

    async def test_a_message_deleted_after_the_memories_were_saved_leaves_nothing(self) -> None:
        _chat([{"role": "user", "content": "I am in therapy since May"}, {"role": "assistant", "content": "Good on you."}])
        lines = {"humor": {"line": "Jokes about therapy.", "evidence_message_indexes": [0]}}

        async def verify(updates: dict, *_: object, **__: object) -> dict:
            delete_conversation_messages(USER, CHAT, [0])  # the last model call of a run
            return updates

        answer = _answer(
            _add("therapy", "Is in therapy since May.", 0),
            self_notes=[{"operation": "add", "kind": "promise", "text": "Ask how therapy goes.", "message_index": 1}],
            vibe=lines,
        )
        updates = {"humor": {"text": "Jokes about therapy.", "evidence": [{"conversation_id": CHAT, "message_index": 0}]}}
        with (
            patch("agent.cognition.background.memory_run.coordination.validate_vibe_updates", return_value=updates),
            patch("agent.cognition.background.memory_run.apply.verify_vibe_updates", side_effect=verify),
        ):
            result = await self._run(answer)
        self.assertEqual(result["status"], "chat_changed")
        self.assertEqual((_active(), get_user_card(USER)), ([], None))
        self.assertEqual((list_active_self_notes(USER), get_vibe_card(USER)["areas"]), ([], {}))

    async def test_a_memory_deleted_during_the_run_is_not_saved_again_by_it(self) -> None:
        _chat(SMOKING)
        memory = _memory("smoking", "Smokes daily.")

        def model(_: dict) -> dict:
            forget_memory(memory, USER)
            return _answer(_add("habit", "Smokes a pack a day.", 0))

        self.assertEqual((await self._run(model))["status"], "chat_changed")
        self.assertEqual(_active(), [])

    async def test_a_delete_between_the_last_check_and_a_write_is_cleaned_up(self) -> None:
        _chat([{"role": "user", "content": "I am in therapy since May"}, {"role": "assistant", "content": "Good on you."}])

        def late(batch, changes) -> None:
            delete_conversation_messages(USER, CHAT, [0])
            apply_self_notes(batch, changes)

        with patch("agent.cognition.background.memory_run.service.apply_self_notes", side_effect=late):
            await self._run(_answer(self_notes=[{"operation": "add", "kind": "promise", "text": "Ask how therapy goes.", "message_index": 1}]))
        self.assertEqual(list_active_self_notes(USER), [])

    async def test_a_run_cannot_mark_a_chat_read_that_was_set_to_be_read_again(self) -> None:
        _chat(SMOKING)
        await self._run(_answer())
        # An old message goes, one this run does not look at.
        with patch.dict(os.environ, {"MEMORY_BACKGROUND_V2_CONTEXT_OVERLAP": "0"}):
            _chat([*SMOKING, {"role": "user", "content": "I live in Pune"}])

            def model(_: dict) -> dict:
                delete_conversation_messages(USER, CHAT, [0])
                return _answer(_add("home", "Lives in Pune.", 4))

            await self._run(model)
        self.assertEqual(get_processing_state(CHAT, USER).processed_through_message_index, -1)

    async def test_a_changed_chat_is_read_again_and_is_not_a_failure(self) -> None:
        _chat([{"role": "user", "content": "I am in therapy since May"}, {"role": "user", "content": "I live in Pune now"}])

        def model(_: dict) -> dict:
            delete_conversation_messages(USER, CHAT, [0])
            return _answer(_add("therapy", "Is in therapy.", 0), _add("home", "Lives in Pune.", 1))

        with patch(RUN, side_effect=lambda prompt, **_: model({})):
            result = await run_memory_flush_job({"conversation_id": CHAT, "user_id": USER})
        self.assertEqual(result["status"], "chat_changed")
        self.assertIsNotNone(get_agent_job(f"memory_flush:{USER}:{CHAT}"))
        # The rest was never learned, so the next run still does.
        await self._run(_answer(_add("home", "Lives in Pune.", 1)))
        self.assertEqual(_active(), ["Lives in Pune."])

    async def test_a_chat_deleted_during_the_run_leaves_nothing(self) -> None:
        _chat(SMOKING)

        def model(_: dict) -> dict:
            delete_conversation(CHAT, USER)
            return _answer(_add("smoking", "Smokes daily.", 0), user_card="Smokes daily.")

        self.assertEqual((await self._run(model))["status"], "conversation_unavailable")
        self.assertEqual((_active(), get_user_card(USER)), ([], None))

    # 4. It does not come back.
    async def test_a_forgotten_memory_does_not_return_when_another_message_is_deleted(self) -> None:
        def after(memory: str, way: str) -> None:
            if way == "delete":
                forget_memory(memory, USER)
            elif way == "reject":
                review_agent_memory(memory, USER, "disagree")
            else:  # deleted before messages were marked
                delete_agent_memory(memory, USER)

        for way in ("delete", "reject", "no mark"):
            with self.subTest(way):
                reset_db()
                _chat(SMOKING)
                await self._run(_answer(_add("smoking", "Smokes daily.", 0)))
                after(list_agent_memories(USER)[0]["id"], way)
                delete_conversation_messages(USER, CHAT, [3])
                await self._run(_answer(_add("smoking2", "Smokes a pack a day.", 0), user_card="Smokes a pack a day."))
                self.assertEqual((_active(), get_user_card(USER)), ([], None))
                if way != "no mark":
                    self.assertNotIn("pack a day", self._shown_text())

    # 5. The summary is written again, and unread messages are still learned from.
    async def test_the_chat_is_read_again_for_its_summary_and_new_messages_still_count(self) -> None:
        _chat(SMOKING)
        await self._run(_answer(_add("dog", "Has a dog.", 2)))
        forget_memory(_memory("smoking", "Smokes daily."), USER)
        _chat([*get_conversation(CHAT, USER)["messages"], {"role": "user", "content": "I live in Pune"}])

        handoff = {"summary": "", "active_people": [], "active_topics": [], "unresolved_references": [], "conversation_summary": "They adopted a dog."}
        await self._run({**_answer(_add("pet", "Owns a dog.", 2)), "handoff": handoff})
        self.assertEqual(get_processing_state(CHAT, USER).handoff.conversation_summary, "They adopted a dog.")
        self.assertEqual(_active(), ["Has a dog."])  # read again, not learned again
        self.assertFalse(any(message["evidence_eligible"] for message in self.shown[0]["messages"]))

        await self._run(_answer(_add("home", "Lives in Pune.", 4)))
        self.assertEqual(_active(), ["Has a dog.", "Lives in Pune."])
        self.assertEqual(get_processing_state(CHAT, USER).processed_through_message_index, 4)

    async def test_a_chat_with_only_forgotten_messages_does_not_get_stuck(self) -> None:
        _chat(SMOKING[:2])
        await self._run(_answer(_add("smoking", "Smokes daily.", 0)))
        forget_memory(list_agent_memories(USER)[0]["id"], USER)
        _chat([*get_conversation(CHAT, USER)["messages"], {"role": "user", "content": "I live in Pune"}])
        await self._run(_answer(_add("home", "Lives in Pune.", 2)))
        self.assertEqual(_active(), ["Lives in Pune."])

    # 6. What came from those messages goes; the rest stays.
    def test_what_came_from_the_same_messages_goes_and_other_memories_stay(self) -> None:
        _chat(SMOKING)
        home = _memory("home", "Lives in Pune.", 0)
        smoking = _memory("smoking", "Smokes daily.", 0)
        _chat([{"role": "assistant", "content": "Later chat."}] * 8, "elsewhere")
        add_open_questions(USER, "elsewhere", [{"id": "q", "text": "Still smoking?", "message_index": 7, "about_memory_ids": [smoking]}])
        add_self_notes(USER, CHAT, [
            {"id": "from-reply", "kind": "promise", "text": "Ask about cutting down.", "message_index": 1},
            {"id": "kept", "kind": "promise", "text": "Ask the dog's name.", "message_index": 3},
        ])
        update_vibe_card(USER, {"humor": {"text": "Jokes about smoking.", "evidence": [{"conversation_id": CHAT, "message_index": 0}]}})

        self.assertEqual(forget_memory(smoking, USER), [CHAT])

        self.assertEqual([memory["id"] for memory in list_agent_memories(USER)], [home])
        self.assertEqual(list_open_questions(USER), [])
        self.assertEqual([note["id"] for note in list_active_self_notes(USER)], ["kept"])
        self.assertEqual(get_vibe_card(USER)["areas"], {})
        messages = get_conversation(CHAT, USER)["messages"]
        self.assertEqual([message["content"] for message in messages], [message["content"] for message in SMOKING])  # the chat is untouched
        self.assertEqual([bool(message.get("forgotten_at")) for message in messages], [True, True, False, False])
        # Nothing that learns from or searches old chats reads them.
        self.assertEqual([item["message_index"] for item in own_messages(list_conversations(USER))], [2])
        self.assertNotIn("pack a day", json.dumps(load_chats(USER)[CHAT]["messages"]))

    def test_a_rejected_memory_stays_in_the_list_with_its_words(self) -> None:
        _chat(SMOKING)
        memory = _memory("smoking", "Smokes daily.")
        review_agent_memory(memory, USER, "disagree")
        stored = list_agent_memories(USER)[0]
        self.assertEqual((stored["status"], len(stored["evidence"])), ("retracted", 1))

    # 7. Memories made outside the background run.
    def test_a_how_to_talk_memory_is_not_saved_again_from_the_same_message(self) -> None:
        ask = "please stop sending emojis"
        _chat([{"role": "user", "content": ask}, {"role": "assistant", "content": "ok"}, {"role": "user", "content": "so what now"}])

        def next_turn() -> list[str]:
            return save_talk_requests(USER, CHAT, get_conversation(CHAT, USER)["messages"][:2], "so what now", [("Do not send emojis.", ask)])

        first = next_turn()
        self.assertEqual(len(first), 1)
        forget_memory(first[0], USER)
        self.assertEqual(next_turn(), [])

    def test_a_rejected_rating_memory_is_not_made_again_from_the_same_ratings(self) -> None:
        _chat(SMOKING)
        for index in (1, 3):
            replace_agent_message_feedback(
                {"id": f"f{index}", "user_id": USER, "conversation_id": CHAT, "message_index": index, "rating": "bad", "metadata": {"reasons": ["too_much"]}}
            )
        self.assertEqual(sync_rating_memories(USER)["added"], ["too_much"])
        review_agent_memory(list_agent_memories(USER)[0]["id"], USER, "disagree")
        self.assertEqual(sync_rating_memories(USER)["added"], [])

    # 8. Uploads.
    async def test_an_upload_is_read_again_for_its_digest_only(self) -> None:
        _chat(
            [{"role": "user", "content": "I smoke a pack a day"}, {"role": "other", "speaker": "Riya", "content": "stop it"}, {"role": "user", "content": "we go to Goa in May"}],
            import_source_id="upload",
        )
        save_upload_digest("upload", USER, CHAT, "Riya", {"summary": "They smoke.", "index_line": "smoking", "chat_with": "Riya"})
        parts: list[str] = []

        async def part(text: str, **_: object) -> dict:
            parts.append(text)
            return {"memories": [], "threads": []}

        read = "agent.cognition.background.uploads.read."
        with (
            patch(read + "analyze_upload_part", side_effect=part),
            patch(read + "analyze_upload_merge", AsyncMock(return_value={"summary": "A trip."})),
            patch(read + "build_person_card", AsyncMock(return_value={})),
            patch(read + "RETRY_WAITS", (0.0, 0.0)),
        ):
            await run_memory_flush_job({"conversation_id": CHAT, "user_id": USER})
            smoking = _memory("smoking", "Smokes daily.")
            save_upload_digest("upload", USER, CHAT, "Riya", {"summary": "They smoke.", "index_line": "smoking", "chat_with": "Riya"})
            forget_memory(smoking, USER)
            self.assertEqual(get_upload_digest("upload", USER), {"chat_with": "Riya"})
            parts.clear()
            with patch(read + "merged_memories", return_value=()) as learned:
                await run_memory_flush_job({"conversation_id": CHAT, "user_id": USER})
        learned.assert_not_called()
        self.assertTrue(parts)
        self.assertNotIn("pack a day", " ".join(parts))
        self.assertIn("Goa", " ".join(parts))
        self.assertIn("threads", get_upload_digest("upload", USER))

    # 9. Only your own.
    def test_nobody_forgets_for_someone_else(self) -> None:
        _chat(SMOKING)
        memory = _memory("smoking", "Smokes daily.")
        set_user_card(USER, "Smokes daily.")
        self.assertIsNone(forget_memory(memory, OTHER))
        self.assertIsNone(review_agent_memory(memory, OTHER, "disagree"))
        self.assertEqual((_active(), get_user_card(USER)), (["Smokes daily."], "Smokes daily."))
        self.assertFalse(any(message.get("forgotten_at") for message in get_conversation(CHAT, USER)["messages"]))


if __name__ == "__main__":
    unittest.main()
