"""Something is forgotten while a background step is still writing about it: it stays forgotten.

Each step reads the chat, waits seconds for a model, then saves. See docs/specs/2026-12-22-forgetting.md.
"""

from __future__ import annotations

import json
import os
import unittest
from unittest.mock import AsyncMock, patch

from sqlalchemy import select

from agent.cognition.background.cards.rebuild import rebuild_user_card
from agent.cognition.background.idle import run_memory_flush_job
from agent.cognition.background.memory_run.inputs import existing_memory_context
from agent.cognition.background.memory_run.service import run_background_cognition
from agent.cognition.background.uploads import chat_read
from agent.jobs.worker import _job_handlers
from agent.matching.notes import NOTE_KINDS, NOTES_VERSION, add_upload_to_notes, rebuild_match_notes
from agent.memory_engine.processing.service import get_processing_state
from agent.memory_engine.search import chat_index
from agent.providers.extraction import service as extraction
from agent.providers.shared.errors import NoReadableAnswerError
from security.encryption import decrypt_json
from storage import (
    delete_conversation,
    delete_conversation_messages,
    forget_memory,
    get_agent_job,
    get_conversation,
    get_match_notes,
    get_upload_digest,
    get_user_card,
    get_vibe_card,
    list_agent_memories,
    reset_db,
    review_agent_memory,
    save_upload_digest,
    set_match_notes,
    set_user_card,
    update_agent_memory_allowed_uses,
    update_vibe_card,
)
from storage.conversations import delete_import_conversations
from storage.database import ENGINE
from storage.forgetting import FORGET_PROOF_JOB
from storage.schema import chat_chunk_embeddings, memory_operation_applications
from storage.upload_digests import CHAT_READ_KEY, delete_upload_digest, set_upload_digest_part
from storage.user_deletion import clear_omi_data, delete_user_private_data
from tests.test_forgetting import CHAT, REBUILD, RUN, SMOKING, USER, _add, _answer, _chat, _memory

UPLOAD = [
    {"role": "user", "content": "I smoke a pack a day"},
    {"role": "other", "speaker": "Riya", "content": "stop it"},
    {"role": "user", "content": "we go to Goa in May"},
]
KIND = next(iter(NOTE_KINDS))
WRITE_NOTES = "agent.providers.write_match_notes"


class ForgottenMeanwhileTest(unittest.IsolatedAsyncioTestCase):
    def setUp(self) -> None:
        reset_db()
        env = patch.dict(os.environ, {"AGENT_PIPELINE_VERSION": "v3", "MEMORY_EMBEDDING_MODEL": "off", "MEMORY_BACKGROUND_V2_ENABLED": "true"})
        env.start()
        self.addCleanup(env.stop)

    async def _run(self, answer, chat: str = CHAT) -> dict:
        async def model(prompt: str, **_: object) -> dict:
            return answer(json.loads(prompt)) if callable(answer) else answer

        with patch(RUN, side_effect=model):
            return await run_background_cognition(chat, USER, get_conversation(chat, USER)["messages"])

    # Match notes.
    async def test_match_notes_written_meanwhile_are_not_saved(self) -> None:
        for how in ("message", "memory"):
            with self.subTest(how):
                reset_db()
                _chat([{"role": "user", "content": f"I smoke a pack a day {n}"} for n in range(10)])
                memory = _memory("smoking", "Smokes daily.")

                async def write(text: str, **_: object) -> dict:
                    if how == "message":
                        delete_conversation_messages(USER, CHAT, [0])
                    else:
                        forget_memory(memory, USER)
                    return {"notes": [{"kind": KIND, "text": "Smokes a pack a day", "from": [1, 2]}]}

                with patch(WRITE_NOTES, side_effect=write):
                    result = await rebuild_match_notes(USER, force=True)
                self.assertEqual(result["status"], "chat_changed")
                self.assertIsNone(get_match_notes(USER))
                # The messages count as unread, so the next build reads what is left.
                with patch(WRITE_NOTES, AsyncMock(return_value={"notes": [{"kind": KIND, "text": "Talks a lot.", "from": [2]}]})) as again:
                    self.assertEqual((await rebuild_match_notes(USER, force=True))["status"], "rebuilt")
                self.assertNotIn("pack a day 0", again.await_args.args[0])

    async def test_an_old_note_whose_proof_went_meanwhile_does_not_return(self) -> None:
        _chat([{"role": "user", "content": "I smoke"}], "old")
        _chat([{"role": "user", "content": f"line {n}"} for n in range(10)])
        note = {"id": "n1", "kind": KIND, "text": "Smokes.", "evidence": [{"conversation_id": "old", "message_index": 0}]}
        set_match_notes(USER, {"version": NOTES_VERSION, "notes": [note], "covered_upto": "2026-12-20T10:00:00+00:00", "messages_seen": 1})

        async def write(text: str, **_: object) -> dict:
            delete_conversation("old", USER)
            return {"notes": [{"kind": KIND, "text": "Smokes a lot.", "keeps": "n1", "from": [1]}]}

        with patch(WRITE_NOTES, side_effect=write):
            await rebuild_match_notes(USER, force=True)
        self.assertEqual(get_match_notes(USER)["notes"], [])

    async def test_an_upload_changed_while_it_is_read_into_the_notes_is_read_again(self) -> None:
        _chat([{"role": "user", "content": f"I smoke a pack a day {n}"} for n in range(10)], import_source_id="upload")
        shown: list[str] = []

        async def write(text: str, **_: object) -> dict:
            shown.append(text)
            if len(shown) == 1:
                delete_conversation_messages(USER, CHAT, [0])
            return {"notes": [{"kind": KIND, "text": "Smokes.", "from": [1]}]}

        with patch(WRITE_NOTES, side_effect=write):
            self.assertEqual((await add_upload_to_notes(USER, "upload"))["status"], "rebuilt")
        self.assertEqual([("pack a day 0" in text) for text in shown], [True, False])
        self.assertEqual(get_match_notes(USER)["notes"][0]["evidence"][0]["message_index"], 1)

    # The card.
    async def test_a_first_card_is_not_left_behind_when_everything_is_cleared(self) -> None:
        for clear in (clear_omi_data, delete_user_private_data):
            with self.subTest(clear.__name__):
                reset_db()
                _chat(SMOKING)
                _memory("smoking", "Smokes daily.")

                async def write(*_: object, **__: object) -> dict:
                    clear(USER)
                    return {"user_card": "Smokes daily."}

                with patch(REBUILD, side_effect=write):
                    await rebuild_user_card(USER)
                self.assertIsNone(get_user_card(USER))

    async def test_a_chat_deleted_in_its_first_run_is_out_of_the_card(self) -> None:
        _chat([{"role": "user", "content": "I am in therapy since May"}])
        set_user_card(USER, "Lives in Pune.\nIn therapy since May.")
        delete_conversation(CHAT, USER)
        self.assertIsNone(get_user_card(USER))

    async def test_a_memory_kept_out_of_chats_does_not_return_to_the_card(self) -> None:
        for how in ("switched off", "rejected"):
            with self.subTest(how):
                reset_db()
                _chat(SMOKING)
                memory = _memory("smoking", "Smokes daily.")
                if how == "rejected":
                    review_agent_memory(memory, USER, "disagree")
                else:
                    update_agent_memory_allowed_uses(memory, USER, ["matching"])
                _chat([{"role": "user", "content": "I started running, no more smoke breaks"}], "second")
                await self._run(_answer(user_card="Smokes daily.\nRuns every morning."), "second")
                self.assertEqual(get_user_card(USER), "Runs every morning.")

    async def test_a_corrected_fact_keeps_its_card_line(self) -> None:
        _chat([{"role": "user", "content": "I work as a designer at Google"}, {"role": "user", "content": "sorry, at Meta"}])
        wrong = _memory("work", "Works as a designer at Google.")
        review_agent_memory(wrong, USER, "disagree")
        _memory("work.now", "Works as a designer at Meta.", 1)
        _chat([{"role": "user", "content": "I got a cat"}], "second")
        await self._run(_answer(user_card="Works as a designer at Google.\nWorks as a designer at Meta.\nHas a cat."), "second")
        self.assertEqual(get_user_card(USER), "Works as a designer at Meta.\nHas a cat.")

    async def test_the_card_writers_are_told_what_to_keep_off(self) -> None:
        _chat(SMOKING)
        update_agent_memory_allowed_uses(_memory("smoking", "Smokes daily."), USER, ["matching"])
        _memory("dog", "Has a dog.", 2)
        shown = {memory["statement"]: memory.get("keep_off_card") for memory in existing_memory_context(USER, 3, "smoke dog")}
        self.assertEqual(shown, {"Smokes daily.": True, "Has a dog.": None})

    # Uploads.
    async def test_an_upload_does_not_put_a_switched_off_memory_on_the_card(self) -> None:
        _chat(SMOKING, "first")
        update_agent_memory_allowed_uses(_memory("smoking", "Smokes daily.", chat="first"), USER, ["matching"])
        _chat(UPLOAD, import_source_id="upload")
        merged: list[dict] = []

        async def merge(text: str, **_: object) -> dict:
            merged.append(json.loads(text))
            return {"summary": "A trip.", "user_card": "Smokes daily.\nGoes to Goa in May."}

        read = "agent.cognition.background.uploads.read."
        part = {"memories": [], "threads": [{"title": "Goa trip", "summary": "They plan Goa.", "lines": [2]}], "about_other": [], "plans": [{"what": "Goa in May", "lines": [2]}]}
        with (
            patch(read + "analyze_upload_part", AsyncMock(return_value=part)),
            patch(read + "analyze_upload_merge", side_effect=merge),
            patch(read + "build_person_card", AsyncMock(return_value={})),
            patch(read + "RETRY_WAITS", (0.0, 0.0)),
        ):
            await run_memory_flush_job({"conversation_id": CHAT, "user_id": USER})
        self.assertTrue(merged[0]["existing_memories"][0]["keep_off_card"])
        self.assertEqual(get_user_card(USER), "Goes to Goa in May.")

    async def test_an_upload_deleted_while_it_is_read_leaves_no_digest(self) -> None:
        _chat(UPLOAD, import_source_id="upload")

        async def person(*_: object, **__: object) -> dict:
            self._delete_upload()
            return {"facts": ["Riya is ill"]}

        read = "agent.cognition.background.uploads.read."
        with (
            patch(read + "analyze_upload_part", AsyncMock(return_value={"memories": [], "threads": []})),
            patch(read + "analyze_upload_merge", AsyncMock(return_value={"summary": "A trip."})),
            patch(read + "build_person_card", side_effect=person),
            patch(read + "RETRY_WAITS", (0.0, 0.0)),
        ):
            await run_memory_flush_job({"conversation_id": CHAT, "user_id": USER})
        self.assertIsNone(get_upload_digest("upload", USER))

    async def test_a_chat_read_made_meanwhile_is_not_kept(self) -> None:
        for how, change in {"upload": self._delete_upload, "message": lambda: delete_conversation_messages(USER, CHAT, [0])}.items():
            with self.subTest(how):
                reset_db()
                _chat(UPLOAD, import_source_id="upload")

                async def build(*_: object, **__: object) -> dict:
                    change()
                    return {"state": "ready", "version": chat_read.READ_VERSION, "them": "Riya", "roast": "A pack a day."}

                with patch.object(chat_read, "build_chat_read", side_effect=build):
                    self.assertEqual((await chat_read.make_stored_read(USER, "upload"))["state"], "no_chat")
                self.assertNotIn("pack", json.dumps(get_upload_digest("upload", USER)))

    async def test_the_read_of_an_upload_goes_with_what_it_quotes(self) -> None:
        _chat(UPLOAD, import_source_id="upload")
        memory = _memory("smoking", "Smokes daily.")
        save_upload_digest("upload", USER, CHAT, "Riya", {"chat_with": "Riya"})
        set_upload_digest_part("upload", USER, CHAT, "Riya", CHAT_READ_KEY, {"state": "ready", "first_message": "I smoke a pack a day"})
        forget_memory(memory, USER)
        self.assertEqual(get_upload_digest("upload", USER), {"chat_with": "Riya"})

    def _delete_upload(self) -> None:
        delete_import_conversations(USER, "upload")
        delete_upload_digest("upload", USER)

    # Search.
    async def test_no_vector_is_saved_for_a_chat_that_changed(self) -> None:
        for how, change in {"message": lambda: delete_conversation_messages(USER, CHAT, [0, 1]), "chat": lambda: delete_conversation(CHAT, USER)}.items():
            with self.subTest(how):
                reset_db()
                _chat(SMOKING[:2])

                async def embed(**kwargs) -> list[list[float]]:
                    change()
                    return [[0.1, 0.2] for _ in kwargs["inputs"]]

                with patch.object(chat_index, "embedding_target", return_value=("p", "m")), patch.object(chat_index, "provider_embeddings", side_effect=embed):
                    self.assertEqual(await chat_index.index_chat(USER, CHAT), 0)
                with ENGINE.begin() as connection:
                    self.assertEqual(connection.execute(select(chat_chunk_embeddings.c.id)).all(), [])

    # What is left elsewhere.
    async def test_the_log_of_another_chat_loses_the_text_too(self) -> None:
        _chat([{"role": "user", "content": "I live in Pune"}])
        await self._run(_answer(_add("home", "Lives in Pune.", 0)))
        [home] = list_agent_memories(USER)
        _chat([{"role": "user", "content": "I moved to Mumbai now"}], "second")
        await self._run(_answer({**_add("home", "Lives in Mumbai.", 0), "operation": "supersede", "target_memory_id": home["id"]}), "second")
        delete_conversation_messages(USER, CHAT, [0])
        with ENGINE.begin() as connection:
            rows = connection.execute(select(memory_operation_applications)).mappings().all()
        logged = json.dumps([[decrypt_json(USER, row["before_json"]), decrypt_json(USER, row["operation_json"])] for row in rows], default=str)
        self.assertNotIn("Pune", logged)

    async def test_proof_that_could_not_be_dropped_is_dropped_by_a_job(self) -> None:
        for how, forget in {"message": lambda: delete_conversation_messages(USER, CHAT, [0]), "chat": lambda: delete_conversation(CHAT, USER)}.items():
            with self.subTest(how):
                reset_db()
                _chat(SMOKING)
                update_vibe_card(USER, {"humor": {"text": "Jokes about smoking.", "evidence": [{"conversation_id": CHAT, "message_index": 0}]}})
                with patch("storage.vibe_cards.drop_vibe_proof_from_conversation", side_effect=RuntimeError("busy")):
                    self.assertTrue(forget())
                self.assertIn("humor", get_vibe_card(USER)["areas"])
                job = get_agent_job(f"{FORGET_PROOF_JOB}:{USER}:{CHAT}")
                await _job_handlers()[FORGET_PROOF_JOB](job)
                self.assertNotIn("humor", get_vibe_card(USER)["areas"])

    async def test_rejecting_twice_forgets_once(self) -> None:
        _chat(SMOKING)
        memory = _memory("smoking", "Smokes daily.")
        review_agent_memory(memory, USER, "disagree")
        await self._run(_answer(user_card="Has a dog."))
        read = get_processing_state(CHAT, USER).processed_through_message_index
        self.assertIsNotNone(review_agent_memory(memory, USER, "disagree"))
        self.assertEqual(get_processing_state(CHAT, USER).processed_through_message_index, read)
        self.assertEqual(get_user_card(USER), "Has a dog.")

    async def test_an_unreadable_answer_is_no_answer_while_another_model_is_down(self) -> None:
        unreadable = NoReadableAnswerError("not json")
        for answers, raises in (
            ([TimeoutError(), {}], NoReadableAnswerError),
            ([{}, TimeoutError()], NoReadableAnswerError),
            ([unreadable, TimeoutError()], NoReadableAnswerError),
            ([TimeoutError(), TimeoutError()], TimeoutError),
            ([{}, unreadable], None),
            ([TimeoutError(), {"from_user": []}], None),
        ):
            with self.subTest(str(answers)), patch.object(extraction, "_upload_call", side_effect=answers), patch.object(extraction, "request_check_models", return_value=["a", "b"]):
                if raises:
                    with self.assertRaises(raises):
                        await extraction.check_memory_source("{}", conversation_id=CHAT)
                else:
                    self.assertIsInstance(await extraction.check_memory_source("{}", conversation_id=CHAT), dict)

    async def test_a_batch_is_not_stuck_behind_one_check_model_that_stays_down(self) -> None:
        _chat([{"role": "user", "content": "meri behen Nagpur mein rehti hai"}, {"role": "assistant", "content": "Your sister lives in Nagpur, works as a doctor, lovely"}])
        doubtful = _answer(_add("sister", "Sister lives in Nagpur, works as a doctor", 0))
        for error, cursor in ((TimeoutError(), None), (NoReadableAnswerError("x"), 1)):
            with self.subTest(type(error).__name__), patch("agent.providers.check_memory_source", AsyncMock(side_effect=error)):
                for _ in range(3):
                    await self._run(doubtful)
                state = get_processing_state(CHAT, USER)
                self.assertEqual(state.processed_through_message_index if state and state.processed_through_message_index >= 0 else None, cursor)


if __name__ == "__main__":
    unittest.main()
