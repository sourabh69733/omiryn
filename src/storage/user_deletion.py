from __future__ import annotations

from typing import Any

from sqlalchemy import func, select

from .conversations import lock_all_chats
from .database import ENGINE
from .schema import (
    agent_behavior_rules,
    agent_context_snapshots,
    agent_conversations,
    agent_message_feedback,
    agent_memories,
    agent_memory_embeddings,
    agent_memory_evidence,
    agent_memory_reviews,
    agent_trace_steps,
    agent_traces,
    agent_usage_events,
    agent_jobs,
    agent_self_notes,
    agent_open_questions,
    agent_user_cards,
    agent_user_style,
    agent_match_notes,
    agent_vibe_cards,
    agent_user_settings,
    app_events,
    channel_link_codes,
    channel_links,
    conversation_context_sources,
    conversation_states,
    conversation_threads,
    thread_operation_applications,
    data_point_extraction_debug,
    data_point_feedback,
    data_requests,
    draft_profiles,
    feedback_attachments,
    feedback_submissions,
    memory_operation_applications,
    memory_batch_failures,
    memory_processing_leases,
    memory_processing_states,
    profile_facts,
    public_leads,
    share_card_lines,
    share_links,
    share_questions,
    share_sessions,
    user_profiles,
    whatsapp_chunks,
    whatsapp_imports,
    whatsapp_messages,
    whatsapp_people,
    whatsapp_style_profiles,
    upload_digests,
    chat_chunk_embeddings,
)
from .user_cards import hold_user_card


def delete_user_private_data(user_id: str, email: str | None = None) -> dict[str, Any]:
    summary: dict[str, Any] = {
        "user_id": user_id,
        "deleted": {},
        "profile_photo_file_names": [],
    }
    with ENGINE.begin() as connection:
        lock_all_chats(connection, user_id)
        hold_user_card(connection, user_id)
        profile = connection.execute(
            select(user_profiles).where(user_profiles.c.user_id == user_id)
        ).mappings().first()
        summary["profile_photo_file_names"] = _profile_photo_file_names(profile)

        for table in (
            data_point_feedback,
            profile_facts,
            agent_behavior_rules,
            data_point_extraction_debug,
            whatsapp_style_profiles,
            upload_digests,
            chat_chunk_embeddings,
            whatsapp_people,
            whatsapp_chunks,
            whatsapp_messages,
            whatsapp_imports,
            conversation_context_sources,
            conversation_states,
            agent_memory_reviews,
            agent_memory_evidence,
            agent_memory_embeddings,
            agent_memories,
            memory_operation_applications,
            memory_batch_failures,
            memory_processing_leases,
            memory_processing_states,
            thread_operation_applications,
            conversation_threads,
            agent_message_feedback,
            agent_context_snapshots,
            agent_trace_steps,
            agent_traces,
            agent_usage_events,
            agent_conversations,
            agent_user_settings,
            channel_links,
            channel_link_codes,
            share_questions,
            share_sessions,
            share_links,
            share_card_lines,
            agent_user_cards,
            agent_user_style,
            agent_match_notes,
            agent_vibe_cards,
            agent_self_notes,
            agent_open_questions,
            agent_jobs,
            draft_profiles,
            app_events,
            feedback_attachments,
            feedback_submissions,
            data_requests,
            user_profiles,
        ):
            result = connection.execute(table.delete().where(table.c.user_id == user_id))
            summary["deleted"][table.name] = int(result.rowcount or 0)

        from .match_pools import delete_match_data_for_user

        summary["deleted"].update(delete_match_data_for_user(connection, user_id))

        if email:
            result = connection.execute(
                public_leads.delete().where(func.lower(public_leads.c.contact) == email.lower())
            )
            summary["deleted"][public_leads.name] = int(result.rowcount or 0)

    return summary


# Everything Omi has about the user: chats and what it learned from them. Not the account,
# profile, settings, usage limits or requests to us.
_OMI_TABLES = (
    data_point_feedback,
    profile_facts,
    agent_behavior_rules,
    data_point_extraction_debug,
    whatsapp_style_profiles,
    upload_digests,
    chat_chunk_embeddings,
    whatsapp_people,
    whatsapp_chunks,
    whatsapp_messages,
    whatsapp_imports,
    conversation_context_sources,
    conversation_states,
    agent_memory_reviews,
    agent_memory_evidence,
    agent_memory_embeddings,
    agent_memories,
    memory_operation_applications,
    memory_batch_failures,
    memory_processing_leases,
    memory_processing_states,
    thread_operation_applications,
    conversation_threads,
    agent_message_feedback,
    agent_context_snapshots,
    agent_trace_steps,
    agent_traces,
    agent_usage_events,
    agent_conversations,
    agent_user_cards,
    agent_user_style,
    agent_match_notes,
    agent_vibe_cards,
    agent_self_notes,
    agent_open_questions,
    agent_jobs,
    # The card is made from what Omi learned, and links answer from the card.
    share_questions,
    share_sessions,
    share_links,
    share_card_lines,
)


def clear_omi_data(user_id: str) -> dict[str, int]:
    """Delete all of Omi's chats and everything it learned; the account and profile stay."""
    deleted: dict[str, int] = {}
    with ENGINE.begin() as connection:
        lock_all_chats(connection, user_id)
        hold_user_card(connection, user_id)
        for table in _OMI_TABLES:
            result = connection.execute(table.delete().where(table.c.user_id == user_id))
            deleted[table.name] = int(result.rowcount or 0)
    return deleted


def _profile_photo_file_names(profile: Any) -> list[str]:
    if not profile:
        return []
    names: list[str] = []
    for value in profile["profile_photo_file_names"] or []:
        if value:
            names.append(str(value))
    single = profile["profile_photo_file_name"]
    if single:
        names.append(str(single))
    return sorted(set(names))
