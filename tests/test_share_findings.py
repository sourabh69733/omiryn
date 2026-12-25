"""The open findings on "ask my AI" links (docs/specs/2026-12-25-guest-answers-v2.md, part B)."""

import asyncio
import json
import unittest
from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from threading import Barrier
from unittest.mock import AsyncMock, patch

from sqlalchemy import func, select

from agent.guest.card import add_owner_line, change_line, lines_from_own_words, write_sections
from agent.guest.never import code_findings, without_contact_details
from agent.shared.clock import frozen_time, utc_now
from storage import (
    LineChanged,
    ShareLinkGone,
    add_card_line,
    add_share_turn,
    approved_card_lines,
    clear_omi_data,
    create_share_link,
    delete_conversation,
    delete_conversation_messages,
    delete_user_private_data,
    find_share_link,
    flag_share_turn,
    get_share_session,
    give_back_share_question,
    list_card_lines,
    list_share_questions,
    pass_on_share_question,
    purge_expired_records,
    reserve_share_question,
    reset_db,
    save_conversation,
    save_public_event,
    save_setup_basics,
    share_session_turns,
    start_share_session,
)
from storage.database import ENGINE
from storage.schema import public_events, share_card_lines, share_sessions

OWNER, OTHER = "findings-owner", "findings-other"


def run(coroutine):
    return asyncio.run(coroutine)


def _rows(table) -> int:
    with ENGINE.begin() as connection:
        return int(connection.execute(select(func.count()).select_from(table)).scalar_one())


def at_once(count: int, work) -> list:
    """Run `work(index)` in this many threads that all start together."""
    ready = Barrier(count)

    def one(index: int):
        ready.wait()
        return work(index)

    with ThreadPoolExecutor(count) as pool:
        return list(pool.map(one, range(count)))


class NamesLikeLinksTest(unittest.TestCase):
    """C3: a degree or a tool is not a link, and a link still is one."""

    def test_names_that_only_look_like_a_site(self) -> None:
        for text in (
            "Has a B.Com from Pune.", "Did an M.Com and then CA.", "Has a B.Com/M.Com.", "Builds with ASP.NET and Socket.io.",
            "Knows asp.net well.", "Lives in Pune.In 2021 moved there.",
        ):
            self.assertEqual(code_findings(text), [], text)
            self.assertEqual(without_contact_details(text), text)

    def test_a_site_a_handle_or_an_address_is_still_found(self) -> None:
        for text in (
            "See riya.in for more.", "Find me on x.com/riya.", "It is at https://Riya.Com today.", "Go to www.Riya.Com now.", "RIYA.COM has it.",
            "Write to riya@example.com.", "I am @riya there.", "socket.io/riya is mine.", "Try riya.b.com or linktr.ee and riya.link.",
        ):
            self.assertEqual(code_findings(text), ["contacts"], text)
            self.assertIn("[contact]", without_contact_details(text))


SAID = ("I build data tools for small shops", "I am looking for a designer to work with")


class LateSaveTest(unittest.TestCase):
    """C1: what is saved after a model call finds its source and its account gone, and is not saved."""

    def setUp(self) -> None:
        reset_db()
        save_setup_basics(OWNER, "Riya Sen")
        for chat_id, text in zip(("c1", "c2"), SAID):
            save_conversation({"id": chat_id, "status": "active", "messages": [{"role": "user", "content": text}, {"role": "assistant", "content": "ok"}]}, OWNER)

    def write(self, meanwhile):
        """Omi writes two sections, one from each chat; `meanwhile` happens during the last check."""

        async def facts(payload: str, **_):
            sent = json.loads(payload)["messages"]
            return {"facts": [{"text": message["text"].replace("I ", "She ", 1), "from": [message["n"]]} for message in sent]}

        async def sections(payload: str, **_):
            return {"sections": [{"title": f"Part {fact['id']}", "sentences": [{"text": fact["text"] + ".", "from": [fact["id"]]}]} for fact in json.loads(payload)["facts"]]}

        async def flags(*_, **__):
            meanwhile()
            return {"flags": []}

        with (
            patch("agent.guest.card.find_card_facts", AsyncMock(side_effect=facts)),
            patch("agent.guest.card.write_card_sections", AsyncMock(side_effect=sections)),
            patch("agent.guest.card.check_card_sentence", AsyncMock(return_value={"by": [1], "extra": None})),
            patch("agent.guest.never.check_card_lines", AsyncMock(side_effect=flags)),
        ):
            return run(write_sections(OWNER, "work"))

    def test_a_section_from_a_deleted_chat_or_message_is_not_saved_and_the_rest_is(self) -> None:
        self.assertEqual(len(self.write(lambda: None).added), 2)
        for gone in (lambda: delete_conversation_messages(OWNER, "c1", [0]), lambda: delete_conversation("c1", OWNER)):
            self.setUp()
            self.assertEqual([line["text"] for line in self.write(gone).added], [SAID[1].replace("I ", "She ") + "."])
            self.assertEqual(len(list_card_lines(OWNER)), 1)

    def test_nothing_is_saved_after_everything_was_cleared_or_the_account_is_gone(self) -> None:
        for gone in (clear_omi_data, delete_user_private_data):
            self.setUp()
            self.assertEqual(self.write(lambda: gone(OWNER)).added, [])
            self.assertEqual(_rows(share_card_lines), 0)

    def test_when_no_proof_is_left_the_drafts_from_before_stay(self) -> None:
        self.write(lambda: None)

        def both_gone() -> None:
            with patch("storage.forgetting._drop_proof"):
                delete_conversation_messages(OWNER, "c1", [0])
                delete_conversation_messages(OWNER, "c2", [0])

        self.assertEqual(self.write(both_gone).added, [])
        self.assertEqual(len(list_card_lines(OWNER)), 2)

    def test_a_line_from_the_owners_own_words_needs_the_account(self) -> None:
        async def gone(*_, **__):
            delete_user_private_data(OWNER)
            return {"flags": []}

        told = AsyncMock(return_value={"lines": [{"text": "Plays the tabla.", "cards": ["work", "personal"]}]})
        with patch("agent.guest.card.card_lines_from_own_words", told), patch("agent.guest.never.check_card_lines", AsyncMock(side_effect=gone)):
            self.assertEqual(run(lines_from_own_words(OWNER, "I play the tabla")).added, [])
            save_setup_basics(OWNER, "Riya Sen")
            with self.assertRaises(LookupError):
                run(add_owner_line(OWNER, "work", "Plays the tabla."))
        self.assertEqual(_rows(share_card_lines), 0)


class EditTest(unittest.TestCase):
    """C7 and C8: an edit is made on the line as it is now, and is saved as it was typed."""

    def setUp(self) -> None:
        reset_db()
        save_setup_basics(OWNER, "Riya Sen")
        save_conversation({"id": "c1", "status": "active", "messages": [{"role": "user", "content": text} for text in SAID]}, OWNER)
        sentences = [
            {"text": text, "proof": [{"conversation_id": "c1", "message_index": index}]}
            for index, text in enumerate(("Builds data tools.", "Wants a designer."))
        ]
        self.line = add_card_line(
            OWNER, "work", "Builds data tools. Wants a designer.", source_kind="messages", status="approved", detail={"title": "Work", "sentences": sentences}
        )

    def change(self, meanwhile=None, **change):
        async def flags(*_, **__):
            if meanwhile:
                meanwhile()
            return {"flags": []}

        with patch("agent.guest.never.check_card_lines", AsyncMock(side_effect=flags)):
            return run(change_line(OWNER, self.line["id"], **change))

    def forget_the_designer(self) -> None:
        delete_conversation_messages(OWNER, "c1", [1])

    def test_a_new_title_does_not_bring_back_a_sentence_that_was_deleted_meanwhile(self) -> None:
        self.change(self.forget_the_designer, title="Now")

        (line,) = list_card_lines(OWNER)
        self.assertEqual((line["detail"]["title"], line["text"]), ("Now", "Builds data tools."))
        self.assertEqual([sentence["text"] for sentence in line["detail"]["sentences"]], ["Builds data tools."])
        self.assertEqual([line["text"] for line in approved_card_lines(OWNER, "work")], ["Builds data tools."])

    def test_a_text_edit_over_a_line_that_changed_is_refused(self) -> None:
        with self.assertRaises(LineChanged):
            self.change(self.forget_the_designer, text="Builds data tools. Wants a designer. Likes tea.")
        self.assertEqual(list_card_lines(OWNER)[0]["text"], "Builds data tools.")

    def test_removing_needs_no_look_at_what_the_line_said(self) -> None:
        self.assertEqual(self.change(status="removed")["status"], "removed")

    def test_a_change_of_case_or_of_the_last_sign_is_kept_with_its_proof(self) -> None:
        self.change(text="Builds DATA tools! Wants a designer")

        (line,) = list_card_lines(OWNER)
        self.assertEqual([(sentence["text"], len(sentence["proof"])) for sentence in line["detail"]["sentences"]], [("Builds DATA tools!", 1), ("Wants a designer", 1)])
        # What the owner reads and what a visitor's AI gets are the same words.
        self.assertEqual(" ".join(one["text"] for one in approved_card_lines(OWNER, "work")), line["text"])


def reserve(link, session, **limits) -> str | None:
    wanted = {"total_limit": 100, "address_limit": 100, "session_limit": 100, "owner_limit": 100, **limits}
    return reserve_share_question(link["id"], session["id"], since=utc_now() - timedelta(days=1), **wanted)


def give_back(link, session, asked_id: str, *, total: int = 50, address: int = 5) -> bool:
    return give_back_share_question(link["id"], session["id"], asked_id, since=utc_now() - timedelta(days=1), total_limit=total, address_limit=address)


class CountingTest(unittest.TestCase):
    """C2, C5 and C6: the limits hold for one owner, for questions sent at once, and for one given back."""

    def setUp(self) -> None:
        reset_db()
        self.link, self.token = create_share_link(OWNER, "work", "Bio")
        self.session = start_share_session(self.link, "mark-a", adult_ok=True)

    def test_one_owners_links_cannot_use_up_the_day_for_everybody(self) -> None:
        second, _ = create_share_link(OWNER, "work", "Other")
        theirs, _ = create_share_link(OTHER, "work", "Theirs")
        self.assertIsNone(reserve(self.link, self.session, owner_limit=2))
        self.assertIsNone(reserve(second, start_share_session(second, "mark-b", adult_ok=True), owner_limit=2))
        self.assertEqual(reserve(self.link, start_share_session(self.link, "mark-c", adult_ok=True), owner_limit=2), "owner")
        self.assertIsNone(reserve(theirs, start_share_session(theirs, "mark-c", adult_ok=True), owner_limit=2))

    def test_questions_sent_at_once_do_not_pass_a_limit_together(self) -> None:
        links = [self.link, *(create_share_link(OWNER, "work", f"Link {index}")[0] for index in range(7))]
        for limit in ("total_limit", "address_limit", "owner_limit"):
            sessions = [start_share_session(link, "mark-same", adult_ok=True) for link in links]
            with ENGINE.begin() as connection:
                connection.execute(public_events.delete())
            said = at_once(8, lambda index: reserve(links[index], sessions[index], **{limit: 3}))
            self.assertEqual(said.count(None), 3, (limit, said))
        said = at_once(8, lambda _: reserve(self.link, self.session, session_limit=3))
        self.assertEqual(said.count(None), 3, said)

    def test_a_question_given_back_counts_nowhere_and_only_once(self) -> None:
        self.assertIsNone(reserve(self.link, self.session, asked_id="q1"))

        self.assertTrue(give_back(self.link, self.session, "q1"))
        self.assertFalse(give_back(self.link, self.session, "q1"))

        self.assertEqual(find_share_link(self.token)["question_count"], 0)
        self.assertEqual(get_share_session(self.session["id"], self.link["id"])["question_count"], 0)
        self.assertIsNone(reserve(self.link, self.session, total_limit=1, address_limit=1, session_limit=1, owner_limit=1))

    def test_giving_back_has_its_own_limits(self) -> None:
        def ask(session, asked_id: str, **limits) -> bool:
            self.assertIsNone(reserve(self.link, session, asked_id=asked_id))
            return give_back(self.link, session, asked_id, **limits)

        self.assertEqual([ask(self.session, f"a{index}", address=2) for index in range(4)], [True, True, False, False])
        # A new chat of the same visitor changes nothing; another visitor has their own.
        self.assertFalse(ask(start_share_session(self.link, "mark-a", adult_ok=True), "a5", address=2))
        other = start_share_session(self.link, "mark-b", adult_ok=True)
        self.assertTrue(ask(other, "b1", address=2))
        self.assertFalse(ask(other, "b2", address=2, total=3))
        self.assertEqual(find_share_link(self.token)["question_count"], 4)


class SameMomentTest(unittest.TestCase):
    """C6: nothing in a visitor's chat is lost or doubled when two things happen at once."""

    def setUp(self) -> None:
        reset_db()
        self.link, _ = create_share_link(OWNER, "work", "Bio")
        self.session = start_share_session(self.link, "mark-a", adult_ok=True)

    def test_turns_and_marks_written_at_once_are_all_kept(self) -> None:
        for index in range(4):
            add_share_turn(self.session["id"], self.link["id"], {"question": f"old {index}", "answer": "a", "outcome": "answered"})

        def one(index: int):
            if index < 4:
                return flag_share_turn(OWNER, self.link["id"], self.session["id"], index, True)
            return add_share_turn(self.session["id"], self.link["id"], {"question": f"new {index}", "answer": "a", "outcome": "answered"})

        at_once(8, one)

        turns = share_session_turns(self.session["id"], self.link["id"])
        self.assertEqual(sorted(turn["question"] for turn in turns), sorted([f"old {index}" for index in range(4)] + [f"new {index}" for index in range(4, 8)]))
        self.assertEqual(sum(bool(turn.get("flagged")) for turn in turns), 4)

    def test_questions_passed_on_at_once_stay_within_the_limit(self) -> None:
        def one(index: int) -> str:
            return pass_on_share_question(self.link, self.session["id"], f"question {index}", None, limit=5)

        self.assertEqual(sorted(at_once(8, one)), ["limited"] * 3 + ["passed"] * 5)
        same = [pass_on_share_question(self.link, self.session["id"], "question", None, limit=9) for _ in range(2)]
        self.assertEqual((same, len(list_share_questions(OWNER))), (["passed", "already"], 6))

    def test_nothing_is_kept_for_a_link_that_was_deleted_in_the_same_moment(self) -> None:
        clear_omi_data(OWNER)

        with self.assertRaises(ShareLinkGone):
            start_share_session(self.link, "mark-b", adult_ok=True)
        self.assertEqual(pass_on_share_question(self.link, self.session["id"], "q", None, limit=5), "gone")
        self.assertFalse(add_share_turn(self.session["id"], self.link["id"], {"question": "q"}))
        self.assertEqual(_rows(share_sessions), 0)


class CountsRetentionTest(unittest.TestCase):
    """C9: the counts of these links go after 90 days; other counts stay."""

    def test_old_counts_go(self) -> None:
        reset_db()
        for name in ("server.share_asked", "server.share_answer", "landing_view"):
            save_public_event({"event_name": name, "session_id": "mark", "path": "/s", "metadata": {}})

        self.assertEqual(purge_expired_records()["share_events"], 0)
        with frozen_time(utc_now() + timedelta(days=91)):
            self.assertEqual(purge_expired_records()["share_events"], 2)
        with ENGINE.begin() as connection:
            self.assertEqual(connection.execute(select(public_events.c.event_name)).scalars().all(), ["landing_view"])


if __name__ == "__main__":
    unittest.main()
