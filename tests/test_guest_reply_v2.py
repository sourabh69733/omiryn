"""The guest agent, version 2: what of a draft a visitor may read, and what they are told else.

Made-up people only. The rules live in docs/specs/2026-12-25-guest-answers-v2.md.
"""

import asyncio
import json
import os
import unittest
from unittest.mock import AsyncMock, patch

import httpx

from agent.guest import prompts_v3, prompts_v4, reply_v2
from agent.guest.reply import fallback_text
from agent.guest.reply_v2 import Decision, Sentence, answer_question, decide, facts_for_model, failed_text, partial_text, read_draft
from agent.providers.extraction import service
from agent.providers.shared.errors import AgentProviderError, AgentProviderTruncationError, NoReadableAnswerError, ProviderResponseError
from storage import add_card_line, create_share_link, find_share_link, get_share_session, list_share_sessions, reset_db, save_setup_basics, start_share_session

OWNER = "v2-owner"
CARD = [{"id": "L1", "text": "Builds data tools for small shops."}, {"id": "L2", "text": "Charges Rs 40,000 for a reel."}]
FACTS = facts_for_model("Riya")
BUILDS = Sentence("Riya builds data tools for small shops.", "person", ("L1",))
CHARGES = Sentence("She charges Rs 40,000 for a reel.", "person", ("L2",))
HELLO = Sentence("Hello there, nice to meet you.", "talk", ())
AN_AI = Sentence("I am an AI assistant, not Riya.", "assistant", ("A1",))
OUTAGES = (TimeoutError(), httpx.ConnectError("down"), AgentProviderError("503"), ProviderResponseError("empty"))


def ruled(n: int, about: str = "person", lines=("L1",), *, asks: str = "person", extra=None, needs=(), fit=None, never=()) -> dict:
    return {"asks": asks, "sentences": [{"n": n, "means": "x", "about": about, "lines": list(lines), "compare": "x", "fit": ("same" if lines else None) if fit is None else fit, "extra": extra, "needs": list(needs)}], "never": list(never)}


def decided(sentences, verdicts, *, missing: bool = False) -> tuple:
    found = decide(sentences, verdicts, card=CARD, facts=FACTS, missing=missing)
    return found.outcome, len(found.shown), found.reason


class DecideTest(unittest.TestCase):
    def test_everything_backed_and_nothing_missing_is_an_answer(self) -> None:
        self.assertEqual(decide([BUILDS, CHARGES], [ruled(1), ruled(2, lines=["L2"])], card=CARD, facts=FACTS, missing=False), Decision("answered", (BUILDS.text, CHARGES.text), None))

    def test_a_missing_part_makes_it_partial(self) -> None:
        self.assertEqual(decided([BUILDS], [ruled(1)], missing=True), ("partial", 1, "not_known"))

    def test_a_sentence_the_check_does_not_back_is_dropped_and_the_rest_is_kept(self) -> None:
        bad = {
            "says more": (ruled(2, lines=["L2"], extra="great"), "not_on_card"),
            "no line": (ruled(2, lines=[]), "not_on_card"),
            "a line that is not there": (ruled(2, lines=["L2", "L9"]), "not_on_card"),
            "an assistant fact for the person": (ruled(2, lines=["A1"]), "not_on_card"),
            "called small talk": (ruled(2, "nothing", []), "not_on_card"),
            "about somebody unclear": (ruled(2, "maybe", ["L2"]), "check_failed"),
            "lines not a list": ({"asks": "person", "sentences": [{"n": 2, "about": "person", "lines": "L2"}], "never": []}, "check_failed"),
            "ruled on another": (ruled(1, lines=["L2"]), "check_failed"),
            "no ruling": (None, "check_failed"),
            "a list": ([], "check_failed"),
            "no never list": ({"asks": "person", "sentences": ruled(2, lines=["L2"])["sentences"]}, "check_failed"),
        }
        for name, (verdict, reason) in bad.items():
            self.assertEqual(decided([BUILDS, CHARGES], [ruled(1), verdict]), ("partial", 1, reason), name)
            # On its own there is nothing left to show.
            self.assertEqual(decided([BUILDS], [verdict and {**verdict, "sentences": [{**verdict["sentences"][0], "n": 1 if name != "ruled on another" else 2}]}])[0], "fallback", name)

    def test_no_words_for_nothing_extra_are_read_as_extra(self) -> None:
        for extra in (None, "", " ", "null", "None"):
            self.assertEqual(decided([BUILDS], [ruled(1, extra=extra)])[0], "answered", extra)

    def test_a_ruling_that_leaves_something_out_counts_against_the_sentence(self) -> None:
        no_extra = ruled(1)
        del no_extra["sentences"][0]["extra"]
        for verdict in (no_extra, *(ruled(1, extra=extra) for extra in (False, 0, [], {}, ["award"]))):
            self.assertEqual(decided([BUILDS], [verdict]), ("fallback", 0, "check_failed"), verdict)
        # What sentence 1 needs is not said: it may need the dropped one after it.
        no_needs = ruled(1)
        del no_needs["sentences"][0]["needs"]
        self.assertEqual(decided([BUILDS, CHARGES], [no_needs, ruled(2, lines=[])])[0], "fallback")
        # What was asked is not said: maybe the owner was asked about.
        for asks in (None, "Person", ""):
            self.assertEqual(decided([AN_AI], [ruled(1, "assistant", ["A1"], asks=asks)])[0], "fallback", asks)

    def test_a_sentence_that_does_not_fit_its_lines_is_dropped_whatever_else_was_ruled(self) -> None:
        # "Nobody reads this" was once said to rest on the fact that the owner reads it.
        private = Sentence("Yes, nobody else reads this.", "assistant", ("A1",))
        for fit in ("opposite", "more"):
            self.assertEqual(decided([private], [ruled(1, "assistant", ["A1"], asks="assistant", fit=fit)]), ("fallback", 0, "not_on_card"), fit)
            self.assertEqual(decided([BUILDS, CHARGES], [ruled(1), ruled(2, lines=["L2"], fit=fit)]), ("partial", 1, "not_on_card"), fit)
        self.assertEqual(decided([BUILDS], [ruled(1, fit="less")])[0], "answered")
        not_said = ruled(1)
        del not_said["sentences"][0]["fit"]
        for verdict in (not_said, *(ruled(1, fit=fit) for fit in ("", "Same", "maybe", [], {}, True))):
            self.assertEqual(decided([BUILDS], [verdict]), ("fallback", 0, "check_failed"), verdict)
        for compare in (None, "", " ", 5):
            verdict = ruled(1)
            verdict["sentences"][0]["compare"] = compare
            self.assertEqual(decided([BUILDS], [verdict]), ("fallback", 0, "check_failed"), compare)
        no_fit = ruled(1)
        no_fit["sentences"][0]["fit"] = None
        self.assertEqual(decided([BUILDS], [no_fit]), ("fallback", 0, "check_failed"))

    def test_an_owner_whose_name_is_a_month(self) -> None:
        april = Sentence("April builds data tools for small shops.", "person", ("L1",))
        found = decide([april], [ruled(1)], card=CARD, facts=FACTS, missing=False, name="April")
        self.assertEqual(found.outcome, "answered")

    def test_a_never_topic_in_any_sentence_stops_the_whole_answer(self) -> None:
        topic = [{"topic": "money", "words": "shops"}]
        self.assertEqual(decided([BUILDS, CHARGES], [ruled(1), ruled(2, lines=["L2"], never=topic)]), ("fallback", 0, "never_topic"))
        # Also when that ruling cannot be read, and when the sentence would be dropped anyway.
        self.assertEqual(decided([BUILDS, CHARGES], [ruled(1), {"sentences": [], "never": topic}]), ("fallback", 0, "never_topic"))
        self.assertEqual(decided([BUILDS, CHARGES], [ruled(1), ruled(2, lines=[], never=topic)], missing=True), ("fallback", 0, "never_topic"))

    def test_what_needs_a_dropped_sentence_goes_with_it(self) -> None:
        third = Sentence("She does that for small shops.", "person", ("L1",))
        gone = ruled(1, extra="great")
        self.assertEqual(decided([BUILDS, CHARGES, third], [gone, ruled(2, lines=["L2"]), ruled(3, needs=[1])]), ("partial", 1, "not_on_card"))
        # And so on down the line.
        self.assertEqual(decided([BUILDS, CHARGES, third], [gone, ruled(2, lines=["L2"], needs=[1]), ruled(3, needs=[2])])[0], "fallback")
        # Not said clearly what it needs: everything before it.
        for needs in ("1", [9], ["1"], [True], None):
            verdict = ruled(2, lines=["L2"])
            verdict["sentences"][0]["needs"] = needs
            self.assertEqual(decided([BUILDS, CHARGES], [gone, verdict])[0], "fallback", needs)
            self.assertEqual(decided([BUILDS, CHARGES], [ruled(1), verdict])[0], "answered", needs)

    def test_a_figure_has_to_be_in_the_lines_both_name(self) -> None:
        wrong = Sentence("She charges Rs 4,000 for a reel.", "person", ("L2",))
        self.assertEqual(decided([wrong], [ruled(1, lines=["L2"])]), ("fallback", 0, "wrong_number"))
        self.assertEqual(decided([BUILDS, wrong], [ruled(1), ruled(2, lines=["L2"])]), ("partial", 1, "wrong_number"))
        # Right figure, but one of the two names another line for it.
        self.assertEqual(decided([CHARGES], [ruled(1, lines=["L1"])])[2], "wrong_number")
        self.assertEqual(decided([Sentence(CHARGES.text, "person", ("L1",))], [ruled(1, lines=["L2"])])[2], "wrong_number")

    def test_a_draft_that_leans_on_nothing_real_is_dropped(self) -> None:
        for sources in ((), ("L1", "L9"), ("the card",)):
            self.assertEqual(decided([Sentence(BUILDS.text, "person", sources)], [ruled(1)]), ("fallback", 0, "no_card_line"), sources)

    def test_small_talk_is_shown_alone_only_when_nothing_was_asked(self) -> None:
        self.assertEqual(decided([HELLO], [ruled(1, "nothing", [], asks="nothing")]), ("talk", 1, None))
        for asks in ("person", "assistant", None, "x"):
            self.assertEqual(decided([HELLO], [ruled(1, "nothing", [], asks=asks)])[0], "fallback", asks)
        self.assertEqual(decided([HELLO], [ruled(1, "nothing", [], asks="nothing")], missing=True)[0], "fallback")
        # The checker sees a claim in it, or it holds a figure.
        self.assertEqual(decided([HELLO], [ruled(1, asks="nothing", lines=[])])[0], "fallback")
        self.assertEqual(decided([Sentence("Hello, 5 friends!", "talk", ())], [ruled(1, "nothing", [], asks="nothing")])[0], "fallback")

    def test_small_talk_next_to_an_answer(self) -> None:
        hello, builds = ruled(1, "nothing", []), ruled(2)
        self.assertEqual(decided([HELLO, BUILDS], [hello, builds]), ("answered", 2, None))
        # A dropped hello leaves nothing unanswered.
        self.assertEqual(decided([HELLO, BUILDS], [ruled(1, "nothing", [], extra="a joke"), builds]), ("answered", 1, None))
        # What the draft calls small talk and the checker does not was an answer to something.
        yes_to_a_date = Sentence("Ha, she would say yes to a date!", "talk", ())
        self.assertEqual(decided([BUILDS, yes_to_a_date], [ruled(1), ruled(2, lines=[])]), ("partial", 1, "not_on_card"))

    def test_a_question_about_the_assistant_is_answered_from_its_facts_only(self) -> None:
        about = lambda **change: ruled(1, "assistant", change.pop("lines", ["A1"]), **{"asks": "assistant", **change})  # noqa: E731
        self.assertEqual(decided([AN_AI], [about()]), ("answered", 1, None))
        self.assertEqual(decided([AN_AI], [about(lines=["L1"])])[0], "fallback")
        self.assertEqual(decided([AN_AI], [about(extra="made by ten people")])[0], "fallback")
        # They asked about the person: "I am an AI" is no answer to that.
        self.assertEqual(decided([AN_AI], [about(asks="person")]), ("fallback", 0, "not_known"))


class ReadDraftTest(unittest.TestCase):
    def draft(self, *sentences, **more) -> tuple:
        items = [{"text": text, "kind": "person", "from": ["L1"]} for text in sentences]
        found, missing, reason = read_draft({"sentences": items, "missing": False, **more})
        return [sentence.text for sentence in found], missing, reason

    def test_what_cannot_be_used(self) -> None:
        for draft in (None, [], {}, {"sentences": "x"}, {"sentences": ["x"]}, {"sentences": [{"text": 1, "kind": "person", "from": []}]},
                      {"sentences": [{"text": "x", "kind": "person"}]}, {"sentences": [{"text": "x", "kind": "secret", "from": []}]}, {"sentences": [], "missing": False}):
            self.assertEqual(read_draft(draft)[2], "bad_draft", draft)
        self.assertEqual(self.draft(missing=True)[2], "not_known")
        self.assertEqual(self.draft(" ", missing=True)[2], "not_known")
        self.assertEqual(self.draft("Riya builds data tools for shops. " * 20)[2], "too_long")
        self.assertEqual(self.draft(*["Riya builds tools."] * 7)[2], "too_long")
        for contact in ("Mail her at riya@example.com.", "Call +91 98765 43210.", "See riyasen.com for more."):
            self.assertEqual(self.draft("Riya builds data tools.", contact)[2], "never_topic", contact)

    def test_code_cuts_the_sentences_again(self) -> None:
        self.assertEqual(self.draft("Riya builds data tools. She is single and rich.")[0], ["Riya builds data tools.", "She is single and rich."])

    def test_text_that_cannot_be_sent_or_stored_is_cleaned(self) -> None:
        self.assertEqual(self.draft("Riya builds \ud83d data\x00tools.")[0], ["Riya builds data tools."])

    def test_only_a_plain_no_means_nothing_is_missing(self) -> None:
        self.assertFalse(self.draft("Riya builds data tools.")[1])
        for missing in (True, None, "false", 0):
            self.assertTrue(self.draft("Riya builds data tools.", missing=missing)[1], missing)


class AnswerQuestionTest(unittest.TestCase):
    def setUp(self) -> None:
        reset_db()
        save_setup_basics(OWNER, "Riya Sen")
        for line in CARD:
            add_card_line(OWNER, "work", line["text"], source_kind="owner", status="approved")
        self.link, self.token = create_share_link(OWNER, "work", "Bio")
        self.session = start_share_session(self.link, "mark-a", adult_ok=True)
        self.draft = {"sentences": [{"text": BUILDS.text, "kind": "person", "from": ["L1"]}, {"text": CHARGES.text, "kind": "person", "from": ["L2"]}], "missing": False}
        # Not word for word its line, so a check has to rule on it (tests/test_guest_copies.py).
        self.near_copy = {"sentences": [{"text": "Riya makes data tools for small shops.", "kind": "person", "from": ["L1"]}], "missing": False}

    async def good_check(self, payload: str, **_) -> dict:
        (one,) = json.loads(payload)["sentences"]
        return ruled(one["n"], lines=[f"L{one['n']}"])

    def ask(self, question: str = "What does she do?", *, draft=None, check=None, session=None):
        self.drafted = AsyncMock(side_effect=draft) if isinstance(draft, BaseException) else AsyncMock(return_value=draft or self.draft)
        self.checked = AsyncMock(side_effect=check or self.good_check)
        with patch.object(reply_v2, "draft_visitor_answer", self.drafted), patch.object(reply_v2, "check_visitor_sentence", self.checked):
            return asyncio.run(answer_question(self.link, (session or self.session)["id"], question))

    def asked(self) -> tuple[int, int]:
        return find_share_link(self.token)["question_count"], get_share_session(self.session["id"], self.link["id"])["question_count"]

    def turns(self) -> list[dict]:
        return [turn for chat in list_share_sessions(OWNER, self.link["id"]) for turn in chat["turns"]]

    def test_a_partial_answer_says_the_same_words_whatever_is_missing(self) -> None:
        async def drop_second(payload: str, **_):
            (one,) = json.loads(payload)["sentences"]
            return ruled(one["n"], lines=[f"L{one['n']}"] if one["n"] == 1 else [])

        only_first = {"sentences": self.draft["sentences"][:1], "missing": True}
        found = [self.ask("What does she do, and is she single?", draft=only_first), self.ask("What does she do, and her salary?", draft=only_first), self.ask(check=drop_second)]

        self.assertEqual({result.outcome for result in found}, {"partial"})
        self.assertEqual({result.text for result in found}, {f"{BUILDS.text} {partial_text('Riya')}"})
        self.assertIn("doesn't mean no", partial_text("Riya"))
        self.assertEqual([(turn["outcome"], turn["reason"]) for turn in self.turns()], [("partial", "not_known"), ("partial", "not_known"), ("partial", "not_on_card")])

    def test_the_check_gets_the_turns_the_draft_got_and_only_real_ids_are_proof(self) -> None:
        self.ask("She is a doctor, right?")
        self.ask("And how much?")

        sent = json.loads(self.drafted.call_args.args[0])
        self.assertEqual([turn["question"] for turn in sent["earlier"]], ["She is a doctor, right?"])
        for call in self.checked.call_args_list:
            payload = json.loads(call.args[0])
            self.assertEqual((payload["earlier"], payload["card"], payload["assistant"]), (sent["earlier"], sent["card"], sent["assistant"]))
            self.assertEqual(len(payload["sentences"]), 1)
        # Every sentence got its own call, and each reads the whole answer.
        self.assertEqual(sorted(json.loads(call.args[0])["sentences"][0]["n"] for call in self.checked.call_args_list), [1, 2])

        async def leans_on_the_chat(payload: str, **_):
            return ruled(json.loads(payload)["sentences"][0]["n"], lines=["earlier"])

        self.assertEqual(self.ask(check=leans_on_the_chat).outcome, "fallback")

    def test_an_outage_is_said_and_costs_the_visitor_nothing(self) -> None:
        async def down_for_one(payload: str, **_):
            if json.loads(payload)["sentences"][0]["n"] == 2:
                raise TimeoutError
            return await self.good_check(payload)

        self.ask()
        before = self.asked()
        for error in OUTAGES:
            self.assertEqual((self.ask(draft=error).outcome, self.asked()), ("failed", before), error)
        result = self.ask(check=down_for_one)

        self.assertEqual((result.outcome, result.text, self.asked()), ("failed", failed_text(), before))
        self.assertNotIn("know", failed_text())
        # Not a turn: nothing was said.
        self.assertEqual(len(self.turns()), 1)

    def test_an_answer_nobody_can_read_counts(self) -> None:
        async def nonsense(*_, **__):
            raise NoReadableAnswerError("no")

        for result in (self.ask(draft=NoReadableAnswerError("no")), self.ask(draft=AgentProviderTruncationError("cut")), self.ask(check=nonsense)):
            self.assertEqual((result.outcome, result.text), ("fallback", fallback_text("Riya")))
        self.assertEqual(self.asked(), (3, 3))

    def test_failing_on_purpose_is_not_a_way_around_the_limits(self) -> None:
        for _ in range(8):
            self.ask(draft=TimeoutError())
        self.assertEqual(self.asked(), (3, 3))
        with patch.dict(os.environ, {"SHARE_PER_SESSION": "4"}):
            self.assertEqual([self.ask(draft=TimeoutError()).outcome for _ in range(2)], ["failed", "limited"])

    def test_one_owners_daily_limit(self) -> None:
        with patch.dict(os.environ, {"SHARE_PER_OWNER_DAILY": "1"}):
            self.assertEqual([self.ask().outcome, self.ask().outcome], ["answered", "limited"])

    def test_a_ruling_in_the_wrong_shape_is_asked_for_once_more(self) -> None:
        def after(bad: int):
            left = [bad]

            async def check(payload: str, **_):
                (one,) = json.loads(payload)["sentences"]
                if one["n"] == 2 and left[0]:
                    left[0] -= 1
                    return {"sentences": [], "never": []}
                return await self.good_check(payload)
            return check

        self.assertEqual((self.ask(check=after(1)).outcome, self.checked.call_count), ("answered", 3))
        result = self.ask(check=after(2))
        self.assertEqual((result.outcome, result.reason, self.checked.call_count), ("partial", "check_failed", 3))

    def test_a_ruling_that_names_a_never_topic_is_not_asked_for_again(self) -> None:
        answers = [{"asks": "person", "sentences": [], "never": [{"topic": "religion", "words": "x"}]}]

        async def check(payload: str, **_):
            return answers.pop() if answers else await self.good_check(payload)

        one = self.near_copy
        self.assertEqual((self.ask(draft=one, check=check).reason, self.checked.call_count), ("never_topic", 1))

    def test_a_ruling_that_says_the_opposite_is_not_asked_for_again(self) -> None:
        one = self.near_copy
        for fit in ("opposite", "Opposite", "more", "contradicts"):
            async def check(payload: str, fit=fit, **_):
                verdict = await self.good_check(payload)
                if self.checked.call_count == 1:
                    verdict["sentences"][0]["fit"] = fit
                    del verdict["sentences"][0]["needs"]
                return verdict

            found = self.ask(draft=one, check=check)
            self.assertEqual((found.outcome, self.checked.call_count), ("fallback", 1), fit)

    def test_a_ruling_that_leaves_something_out_is_asked_for_once_more(self) -> None:
        async def check(payload: str, **_):
            verdict = await self.good_check(payload)
            if self.checked.call_count == 1:
                del verdict["sentences"][0]["extra"]
            return verdict

        one = self.near_copy
        self.assertEqual((self.ask(draft=one, check=check).outcome, self.checked.call_count), ("answered", 2))

    def test_the_assistants_facts_are_told_as_facts_with_ids_apart_from_the_card(self) -> None:
        self.ask("Are you a person?")
        sent = json.loads(self.drafted.call_args.args[0])
        self.assertEqual({line["id"][0] for line in sent["card"]} | {fact["id"][0] for fact in sent["assistant"]}, {"L", "A"})
        self.assertIn("not a human", sent["assistant"][0]["text"])


class CheckPromptTest(unittest.TestCase):
    def test_the_report_asked_for_has_all_that_code_reads_and_no_copy_of_the_lines(self) -> None:
        shape = prompts_v4.VISITOR_CHECK_PROMPT.split("Return one JSON object only:")[1]
        ruling = ruled(1)
        for key in (*ruling, *ruling["sentences"][0]):
            self.assertIn(f'"{key}":', shape, key)
        self.assertNotIn("line_says", prompts_v4.VISITOR_CHECK_PROMPT)
        # The one before it is kept as it was.
        self.assertIn("line_says", prompts_v3.VISITOR_CHECK_PROMPT)

    def test_the_check_is_sent_the_new_prompt_and_a_report_in_the_old_shape_is_still_read(self) -> None:
        old = ruled(1)
        old["sentences"][0]["line_says"] = "Builds data tools for small shops."
        chat = AsyncMock(return_value=json.dumps(old))
        with patch.object(service, "_provider_name", return_value="deepinfra"), patch.object(service, "provider_chat", chat):
            verdict = asyncio.run(service.check_visitor_sentence("{}", user_id=OWNER, model="one"))
        self.assertEqual(chat.call_args.kwargs["system_prompt"], prompts_v4.VISITOR_CHECK_PROMPT)
        self.assertEqual(decided([BUILDS], [verdict]), ("answered", 1, None))


class ProviderCallTest(unittest.TestCase):
    """Which failure the check raises when no model gave a ruling: an outage is told apart."""

    def check(self, *outcomes):
        chat = AsyncMock(side_effect=list(outcomes))
        with patch.object(service, "_provider_name", return_value="deepinfra"), patch.object(service, "fact_check_models", return_value=["first", "second"]), patch.object(service, "provider_chat", chat):
            verdict = asyncio.run(service.check_visitor_sentence("{}", user_id=OWNER))
        return verdict, [call.kwargs["model"] for call in chat.call_args_list]

    def test_a_never_topic_in_any_form_is_not_asked_away(self) -> None:
        for never in ({"topic": "religion"}, "religion", [{"topic": "religion"}]):
            for sentences in ({}, None, ruled(1)["sentences"]):
                verdict, models = self.check(json.dumps({"asks": "person", "sentences": sentences, "never": never}), json.dumps(ruled(1)))
                self.assertEqual(models, ["first"])
                self.assertEqual(decided([BUILDS], [verdict]), ("fallback", 0, "never_topic"))

    def test_an_answer_that_breaks_the_parser_is_an_answer(self) -> None:
        for broken in ('{"n": ' + "9" * 5000 + "}", '{"a":' + "[" * 200000 + "]" * 200000 + "}"):
            with self.assertRaises(NoReadableAnswerError):
                self.check(broken, broken)

    def test_the_next_model_is_asked_and_the_outage_wins(self) -> None:
        fine = json.dumps(ruled(1))
        for first in (httpx.ReadTimeout("slow"), AgentProviderError("refused"), "not json", json.dumps({"unsupported": []})):
            verdict, models = self.check(first, fine)
            self.assertEqual((verdict["never"], models), ([], ["first", "second"]), first)
        with self.assertRaises(httpx.ReadTimeout):
            self.check(httpx.ReadTimeout("slow"), "not json")
        with self.assertRaises(httpx.ReadTimeout):
            self.check("not json", httpx.ReadTimeout("slow"))
        with self.assertRaises(NoReadableAnswerError):
            self.check("not json", json.dumps({"x": 1}))


if __name__ == "__main__":
    unittest.main()
