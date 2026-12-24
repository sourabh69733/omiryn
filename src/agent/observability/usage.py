"""Defines stable usage-event names shared by model calls and analytics."""

from __future__ import annotations


CHAT_REPLY = "chat_reply"
INPUT_GUARDRAIL = "input_guardrail"
PROFILE_EXTRACT = "profile_extract"
PROFILE_EXTRACT_REPAIR = "profile_extract_repair"
PROFILE_FACT_EXTRACT = "profile_fact_extract"
DATA_POINT_EXTRACT = "data_point_extract"
MEMORY_SHADOW_EXTRACT = "memory_shadow_extract"
BACKGROUND_COGNITION = "background_cognition"
# Small checks before a memory is saved: is it the user's, and does it repeat or replace one.
MEMORY_SOURCE_CHECK = "memory_source_check"
MEMORY_SAME_KEY = "memory_same_key"
VIBE_BACKFILL = "vibe_backfill"
VIBE_VERIFY = "vibe_verify"
VIBE_INTRO = "vibe_intro"
REPLY_REQUEST_CHECK = "reply_request_check"
REPLY_FACT_CHECK = "reply_fact_check"
REPLY_PROMISE_CHECK = "reply_promise_check"
CRISIS_CHECK = "crisis_check"
UPLOAD_PART = "upload_part"
UPLOAD_MERGE = "upload_merge"
CHAT_READ = "chat_read"
CARD_REBUILD = "card_rebuild"
PERSON_CARD = "person_card"
SEARCH_QUERIES = "search_queries"
LOOKUP_PLAN = "lookup_plan"
MATCH_REASONS = "match_reasons"
MATCH_JUDGE = "match_judge"
MATCH_CHOOSE = "match_choose"
MATCH_NOTES = "match_notes"
# "Ask my AI" links: drafting the owner's card and checking its lines.
SHARE_CARD_DRAFT = "share_card_draft"
SHARE_CARD_CHECK = "share_card_check"
# Card lines written from what the owner wrote about themselves.
SHARE_CARD_TELL = "share_card_tell"
# Questions a card cannot answer yet, for the owner to answer.
SHARE_CARD_GAPS = "share_card_gaps"
# A visitor's question answered from the card, and the check of that answer. Booked to the owner.
GUEST_REPLY = "guest_reply"
GUEST_CHECK = "guest_check"

PROFILE_SIGNAL_EXTRACT = "profile_signal_extract"
PROFILE_SIGNAL_BACKFILL = "profile_signal_backfill"
PROFILE_FACT_AGGREGATE = "profile_fact_aggregate"
MATCH_SNAPSHOT_GENERATE = "match_snapshot_generate"

PROFILE_INTELLIGENCE_REQUEST_KINDS = {
    PROFILE_SIGNAL_EXTRACT,
    PROFILE_SIGNAL_BACKFILL,
    PROFILE_FACT_AGGREGATE,
    MATCH_SNAPSHOT_GENERATE,
}
