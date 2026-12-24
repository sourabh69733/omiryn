"""Verifies safe, bounded retrieval of canonical v3 memories for replies."""

from __future__ import annotations

import importlib
import math
import os
from datetime import UTC, datetime, timedelta
from unittest.mock import patch
from zoneinfo import ZoneInfo

import storage
from agent.context_engine.assembly.sources import build_reply_context_sources
from agent.context_engine.sources.memories import memory_time_note
from storage.memory_embeddings import save_agent_memory_embedding


USER_ID = "memory-v3-retrieval-user"
CONVERSATION_ID = "memory-v3-retrieval-conversation"
NOW = datetime(2026, 9, 2, 12, 0, tzinfo=UTC)


def setup_function() -> None:
    storage.reset_db()
    storage.save_conversation(
        {
            "id": CONVERSATION_ID,
            "status": "active",
            "messages": [{"role": "user", "content": "seed"}],
        },
        USER_ID,
    )


def test_retrieval_excludes_inactive_disallowed_and_highly_sensitive_memories() -> None:
    allowed = _save_memory(key="home.location", value="Pune")
    _save_memory(key="private.health", value="diagnosis", sensitivity="highly_sensitive")
    _save_memory(key="matching.only", value="vegetarian", allowed_uses=["matching"])
    _save_memory(key="old.location", value="Bengaluru", status="superseded")

    selected = _retrieve("What is my home location in Pune?")

    assert [memory["id"] for memory in selected] == [allowed["id"]]


def test_retrieval_excludes_memory_after_valid_until() -> None:
    expired = _save_memory(
        key="home.location",
        value="Bengaluru",
        valid_until=NOW - timedelta(seconds=1),
    )

    selected = _retrieve("What is my home location in Pune?")

    assert expired["id"] not in {memory["id"] for memory in selected}


def test_retrieval_includes_memory_before_valid_until() -> None:
    current = _save_memory(
        key="home.location",
        value="Pune",
        valid_until=NOW + timedelta(days=1),
    )

    selected = _retrieve("What is my home location in Pune?")

    assert current["id"] in {memory["id"] for memory in selected}


def test_a_plan_that_has_not_started_comes_with_its_start_date() -> None:
    plan = _save_memory(
        key="home.location",
        value="Pune",
        statement="Is moving to Pune.",
        valid_from=NOW + timedelta(days=9),
    )

    selected = _retrieve("What do I still need for Pune?")

    assert [memory["id"] for memory in selected] == [plan["id"]]
    note = memory_time_note(selected[0], ZoneInfo("Asia/Kolkata"), now=NOW)
    assert "not yet: starts Fri 11 Sep 2026" in note
    assert "not yet" not in memory_time_note(selected[0], ZoneInfo("Asia/Kolkata"), now=NOW + timedelta(days=9))


_ORDINARY = (
    "Lives in Pune.", "Works at a bank in Pune.", "Has a dog called Bruno.", "Is allergic to peanuts.",
    "Goes to the gym on Tuesdays.", "Sister Riya is getting married in Jaipur.", "Loves biryani and chai.",
    "Wants to learn the guitar.", "Is the youngest of three children.", "Moved from Jaipur to Pune for work.",
    "Is afraid of flying.", "Broke up with Arjun in May.",
)


def test_a_message_that_touches_nothing_brings_nothing() -> None:
    for index, statement in enumerate(_ORDINARY):
        _save_memory(key=f"profile.fact.{index}", value=statement, statement=statement)

    # Little words, and our own labels ("profile"), are not something in common.
    for message in ("what is the time in tokyo?", "update my profile", "is it going to rain", "for real?", "write a poem to the moon"):
        assert _retrieve(message) == [], message


def test_a_word_or_a_name_in_common_still_brings_the_memory() -> None:
    for index, statement in enumerate(_ORDINARY):
        _save_memory(key=f"profile.fact.{index}", value=statement, statement=statement)

    for message, expected in {
        "is bruno's food finished": "Has a dog called Bruno.",
        "my guitar is out of tune": "Wants to learn the guitar.",
        "arjun texted": "Broke up with Arjun in May.",
        "can i eat a peanut bar": "Is allergic to peanuts.",
    }.items():
        assert [memory["statement"] for memory in _retrieve(message)] == [expected], message


def test_a_word_in_most_memories_brings_none_of_them_by_itself() -> None:
    for index in range(20):
        _save_memory(key=f"fact.{index}", value=index, statement=f"Talked with {chr(97 + index) * 4} yesterday.")

    assert _retrieve("come with me") == []
    assert len(_retrieve("cccc called yesterday")) == 1


def test_the_right_memory_is_not_pushed_out_by_ones_that_share_a_small_word() -> None:
    def near(similarity: float) -> dict[str, object]:
        return {"provider": "p", "model": "m", "dimensions": 2, "values": [similarity, math.sqrt(1 - similarity**2)]}

    right = _save_memory(key="nerves", value="x", statement="Gets nervous when speaking on stage.", confidence=0.7, importance=0.4)
    save_agent_memory_embedding(right["id"], USER_ID, near(0.5))
    exam = _save_memory(key="exam", value="x", statement="Is preparing for an exam.")
    save_agent_memory_embedding(exam["id"], USER_ID, near(0.42))
    for index, statement in enumerate(
        ("Lives in the old part of Pune.", "Has a front room.", "Has an office key.", "Goes out in the morning.", "Is part of a choir.")
    ):
        memory = _save_memory(key=f"junk.{index}", value="x", statement=statement, confidence=0.95, importance=0.9)
        save_agent_memory_embedding(memory["id"], USER_ID, near(0.38))

    def recall(message: str) -> list[str]:
        package = importlib.import_module("agent.memory_engine.memories")
        found = package.retrieve_agent_memories_for_reply(USER_ID, message, now=NOW, query_embedding=near(1.0))
        return [memory["id"] for memory in found]

    assert recall("the big part in front of the office") == [right["id"]]
    # Close in meaning and a word in common together are enough.
    assert set(recall("my exam is in front of the whole office")) == {right["id"], exam["id"]}


def test_retrieval_returns_no_unrelated_content_memories() -> None:
    _save_memory(key="favorite.dessert", value="tiramisu")
    _save_memory(
        key="relationship.riya",
        value={"person": "Riya", "pattern": "easy conversations"},
        kind="relationship",
        purposes=["personalization"],
    )

    assert _retrieve("Why did my deployment fail?") == []


def test_retrieval_keeps_procedural_guidance_without_topic_overlap() -> None:
    procedural = _save_memory(
        key="conversation.style",
        value="Ask one question at a time",
        kind="procedural",
        purposes=["personalization"],
    )

    selected = _retrieve("Why did my deployment fail?")

    assert [memory["id"] for memory in selected] == [procedural["id"]]


def test_every_how_to_talk_memory_reaches_the_reply_outside_the_fact_slots() -> None:
    requests = [
        _save_memory(key=f"conversation.style.{index}", value=f"style rule {index}", kind="procedural", purposes=["personalization"])
        for index in range(7)
    ]
    facts = [_save_memory(key=f"deploy.fact.{index}", value=f"deployment fact {index}") for index in range(3)]

    selected = _retrieve("my deployment failed", limit=3)

    ids = {memory["id"] for memory in selected}
    assert {memory["id"] for memory in requests} <= ids
    assert {memory["id"] for memory in facts} <= ids


def test_retrieval_is_kind_aware_and_ranks_relevant_memory_first() -> None:
    unrelated = _save_memory(
        key="food.preference",
        value="spicy food",
        confidence=1.0,
        importance=1.0,
    )
    relevant = _save_memory(
        key="relationship.riya",
        value={"person": "Riya", "pattern": "feels understood by her"},
        kind="relationship",
        purposes=["personalization"],
        confidence=0.8,
        importance=0.7,
    )
    procedural = _save_memory(
        key="conversation.style",
        value="Do not ask many questions at once",
        kind="procedural",
        purposes=["personalization"],
    )

    selected = _retrieve("Riya called me again")

    ids = [memory["id"] for memory in selected]
    assert relevant["id"] in ids
    assert unrelated["id"] not in ids
    assert procedural["id"] in ids


def test_retrieval_uses_one_total_budget_with_a_soft_cap_per_kind() -> None:
    for index in range(7):
        _save_memory(
            key=f"profile.fact.{index}",
            value=f"fact {index}",
            importance=1.0 - index / 10,
        )
    for index in range(3):
        _save_memory(
            key=f"event.{index}",
            value=f"event {index}",
            kind="episodic",
            purposes=["personalization"],
            importance=1.0 - index / 10,
        )

    selected = _retrieve("Tell me about my profile facts and events", limit=8)

    assert len(selected) == 8
    assert sum(item["kind"] == "semantic" for item in selected) == 5  # capped, not 2
    assert sum(item["kind"] == "episodic" for item in selected) == 3  # all of them, not 1
    assert len(_retrieve("Tell me about my profile facts and events", limit=4)) == 4


def test_broad_recall_skips_the_relevance_floor() -> None:
    dog = _save_memory(key="pets.dog", value="Bruno", statement="Has a beagle called Bruno.")
    city = _save_memory(key="home.city", value="Pune", statement="Lives in Pune.")

    assert _retrieve("what do you know about me") == []
    package = importlib.import_module("agent.memory_engine.memories")
    broad = package.retrieve_agent_memories_for_reply(
        USER_ID, "what do you know about me", now=NOW, broad=True
    )
    assert {memory["id"] for memory in broad} == {dog["id"], city["id"]}


def test_profile_recall_question_brings_the_whole_picture_into_context() -> None:
    _save_memory(key="pets.dog", value="Bruno", statement="Has a beagle called Bruno.")
    _save_memory(key="home.city", value="Pune", statement="Lives in Pune.")

    content = _memory_context("what do you remember about me?")
    assert "Has a beagle called Bruno." in content
    assert "Lives in Pune." in content


def test_context_uses_v3_memories_only_for_v3_pipeline() -> None:
    memory = _save_memory(
        key="relationship.riya",
        value={"person": "Riya", "experience": "easy conversations"},
        kind="relationship",
        purposes=["personalization"],
    )

    with patch.dict(os.environ, {"AGENT_PIPELINE_VERSION": "v3"}, clear=False):
        v3_sources = build_reply_context_sources(
            CONVERSATION_ID,
            None,
            "Riya messaged me",
            USER_ID,
        )
    with patch.dict(
        os.environ,
        {"AGENT_PIPELINE_VERSION": "v2", "AGENT_ROLLOUT": "live"},
        clear=False,
    ):
        v2_sources = build_reply_context_sources(
            CONVERSATION_ID,
            None,
            "Riya messaged me",
            USER_ID,
        )

    v3_memory_source = next(
        source for source in v3_sources if source["source_type"] == "agent_memories_v3"
    )
    assert memory["id"] in v3_memory_source["metadata"]["memory_ids"]
    assert "Riya" in v3_memory_source["content"]
    assert all(source["source_type"] != "agent_memories_v3" for source in v2_sources)


def test_context_shows_event_and_expiry_dates_to_the_model() -> None:
    _save_memory(
        key="relationship.riya",
        value="Met Riya at a wedding",
        kind="episodic",
        purposes=["personalization"],
        occurred_at=datetime(2025, 3, 14, 10, 0, tzinfo=UTC),
        valid_until=datetime.now(UTC) + timedelta(days=30),
    )

    with patch.dict(os.environ, {"AGENT_PIPELINE_VERSION": "v3"}, clear=False):
        sources = build_reply_context_sources(CONVERSATION_ID, None, "Riya wedding", USER_ID)

    content = next(s for s in sources if s["source_type"] == "agent_memories_v3")["content"]
    assert "happened Fri 14 Mar 2025 (" in content
    assert "told you Tue 1 Sep 2026 (" in content
    assert "valid until" in content
    assert "not present past events as current" in content


def _memory_context(user_text: str) -> str:
    with patch.dict(os.environ, {"AGENT_PIPELINE_VERSION": "v3"}, clear=False):
        sources = build_reply_context_sources(CONVERSATION_ID, None, user_text, USER_ID)
    return next(s for s in sources if s["source_type"] == "agent_memories_v3")["content"]


def test_context_shows_the_memory_as_a_plain_sentence() -> None:
    saved = _save_memory(
        key="pets.dog",
        value={"name": "Bruno", "breed": "beagle"},
        statement="Has a beagle called Bruno.",
    )

    assert saved["statement"] == "Has a beagle called Bruno."
    content = _memory_context("how is my dog Bruno")
    assert "- Has a beagle called Bruno. (told you" in content
    assert "semantic" not in content and "pets.dog" not in content


def test_memory_without_a_statement_still_reads_as_text() -> None:
    _save_memory(key="pets.dog", value={"name": "Bruno", "breed": "beagle", "age": None})

    content = _memory_context("how is my dog Bruno")
    assert "- Pets dog: name: Bruno; breed: beagle (told you" in content


def test_statement_is_searchable() -> None:
    saved = _save_memory(key="misc.item", value="x", statement="Plays the tabla on weekends.")

    assert saved["id"] in {memory["id"] for memory in _retrieve("I practised tabla today")}


def _retrieve(user_text: str, *, limit: int = 5) -> list[dict[str, object]]:
    package = importlib.import_module("agent.memory_engine.memories")
    function = getattr(package, "retrieve_agent_memories_for_reply", None)
    assert callable(function), "v3 reply-memory retrieval is missing"
    return function(USER_ID, user_text, limit=limit, now=NOW)


def _save_memory(
    *,
    key: str,
    value: object,
    kind: str = "semantic",
    purposes: list[str] | None = None,
    allowed_uses: list[str] | None = None,
    sensitivity: str = "standard",
    status: str = "active",
    confidence: float = 0.9,
    importance: float = 0.8,
    valid_from: datetime | None = None,
    valid_until: datetime | None = None,
    occurred_at: datetime | None = None,
    statement: str | None = None,
) -> dict[str, object]:
    observed_at = (NOW - timedelta(days=1)).isoformat()
    return storage.create_agent_memory(
        {
            "user_id": USER_ID,
            "kind": kind,
            "purposes": purposes or ["profile"],
            "key": key,
            "value": value,
            "statement": statement,
            "allowed_uses": allowed_uses or ["reply_context"],
            "status": status,
            "sensitivity": sensitivity,
            "confidence": confidence,
            "importance": importance,
            "occurred_at": occurred_at.isoformat() if occurred_at else None,
            "valid_from": valid_from.isoformat() if valid_from else None,
            "valid_until": valid_until.isoformat() if valid_until else None,
            "evidence": [
                {
                    "conversation_id": CONVERSATION_ID,
                    "message_index": 0,
                    "exact_quote": f"Evidence for {key}",
                    "observed_at": observed_at,
                }
            ],
        }
    )
