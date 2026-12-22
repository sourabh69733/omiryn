"""Storage behind "ask my AI" links: the card, links, limits, the owner's log, deletion, retention."""

import unittest
from datetime import timedelta

from sqlalchemy import func, select

from agent.shared.clock import frozen_time, utc_now
from storage import (
    add_card_line,
    add_share_question,
    add_share_turn,
    answer_share_question,
    approved_card_lines,
    clear_omi_data,
    create_share_link,
    delete_user_private_data,
    dismiss_share_question,
    find_share_link,
    get_share_session,
    list_card_lines,
    list_share_links,
    list_share_questions,
    list_share_sessions,
    purge_expired_records,
    reserve_share_question,
    reset_db,
    revoke_all_share_links,
    revoke_share_link,
    share_replies_for_session,
    start_share_session,
    update_card_line,
)
from storage.database import ENGINE
from storage.schema import public_events, share_card_lines, share_links, share_questions, share_sessions

OWNER, OTHER = "share-owner", "share-other"
SHARE_TABLES = (share_card_lines, share_links, share_sessions, share_questions)


def _count(table, user_id: str | None = None) -> int:
    query = select(func.count()).select_from(table)
    if user_id:
        query = query.where(table.c.user_id == user_id)
    with ENGINE.begin() as connection:
        return int(connection.execute(query).scalar_one())


def _reserve(link, session, *, total=100, address=100, per_session=100) -> str | None:
    return reserve_share_question(
        link["id"],
        session["id"],
        since=utc_now() - timedelta(days=1),
        total_limit=total,
        address_limit=address,
        session_limit=per_session,
    )


def _owner_with_everything(user_id: str) -> None:
    """One row in each of the four tables for this owner."""
    add_card_line(user_id, "work", "Builds data tools.", source_kind="owner", status="approved")
    link, _ = create_share_link(user_id, "work", "Bio link")
    session = start_share_session(link, "mark-" + user_id, adult_ok=True)
    add_share_turn(session["id"], link["id"], {"question": "What do they do?", "answer": "Data tools.", "outcome": "answered"})
    add_share_question(link, session["id"], "Are they free in March?", "Asha")


class CardLinesTest(unittest.TestCase):
    def setUp(self) -> None:
        reset_db()

    def test_only_approved_lines_of_the_asked_context_reach_the_guest(self) -> None:
        approved = add_card_line(OWNER, "work", "Builds data tools.", source_kind="owner", status="approved")
        draft = add_card_line(OWNER, "work", "Mentors two people.", source_kind="memory", source_id="m1")
        removed = add_card_line(OWNER, "work", "Old line.", source_kind="owner", status="approved")
        update_card_line(OWNER, removed["id"], status="removed")
        add_card_line(OWNER, "personal", "Runs on weekends.", source_kind="vibe", status="approved")
        add_card_line(OTHER, "work", "Someone else's line.", source_kind="owner", status="approved")

        self.assertEqual([line["text"] for line in approved_card_lines(OWNER, "work")], ["Builds data tools."])
        # The owner's editor shows drafts too, never removed lines.
        self.assertEqual({line["id"] for line in list_card_lines(OWNER, "work")}, {approved["id"], draft["id"]})

    def test_a_draft_is_live_only_after_the_owner_approves_it(self) -> None:
        draft = add_card_line(OWNER, "work", "Mentors two people.", source_kind="memory")
        self.assertEqual(draft["status"], "draft")
        self.assertIsNone(draft["approved_at"])
        self.assertEqual(approved_card_lines(OWNER, "work"), [])

        line = update_card_line(OWNER, draft["id"], text="Mentors three people.", status="approved")

        self.assertIsNotNone(line["approved_at"])
        self.assertEqual([item["text"] for item in approved_card_lines(OWNER, "work")], ["Mentors three people."])

    def test_another_owner_cannot_change_a_line_and_a_removed_line_stays_removed(self) -> None:
        line = add_card_line(OWNER, "work", "Builds data tools.", source_kind="owner", status="approved")
        self.assertIsNone(update_card_line(OTHER, line["id"], status="removed"))
        self.assertEqual(len(approved_card_lines(OWNER, "work")), 1)

        update_card_line(OWNER, line["id"], status="removed")
        self.assertIsNone(update_card_line(OWNER, line["id"], status="approved"))
        self.assertEqual(approved_card_lines(OWNER, "work"), [])

    def test_unknown_values_and_empty_text_are_refused(self) -> None:
        for kwargs in (
            {"context": "dating", "text": "x", "source_kind": "owner"},
            {"context": "work", "text": "x", "source_kind": "chat"},
            {"context": "work", "text": "   ", "source_kind": "owner"},
            {"context": "work", "text": "x", "source_kind": "owner", "status": "removed"},
        ):
            with self.assertRaises(ValueError):
                add_card_line(OWNER, **kwargs)


class LinksTest(unittest.TestCase):
    def setUp(self) -> None:
        reset_db()

    def test_a_new_link_is_found_by_its_token_and_only_a_hash_is_looked_up(self) -> None:
        link, token = create_share_link(OWNER, "work", "Bio link")

        found = find_share_link(token)

        self.assertEqual(found["id"], link["id"])
        self.assertEqual((found["user_id"], found["context"], found["label"], found["state"]), (OWNER, "work", "Bio link", "active"))
        with ENGINE.begin() as connection:
            stored = connection.execute(select(share_links.c.token_hash)).scalar_one()
        self.assertNotEqual(stored, token)
        self.assertNotIn(token, stored)

    def test_unknown_expired_and_revoked_links_all_look_the_same(self) -> None:
        _, expired_token = create_share_link(OWNER, "work", "Old")
        revoked, revoked_token = create_share_link(OWNER, "work", "Stopped")
        self.assertTrue(revoke_share_link(OWNER, revoked["id"]))

        self.assertIsNone(find_share_link("no-such-token"))
        self.assertIsNone(find_share_link(""))
        self.assertIsNone(find_share_link(revoked_token))
        with frozen_time(utc_now() + timedelta(days=7, minutes=1)):
            self.assertIsNone(find_share_link(expired_token))
        # Still fine just before the 7 days are up.
        with frozen_time(utc_now() + timedelta(days=6, hours=23)):
            self.assertIsNotNone(find_share_link(expired_token))

    def test_only_the_owner_can_stop_a_link_and_stop_all_stops_the_rest(self) -> None:
        first, first_token = create_share_link(OWNER, "work", "One")
        _, second_token = create_share_link(OWNER, "personal", "Two")
        _, other_token = create_share_link(OTHER, "work", "Theirs")

        self.assertFalse(revoke_share_link(OTHER, first["id"]))
        self.assertIsNotNone(find_share_link(first_token))
        self.assertTrue(revoke_share_link(OWNER, first["id"]))
        self.assertFalse(revoke_share_link(OWNER, first["id"]))

        self.assertEqual(revoke_all_share_links(OWNER), 1)
        self.assertIsNone(find_share_link(second_token))
        self.assertIsNotNone(find_share_link(other_token))

    def test_the_owner_can_copy_a_live_link_again_but_not_a_stopped_one(self) -> None:
        live, live_token = create_share_link(OWNER, "work", "Live")
        stopped, _ = create_share_link(OWNER, "work", "Stopped")
        revoke_share_link(OWNER, stopped["id"])

        links = {link["id"]: link for link in list_share_links(OWNER)}

        self.assertEqual(links[live["id"]]["token"], live_token)
        self.assertEqual((links[stopped["id"]]["state"], links[stopped["id"]]["token"]), ("revoked", None))
        self.assertEqual(list_share_links(OTHER), [])


class LimitsTest(unittest.TestCase):
    def setUp(self) -> None:
        reset_db()
        self.link, self.token = create_share_link(OWNER, "work", "Bio link", max_questions=3)
        self.session = start_share_session(self.link, "mark-a", adult_ok=True)

    def test_a_question_is_counted_on_the_link_the_chat_and_the_day(self) -> None:
        self.assertIsNone(_reserve(self.link, self.session))

        self.assertEqual(find_share_link(self.token)["question_count"], 1)
        self.assertEqual(get_share_session(self.session["id"], self.link["id"])["question_count"], 1)
        with ENGINE.begin() as connection:
            event = connection.execute(select(public_events)).mappings().one()
        self.assertEqual((event["event_name"], event["session_id"]), ("server.share_asked", "mark-a"))
        self.assertEqual(event["metadata_json"], {"link_id": self.link["id"]})

    def test_the_chat_limit(self) -> None:
        self.assertIsNone(_reserve(self.link, self.session, per_session=1))
        self.assertEqual(_reserve(self.link, self.session, per_session=1), "session")
        # A second visitor on the same link still gets their own questions.
        other = start_share_session(self.link, "mark-b", adult_ok=True)
        self.assertIsNone(_reserve(self.link, other, per_session=1))

    def test_the_link_cap_and_a_full_link_is_still_a_known_link(self) -> None:
        for _ in range(3):
            self.assertIsNone(_reserve(self.link, self.session))
        self.assertEqual(_reserve(self.link, self.session), "link")
        self.assertEqual(find_share_link(self.token)["state"], "full")

    def test_the_address_limit_holds_across_chats_and_links(self) -> None:
        self.assertIsNone(_reserve(self.link, self.session, address=2))
        same_visitor = start_share_session(self.link, "mark-a", adult_ok=True)
        self.assertIsNone(_reserve(self.link, same_visitor, address=2))
        other_link, _ = create_share_link(OTHER, "work", "Theirs")
        elsewhere = start_share_session(other_link, "mark-a", adult_ok=True)
        self.assertEqual(_reserve(other_link, elsewhere, address=2), "address")
        # Another visitor is not held back by it.
        stranger = start_share_session(other_link, "mark-b", adult_ok=True)
        self.assertIsNone(_reserve(other_link, stranger, address=2))

    def test_the_daily_total_and_it_frees_up_the_next_day(self) -> None:
        self.assertIsNone(_reserve(self.link, self.session, total=1))
        other = start_share_session(self.link, "mark-b", adult_ok=True)
        self.assertEqual(_reserve(self.link, other, total=1), "total")
        with ENGINE.begin() as connection:
            connection.execute(public_events.update().values(created_at=utc_now() - timedelta(days=2)))
        self.assertIsNone(_reserve(self.link, other, total=1))

    def test_a_refused_question_counts_nowhere(self) -> None:
        self.assertEqual(_reserve(self.link, self.session, per_session=0), "session")
        self.assertEqual(_reserve(self.link, self.session, address=0), "address")
        self.assertEqual(_reserve(self.link, self.session, total=0), "total")

        self.assertEqual(find_share_link(self.token)["question_count"], 0)
        self.assertEqual(get_share_session(self.session["id"], self.link["id"])["question_count"], 0)
        self.assertEqual(_count(public_events), 0)

    def test_no_questions_once_the_link_is_stopped_or_the_chat_is_from_another_link(self) -> None:
        other_link, _ = create_share_link(OTHER, "work", "Theirs")
        self.assertEqual(_reserve(other_link, self.session), "session")
        self.assertIsNone(get_share_session(self.session["id"], other_link["id"]))

        revoke_share_link(OWNER, self.link["id"])
        self.assertEqual(_reserve(self.link, self.session), "link")
        self.assertEqual(_count(public_events), 0)


class LogAndInboxTest(unittest.TestCase):
    def setUp(self) -> None:
        reset_db()
        self.link, _ = create_share_link(OWNER, "work", "Bio link")
        self.session = start_share_session(self.link, "mark-a", adult_ok=True)

    def test_the_owner_reads_every_question_and_answer_and_nobody_else_does(self) -> None:
        self.assertTrue(add_share_turn(self.session["id"], self.link["id"], {"question": "What do they do?", "answer": "Data tools.", "outcome": "answered"}))
        self.assertTrue(add_share_turn(self.session["id"], self.link["id"], {"question": "Salary?", "answer": "fallback", "outcome": "fallback"}))
        self.assertFalse(add_share_turn(self.session["id"], "another-link", {"question": "x", "answer": "y", "outcome": "answered"}))

        log = list_share_sessions(OWNER, self.link["id"])

        self.assertEqual([turn["question"] for turn in log[0]["turns"]], ["What do they do?", "Salary?"])
        self.assertEqual([turn["outcome"] for turn in log[0]["turns"]], ["answered", "fallback"])
        self.assertTrue(all(turn["at"] for turn in log[0]["turns"]))
        self.assertEqual(list_share_sessions(OTHER, self.link["id"]), [])
        # The visitor's handle gives back no chat text and no mark.
        self.assertNotIn("turns", get_share_session(self.session["id"], self.link["id"]))
        self.assertNotIn("visitor_mark", get_share_session(self.session["id"], self.link["id"]))

    def test_a_passed_on_question_is_answered_once_and_only_its_visitor_reads_the_answer(self) -> None:
        asked = add_share_question(self.link, self.session["id"], "Are they free in March?", "Asha")
        dropped = add_share_question(self.link, self.session["id"], "Spam", None)
        other_session = start_share_session(self.link, "mark-b", adult_ok=True)

        self.assertEqual([item["id"] for item in list_share_questions(OWNER, "open")], [dropped["id"], asked["id"]])
        self.assertEqual(list_share_questions(OTHER), [])
        self.assertIsNone(answer_share_question(OTHER, asked["id"], "No"))
        self.assertEqual(share_replies_for_session(self.session["id"], self.link["id"]), [])

        answered = answer_share_question(OWNER, asked["id"], "Yes, from the 10th.")
        self.assertTrue(dismiss_share_question(OWNER, dropped["id"]))

        self.assertEqual((answered["status"], answered["visitor_name"]), ("answered", "Asha"))
        self.assertIsNone(answer_share_question(OWNER, asked["id"], "Changed my mind"))
        self.assertFalse(dismiss_share_question(OWNER, asked["id"]))
        replies = share_replies_for_session(self.session["id"], self.link["id"])
        self.assertEqual([(reply["question"], reply["answer"]) for reply in replies], [("Are they free in March?", "Yes, from the 10th.")])
        self.assertEqual(share_replies_for_session(other_session["id"], self.link["id"]), [])


class DeletionAndRetentionTest(unittest.TestCase):
    def setUp(self) -> None:
        reset_db()
        _owner_with_everything(OWNER)
        _owner_with_everything(OTHER)

    def test_deleting_the_account_removes_all_four_tables_for_that_owner_only(self) -> None:
        summary = delete_user_private_data(OWNER)

        for table in SHARE_TABLES:
            self.assertEqual(summary["deleted"][table.name], 1, table.name)
            self.assertEqual(_count(table, OWNER), 0, table.name)
            self.assertEqual(_count(table, OTHER), 1, table.name)

    def test_clearing_omi_data_removes_the_card_and_the_links(self) -> None:
        deleted = clear_omi_data(OWNER)

        for table in SHARE_TABLES:
            self.assertEqual(deleted[table.name], 1, table.name)
            self.assertEqual(_count(table, OTHER), 1, table.name)

    def test_visitor_chats_go_30_days_after_their_link_ends(self) -> None:
        revoke_all_share_links(OTHER)

        # OWNER's link runs 7 days, OTHER's was stopped today.
        with frozen_time(utc_now() + timedelta(days=29)):
            self.assertEqual(purge_expired_records()["share_chats"], 0)
        with frozen_time(utc_now() + timedelta(days=31)):
            self.assertEqual(purge_expired_records()["share_chats"], 2)
            self.assertEqual((_count(share_sessions, OTHER), _count(share_questions, OTHER)), (0, 0))
            self.assertEqual((_count(share_sessions, OWNER), _count(share_questions, OWNER)), (1, 1))
        with frozen_time(utc_now() + timedelta(days=38)):
            self.assertEqual(purge_expired_records()["share_chats"], 2)
        # The card and the link rows stay until the owner deletes them.
        self.assertEqual((_count(share_card_lines), _count(share_links)), (2, 2))
        self.assertEqual((_count(share_sessions), _count(share_questions)), (0, 0))


if __name__ == "__main__":
    unittest.main()
