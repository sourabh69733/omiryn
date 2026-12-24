"""Every transaction that touches rows more than one chat can reach locks its chats, then the user's
card, then the rest (docs/specs/2026-12-22-forgetting.md). Two of them in another order can wait for
each other, and on Postgres one of the two then fails: a message delete, for example. SQLite has no
row locks, so this checks the order of the statements."""

from __future__ import annotations

import asyncio
import os
import unittest
from collections.abc import Callable
from datetime import date, timedelta
from importlib import import_module
from unittest.mock import patch

from fastapi import HTTPException
from sqlalchemy import event, select
from sqlalchemy.exc import OperationalError
from sqlalchemy.sql import Delete, Insert, Select, Update

from agent.cognition.background.cards.rebuild import _rebuild
from agent.shared.clock import utc_now
from agent.shared.forgotten import is_forgotten
from api.routes.memories import delete_me_memory
from security.auth import CurrentUser
from storage import delete_conversation_messages, forget_memory, forgetting, get_agent_memory, get_conversation, get_user_card, purge_expired_records, reset_db, review_agent_memory, save_draft, schema, set_user_card, sweep_forgotten, user_cards
from storage.agent_jobs import claim_due_agent_jobs, schedule_agent_job
from storage.conversation_threads import prune_threads_from_missing_chats
from storage.context_sources import _delete_whatsapp_import_rows
from storage.conversations import delete_conversation, lock_all_chats, places_still_there
from storage.database import ENGINE
from storage.debug_scrub import scrub_debug_records
from storage.memories import apply_agent_memory_operation_batch, delete_agent_memory, update_agent_memory_allowed_uses
from storage.memory_processing import clear_check_outages, record_check_outage, record_memory_batch_failure
from storage.memory_reviews import MemoryNotRestorableError
from storage.open_questions import add_open_questions, resolve_open_questions
from storage.profile_facts import save_data_point_extraction_debug
from storage.schema import agent_jobs, agent_user_cards, conversation_threads, data_point_extraction_debug, memory_batch_failures
from storage.self_notes import add_self_notes, resolve_self_notes
from storage.thread_applications import apply_thread_operation_once
from storage.user_cards import hold_user_card, read_user_card
from storage.user_deletion import clear_omi_data, delete_user_private_data
from tests.test_forgetting import CHAT, SMOKING, USER, _chat, _memory

SECOND = "another-chat"
CHATS, CARD = "agent_conversations", "agent_user_cards"
AT = "2026-12-20T10:00:00+00:00"


def _evidence(chat: str, index: int = 0) -> list[dict]:
    return [{"conversation_id": chat, "message_index": index, "exact_quote": "q", "observed_at": AT}]


def _batch(chat: str, key: str, targets: list[str], operation: str = "reinforce") -> None:
    apply_agent_memory_operation_batch(
        {
            "user_id": USER, "conversation_id": chat, "batch_key": key,
            "operations": [
                {"operation": operation, "operation_index": n, "operation_fingerprint": f"{key}{n}", "target_memory_id": target, "evidence": _evidence(chat, 2), "confidence": 0.9, "importance": 0.8}
                for n, target in enumerate(targets)
            ],
        }
    )


def _topic(chat: str, key: str, operation: dict) -> None:
    apply_thread_operation_once({"user_id": USER, "conversation_id": chat, "batch_key": key, "operation_fingerprint": key, "operation": operation})


def _switch(chat: str, key: str, last_chat: str | None = None) -> None:
    _topic(chat, key, {"operation": "switch", "thread_id": "t1", "changes": {"last_conversation_id": last_chat or chat, "last_message_index": 0}})


class LockOrderTest(unittest.TestCase):
    def setUp(self) -> None:
        env = patch.dict(os.environ, {"AGENT_PIPELINE_VERSION": "v3", "MEMORY_EMBEDDING_MODEL": "off"})
        env.start()
        self.addCleanup(env.stop)
        self._start()

    def _start(self) -> None:
        """Two chats that reach the same rows: a memory proved by both, one whose log is in the
        other chat, a topic both have open."""
        reset_db()
        _chat(SMOKING)
        _chat(SMOKING, SECOND)
        self.both = _memory("smoking", "Smokes", evidence=[*_evidence(CHAT), *_evidence(SECOND)])
        self.here = _memory("dog", "Has a dog", 2)
        self.there = _memory("cat", "Has a cat", chat=SECOND)
        _batch(CHAT, "log", [self.there])
        for chat in (CHAT, SECOND):
            add_open_questions(USER, chat, [{"id": f"q-{chat}", "message_index": 0, "text": "Still?", "about_memory_ids": [self.both]}])
            add_self_notes(USER, chat, [{"id": f"n-{chat}", "message_index": 0, "kind": "promise", "text": "Ask"}])
        thread = {"id": "t1", "user_id": USER, "created_in_conversation_id": CHAT, "last_conversation_id": CHAT, "title": "Dog", "summary": "s", "origin": "user", "last_message_index": 0}
        _topic(CHAT, "t", {"operation": "create", "thread": thread})
        _switch(SECOND, "t2")
        _switch(CHAT, "t3")

    def _transactions(self, action: Callable[[], object]) -> list[list[str]]:
        """What each transaction locks or writes, table by table."""
        found: list[list[str]] = []

        def begin(connection) -> None:
            found.append([])

        def note(connection, statement, *_: object) -> None:
            if isinstance(statement, (Insert, Update, Delete)):
                found[-1].append(statement.table.name)
            elif isinstance(statement, Select) and statement._for_update_arg is not None:
                found[-1].extend(table.name for table in statement.get_final_froms())

        event.listen(ENGINE, "begin", begin)
        event.listen(ENGINE, "before_execute", note)
        try:
            action()
        finally:
            event.remove(ENGINE, "before_execute", note)
            event.remove(ENGINE, "begin", begin)
        return [taken for taken in found if taken]

    def _assert_order(self, taken: list[str]) -> None:
        self.assertIn(CARD, taken, taken)
        card = taken.index(CARD)
        self.assertEqual(set(taken[:card]) - {CHATS}, set(), f"locked before the card: {taken}")

    def test_chats_then_the_card_then_the_rest(self) -> None:
        paths = {
            "message": lambda: delete_conversation_messages(USER, CHAT, [0, 2]),
            "chat": lambda: delete_conversation(CHAT, USER),
            "memory of two chats": lambda: forget_memory(self.both, USER),
            "memory with its log elsewhere": lambda: forget_memory(self.there, USER),
            "not true": lambda: review_agent_memory(self.both, USER, "disagree"),
            "clear": lambda: clear_omi_data(USER),
            "account": lambda: delete_user_private_data(USER),
            "sweep": lambda: sweep_forgotten(USER, CHAT),
            "sweep of a chat that is gone": lambda: sweep_forgotten(USER, "gone"),
            "run": lambda: _batch(SECOND, "b", [self.here, self.both]),
            "topic": lambda: _switch(SECOND, "t4"),
            "topics of deleted chats": lambda: prune_threads_from_missing_chats(USER),
            "rating memory": lambda: delete_agent_memory(self.here, USER),
            "switched off": lambda: update_agent_memory_allowed_uses(self.here, USER, ["matching"]),
        }
        for card in ("no card yet", "a card"):
            for name, path in paths.items():
                with self.subTest(name, card=card):
                    self._start()
                    with ENGINE.begin() as connection:
                        connection.execute(agent_user_cards.delete())
                    if card == "a card":
                        set_user_card(USER, "Smokes.")
                    if name == "topics of deleted chats":
                        with ENGINE.begin() as connection:
                            connection.execute(conversation_threads.update().values(created_in_conversation_id="gone", last_conversation_id="gone"))
                    self._assert_order(self._transactions(path)[0])

    def test_a_chat_is_never_locked_after_the_card(self) -> None:
        # Writing to a chat that is locked already takes nothing new, so this looks at the locks.
        locked: list[str] = []

        def note(connection, statement, *_: object) -> None:
            if isinstance(statement, (Select, Insert, Update)):
                table = statement.get_final_froms()[0].name if isinstance(statement, Select) else statement.table.name
                if table == CARD or (isinstance(statement, Select) and statement._for_update_arg is not None):
                    locked.append(table)

        for name, path in {
            "memory": lambda: forget_memory(self.both, USER),
            "not true": lambda: review_agent_memory(self.both, USER, "disagree"),
            "topic": lambda: _switch(SECOND, "t4"),
        }.items():
            with self.subTest(name):
                self._start()
                locked.clear()
                event.listen(ENGINE, "before_execute", note)
                try:
                    path()
                finally:
                    event.remove(ENGINE, "before_execute", note)
                self.assertNotIn(CHATS, locked[locked.index(CARD):], locked)

    def test_two_chats_are_always_locked_in_the_same_order(self) -> None:
        found: list[str] = []

        def note(connection, statement, multiparams, params, *_: object) -> None:
            if isinstance(statement, Select) and statement._for_update_arg is not None and statement.get_final_froms()[0].name == CHATS:
                found.append(next(value for value in statement.compile().params.values() if value in {CHAT, SECOND}))

        def still_there() -> None:
            with ENGINE.begin() as connection:
                places_still_there(connection, USER, [(CHAT, 0), (SECOND, 0)])

        for name, path in {
            "topic": lambda: _switch(CHAT, "t4", SECOND),
            "topic the other way": lambda: _switch(SECOND, "t4", CHAT),
            "memory": lambda: forget_memory(self.both, USER),
            "not true": lambda: review_agent_memory(self.both, USER, "disagree"),
            "proof of a note": still_there,
        }.items():
            with self.subTest(name):
                self._start()
                found.clear()
                event.listen(ENGINE, "before_execute", note)
                try:
                    path()
                finally:
                    event.remove(ENGINE, "before_execute", note)
                self.assertEqual(list(dict.fromkeys(found)), sorted([CHAT, SECOND]))

    def test_a_temporary_chat_leaves_the_card_as_it_is(self) -> None:
        _chat(SMOKING, "temporary", temporary=True)
        set_user_card(USER, "Smokes.")
        before = read_user_card(USER)
        self._assert_order(self._transactions(lambda: delete_conversation("temporary", USER))[0])
        self.assertEqual(read_user_card(USER), before)

    def test_holding_the_card_changes_nothing_in_it(self) -> None:
        set_user_card(USER, "Smokes.")
        before = read_user_card(USER)
        with ENGINE.begin() as connection:
            hold_user_card(connection, USER)
        self.assertEqual(read_user_card(USER), before)

    def test_holding_makes_the_row_that_is_missing(self) -> None:
        with ENGINE.begin() as connection:
            connection.execute(agent_user_cards.delete())
            hold_user_card(connection, USER)
            self.assertEqual(connection.execute(select(agent_user_cards.c.user_id)).scalars().all(), [USER])
        self.assertIsNone(get_user_card(USER))

    def test_a_run_saves_its_card_over_the_one_it_read(self) -> None:
        # The run holds the card row while it saves memories; its own card is still written after.
        read = read_user_card(USER)
        _batch(SECOND, "b", [self.here])
        self.assertTrue(set_user_card(USER, "Smokes. Has a dog.", over=read))

    def test_clearing_the_waits_of_a_check_locks_the_chat_first(self) -> None:
        for day in (1, 2):
            record_check_outage(CHAT, USER, date(2026, 12, day))
        self.assertEqual(self._transactions(lambda: clear_check_outages(CHAT, USER)), [[CHATS, "memory_batch_failures"]])
        self.assertEqual(record_check_outage(CHAT, USER, date(2026, 12, 3)), 1)
        delete_conversation(CHAT, USER)
        clear_check_outages(CHAT, USER)

    def test_the_cleanup_holds_one_table_at_a_time(self) -> None:
        record_memory_batch_failure("b", CHAT, USER, "broken")
        debug = {"user_id": USER, "source_kind": "agent_conversation", "source_id": CHAT, "decision": "x", "candidate": {"fact": "Has a dog called Bruno, adopted last week"}}
        for _ in range(3):
            save_data_point_extraction_debug(debug)
        for days, scrubbed in ((10, 3), (100, 0)):
            with ENGINE.begin() as connection:
                connection.execute(data_point_extraction_debug.update().values(created_at=utc_now() - timedelta(days=days)))
                connection.execute(memory_batch_failures.update().values(updated_at=utc_now() - timedelta(days=days)))
            counts: dict[str, int] = {}
            for taken in self._transactions(lambda: counts.update(purge_expired_records())):
                # Old visitor chats of share links have their own order.
                if CHATS not in taken and "share_sessions" not in taken:
                    self.assertEqual(len(set(taken)), 1, taken)
            self.assertEqual(counts["scrubbed"], scrubbed)
        self.assertEqual((counts["background_debug"], counts["batch_failures"]), (3, 1))

    def test_questions_notes_scrub_and_claim_hold_one_row_at_a_time(self) -> None:
        for n in range(3):
            save_data_point_extraction_debug(
                {"user_id": USER, "source_kind": "agent_conversation", "source_id": CHAT, "decision": "x", "candidate": {"fact": "Has a dog called Bruno, adopted last week"}}
            )
            schedule_agent_job(kind=f"k{n}", dedupe_key=f"d{n}", user_id=USER, conversation_id=CHAT, run_after=utc_now() - timedelta(minutes=n), now=utc_now())
        with ENGINE.begin() as connection:
            connection.execute(data_point_extraction_debug.update().values(created_at=utc_now() - timedelta(days=10)))
        self.assertEqual(self._transactions(lambda: scrub_debug_records(apply=True)), [["data_point_extraction_debug"]] * 3)
        self.assertEqual(self._transactions(lambda: resolve_open_questions(USER, [(f"q-{SECOND}", "dropped"), (f"q-{CHAT}", "dropped")])), [["agent_open_questions"]] * 2)
        self.assertEqual(self._transactions(lambda: resolve_self_notes(USER, [(f"n-{SECOND}", "dropped"), (f"n-{CHAT}", "dropped")])), [["agent_self_notes"]] * 2)
        claimed: list[dict] = []
        self.assertEqual(self._transactions(lambda: claimed.extend(claim_due_agent_jobs(now=utc_now(), lease_seconds=60))), [["agent_jobs"]] * 3)
        self.assertEqual([job["kind"] for job in claimed], ["k2", "k1", "k0"])
        with ENGINE.begin() as connection:
            self.assertEqual(set(connection.execute(select(agent_jobs.c.status)).scalars()), {"running"})

    def test_a_claim_that_fails_halfway_still_gives_the_jobs_it_has(self) -> None:
        for n in range(3):
            schedule_agent_job(kind=f"k{n}", dedupe_key=f"d{n}", user_id=USER, conversation_id=CHAT, run_after=utc_now() - timedelta(minutes=5 - n), now=utc_now())
        broken = OperationalError("update", {}, Exception("lost connection"))
        # The package gives its table under this name.
        module = import_module("storage.agent_jobs")
        real = module._claim
        calls: list[str] = []

        def claim(job_id: str, *rest):
            calls.append(job_id)
            if len(calls) == 2:
                raise broken
            return real(job_id, *rest)

        with patch.object(module, "_claim", claim):
            self.assertEqual([job["kind"] for job in claim_due_agent_jobs(now=utc_now(), lease_seconds=60)], ["k0"])
        # The others were not touched, so the next look takes them.
        self.assertEqual([job["kind"] for job in claim_due_agent_jobs(now=utc_now(), lease_seconds=60)], ["k1", "k2"])
        with patch.object(module, "_claim", side_effect=broken):
            schedule_agent_job(kind="k3", dedupe_key="d3", user_id=USER, conversation_id=CHAT, run_after=utc_now(), now=utc_now())
            with self.assertRaises(OperationalError):
                claim_due_agent_jobs(now=utc_now() + timedelta(seconds=1), lease_seconds=60)

    def test_nothing_of_a_deleted_account_comes_back(self) -> None:
        late = {
            "sweep": lambda: sweep_forgotten(USER, CHAT),
            "questions": lambda: resolve_open_questions(USER, [(f"q-{CHAT}", "dropped")]),
            "notes": lambda: resolve_self_notes(USER, [(f"n-{CHAT}", "dropped")]),
            "topics": lambda: prune_threads_from_missing_chats(USER),
            "memory": lambda: forget_memory(self.both, USER),
            "rating memory": lambda: delete_agent_memory(self.here, USER),
            "switched off": lambda: update_agent_memory_allowed_uses(self.here, USER, ["matching"]),
        }
        for name, write in late.items():
            with self.subTest(name):
                self._start()
                delete_user_private_data(USER)
                write()
                with ENGINE.begin() as connection:
                    left = [
                        table.name for table in schema.metadata.sorted_tables
                        if "user_id" in table.c and connection.execute(select(table.c.user_id).where(table.c.user_id == USER)).first()
                    ]
                self.assertEqual(left, [])

    def test_an_account_deleted_while_waiting_for_the_card_gets_no_new_one(self) -> None:
        real = user_cards.hold_user_card

        def deleted_meanwhile(connection, owner_id: str, **options) -> None:
            real(connection, owner_id, **options)
            connection.execute(schema.agent_memories.delete())
            connection.execute(schema.agent_conversations.delete())

        for name, place, write in (
            ("memory", "storage.user_cards.hold_user_card", lambda: forget_memory(self.both, USER)),
            ("rating memory", "storage.memories.hold_user_card", lambda: delete_agent_memory(self.here, USER) or None),
            ("switched off", "storage.user_cards.hold_user_card", lambda: update_agent_memory_allowed_uses(self.here, USER, ["matching"])),
        ):
            with self.subTest(name):
                self._start()
                with ENGINE.begin() as connection:
                    connection.execute(agent_user_cards.delete())
                    # The chats of the proof went before: their delete is what the forget waited for.
                    connection.execute(schema.agent_memory_evidence.delete())
                with patch(place, deleted_meanwhile):
                    self.assertIsNone(write())
                with ENGINE.begin() as connection:
                    # Everything of it is undone, here also the delete itself.
                    self.assertEqual(len(connection.execute(select(schema.agent_memories.c.id)).all()), 3)
                    if ENGINE.dialect.name == "postgresql":
                        # SQLite keeps a row made in a savepoint, but there nobody waits either.
                        self.assertIsNone(connection.execute(select(agent_user_cards)).first())

    def test_a_memory_that_goes_while_waiting_is_still_forgotten(self) -> None:
        """Its ratings were undone at the same moment: the user asked, so the card and the messages
        lose it all the same."""
        real = user_cards.hold_user_card

        def gone_meanwhile(connection, owner_id: str, **options) -> None:
            real(connection, owner_id, **options)
            connection.execute(schema.agent_memory_evidence.delete().where(schema.agent_memory_evidence.c.memory_id == self.here))
            connection.execute(schema.agent_memories.delete().where(schema.agent_memories.c.id == self.here))

        for name, write, answer in (
            ("deleted", lambda: forget_memory(self.here, USER), [CHAT]),
            ("switched off", lambda: update_agent_memory_allowed_uses(self.here, USER, ["matching"]), None),
        ):
            with self.subTest(name):
                self._start()
                set_user_card(USER, "Has a dog.")
                with patch("storage.user_cards.hold_user_card", gone_meanwhile):
                    self.assertEqual(write(), answer)
                self.assertIsNone(get_user_card(USER))
                self.assertIsNone(get_agent_memory(self.here, USER))
                self.assertEqual(is_forgotten(get_conversation(CHAT, USER)["messages"][2]), name == "deleted")

    def test_a_rebuild_with_nothing_to_build_makes_no_row(self) -> None:
        delete_user_private_data(USER)
        self.assertEqual(asyncio.run(_rebuild(USER, utc_now())), {"status": "nothing_to_build"})
        with ENGINE.begin() as connection:
            self.assertIsNone(connection.execute(select(agent_user_cards)).first())

    def test_removing_topics_makes_no_card_row(self) -> None:
        with ENGINE.begin() as connection:
            connection.execute(agent_user_cards.delete())
            connection.execute(conversation_threads.update().values(created_in_conversation_id="gone", last_conversation_id="gone"))
        self.assertEqual(prune_threads_from_missing_chats(USER), 1)
        with ENGINE.begin() as connection:
            self.assertIsNone(connection.execute(select(agent_user_cards)).first())

    def test_a_clear_locks_the_chats_in_order(self) -> None:
        with ENGINE.begin() as connection, patch.object(connection, "execute", wraps=connection.execute) as run:
            lock_all_chats(connection, USER)
        query = run.call_args.args[0]
        self.assertEqual([column.name for column in query._order_by_clauses], ["id"])
        self.assertIsNotNone(query._for_update_arg)

    def test_a_draft_written_from_a_chat_locks_the_chat_first(self) -> None:
        draft = {"id": "d", "status": "draft", "submission": {}}
        self.assertEqual(self._transactions(lambda: save_draft(draft, USER, only_with_chat=CHAT)), [[CHATS, "draft_profiles"]])

    def test_proof_a_run_adds_in_another_chat_meanwhile_is_forgotten_too(self) -> None:
        real = forgetting.lock_proof
        for name, place, write in (
            ("memory", "storage.forgetting.lock_proof", lambda memory: forget_memory(memory, USER)),
            ("not true", "storage.memory_reviews.lock_proof", lambda memory: review_agent_memory(memory, USER, "disagree")),
        ):
            with self.subTest(name):
                self._start()
                calls: list[int] = []

                def late_proof(connection, owner_id: str, memory_id: str):
                    locked = real(connection, owner_id, memory_id)
                    calls.append(len(locked.chats))
                    if len(calls) == 1:
                        # As if the run had saved it just before the card was taken.
                        for found in (locked.places, locked.chats):
                            found.pop(max(found))
                    return locked

                with patch(place, late_proof):
                    write(self.both)
                self.assertEqual(calls, [2, 2])
                for chat in (CHAT, SECOND):
                    self.assertTrue(is_forgotten(get_conversation(chat, USER)["messages"][0]), chat)

    def test_proof_that_keeps_growing_ends_with_nothing_changed(self) -> None:
        nothing = forgetting.LockedProof({}, {})
        with patch("storage.forgetting.lock_proof", return_value=nothing), self.assertRaises(HTTPException) as refused:
            asyncio.run(delete_me_memory(self.both, CurrentUser(id=USER)))
        self.assertEqual(refused.exception.status_code, 409)
        with patch("storage.memory_reviews.lock_proof", return_value=nothing), self.assertRaises(MemoryNotRestorableError):
            review_agent_memory(self.both, USER, "disagree")
        self.assertEqual(get_agent_memory(self.both, USER)["status"], "active")

    def test_clear_and_account_start_over_after_a_deadlock(self) -> None:
        def error(state: str) -> OperationalError:
            cause = Exception("x")
            cause.sqlstate = state
            return OperationalError("delete", {}, cause)

        for name, delete in (("_clear_omi_data", clear_omi_data), ("_delete_user_private_data", delete_user_private_data)):
            with self.subTest(name):
                with patch(f"storage.user_deletion.{name}", side_effect=[error("40P01"), {"done": 1}]) as work:
                    self.assertEqual(delete(USER), {"done": 1})
                    self.assertEqual(work.call_count, 2)
                with patch(f"storage.user_deletion.{name}", side_effect=error("40P01")) as work, self.assertRaises(OperationalError):
                    delete(USER)
                self.assertEqual(work.call_count, 3)
                with patch(f"storage.user_deletion.{name}", side_effect=error("08006")) as work, self.assertRaises(OperationalError):
                    delete(USER)
                self.assertEqual(work.call_count, 1)

    def test_clear_and_account_take_shared_tables_like_their_other_users(self) -> None:
        uploads = ["whatsapp_messages", "whatsapp_chunks", "whatsapp_people", "whatsapp_style_profiles"]

        def upload() -> None:
            with ENGINE.begin() as connection:
                _delete_whatsapp_import_rows(connection, ["x"])

        self.assertEqual(self._transactions(upload), [uploads])
        for name, delete in (("clear", clear_omi_data), ("account", delete_user_private_data)):
            with self.subTest(name):
                self._start()
                taken = self._transactions(lambda: delete(USER))[0]
                self.assertEqual([table for table in taken if table in uploads], uploads)
                # A visitor's question counts on the link, then on its session.
                self.assertLess(taken.index("share_links"), taken.index("share_sessions"))

    def test_holding_after_another_first_row_locks_that_one(self) -> None:
        hold = user_cards._row
        seen: list[bool] = []

        def not_there_yet(connection, owner_id: str, *, lock: bool = False):
            seen.append(lock)
            return None if len(seen) == 1 else hold(connection, owner_id, lock=lock)

        set_user_card(USER, "Smokes.")
        with patch("storage.user_cards._row", not_there_yet), ENGINE.begin() as connection:
            hold_user_card(connection, USER)
        self.assertEqual(seen, [True, True])
        self.assertEqual(get_user_card(USER), "Smokes.")


if __name__ == "__main__":
    unittest.main()
