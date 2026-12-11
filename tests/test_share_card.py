"""The "ask my AI" card: never topics, what a draft may be written from, and the owner's routes."""

import asyncio
import json
import os
import unittest
from unittest.mock import AsyncMock, patch

from fastapi.testclient import TestClient
from sqlalchemy import select

from agent.guest.card import (
    GAPS_BATCH,
    MAX_GAP_ANSWER_CHARS,
    MAX_LINES_PER_CONTEXT,
    MAX_OWN_WORDS_CHARS,
    NOT_ON_CARD_REASONS,
    OWN_WORDS_BATCH,
    Gap,
    card_gaps,
    card_sources,
    draft_card,
    lines_from_own_words,
    lines_with_proof,
    tidy_card,
)
from agent.guest.never import NeverCheckFailed, code_findings, never_topics_in, refusal_text
from agent.providers import draft_card_lines, find_card_gaps
from storage import (
    add_card_line,
    add_share_question,
    add_share_turn,
    create_share_link,
    start_share_session,
    unanswered_share_questions,
    approved_card_lines,
    create_agent_memory,
    delete_agent_memory,
    delete_conversation,
    delete_conversation_messages,
    list_card_lines,
    purge_expired_records,
    reset_db,
    save_conversation,
    update_card_line,
    update_vibe_card,
)
from storage.database import ENGINE
from storage.match_notes import get_match_notes, set_match_notes
from storage.schema import agent_usage_events, metadata, share_card_lines

OWNER, OTHER = "card-owner", "card-other"
# Planted in everything a draft must never be written from. None may reach a model.
CANARIES = ("CANARY-PRIVATE-VIBE", "CANARY-SENSITIVE", "CANARY-RELATIONSHIP", "CANARY-RULE", "CANARY-RETRACTED", "CANARY-CONTACT", "CANARY-CHAT")


def run(coroutine):
    return asyncio.run(coroutine)


def vibe_line(text: str) -> dict:
    return {"text": text, "evidence": [{"conversation_id": "c1", "message_index": 0, "sent_at": "2026-09-10T10:00:00+00:00"}]}


def memory(key: str, statement: str, **extra) -> dict:
    return create_agent_memory(
        {
            "user_id": OWNER,
            "kind": "semantic",
            "purposes": ["profile"],
            "key": key,
            "value": statement,
            "statement": statement,
            "confidence": 0.9,
            "importance": 0.5,
            "evidence": [{"conversation_id": "c1", "message_index": 0, "exact_quote": "hi", "observed_at": "2026-10-01T10:00:00Z"}],
            **extra,
        }
    )


def flags(*pairs: tuple[int, list[str]]) -> AsyncMock:
    """A check model that flags the given lines (by position) with the given topics."""
    return AsyncMock(return_value={"flags": [{"id": str(index), "topics": topics} for index, topics in pairs]})


def plant_owner() -> dict[str, dict]:
    """An owner with shareable sources and, next to each, something that must stay private."""
    save_conversation({"id": "c1", "status": "active", "messages": [{"role": "user", "content": "hi CANARY-CHAT"}]}, OWNER)
    update_vibe_card(
        OWNER,
        {
            "interests": vibe_line("Could talk about trains for hours."),
            "values": vibe_line("CANARY-PRIVATE-VIBE believes in fasting."),
        },
    )
    return {
        "work": memory("work.role", "Builds data tools for small shops.", importance=0.9),
        "sensitive": memory("health.note", "CANARY-SENSITIVE sees a doctor monthly.", sensitivity="sensitive"),
        "relationship": memory("rel.sister", "CANARY-RELATIONSHIP is close to a sister.", kind="relationship"),
        "rule": memory("style.short", "CANARY-RULE likes short replies.", kind="procedural"),
        "retracted": memory("old.city", "CANARY-RETRACTED lived in Pune.", status="retracted"),
        "contact": memory("mail", "CANARY-CONTACT mail is someone@example.com."),
    }


class NeverTopicsTest(unittest.TestCase):
    def test_code_finds_contact_details_and_long_quotes_and_nothing_else(self) -> None:
        for text in ("Mail me at someone@example.com.", "Call +91 98765 43210.", "See www.example.com/me.", "On Instagram as @some_handle.", "Find me on example.io."):
            self.assertEqual(code_findings(text), ["contacts"], text)
        self.assertEqual(code_findings('Once said "i really do not want to go back there again".'), ["quotes"])
        for text in ("Worked at a bank from 2019-2023.", 'Wrote "The Art of Small Data".', "Grew an app to 12000000 installs.", "Works in health tech and raised $2M."):
            self.assertEqual(code_findings(text), [], text)

    def test_the_model_judges_the_rest_and_never_sees_lines_code_already_settled(self) -> None:
        check = flags((1, ["health"]), (2, ["made_up_topic"]))
        with patch("agent.guest.never.check_card_lines", check):
            found = run(never_topics_in(["Mail someone@example.com", "Has asthma.", "Odd one.", "Builds data tools."], user_id=OWNER))

        self.assertEqual(found, [["contacts"], ["health"], ["private"], []])
        sent = json.loads(check.call_args.args[0])
        self.assertEqual([line["text"] for line in sent["lines"]], ["Has asthma.", "Odd one.", "Builds data tools."])
        self.assertNotIn("quotes", [topic["id"] for topic in sent["topics"]])
        self.assertEqual(check.call_args.kwargs["user_id"], OWNER)

    def test_no_model_call_when_code_settles_every_line(self) -> None:
        check = AsyncMock()
        with patch("agent.guest.never.check_card_lines", check):
            self.assertEqual(run(never_topics_in(["Mail someone@example.com"], user_id=OWNER)), [["contacts"]])
        check.assert_not_called()

    def test_a_check_that_fails_or_answers_badly_is_never_read_as_fine(self) -> None:
        for check in (
            AsyncMock(side_effect=RuntimeError("provider down")),
            AsyncMock(return_value={}),
            AsyncMock(return_value={"flags": "none"}),
            AsyncMock(return_value={"flags": [{"id": "7", "topics": ["health"]}]}),
            AsyncMock(return_value={"flags": [{"id": "0", "topics": "health"}]}),
        ):
            with patch("agent.guest.never.check_card_lines", check), self.assertRaises(NeverCheckFailed):
                run(never_topics_in(["Has asthma."], user_id=OWNER))

    def test_the_owner_is_told_which_topic(self) -> None:
        self.assertEqual(refusal_text(["health"]), "This line touches health. A card cannot hold that.")
        self.assertEqual(refusal_text(["caste", "private"]), "This line touches caste or community and a private topic. A card cannot hold that.")


class DraftTest(unittest.TestCase):
    def setUp(self) -> None:
        reset_db()
        self.memories = plant_owner()

    def test_sources_leave_out_everything_private(self) -> None:
        sources = card_sources(OWNER)

        self.assertEqual({(source.kind, source.id) for source in sources}, {("vibe", "interests"), ("memory", self.memories["work"]["id"])})
        self.assertFalse([canary for canary in CANARIES if canary in json.dumps([source.text for source in sources])])

    def test_nothing_private_reaches_the_draft_or_check_model_and_drafts_are_not_live(self) -> None:
        with patch("agent.guest.card.draft_card_lines", wraps=draft_card_lines) as draft, patch("agent.guest.never.check_card_lines", flags()) as check:
            drafted = run(draft_card(OWNER, "work"))

        sent = draft.call_args.args[0] + check.call_args.args[0]
        self.assertFalse([canary for canary in CANARIES if canary in sent])
        # Real ids stay in code: the model sees short ones.
        self.assertNotIn(self.memories["work"]["id"], sent)
        self.assertEqual({line["text"] for line in drafted.added}, {"Could talk about trains for hours.", "Builds data tools for small shops."})
        self.assertTrue(all(line["status"] == "draft" for line in drafted.added))
        self.assertEqual(approved_card_lines(OWNER, "work"), [])
        by_text = {line["text"]: line for line in list_card_lines(OWNER, "work")}
        self.assertEqual((by_text["Builds data tools for small shops."]["source_kind"], by_text["Builds data tools for small shops."]["source_id"]), ("memory", self.memories["work"]["id"]))
        self.assertEqual((by_text["Could talk about trains for hours."]["source_kind"], by_text["Could talk about trains for hours."]["source_id"]), ("vibe", "interests"))

    def test_the_draft_is_booked_to_the_owner_though_there_is_no_chat(self) -> None:
        run(draft_card(OWNER, "work"))

        with ENGINE.begin() as connection:
            rows = connection.execute(select(agent_usage_events.c.user_id, agent_usage_events.c.request_kind)).all()
        self.assertEqual([tuple(row) for row in rows], [(OWNER, "share_card_draft")])

    def test_bad_drafted_lines_are_dropped(self) -> None:
        writer = AsyncMock(
            return_value={
                "lines": [
                    {"text": "Builds data tools for small shops.", "from": ["s2"]},
                    {"text": "Has a made-up source.", "from": ["s99"]},
                    {"text": "Has no source."},
                    {"text": "builds data tools for small shops", "from": ["s2"]},
                    {"text": "Sees a doctor every month.", "from": ["s1"]},
                    {"text": "x" * 200, "from": ["s1"]},
                    "not a line",
                ]
            }
        )
        with patch("agent.guest.card.draft_card_lines", writer), patch("agent.guest.never.check_card_lines", flags((1, ["health"]))):
            drafted = run(draft_card(OWNER, "work"))

        self.assertEqual([line["text"] for line in drafted.added], ["Builds data tools for small shops."])
        self.assertEqual(drafted.skipped, 6)
        self.assertEqual(len(list_card_lines(OWNER, "work")), 1)

    def test_the_model_is_told_what_is_on_the_card_and_what_the_owner_removed(self) -> None:
        add_card_line(OWNER, "work", "Mentors two people.", source_kind="owner", status="approved")
        gone = add_card_line(OWNER, "work", "Hates meetings.", source_kind="owner", status="approved")
        update_card_line(OWNER, gone["id"], status="removed")
        writer = AsyncMock(return_value={"lines": [{"text": "Hates meetings.", "from": ["s1"]}]})

        with patch("agent.guest.card.draft_card_lines", writer):
            drafted = run(draft_card(OWNER, "work"))

        sent = json.loads(writer.call_args.args[0])
        self.assertEqual((sent["on_card"], sent["removed"], sent["context"]), (["Mentors two people."], ["Hates meetings."], "work"))
        # A removed line does not come back even when the model writes it again.
        self.assertEqual((drafted.added, drafted.skipped), ([], 1))

    def test_nothing_is_saved_when_the_lines_cannot_be_checked(self) -> None:
        with patch("agent.guest.never.check_card_lines", AsyncMock(side_effect=RuntimeError("down"))), self.assertRaises(NeverCheckFailed):
            run(draft_card(OWNER, "work"))
        self.assertEqual(list_card_lines(OWNER), [])

    def test_no_model_call_without_sources_or_room(self) -> None:
        writer = AsyncMock()
        with patch("agent.guest.card.draft_card_lines", writer):
            self.assertEqual(run(draft_card(OTHER, "work")).reason, "no_sources")
            for index in range(MAX_LINES_PER_CONTEXT):
                add_card_line(OWNER, "work", f"Line {index}.", source_kind="owner")
            self.assertEqual(run(draft_card(OWNER, "work")).reason, "card_full")
        writer.assert_not_called()


def plant_notes(*notes: tuple[str, str, str], chat: str = "c1") -> None:
    """Match notes as (id, kind, text), each proved by one message of `chat`."""
    proof = {"conversation_id": chat, "message_index": 0, "sent_at": "2026-09-10T10:00:00+00:00"}
    set_match_notes(OWNER, {"version": 1, "notes": [{"id": note_id, "kind": kind, "text": text, "evidence": [proof]} for note_id, kind, text in notes]})


class MoreSourcesTest(unittest.TestCase):
    """Omi's notes on who the owner is, and memories that also name someone else."""

    def setUp(self) -> None:
        reset_db()
        self.memories = plant_owner()
        plant_notes(
            ("n1", "wants", "Wants a badminton partner."),
            ("n2", "moment", "Is writing a workbook."),
            ("n3", "views", "CANARY-VIEW thinks luck beats work."),
            ("n4", "cannot_stand", "CANARY-CANNOT-STAND rude people."),
            ("n5", "loves", "Mail is CANARY-NOTE-CONTACT someone@example.com."),
        )
        self.with_friend = memory("club", "Runs a book club with CANARY-NAME on Sundays.", about=["CANARY-NAME"])

    def test_notes_are_sources_except_the_private_kinds(self) -> None:
        sources = {(source.kind, source.id): source for source in card_sources(OWNER)}

        self.assertEqual({key for key in sources if key[0] == "note"}, {("note", "n1"), ("note", "n2")})
        self.assertFalse(sources[("note", "n1")].others)

    def test_a_memory_that_names_someone_comes_without_the_name_and_is_marked(self) -> None:
        source = {(source.kind, source.id): source for source in card_sources(OWNER)}[("memory", self.with_friend["id"])]

        self.assertEqual((source.text, source.others), ("Runs a book club with [name] on Sundays.", True))
        with patch("agent.guest.card.draft_card_lines", wraps=draft_card_lines) as draft, patch("agent.guest.never.check_card_lines", flags()) as check:
            run(draft_card(OWNER, "personal"))
        sent = draft.call_args.args[0] + check.call_args.args[0]
        self.assertFalse([canary for canary in (*CANARIES, "CANARY-NAME", "CANARY-VIEW", "CANARY-CANNOT-STAND", "CANARY-NOTE-CONTACT") if canary in sent])
        marked = [item for item in json.loads(draft.call_args.args[0])["sources"] if item.get("others")]
        self.assertEqual([item["text"] for item in marked], ["Runs a book club with [name] on Sundays."])

    def test_a_drafted_line_that_still_points_at_someone_else_is_dropped(self) -> None:
        refs = {source.id: f"s{index}" for index, source in enumerate(card_sources(OWNER), start=1)}
        written = {"lines": [{"text": "Runs a book club with [name].", "from": [refs[self.with_friend["id"]]]}, {"text": "Runs a book club.", "from": [refs[self.with_friend["id"]]]}]}
        with patch("agent.guest.card.draft_card_lines", AsyncMock(return_value=written)), patch("agent.guest.never.check_card_lines", flags()):
            drafted = run(draft_card(OWNER, "personal"))

        self.assertEqual(([line["text"] for line in drafted.added], drafted.skipped), (["Runs a book club."], 1))

    def test_a_line_is_tied_to_the_memory_first_then_the_note_then_the_vibe_area(self) -> None:
        refs = {source.id: f"s{index}" for index, source in enumerate(card_sources(OWNER), start=1)}
        written = {
            "lines": [
                {"text": "From a note and a vibe line.", "from": [refs["n1"], refs["interests"]]},
                {"text": "From a memory and a note.", "from": [refs[self.memories["work"]["id"]], refs["n2"]]},
            ]
        }
        with patch("agent.guest.card.draft_card_lines", AsyncMock(return_value=written)), patch("agent.guest.never.check_card_lines", flags()):
            run(draft_card(OWNER, "work"))

        tied = {line["text"]: (line["source_kind"], line["source_id"]) for line in list_card_lines(OWNER, "work")}
        self.assertEqual(tied, {"From a note and a vibe line.": ("note", "n1"), "From a memory and a note.": ("memory", self.memories["work"]["id"])})

    def test_a_note_line_goes_when_its_proof_is_deleted_and_stays_when_the_note_is_only_rewritten(self) -> None:
        save_conversation({"id": "c2", "status": "active", "messages": [{"role": "user", "content": "hello"}]}, OWNER)
        plant_notes(("n1", "wants", "Wants a badminton partner."), chat="c2")
        add_card_line(OWNER, "personal", "Wants a badminton partner.", source_kind="note", source_id="n1", status="approved")
        add_card_line(OWNER, "personal", "Is writing a workbook.", source_kind="note", source_id="n2", status="approved")

        # A rebuild that drops n2 and keeps n1 under a new wording: both lines stay.
        set_match_notes(OWNER, {**get_match_notes(OWNER), "notes": [{**get_match_notes(OWNER)["notes"][0], "text": "Looks for a badminton partner."}]})
        tidy_card(OWNER)
        self.assertEqual(len(approved_card_lines(OWNER, "personal")), 2)

        # The chat that proved n1 is deleted: the note goes, and its line with it.
        self.assertTrue(delete_conversation("c2", OWNER))
        self.assertEqual(get_match_notes(OWNER)["notes"], [])
        self.assertEqual([line["text"] for line in approved_card_lines(OWNER, "personal")], ["Is writing a workbook."])

    def test_deleting_the_one_message_that_proved_a_note_takes_its_line_too(self) -> None:
        save_conversation({"id": "c3", "status": "active", "messages": [{"role": "user", "content": "one"}, {"role": "user", "content": "two"}]}, OWNER)
        proof = [{"conversation_id": "c3", "message_index": index, "sent_at": "2026-09-10T10:00:00+00:00"} for index in (0, 1)]
        set_match_notes(OWNER, {"version": 1, "notes": [{"id": "a", "kind": "loves", "text": "Loves trains.", "evidence": proof[:1]}, {"id": "b", "kind": "wants", "text": "Wants a hiking group.", "evidence": proof}]})
        add_card_line(OWNER, "personal", "Loves trains.", source_kind="note", source_id="a", status="approved")
        add_card_line(OWNER, "personal", "Wants a hiking group.", source_kind="note", source_id="b", status="approved")

        delete_conversation_messages(OWNER, "c3", [0])

        # Note b still has its second message as proof; note a had only the deleted one.
        self.assertEqual([note["id"] for note in get_match_notes(OWNER)["notes"]], ["b"])
        self.assertEqual([line["text"] for line in approved_card_lines(OWNER, "personal")], ["Wants a hiking group."])


def writes(*lines: tuple[str, list[str]]) -> AsyncMock:
    """A model that writes the given lines for the given cards."""
    return AsyncMock(return_value={"lines": [{"text": text, "cards": cards} for text, cards in lines]})


class OwnWordsTest(unittest.TestCase):
    """The owner tells Omi about themselves; Omi turns it into draft lines on the right cards."""

    def setUp(self) -> None:
        reset_db()

    def tell(self, text: str, writer: AsyncMock | None = None, check: AsyncMock | None = None):
        with patch("agent.guest.card.card_lines_from_own_words", writer) if writer else patch.dict(os.environ, {}), patch("agent.guest.never.check_card_lines", check or flags()):
            return run(lines_from_own_words(OWNER, text))

    def test_lines_are_drafts_on_the_cards_the_model_names_and_nothing_is_live(self) -> None:
        told = self.tell(
            "anything",
            writes(("Builds robots for farms.", ["work"]), ("Plays the tabla.", ["personal"]), ("Speaks Marathi and English.", ["work", "personal"]), ("Goes nowhere.", ["holiday"]), ("No card.", [])),
        )

        self.assertEqual((len(told.added), told.skipped, told.refused, told.full), (4, 2, [], []))
        self.assertEqual([line["text"] for line in list_card_lines(OWNER, "work")], ["Builds robots for farms.", "Speaks Marathi and English."])
        self.assertEqual([line["text"] for line in list_card_lines(OWNER, "personal")], ["Plays the tabla.", "Speaks Marathi and English."])
        self.assertEqual({(line["source_kind"], line["source_id"], line["status"]) for line in list_card_lines(OWNER)}, {("told", None, "draft")})
        self.assertEqual(approved_card_lines(OWNER, "work") + approved_card_lines(OWNER, "personal"), [])

    def test_a_never_topic_keeps_the_line_off_every_card_and_the_owner_is_told_which(self) -> None:
        told = self.tell(
            "anything",
            writes(("Has asthma.", ["work", "personal"]), ("Builds robots.", ["work"]), ("Earns well.", ["work"])),
            flags((0, ["health"]), (2, ["money", "health"])),
        )

        self.assertEqual(([line["text"] for line in told.added], told.skipped, told.refused), (["Builds robots."], 2, ["health", "money"]))
        self.assertEqual([line["text"] for line in list_card_lines(OWNER)], ["Builds robots."])

    def test_repeats_removed_lines_long_lines_and_lines_past_the_room_are_dropped(self) -> None:
        add_card_line(OWNER, "work", "Builds robots for farms.", source_kind="owner", status="approved")
        gone = add_card_line(OWNER, "work", "Likes cricket.", source_kind="owner", status="approved")
        update_card_line(OWNER, gone["id"], status="removed")
        for index in range(MAX_LINES_PER_CONTEXT - 1):
            add_card_line(OWNER, "personal", f"Line {index}.", source_kind="owner", status="approved")
        writer = writes(
            ("builds robots for farms", ["work", "personal"]),  # on the work card already: goes on personal only
            ("Likes cricket!", ["work"]),  # the owner took it off
            ("x" * 161, ["work"]),
            ("Plays the tabla.", ["personal"]),  # personal is full by now
            ("Is new.", ["work"]),
            ("Is new.", ["work"]),
        )

        told = self.tell("anything", writer)

        self.assertEqual([(line["context"], line["text"]) for line in told.added], [("personal", "builds robots for farms"), ("work", "Is new.")])
        self.assertEqual(told.skipped, 4)
        sent = json.loads(writer.call_args.args[0])
        self.assertEqual((sent["cards"]["work"]["on_card"], sent["cards"]["work"]["removed"]), (["Builds robots for farms."], ["Likes cricket."]))
        self.assertEqual((sent["cards"]["work"]["max_lines"], sent["cards"]["personal"]["max_lines"]), (OWN_WORDS_BATCH, 1))

    def test_a_full_card_is_not_written_for_and_two_full_cards_cost_no_model_call(self) -> None:
        for index in range(MAX_LINES_PER_CONTEXT):
            add_card_line(OWNER, "work", f"Line {index}.", source_kind="owner", status="approved")
        writer = writes(("Plays the tabla.", ["work", "personal"]))
        told = self.tell("anything", writer)
        self.assertEqual((told.full, [line["context"] for line in told.added]), (["work"], ["personal"]))
        self.assertEqual(list(json.loads(writer.call_args.args[0])["cards"]), ["personal"])

        for index in range(MAX_LINES_PER_CONTEXT - 1):
            add_card_line(OWNER, "personal", f"Line {index}.", source_kind="owner", status="approved")
        silent = AsyncMock()
        self.assertEqual(self.tell("anything", silent).full, ["work", "personal"])
        silent.assert_not_called()

    def test_contact_details_never_reach_the_model_and_the_text_is_not_kept(self) -> None:
        writer = writes(("Builds robots for farms.", ["work"]))
        self.tell("CANARY-TOLD I build robots for farms. Mail someone@example.com or call +91 98765 43210, see www.example.com/me.", writer)

        sent = writer.call_args.args[0]
        for detail in ("someone@example.com", "98765", "www.example.com"):
            self.assertNotIn(detail, sent)
        self.assertIn("CANARY-TOLD I build robots for farms.", sent)
        with ENGINE.begin() as connection:
            kept = [table.name for table in metadata.sorted_tables if "CANARY-TOLD" in str(connection.execute(select(table)).all())]
        self.assertEqual(kept, [])

    def test_nothing_is_saved_when_the_lines_cannot_be_checked(self) -> None:
        with self.assertRaises(NeverCheckFailed):
            self.tell("anything", writes(("Builds robots.", ["work"])), AsyncMock(side_effect=RuntimeError("down")))
        self.assertEqual(list_card_lines(OWNER), [])

    def test_empty_and_too_long_texts_are_refused_before_any_model_call(self) -> None:
        silent = AsyncMock()
        for text in ("", "   \n ", "x" * (MAX_OWN_WORDS_CHARS + 1)):
            with self.assertRaises(ValueError):
                self.tell(text, silent)
        silent.assert_not_called()

    def test_the_call_is_booked_to_the_owner_under_its_own_kind(self) -> None:
        # The stand-in model makes one line of each sentence, on both cards.
        told = self.tell("Builds robots for farms. Plays the tabla.")

        self.assertEqual(len(told.added), 4)
        with ENGINE.begin() as connection:
            rows = connection.execute(select(agent_usage_events.c.user_id, agent_usage_events.c.request_kind)).all()
        self.assertEqual([tuple(row) for row in rows], [(OWNER, "share_card_tell")])


def visitor_asks(owner: str, context: str, *turns: tuple[str, str, str | None], mark: str = "v") -> tuple[dict, str]:
    """A visitor chat on a new link of `owner`: turns are (question, outcome, reason)."""
    link, _token = create_share_link(owner, context, "test link")
    chat = start_share_session(link, mark, adult_ok=True)["id"]
    for question, outcome, reason in turns:
        add_share_turn(chat, link["id"], {"question": question, "answer": "said", "outcome": outcome, "reason": reason})
    return link, chat


def asks(*questions: tuple[str, list[str]]) -> AsyncMock:
    """A model that picks the given gap questions, each standing for the given visitor questions."""
    return AsyncMock(return_value={"questions": [{"text": text, "from": refs} for text, refs in questions]})


class GapsTest(unittest.TestCase):
    """What the card cannot answer yet: visitors' unanswered questions and Omi's own guesses."""

    def setUp(self) -> None:
        reset_db()
        self.memories = plant_owner()
        add_card_line(OWNER, "work", "Builds data tools for small shops.", source_kind="owner", status="approved")
        gone = add_card_line(OWNER, "work", "Likes cricket.", source_kind="owner", status="approved")
        update_card_line(OWNER, gone["id"], status="removed")

    def test_only_questions_the_card_could_not_answer_count_and_a_passed_on_one_does_not(self) -> None:
        link, chat = visitor_asks(
            OWNER,
            "work",
            ("What does she build?", "answered", None),
            ("Where did she study?", "fallback", "not_known"),
            ("What is her salary?", "fallback", "never_topic"),
            ("Does she mentor?", "fallback", "check_failed"),
            ("Is she hiring?", "fallback", "not_on_card"),
            ("Does she speak Hindi?", "fallback", "no_card_line"),
        )
        add_share_question(link, chat, "Is she hiring?")
        visitor_asks(OWNER, "work", ("where did she  STUDY?", "fallback", "not_known"), ("Which city?", "fallback", "empty_card"), mark="w")
        visitor_asks(OWNER, "personal", ("Does she run?", "fallback", "not_known"))
        visitor_asks(OTHER, "work", ("Someone else's link?", "fallback", "not_known"))

        found = unanswered_share_questions(OWNER, "work", NOT_ON_CARD_REASONS)

        self.assertEqual(sorted(found), sorted(["Which city?", "where did she STUDY?", "Does she speak Hindi?"]))
        self.assertEqual(unanswered_share_questions(OWNER, "personal", NOT_ON_CARD_REASONS), ["Does she run?"])
        self.assertEqual(len(unanswered_share_questions(OWNER, "work", NOT_ON_CARD_REASONS, limit=2)), 2)

    def test_the_model_sees_the_card_and_the_visitors_questions_and_nothing_else_omi_knows(self) -> None:
        visitor_asks(OWNER, "work", ("Where did she study? Mail me at someone@example.com", "fallback", "not_known"))
        with patch("agent.guest.card.find_card_gaps", wraps=find_card_gaps) as finder:
            gaps = run(card_gaps(OWNER, "work", skip=["  Already   shown? "]))

        self.assertEqual(gaps, [Gap("Where did she study? Mail me at [contact]", 1)])
        sent = finder.call_args.args[0]
        self.assertFalse([canary for canary in (*CANARIES, "someone@example.com", "trains for hours") if canary in sent])
        payload = json.loads(sent)
        self.assertEqual((payload["context"], payload["card"], payload["removed"], payload["skip"], payload["max_questions"]), ("work", ["Builds data tools for small shops."], ["Likes cricket."], ["Already shown?"], GAPS_BATCH))
        self.assertEqual(len(payload["never"]), 11)
        # Nothing is saved, and the call is booked to the owner.
        self.assertEqual([line["text"] for line in list_card_lines(OWNER)], ["Builds data tools for small shops."])
        with ENGINE.begin() as connection:
            rows = connection.execute(select(agent_usage_events.c.user_id, agent_usage_events.c.request_kind)).all()
        self.assertEqual([tuple(row) for row in rows], [(OWNER, "share_card_gaps")])

    def test_bad_questions_are_dropped_and_what_visitors_asked_comes_first(self) -> None:
        visitor_asks(OWNER, "work", ("Where did she study?", "fallback", "not_known"), ("Which college?", "fallback", "not_known"), ("Does she mentor?", "fallback", "not_known"))
        finder = asks(
            ("How do you like to work with people?", []),
            ("Do you mentor?", ["v1", "v9"]),
            ("Where did you study?", ["v2", "v3", "v3"]),
            ("where did you study", []),
            ("Already shown", []),
            ("Can people mail you at someone@example.com?", []),
            ("x" * 161, []),
            ("", []),
            ("What are you learning now?", []),
            ("Four?", []),
            ("Five?", []),
            ("Six?", []),
        )
        with patch("agent.guest.card.find_card_gaps", finder):
            gaps = run(card_gaps(OWNER, "work", skip=["Already shown?"]))

        self.assertEqual(
            gaps,
            [Gap("Where did you study?", 2), Gap("Do you mentor?", 1), Gap("How do you like to work with people?", 0), Gap("What are you learning now?", 0), Gap("Four?", 0)],
        )

    def test_a_card_with_no_lines_and_no_visitors_still_gets_questions(self) -> None:
        finder = asks(("What do you do?", []))
        with patch("agent.guest.card.find_card_gaps", finder):
            self.assertEqual(run(card_gaps(OTHER, "personal")), [Gap("What do you do?", 0)])
        self.assertEqual((json.loads(finder.call_args.args[0])["card"], json.loads(finder.call_args.args[0])["asked"]), ([], []))

    def test_an_answer_becomes_a_draft_on_that_card_only(self) -> None:
        writer = writes(("Studied physics in Pune.", ["work", "personal"]), ("Only personal.", ["personal"]))
        with patch("agent.guest.card.card_lines_from_own_words", writer), patch("agent.guest.never.check_card_lines", flags()):
            told = run(lines_from_own_words(OWNER, "Physics, in Pune", question="Where did you study? someone@example.com", only="work"))

        self.assertEqual([(line["context"], line["text"], line["status"], line["source_kind"]) for line in told.added], [("work", "Studied physics in Pune.", "draft", "told")])
        payload = json.loads(writer.call_args.args[0])
        self.assertEqual((list(payload["cards"]), payload["question"], payload["text"]), (["work"], "Where did you study? [contact]", "Physics, in Pune"))
        self.assertEqual(list_card_lines(OWNER, "personal"), [])


class ProofTest(unittest.TestCase):
    """The owner sees what each of Omi's lines is based on; nobody else does."""

    def setUp(self) -> None:
        reset_db()
        save_conversation(
            {
                "id": "c1",
                "status": "active",
                "messages": [
                    {"role": "user", "content": "i   build data tools for small shops"},
                    {"role": "assistant", "content": "CANARY-OMI-SAID nice"},
                    {"role": "user", "content": "x" * 300},
                ],
            },
            OWNER,
        )
        proof = lambda index: {"conversation_id": "c1", "message_index": index, "sent_at": "2026-09-10T10:00:00+00:00"}  # noqa: E731
        update_vibe_card(OWNER, {"interests": {"text": "Could talk about trains for hours.", "evidence": [proof(0), proof(1), proof(2), proof(9)]}})
        set_match_notes(OWNER, {"version": 1, "notes": [{"id": "n1", "kind": "wants", "text": "Wants a badminton partner.", "evidence": [proof(0)]}]})
        self.memory = memory("work.role", "Builds data tools with Farhan.", about=["Farhan"])

    def lines(self) -> dict[str, dict]:
        add_card_line(OWNER, "work", "Talks about trains.", source_kind="vibe", source_id="interests", status="draft")
        add_card_line(OWNER, "work", "Wants a badminton partner.", source_kind="note", source_id="n1,gone", status="draft")
        add_card_line(OWNER, "work", "Builds data tools.", source_kind="memory", source_id=self.memory["id"], status="approved")
        add_card_line(OWNER, "work", "Told line.", source_kind="told", status="draft")
        add_card_line(OWNER, "work", "My own line.", source_kind="owner", status="approved")
        add_card_line(OWNER, "work", "Source is gone.", source_kind="note", source_id="gone", status="draft")
        return {line["text"]: line for line in lines_with_proof(OWNER, list_card_lines(OWNER))}

    def test_each_line_of_omis_carries_its_source_and_the_owners_own_messages(self) -> None:
        lines = self.lines()

        vibe = lines["Talks about trains."]["proof"]
        self.assertEqual([(item["kind"], item["text"]) for item in vibe], [("vibe", "Could talk about trains for hours.")])
        # Newest first; Omi's own message and a message that does not exist are not proof.
        self.assertEqual([quote["message_index"] for quote in vibe[0]["quotes"]], [2, 0])
        self.assertEqual(len(vibe[0]["quotes"][0]["quote"]), 200)
        self.assertEqual(vibe[0]["quotes"][1], {"quote": "i build data tools for small shops", "conversation_id": "c1", "message_index": 0, "sent_at": "2026-09-10T10:00:00+00:00"})
        self.assertEqual([(item["kind"], item["text"], len(item["quotes"])) for item in lines["Wants a badminton partner."]["proof"]], [("note", "Wants a badminton partner.", 1)])
        # The owner reads their own memory as it is, with the words they said.
        self.assertEqual(lines["Builds data tools."]["proof"], [{"kind": "memory", "text": "Builds data tools with Farhan.", "quotes": [{"quote": "hi", "conversation_id": "c1", "message_index": 0, "sent_at": "2026-10-01T10:00:00Z"}]}])
        self.assertEqual(lines["Source is gone."]["proof"], [])
        self.assertNotIn("proof", lines["Told line."])
        self.assertNotIn("proof", lines["My own line."])
        self.assertNotIn("CANARY-OMI-SAID", json.dumps(list(lines.values())))

    def test_proof_goes_when_the_chat_goes_and_never_reaches_a_visitor(self) -> None:
        self.lines()
        self.assertFalse([key for line in approved_card_lines(OWNER, "work") for key in line if key == "proof"])
        delete_conversation("c1", OWNER)
        left = {line["text"]: line for line in lines_with_proof(OWNER, list_card_lines(OWNER))}
        self.assertEqual([quote for line in left.values() for item in line.get("proof", []) for quote in item["quotes"]], [])


class DeadSourceTest(unittest.TestCase):
    def setUp(self) -> None:
        reset_db()
        self.memories = plant_owner()
        run(draft_card(OWNER, "work"))
        for line in list_card_lines(OWNER, "work"):
            update_card_line(OWNER, line["id"], status="approved")

    def test_a_line_stops_being_served_the_moment_its_memory_is_deleted(self) -> None:
        self.assertEqual(len(approved_card_lines(OWNER, "work")), 2)

        delete_agent_memory(self.memories["work"]["id"], OWNER)

        self.assertEqual([line["text"] for line in approved_card_lines(OWNER, "work")], ["Could talk about trains for hours."])
        # The daily cleanup then deletes the row, text and all.
        self.assertEqual(purge_expired_records()["share_card_lines"], 1)
        with ENGINE.begin() as connection:
            kinds = connection.execute(select(share_card_lines.c.source_kind)).scalars().all()
        self.assertEqual(kinds, ["vibe"])


class CardRoutesTest(unittest.TestCase):
    def setUp(self) -> None:
        reset_db()
        from api.main import app
        from security.auth import CurrentUser, require_user

        self.user = OWNER
        app.dependency_overrides[require_user] = lambda: CurrentUser(id=self.user, email="owner@example.com", display_name="Riya Sen")
        self.app = app
        self.client = TestClient(app)
        self.switch = patch.dict(os.environ, {"SHARE_LINKS_ENABLED": "true"})
        self.switch.start()

    def tearDown(self) -> None:
        self.switch.stop()
        self.app.dependency_overrides.clear()

    def _add(self, text: str, check: AsyncMock | None = None, context: str = "work"):
        with patch("agent.guest.never.check_card_lines", check or flags()):
            return self.client.post("/api/me/card/lines", json={"context": context, "text": text})

    def test_the_routes_do_not_exist_while_the_switch_is_off(self) -> None:
        with patch.dict(os.environ, {"SHARE_LINKS_ENABLED": "false"}):
            for response in (
                self.client.get("/api/me/card"),
                self.client.post("/api/me/card/draft", json={"context": "work"}),
                self.client.post("/api/me/card/tell", json={"text": "Builds data tools."}),
                self.client.post("/api/me/card/gaps", json={"context": "work"}),
                self.client.post("/api/me/card/gaps/answer", json={"context": "work", "question": "Where did you study?", "answer": "Pune"}),
                self.client.post("/api/me/card/lines", json={"context": "work", "text": "Builds data tools."}),
                self.client.patch("/api/me/card/lines/x", json={"status": "approved"}),
            ):
                self.assertEqual(response.status_code, 404)
        self.assertEqual(list_card_lines(OWNER), [])

    def test_omi_drafts_the_owner_approves_and_only_then_is_a_line_live(self) -> None:
        plant_owner()

        body = self.client.post("/api/me/card/draft", json={"context": "work"}).json()

        self.assertEqual((len(body["added"]), body["skipped"], body["reason"]), (2, 0, None))
        self.assertEqual(approved_card_lines(OWNER, "work"), [])
        line_id = body["added"][0]["id"]
        with patch("agent.guest.never.check_card_lines", flags()):
            approved = self.client.patch(f"/api/me/card/lines/{line_id}", json={"status": "approved"}).json()["line"]
        self.assertEqual(approved["status"], "approved")
        self.assertEqual([line["id"] for line in approved_card_lines(OWNER, "work")], [line_id])
        # The other context and the other draft stay out.
        self.assertEqual(approved_card_lines(OWNER, "personal"), [])
        card = self.client.get("/api/me/card", params={"context": "work"}).json()
        self.assertEqual(sorted(line["status"] for line in card["lines"]), ["approved", "draft"])

    def test_the_owner_tells_omi_and_gets_drafts_on_both_cards(self) -> None:
        writer = writes(("Builds robots for farms.", ["work"]), ("Plays the tabla.", ["personal"]), ("Has asthma.", ["personal"]))
        with patch("agent.guest.card.card_lines_from_own_words", writer), patch("agent.guest.never.check_card_lines", flags((2, ["health"]))):
            response = self.client.post("/api/me/card/tell", json={"text": "I build robots for farms, play the tabla and have asthma."})

        self.assertEqual(response.status_code, 200)
        body = response.json()
        self.assertEqual([(line["context"], line["text"], line["status"], line["source_kind"]) for line in body["added"]], [("work", "Builds robots for farms.", "draft", "told"), ("personal", "Plays the tabla.", "draft", "told")])
        self.assertEqual((body["skipped"], body["refused"], body["full"], len(body["lines"])), (1, ["health"], [], 2))
        self.assertEqual(approved_card_lines(self.user, "work"), [])

    def test_own_words_bad_input_and_a_model_that_is_down(self) -> None:
        self.assertEqual(self.client.post("/api/me/card/tell", json={"text": ""}).status_code, 422)
        self.assertEqual(self.client.post("/api/me/card/tell", json={"text": "x" * (MAX_OWN_WORDS_CHARS + 1)}).status_code, 422)
        self.assertEqual(self.client.post("/api/me/card/tell", json={"text": "   "}).status_code, 422)
        with patch("agent.guest.card.card_lines_from_own_words", AsyncMock(side_effect=RuntimeError("down"))):
            self.assertEqual(self.client.post("/api/me/card/tell", json={"text": "I build robots."}).status_code, 503)
        with patch("agent.guest.card.card_lines_from_own_words", writes(("Builds robots.", ["work"]))), patch("agent.guest.never.check_card_lines", AsyncMock(side_effect=RuntimeError("down"))):
            self.assertEqual(self.client.post("/api/me/card/tell", json={"text": "I build robots."}).status_code, 503)
        self.assertEqual(list_card_lines(self.user), [])

    def test_the_card_page_gets_the_proof_and_the_visitor_page_does_not(self) -> None:
        update_vibe_card(self.user, {"interests": vibe_line("Could talk about trains for hours.")})
        made = add_card_line(self.user, "work", "Talks about trains.", source_kind="vibe", source_id="interests", status="draft")

        (line,) = self.client.get("/api/me/card", params={"context": "work"}).json()["lines"]
        self.assertEqual([(item["kind"], item["text"]) for item in line["proof"]], [("vibe", "Could talk about trains for hours.")])
        approved = self.client.patch(f"/api/me/card/lines/{made['id']}", json={"status": "approved"}).json()["line"]
        self.assertEqual((approved["status"], approved["proof"][0]["kind"]), ("approved", "vibe"))

        _link, token = create_share_link(self.user, "work", "test")
        with patch.dict(os.environ, {"SHARE_LINKS_ENABLED": "true"}):
            page = self.client.get(f"/api/public/s/{token}")
        self.assertEqual(page.status_code, 200)
        self.assertFalse([word for word in ("proof", "trains for hours", "quotes") if word in page.text])

    def test_the_owner_sees_gaps_answers_one_and_gets_a_draft(self) -> None:
        visitor_asks(self.user, "work", ("Where did she study?", "fallback", "not_known"))
        with patch("agent.guest.card.find_card_gaps", asks(("Where did you study?", ["v1"]), ("What are you learning now?", []))) as finder:
            response = self.client.post("/api/me/card/gaps", json={"context": "work", "skip": ["Do you mentor?"]})

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), {"context": "work", "gaps": [{"text": "Where did you study?", "asked": 1}, {"text": "What are you learning now?", "asked": 0}]})
        self.assertEqual(json.loads(finder.call_args.args[0])["skip"], ["Do you mentor?"])

        with patch("agent.guest.card.card_lines_from_own_words", writes(("Studied physics in Pune.", ["work"]), ("Has asthma.", ["work"]))), patch("agent.guest.never.check_card_lines", flags((1, ["health"]))):
            answered = self.client.post("/api/me/card/gaps/answer", json={"context": "work", "question": "Where did you study?", "answer": "Physics in Pune. I have asthma."})

        body = answered.json()
        self.assertEqual(answered.status_code, 200)
        self.assertEqual(([(line["text"], line["status"]) for line in body["added"]], body["refused"], body["full"], body["context"]), ([("Studied physics in Pune.", "draft")], ["health"], False, "work"))
        self.assertEqual([line["text"] for line in body["lines"]], ["Studied physics in Pune."])
        self.assertEqual(approved_card_lines(self.user, "work"), [])

    def test_gaps_bad_input_and_a_model_that_is_down(self) -> None:
        answer = {"context": "work", "question": "Where did you study?", "answer": "Pune"}
        for body in ({**answer, "answer": ""}, {**answer, "question": ""}, {**answer, "answer": "x" * (MAX_GAP_ANSWER_CHARS + 1)}, {**answer, "context": "holiday"}, {**answer, "answer": "   "}):
            self.assertEqual(self.client.post("/api/me/card/gaps/answer", json=body).status_code, 422, body)
        self.assertEqual(self.client.post("/api/me/card/gaps", json={"context": "holiday"}).status_code, 422)
        self.assertEqual(self.client.post("/api/me/card/gaps", json={"context": "work", "skip": ["x"] * 41}).status_code, 422)
        with patch("agent.guest.card.find_card_gaps", AsyncMock(side_effect=RuntimeError("down"))):
            self.assertEqual(self.client.post("/api/me/card/gaps", json={"context": "work"}).status_code, 503)
        with patch("agent.guest.card.card_lines_from_own_words", AsyncMock(side_effect=RuntimeError("down"))):
            self.assertEqual(self.client.post("/api/me/card/gaps/answer", json=answer).status_code, 503)
        self.assertEqual(list_card_lines(self.user), [])

    def test_the_owners_own_line_is_live_at_once(self) -> None:
        response = self._add("  Mentors two\npeople.  ")

        self.assertEqual(response.status_code, 201)
        self.assertEqual((response.json()["line"]["text"], response.json()["line"]["status"], response.json()["line"]["source_kind"]), ("Mentors two people.", "approved", "owner"))
        self.assertEqual(len(approved_card_lines(OWNER, "work")), 1)

    def test_a_never_topic_is_refused_for_the_owners_own_line_too(self) -> None:
        refused = self._add("Has asthma since childhood.", flags((0, ["health"])))
        contact = self._add("Mail me at someone@example.com.", AsyncMock(side_effect=AssertionError("code settles this")))

        self.assertEqual((refused.status_code, refused.json()["detail"]), (422, "This line touches health. A card cannot hold that."))
        self.assertEqual((contact.status_code, contact.json()["detail"]), (422, "This line touches contact details. A card cannot hold that."))
        self.assertEqual(list_card_lines(OWNER), [])

    def test_a_line_nobody_could_check_is_not_saved_or_approved(self) -> None:
        down = AsyncMock(side_effect=RuntimeError("provider down"))
        self.assertEqual(self._add("Builds data tools.", down).status_code, 503)
        self.assertEqual(list_card_lines(OWNER), [])

        draft = add_card_line(OWNER, "work", "Mentors two people.", source_kind="memory", source_id="gone")
        with patch("agent.guest.never.check_card_lines", down):
            self.assertEqual(self.client.patch(f"/api/me/card/lines/{draft['id']}", json={"status": "approved"}).status_code, 503)
        self.assertEqual(approved_card_lines(OWNER, "work"), [])

    def test_an_edit_into_a_never_topic_is_refused_and_the_old_line_stays(self) -> None:
        line = self._add("Builds data tools.").json()["line"]

        with patch("agent.guest.never.check_card_lines", flags((0, ["politics"]))):
            response = self.client.patch(f"/api/me/card/lines/{line['id']}", json={"text": "Campaigns for a party."})

        self.assertEqual(response.status_code, 422)
        self.assertEqual([item["text"] for item in approved_card_lines(OWNER, "work")], ["Builds data tools."])

    def test_remove_needs_no_check_and_a_removed_line_is_gone_for_good(self) -> None:
        line = self._add("Builds data tools.").json()["line"]

        with patch("agent.guest.never.check_card_lines", AsyncMock(side_effect=AssertionError("no check to remove"))):
            removed = self.client.patch(f"/api/me/card/lines/{line['id']}", json={"status": "removed"})

        self.assertEqual(removed.json()["line"]["status"], "removed")
        self.assertEqual(self.client.get("/api/me/card").json()["lines"], [])
        with patch("agent.guest.never.check_card_lines", flags()):
            self.assertEqual(self.client.patch(f"/api/me/card/lines/{line['id']}", json={"status": "approved"}).status_code, 404)

    def test_another_owner_cannot_touch_the_line(self) -> None:
        line = self._add("Builds data tools.").json()["line"]
        self.user = OTHER

        with patch("agent.guest.never.check_card_lines", flags()):
            response = self.client.patch(f"/api/me/card/lines/{line['id']}", json={"status": "removed"})

        self.assertEqual(response.status_code, 404)
        self.assertEqual(self.client.get("/api/me/card").json()["lines"], [])
        self.assertEqual(len(approved_card_lines(OWNER, "work")), 1)

    def test_bad_input_and_a_full_card(self) -> None:
        self.assertEqual(self._add("x" * 161).status_code, 422)
        self.assertEqual(self._add("Likes trains.", context="dating").status_code, 422)
        self.assertEqual(self.client.patch("/api/me/card/lines/x", json={}).status_code, 422)
        self.assertEqual(self.client.get("/api/me/card", params={"context": "dating"}).status_code, 422)
        for index in range(MAX_LINES_PER_CONTEXT):
            add_card_line(OWNER, "work", f"Line {index}.", source_kind="owner")
        self.assertEqual(self._add("One more.").status_code, 409)

    def test_opening_the_card_drops_lines_whose_vibe_line_the_owner_rejected(self) -> None:
        plant_owner()
        self.client.post("/api/me/card/draft", json={"context": "personal"})
        self.assertEqual(len(self.client.get("/api/me/card").json()["lines"]), 2)

        self.client.delete("/api/me/vibe/interests")

        self.assertEqual([line["source_kind"] for line in self.client.get("/api/me/card").json()["lines"]], ["memory"])


if __name__ == "__main__":
    unittest.main()
