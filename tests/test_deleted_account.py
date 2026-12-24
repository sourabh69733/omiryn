"""Late work saves nothing for an account that is deleted, and nothing made from chats that were
cleared (docs/specs/2026-12-22-forgetting.md, checks 18 and 19). SQLite has no row locks, so a delete
that overlaps a save is run here at the moment the save would have waited for it."""

from __future__ import annotations

import asyncio
import os
import unittest
from collections.abc import Callable
from unittest.mock import AsyncMock, patch

from sqlalchemy import event, func, or_, select
from sqlalchemy.sql import Delete, Insert, Select

from agent.cognition.background.cards.rebuild import CARD_REBUILD_JOB, rebuild_user_card, run_card_rebuild_job
from agent.cognition.background.idle import rebuild_after_forgetting
from agent.cognition.background.vibe.backfill import recheck_user_vibe
from agent.jobs.queue import schedule_job
from agent.matching.pick_job import start_pick
from agent.matching.style import rebuild_user_style
from agent.memory_engine.memories.vibe import PRIVATE_AREA_IDS
from agent.shared.vibe import VIBE_AREAS
from api.routes.vibe import get_intro
from security.auth import CurrentUser
from storage import (
    add_open_questions,
    add_self_notes,
    clear_omi_data,
    create_match_pool,
    delete_conversation,
    delete_user_private_data,
    get_match_notes,
    get_user_card,
    get_user_style,
    get_vibe_card,
    join_match_pool,
    live_conversations_everywhere,
    match_notes,
    refresh_live,
    reset_db,
    save_agent_context_snapshot,
    save_agent_memory_embedding,
    save_agent_trace,
    save_agent_trace_step,
    save_agent_usage_event,
    save_conversation,
    save_data_point_extraction_debug,
    save_match_pair,
    save_setup_basics,
    schedule_agent_job,
    schema,
    set_user_card,
    set_vibe_intro,
    update_vibe_card,
    upsert_agent_behavior_rule,
    upsert_profile_fact,
    vibe_cards,
)
from storage.database import ENGINE
from storage.forgetting import FORGET_PROOF_JOB
from storage.match_notes import drop_match_note_proof_from_conversation, forget_upload_in_match_notes, set_match_notes
from storage.memories import ChatChangedError
from storage.memory_processing import claim_user_background_lease
from storage.user_cards import hold_account, read_user_card
from storage.vibe_cards import drop_vibe_proof_from_conversation
from agent.shared.clock import utc_now
from tests.test_forgetting import CHAT, SMOKING, USER, _chat, _memory

OTHER = "other-person"
SECOND = "another-chat"
CHATS, CARD = "agent_conversations", "agent_user_cards"
VECTOR = {"provider": "p", "model": "m", "dimensions": 2, "values": [0.1, 0.2]}


def _proof(chat: str = CHAT, index: int = 0) -> dict:
    return {"conversation_id": chat, "message_index": index, "quote": "I smoke a pack a day"}


def _notes(*chats: str) -> dict:
    return {
        "version": 1, "covered_upto": None, "messages_seen": 2, "uploads": ["up"],
        "notes": [{"id": "n1", "kind": "life", "text": "Smokes a pack a day", "evidence": [_proof(chat) for chat in chats]}],
    }


def _rows_of(user_id: str) -> list[str]:
    """Every table that still names this user."""
    with ENGINE.begin() as connection:
        left = [
            table.name for table in schema.metadata.sorted_tables
            if "user_id" in table.c and connection.execute(select(table.c.user_id).where(table.c.user_id == user_id)).first()
        ]
        pairs = schema.match_pairs
        if connection.execute(select(pairs.c.id).where(or_(pairs.c.user_a == user_id, pairs.c.user_b == user_id))).first():
            left.append(pairs.name)
    return left


def _job(user_id: str = USER, chat: str | None = CHAT) -> dict | None:
    return schedule_agent_job(kind="k", dedupe_key=f"k:{user_id}:{chat}", user_id=user_id, conversation_id=chat, run_after=utc_now(), now=utc_now())


def _usage(**event_values: object) -> None:
    save_agent_usage_event({"user_id": USER, "request_kind": "k", "provider": "p", "success": True, **event_values})


class DeletedAccountTest(unittest.TestCase):
    def setUp(self) -> None:
        env = patch.dict(os.environ, {"AGENT_PIPELINE_VERSION": "v3", "MEMORY_EMBEDDING_MODEL": "off"})
        env.start()
        self.addCleanup(env.stop)
        self._start()

    def _start(self) -> None:
        reset_db()
        save_setup_basics(USER, "Asha")
        save_setup_basics(OTHER, "Bina")
        _chat(SMOKING)
        _chat(SMOKING, SECOND)
        self.memory = _memory("smoking", "Smokes")

    def _late_saves(self) -> dict[str, Callable[[], object]]:
        fact = {"user_id": USER, "category": "life", "key": "smokes", "label": "Smokes", "value": {"detail": "yes"}, "confidence": 0.9, "source_kind": "x", "source_id": CHAT}
        rule = {"user_id": USER, "category": "tone", "key": "short", "rule_text": "Keep it short", "source_kind": "x", "source_id": CHAT}
        debug = {"user_id": USER, "source_kind": "whatsapp_import", "source_id": "up", "decision": "x", "candidate": {"fact": "Smokes"}}
        turn = {"user_id": USER, "conversation_id": CHAT}
        return {
            "style": lambda: rebuild_user_style(USER),
            "first card row": lambda: read_user_card(USER),
            "job of a chat": _job,
            "job without a chat": lambda: _job(chat=None),
            "jobs after a forget": lambda: rebuild_after_forgetting(USER, [CHAT]),
            "background lease": lambda: claim_user_background_lease(USER, CHAT, lease_seconds=60),
            "card rebuild": lambda: asyncio.run(rebuild_user_card(USER)),
            "card job": lambda: asyncio.run(run_card_rebuild_job({"user_id": USER})),
            "usage of a chat": lambda: _usage(conversation_id=CHAT),
            "usage without a chat": lambda: _usage(conversation_id=None),
            "trace": lambda: save_agent_trace({**turn, "turn_index": 1}),
            "trace step": lambda: save_agent_trace_step({**turn, "trace_id": "t", "step_index": 1, "step_name": "s"}),
            "snapshot": lambda: save_agent_context_snapshot({**turn, "message_index": 1}),
            "vibe line": lambda: update_vibe_card(USER, {"humor": {"text": "Dry", "evidence": [_proof()]}}),
            "vibe line of a run": lambda: update_vibe_card(USER, {"humor": {"text": "Dry", "evidence": [_proof()]}}, only_with_proof=True),
            "intro": lambda: set_vibe_intro(USER, {"text": "Dry humour", "chips": [], "source": "x"}),
            "pair": lambda: save_match_pair("pool", USER, OTHER, {"fit": "yes"}),
            "pair the other way": lambda: save_match_pair("pool", OTHER, USER, {"fit": "yes"}),
            "fact": lambda: upsert_profile_fact(fact),
            "rule": lambda: upsert_agent_behavior_rule(rule),
            "debug row": lambda: save_data_point_extraction_debug(debug),
        }

    def _late_saves_that_say_so(self) -> dict[str, tuple[type[Exception], Callable[[], object]]]:
        """Saves whose caller has to stop."""
        return {
            "note": (ChatChangedError, lambda: add_self_notes(USER, CHAT, [{"id": "n", "message_index": 0, "kind": "promise", "text": "Ask"}])),
            "question": (ChatChangedError, lambda: add_open_questions(USER, CHAT, [{"id": "q", "message_index": 0, "text": "Still?"}])),
            "vector": (ValueError, lambda: save_agent_memory_embedding(self.memory, USER, VECTOR)),
        }

    def test_nothing_is_saved_after_the_delete(self) -> None:
        for name, save in self._late_saves().items():
            with self.subTest(name):
                self._start()
                delete_user_private_data(USER)
                save()
                self.assertEqual(_rows_of(USER), [])
        for name, (error, save) in self._late_saves_that_say_so().items():
            with self.subTest(name):
                self._start()
                delete_user_private_data(USER)
                with self.assertRaises(error):
                    save()
                self.assertEqual(_rows_of(USER), [])

    def test_the_same_saves_work_while_the_account_is_there(self) -> None:
        """Else the test above would pass for a save that never saves."""
        saves = {**self._late_saves(), **{name: save for name, (_, save) in self._late_saves_that_say_so().items()}}
        # These end with their own lease released, or need a model to go on.
        for name in ("card rebuild", "card job"):
            saves.pop(name)
        for name, save in saves.items():
            with self.subTest(name):
                self._start()
                self.memory = _memory("dog", "Has a dog", 2) if name == "vector" else self.memory
                before = self._count()
                save()
                self.assertGreater(self._count(), before)

    def _count(self) -> int:
        with ENGINE.begin() as connection:
            return sum(connection.execute(select(func.count()).select_from(table)).scalar() or 0 for table in schema.metadata.sorted_tables)

    def test_every_save_holds_the_chat_or_the_card_before_it_writes(self) -> None:
        """What the account delete takes first too, so one of the two waits for the other."""
        saves = {**self._late_saves(), **{name: save for name, (_, save) in self._late_saves_that_say_so().items()}}
        for name in ("card rebuild", "card job", "jobs after a forget"):
            saves.pop(name)
        for name, save in saves.items():
            with self.subTest(name):
                self._start()
                taken: list[list[str]] = []

                def begin(connection, taken=taken) -> None:
                    taken.append([])

                def note(connection, statement, *_: object, taken=taken) -> None:
                    if isinstance(statement, Insert):
                        taken[-1].append(statement.table.name)
                    elif isinstance(statement, Select) and statement._for_update_arg is not None:
                        taken[-1].extend(table.name for table in statement.get_final_froms())

                event.listen(ENGINE, "begin", begin)
                event.listen(ENGINE, "before_execute", note)
                try:
                    save()
                finally:
                    event.remove(ENGINE, "before_execute", note)
                    event.remove(ENGINE, "begin", begin)
                writes = [tables for tables in taken if tables]
                self.assertTrue(writes)
                for tables in writes:
                    self.assertIn(tables[0], {CHATS, CARD}, tables)
                    if CARD in tables:
                        self.assertNotIn(CHATS, tables[tables.index(CARD):], tables)

    def test_a_user_with_a_profile_or_a_chat_is_there(self) -> None:
        for name, start in {
            "only a profile": lambda: save_setup_basics(USER, "Asha"),
            "only a chat": lambda: _chat(SMOKING),
        }.items():
            with self.subTest(name):
                reset_db()
                start()
                self.assertIsNotNone(rebuild_user_style(USER))
                self.assertIsNotNone(get_user_style(USER))
                self.assertTrue(set_user_card(USER, "Smokes.", over=read_user_card(USER)))
                self.assertEqual(get_user_card(USER), "Smokes.")
                self.assertIsNotNone(_job(chat=None))
                self.assertIsNotNone(claim_user_background_lease(USER, "x", lease_seconds=60))

    def test_a_cleared_user_still_gets_a_card_and_a_style(self) -> None:
        clear_omi_data(USER)
        self.assertEqual(rebuild_user_style(USER)["message_count"], 0)
        _chat(SMOKING)
        self.assertGreater(rebuild_user_style(USER)["message_count"], 0)
        self.assertTrue(set_user_card(USER, "Smokes.", over=read_user_card(USER)))

    def test_a_user_without_a_profile_who_deletes_their_only_chat_is_there(self) -> None:
        """Else the counts of that chat would stay, and proof that could not be dropped with it."""
        line = {"humor": {"text": "Dry", "evidence": [_proof()]}}
        for name, make in {
            "style": lambda: rebuild_user_style(USER),
            "vibe line": lambda: update_vibe_card(USER, line),
            "match notes": lambda: set_match_notes(USER, _notes(CHAT)),
        }.items():
            with self.subTest(name), patch("storage.forgetting._drop_proof", side_effect=RuntimeError("busy")):
                reset_db()
                _chat(SMOKING)
                make()
                delete_conversation(CHAT, USER)
                rebuild_after_forgetting(USER)
                with ENGINE.begin() as connection:
                    kinds = set(connection.execute(select(schema.agent_jobs.c.kind)).scalars())
                self.assertEqual(kinds, {FORGET_PROOF_JOB})
                self.assertEqual(rebuild_user_style(USER)["message_count"], 0)
                delete_user_private_data(USER)
                self.assertIsNone(rebuild_user_style(USER))
                self.assertEqual(_rows_of(USER), [])

    def test_holding_a_gone_account_leaves_no_card_row(self) -> None:
        with ENGINE.begin() as connection:
            self.assertFalse(hold_account(connection, "nobody"))
        self.assertEqual(_rows_of("nobody"), [])

    def test_a_card_read_for_a_gone_account_cannot_be_saved(self) -> None:
        delete_user_private_data(USER)
        read = read_user_card(USER)
        self.assertEqual(read.card, "")
        # They came back, with a card of their own.
        save_setup_basics(USER, "Asha")
        self.assertFalse(set_user_card(USER, "Smokes.", over=read))
        set_user_card(USER, "New here.")
        self.assertFalse(set_user_card(USER, "Smokes.", over=read))

    def test_the_card_job_of_a_gone_account_asks_no_model(self) -> None:
        delete_user_private_data(USER)
        with (
            patch("agent.cognition.background.cards.rebuild.refresh_match_notes", new_callable=AsyncMock) as notes,
            patch("agent.cognition.background.cards.rebuild.rebuild_user_card", new_callable=AsyncMock) as card,
        ):
            self.assertEqual(asyncio.run(run_card_rebuild_job({"user_id": USER})), {"status": "no_account"})
        notes.assert_not_called()
        card.assert_not_called()

    def test_a_style_counts_only_what_is_there_when_it_is_saved(self) -> None:
        """The clear or account delete ends while the save waits for the card."""
        for name, gone in {"cleared": clear_omi_data, "deleted": delete_user_private_data}.items():
            with self.subTest(name):
                self._start()

                def late(connection, owner_id: str, gone=gone) -> bool:
                    gone(owner_id)
                    return hold_account(connection, owner_id)

                with patch("storage.user_style.hold_account", late):
                    rebuild_user_style(USER)
                style = get_user_style(USER)
                self.assertEqual(style["message_count"] if style else None, 0 if name == "cleared" else None)

    def test_taking_proof_off_match_notes_never_brings_them_back(self) -> None:
        for name, change in {
            "proof": lambda: drop_match_note_proof_from_conversation(USER, CHAT),
            "upload": lambda: forget_upload_in_match_notes(USER, "up"),
        }.items():
            with self.subTest(name):
                self._start()
                set_match_notes(USER, _notes(CHAT, SECOND))
                real = match_notes._notes_from

                def cleared_after_the_read(owner_id: str, value: str | None):
                    stored = real(owner_id, value)
                    with patch.object(match_notes, "_notes_from", real):
                        clear_omi_data(owner_id)
                    return stored

                if ENGINE.dialect.name == "sqlite":
                    # On Postgres the clear would wait for the row, so nothing can come between.
                    with patch.object(match_notes, "_notes_from", side_effect=cleared_after_the_read):
                        change()
                    self.assertIsNone(get_match_notes(USER))
                clear_omi_data(USER)
                change()
                self.assertNotIn("agent_match_notes", _rows_of(USER))

    def test_taking_proof_off_match_notes_still_works(self) -> None:
        set_match_notes(USER, _notes(CHAT, SECOND))
        self.assertEqual(drop_match_note_proof_from_conversation(USER, CHAT), 0)
        self.assertEqual([item["conversation_id"] for item in get_match_notes(USER)["notes"][0]["evidence"]], [SECOND])
        forget_upload_in_match_notes(USER, "up")
        self.assertEqual(get_match_notes(USER)["uploads"], [])
        self.assertEqual(drop_match_note_proof_from_conversation(USER, SECOND), 1)
        self.assertEqual(get_match_notes(USER)["notes"], [])

    def _vibe_changes_after_the_first_read(self, change: Callable[[], object], meanwhile: Callable[[], object]) -> None:
        real = vibe_cards._read
        reads: list[int] = []

        def read(owner_id: str):
            found = real(owner_id)
            reads.append(1)
            if len(reads) == 1:
                meanwhile()
            return found

        with patch.object(vibe_cards, "_read", read):
            change()

    def test_a_vibe_line_never_comes_back_after_a_clear(self) -> None:
        line = {"humor": {"text": "Dry", "evidence": [_proof(), _proof(SECOND)]}}
        for name, change in {
            "proof taken off": lambda: drop_vibe_proof_from_conversation(USER, CHAT),
            "saved by a run": lambda: update_vibe_card(USER, line, replace_evidence=True, only_with_proof=True),
        }.items():
            with self.subTest(name):
                self._start()
                update_vibe_card(USER, line)
                self._vibe_changes_after_the_first_read(change, lambda: clear_omi_data(USER))
                self.assertNotIn("agent_vibe_cards", _rows_of(USER))

    def test_two_chats_that_take_their_proof_off_at_once_both_do(self) -> None:
        update_vibe_card(USER, {"humor": {"text": "Dry", "evidence": [_proof(), _proof(SECOND)]}})
        self._vibe_changes_after_the_first_read(
            lambda: drop_vibe_proof_from_conversation(USER, CHAT), lambda: drop_vibe_proof_from_conversation(USER, SECOND)
        )
        self.assertEqual(get_vibe_card(USER)["areas"], {})

    def test_a_vibe_line_of_a_run_needs_its_proof(self) -> None:
        line = {"humor": {"text": "Dry", "evidence": [_proof()]}}
        saved = update_vibe_card(USER, line, only_with_proof=True)
        self.assertEqual(saved["applied"], ("humor",))
        clear_omi_data(USER)
        saved = update_vibe_card(USER, line, only_with_proof=True)
        self.assertEqual((saved["applied"], saved["areas"], saved["milestone"]), ((), {}, "starting"))

    def test_the_pick_job_of_a_pool_belongs_to_nobody(self) -> None:
        pool = create_match_pool("Baner")
        start_pick(pool["id"])
        with ENGINE.begin() as connection:
            self.assertEqual(connection.execute(select(schema.agent_jobs.c.kind)).scalars().all(), ["match_pick"])

    def test_a_job_that_was_deleted_while_it_ran_is_not_queued_again(self) -> None:
        schedule_job(CARD_REBUILD_JOB, USER, "user-card")
        delete_user_private_data(USER)
        schedule_job(CARD_REBUILD_JOB, USER, "user-card", delay_seconds=5)
        self.assertEqual(_rows_of(USER), [])

    def test_a_pick_leaves_out_who_left_while_it_judged(self) -> None:
        from agent.matching.pool import propose_pair

        pool = create_match_pool("Baner")
        for user_id in (USER, OTHER):
            join_match_pool(user_id, pool["join_code"])

        async def judged(*_: object, **__: object):
            delete_user_private_data(USER)
            return AsyncMock(as_dict=lambda: {"fit": "yes"})

        with (
            patch("agent.matching.choose.judge_version", return_value=2),
            patch("agent.matching.pool.check_compatibility", judged),
            self.assertRaises(ValueError),
        ):
            asyncio.run(propose_pair(pool["id"], USER, OTHER))
        self.assertEqual(_rows_of(USER), [])

    def test_a_chat_started_while_the_account_is_deleted_leaves_nothing(self) -> None:
        """Its late saves hold only that chat, so it has to go before the rows that such saves write."""
        for name, delete in {"delete": delete_user_private_data, "clear": clear_omi_data}.items():
            with self.subTest(name):
                self._start()
                order: list[str] = []

                def note(connection, statement, *_: object, order=order) -> None:
                    if isinstance(statement, Delete):
                        order.append(statement.table.name)

                event.listen(ENGINE, "before_execute", note)
                try:
                    delete(USER)
                finally:
                    event.remove(ENGINE, "before_execute", note)
                self.assertEqual(order[0], CHATS)

    def test_an_open_socket_does_not_write_the_deleted_user_again(self) -> None:
        pairs = [(USER, CHAT), (OTHER, "others-chat")]
        _chat(SMOKING, "others-chat", OTHER)
        refresh_live("i", pairs, now=utc_now())
        self.assertEqual(set(live_conversations_everywhere(now=utc_now())), set(pairs))
        delete_user_private_data(USER)
        self.assertEqual(_rows_of(USER), [])
        refresh_live("i", pairs, now=utc_now())
        self.assertEqual(set(live_conversations_everywhere(now=utc_now())), {pairs[1]})
        # Someone else's chat is not theirs to watch.
        refresh_live("i", [(OTHER, SECOND), (USER, "others-chat")], now=utc_now())
        self.assertEqual(live_conversations_everywhere(now=utc_now()), {})

    def test_an_intro_made_from_cleared_lines_is_not_saved(self) -> None:
        lines = {area: {"text": f"Line {area}", "evidence": [_proof()]} for area, _, _ in VIBE_AREAS if area not in PRIVATE_AREA_IDS}
        user = CurrentUser(id=USER, email="a@example.com", display_name="Asha")
        own = {"text": "My own words.", "chips": [], "edited": True}
        for name, meanwhile, left in (
            ("cleared", lambda: clear_omi_data(USER), None),
            ("deleted", lambda: delete_user_private_data(USER), None),
            ("a line changed", lambda: drop_vibe_proof_from_conversation(USER, CHAT), None),
            ("edited by the user", lambda: set_vibe_intro(USER, own), own),
        ):
            with self.subTest(name):
                self._start()
                update_vibe_card(USER, lines)

                async def write(*_: object, meanwhile=meanwhile, **__: object) -> dict:
                    meanwhile()
                    return {"intro": "Smokes a pack a day.", "chips": []}

                with patch("api.routes.vibe.write_vibe_intro", write):
                    shown = asyncio.run(get_intro(user))
                self.assertEqual(get_vibe_card(USER)["intro"], left)
                self.assertEqual(shown["intro"], left["text"] if left else None)
                self.assertEqual("agent_vibe_cards" in _rows_of(USER), name not in {"cleared", "deleted"})

    def test_the_vibe_scripts_save_nothing_from_cleared_chats(self) -> None:
        line = {"humor": {"text": "Dry", "evidence": [_proof()]}}

        async def proven(*_: object, **__: object) -> dict:
            clear_omi_data(USER)
            return {"humor": {"text": "Dry", "evidence": [_proof()]}}

        with patch("agent.cognition.background.vibe.backfill.verify_vibe_updates", proven):
            update_vibe_card(USER, {**line, "values": {"text": "Kind", "evidence": [_proof(SECOND)]}})
            asyncio.run(recheck_user_vibe(USER, apply=True))
            self.assertNotIn("agent_vibe_cards", _rows_of(USER))

    def test_usage_of_a_chat_that_is_gone_is_kept_while_the_account_is_there(self) -> None:
        save_conversation({"id": "gone", "status": "active", "messages": []}, USER)
        with ENGINE.begin() as connection:
            connection.execute(schema.agent_conversations.delete().where(schema.agent_conversations.c.id == "gone"))
        _usage(conversation_id="gone")
        self.assertIn("agent_usage_events", _rows_of(USER))


if __name__ == "__main__":
    unittest.main()
