"""Public model-provider gateway used by chat, extraction, evaluation, and runtime code.

Callers should import supported operations from this package instead of reaching into
provider-specific clients, except for focused provider tests.
"""

from __future__ import annotations

from .companion.service import generate_agent_reply
from .gateway.clients import (
    _groq_chat,
    _groq_rate_limit_headers,
    _ollama_chat,
    _openai_compatible_chat,
    _openai_compatible_provider_config,
    _provider_error_detail,
    _provider_rate_limit_headers,
)
from .shared.config import (
    CONTEXT_SOURCE_CHAR_LIMIT,
    CONTEXT_SOURCE_LIMIT,
    ONBOARDING_SYSTEM_PROMPT,
    OPENAI_COMPATIBLE_PROVIDERS,
    RECENT_CHAT_MESSAGE_LIMIT,
    STYLE_CONTEXT_CHAR_LIMIT,
    STYLE_CONTEXT_TYPES,
    agent_runtime_status,
    _available_models,
    _deepinfra_api_key,
    _models_from_env,
    _provider_api_key_loaded,
    _provider_model,
    _provider_name,
)
from .shared.errors import AgentProviderError, AgentProviderTruncationError
from .extraction.service import (
    analyze_background_cognition,
    analyze_vibe_backfill,
    analyze_vibe_verification,
    analyze_memory_batch,
    analyze_person_part,
    analyze_upload_merge,
    analyze_upload_part,
    answer_from_card,
    check_card_answer,
    check_visitor_sentence,
    check_card_lines,
    check_memory_source,
    check_reply_facts,
    check_reply_promises,
    check_reply_requests,
    compare_memories,
    plan_lookup,
    rebuild_user_card_text,
    choose_match,
    check_crisis,
    judge_match,
    write_chat_read,
    write_match_notes,
    write_match_reasons,
    write_memory_names,
    write_search_queries,
    extract_deep_profile_facts,
    write_vibe_intro,
    draft_card_lines,
    draft_visitor_answer,
    find_card_facts,
    write_card_sections,
    check_card_sentence,
    card_lines_from_own_words,
    find_card_gaps,
    extract_llm_data_point_candidates,
    review_llm_data_point_candidates,
)
from .shared.json_utils import _parse_json_object
from .shared.messages import (
    _compact_chat_reply,
    _conversation_summary_message,
    _is_greeting_only,
    _latest_user_text,
    _messages_for_profile_extraction,
    _provider_messages,
    _user_message_count,
    _user_messages_for_memory_extraction,
)
from .shared.mock import (
    _mock_deep_profile_facts,
    _mock_llm_data_point_reviews,
    _mock_llm_data_points,
    _mock_reply,
)
from .extraction.normalization import (
    _deep_fact_extraction_text,
    _normalize_deep_profile_fact,
    _normalize_deep_profile_facts,
    _safe_confidence,
    _snake_key,
)
from .companion.prompts import (
    _agent_persona_for_interest,
    _agent_persona_prompt,
    _agent_tone_prompt,
    _context_sources_text,
    _system_prompt_with_context,
    _truncate_for_context,
)
from .companion.quality import (
    _looks_like_gibberish,
    _normalized_user_text,
    _previous_prompt_allows_short_confirmation,
    _quality_result,
    assess_user_message_quality,
)
from .gateway.router import provider_chat
from .shared.usage_events import (
    _elapsed_ms,
    _emit_prompt_debug,
    _estimated_cost_usd,
    _prompt_debug,
    _provider_token_costs,
    _record_usage_event,
    _sum_optional_ints,
)

__all__ = [
    "AgentProviderError",
    "AgentProviderTruncationError",
    "agent_runtime_status",
    "analyze_background_cognition",
    "analyze_vibe_backfill",
    "analyze_vibe_verification",
    "analyze_memory_batch",
    "analyze_person_part",
    "analyze_upload_merge",
    "analyze_upload_part",
    "assess_user_message_quality",
    "check_memory_source",
    "check_reply_requests",
    "compare_memories",
    "extract_deep_profile_facts",
    "extract_llm_data_point_candidates",
    "generate_agent_reply",
    "provider_chat",
    "rebuild_user_card_text",
    "choose_match",
    "judge_match",
    "write_chat_read",
    "write_match_notes",
    "write_match_reasons",
    "write_memory_names",
    "answer_from_card",
    "check_card_answer",
    "check_visitor_sentence",
    "check_card_lines",
    "check_reply_facts",
    "draft_card_lines",
    "draft_visitor_answer",
    "find_card_facts",
    "write_card_sections",
    "check_card_sentence",
    "card_lines_from_own_words",
    "find_card_gaps",
    "check_reply_promises",
    "plan_lookup",
    "write_search_queries",
    "review_llm_data_point_candidates",
    "write_vibe_intro",
    "check_crisis",
]
