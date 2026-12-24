from __future__ import annotations

from sqlalchemy import JSON, BigInteger, Boolean, Column, DateTime, Float, Index, Integer, MetaData, String, Table, Text, func

DEFAULT_DATABASE_URL = "sqlite:///./data/omiryn.db"

# Vercel/serverless should not keep an application-side SQLAlchemy pool.
DB_DISABLE_POOL = "false"


# Vercel/serverless should not keep an application-side SQLAlchemy pool.
DB_DISABLE_POOL="false"

metadata = MetaData()

draft_profiles = Table(
    "draft_profiles",
    metadata,
    Column("id", String, primary_key=True),
    Column("user_id", String, nullable=False),
    Column("status", String, nullable=False),
    Column("submission_json", JSON, nullable=False),
    Column("created_at", DateTime(timezone=True), server_default=func.now(), nullable=False),
    Column("updated_at", DateTime(timezone=True), server_default=func.now(), nullable=False),
)

agent_conversations = Table(
    "agent_conversations",
    metadata,
    Column("id", String, primary_key=True),
    Column("user_id", String, nullable=False),
    Column("status", String, nullable=False),
    Column("agent_provider", String, nullable=True),
    Column("agent_model", String, nullable=True),
    Column("agent_mode", String, nullable=True),
    Column("agent_tone", String, nullable=True),
    Column("agent_name", String, nullable=True),
    # How the companion speaks about itself: neutral (default), female or male.
    Column("agent_voice", String, nullable=True),
    Column("agent_style_source_id", String, nullable=True),
    # Set when the user archives the chat: it leaves the main History list and gets no proactive messages.
    Column("archived_at", DateTime(timezone=True), nullable=True),
    # Temporary Chat: Omi reads what it knows but learns nothing here; deleted when ended.
    Column("temporary", Boolean, nullable=False, server_default="false"),
    # Set on a hidden chat made from an upload (the context source it came from). Omi learns from
    # it like any chat but never replies there; deleting the upload deletes it and what it taught.
    Column("import_source_id", String, nullable=True),
    # Set on a messaging app's chat ("telegram"). It is its own chat, kept out of the web app's
    # list; memories and vibe are per user, so they are shared with the web chat.
    Column("channel", String, nullable=True),
    Column("messages_json", JSON, nullable=False),
    Column("created_at", DateTime(timezone=True), server_default=func.now(), nullable=False),
    Column("updated_at", DateTime(timezone=True), server_default=func.now(), nullable=False),
)

# One lightweight pointer per chat session. Detailed subjects live in the
# user-level conversation_threads table so they can continue across sessions.
conversation_states = Table(
    "conversation_states",
    metadata,
    Column("conversation_id", String, primary_key=True),
    Column("user_id", String, nullable=False),
    Column("state_through_message_index", Integer, nullable=False, default=-1),
    Column("active_thread_id", String, nullable=True),
    Column("user_need", String, nullable=False, default="normal_chat"),
    Column("session_goal", String, nullable=True),
    Column("version", Integer, nullable=False, default=1),
    Column("created_at", DateTime(timezone=True), server_default=func.now(), nullable=False),
    Column("updated_at", DateTime(timezone=True), server_default=func.now(), nullable=False),
)
Index("ix_conversation_states_user", conversation_states.c.user_id)

# Tracks background-memory progress independently from live conversation state.
# The encrypted handoff connects adjacent extraction batches without resending the
# complete conversation or treating overlap messages as new evidence.
memory_processing_states = Table(
    "memory_processing_states",
    metadata,
    Column("conversation_id", String, primary_key=True),
    Column("user_id", String, nullable=False),
    Column("processed_through_message_index", Integer, nullable=False, default=-1),
    Column("last_batch_key", String, nullable=True),
    Column("handoff_json", JSON, nullable=False),
    Column("version", Integer, nullable=False, default=1),
    Column("created_at", DateTime(timezone=True), server_default=func.now(), nullable=False),
    Column("updated_at", DateTime(timezone=True), server_default=func.now(), nullable=False),
)
Index("ix_memory_processing_states_user", memory_processing_states.c.user_id)

# Content failures per background batch (not provider outages). After a few, the batch is
# skipped so one bad batch cannot stop a conversation's memory for good.
memory_batch_failures = Table(
    "memory_batch_failures",
    metadata,
    Column("batch_key", String, primary_key=True),
    Column("conversation_id", String, nullable=False),
    Column("user_id", String, nullable=False),
    Column("attempts", Integer, nullable=False, default=0),
    Column("last_error", String, nullable=True),
    Column("updated_at", DateTime(timezone=True), server_default=func.now(), nullable=False),
)
Index("ix_memory_batch_failures_user", memory_batch_failures.c.user_id)

# Claims one bounded cognition batch before its model call. The expiring owner
# token prevents duplicate calls while allowing recovery after a crashed worker.
memory_processing_leases = Table(
    "memory_processing_leases",
    metadata,
    Column("batch_key", String, primary_key=True),
    Column("conversation_id", String, nullable=False),
    Column("user_id", String, nullable=False),
    Column("owner_token", String, nullable=False),
    Column("expires_at", DateTime(timezone=True), nullable=False),
    Column("created_at", DateTime(timezone=True), server_default=func.now(), nullable=False),
    Column("updated_at", DateTime(timezone=True), server_default=func.now(), nullable=False),
)
Index("ix_memory_processing_leases_user", memory_processing_leases.c.user_id)
Index(
    "ix_memory_processing_leases_conversation",
    memory_processing_leases.c.conversation_id,
)

# Records each validated background-memory operation exactly once. Operation and
# snapshots may contain private evidence, so storage encrypts the JSON payloads.
memory_operation_applications = Table(
    "memory_operation_applications",
    metadata,
    Column("id", String, primary_key=True),
    Column("user_id", String, nullable=False),
    Column("conversation_id", String, nullable=False),
    Column("batch_key", String, nullable=False),
    Column("operation_index", Integer, nullable=False),
    Column("operation_fingerprint", String, nullable=False),
    Column("operation_kind", String, nullable=False),
    Column("outcome", String, nullable=False),
    Column("target_memory_id", String, nullable=True),
    Column("result_memory_id", String, nullable=True),
    Column("operation_json", JSON, nullable=False),
    Column("before_json", JSON, nullable=True),
    Column("after_json", JSON, nullable=True),
    Column("created_at", DateTime(timezone=True), server_default=func.now(), nullable=False),
)
Index(
    "uq_memory_operation_applications_batch_index",
    memory_operation_applications.c.user_id,
    memory_operation_applications.c.conversation_id,
    memory_operation_applications.c.batch_key,
    memory_operation_applications.c.operation_index,
    unique=True,
)
Index(
    "ix_memory_operation_applications_user_created",
    memory_operation_applications.c.user_id,
    memory_operation_applications.c.created_at,
)

# Canonical v3 durable memories. Working context and conversation threads remain
# separate systems because they have different lifecycles and retrieval rules.
agent_memories = Table(
    "agent_memories",
    metadata,
    Column("id", String, primary_key=True),
    Column("user_id", String, nullable=False),
    Column("kind", String, nullable=False),
    Column("purposes_json", JSON, nullable=False),
    Column("key", String, nullable=False),
    Column("value_json", JSON, nullable=False),
    # One plain sentence for prompts and search ("Has a job interview at a design studio.").
    Column("statement", String, nullable=True),
    Column("allowed_uses_json", JSON, nullable=False),
    Column("status", String, nullable=False),
    Column("sensitivity", String, nullable=False),
    Column("confidence", Float, nullable=False),
    Column("importance", Float, nullable=False),
    Column("occurred_at", DateTime(timezone=True), nullable=True),
    Column("valid_from", DateTime(timezone=True), nullable=True),
    Column("valid_until", DateTime(timezone=True), nullable=True),
    # Comes back on a calendar: yearly:03-12, monthly:5 or weekly:tue,thu.
    Column("repeats", String, nullable=True),
    # The people, places and things it is about, encrypted like value_json. Sharing a name links memories.
    Column("about_json", JSON, nullable=True),
    # Something the user is into for a while (studying a topic, a project); it fades when not mentioned.
    Column("focus", Boolean, nullable=False, server_default="false"),
    Column("last_reinforced_at", DateTime(timezone=True), nullable=True),
    # When Omi asked how a dated plan went (or chose not to); a plan is followed up once.
    Column("followed_up_at", DateTime(timezone=True), nullable=True),
    Column("supersedes_memory_id", String, nullable=True),
    Column("extractor", String, nullable=True),
    Column("extractor_model", String, nullable=True),
    Column("schema_version", Integer, nullable=False),
    Column("created_at", DateTime(timezone=True), server_default=func.now(), nullable=False),
    Column("updated_at", DateTime(timezone=True), server_default=func.now(), nullable=False),
)
Index(
    "ix_agent_memories_user_status_kind_updated",
    agent_memories.c.user_id,
    agent_memories.c.status,
    agent_memories.c.kind,
    agent_memories.c.updated_at,
)

# Embeddings are stored separately from canonical memory content so models can be
# changed or re-indexed without rewriting the user's memory record.
agent_memory_embeddings = Table(
    "agent_memory_embeddings",
    metadata,
    Column("id", String, primary_key=True),
    Column("memory_id", String, nullable=False),
    Column("user_id", String, nullable=False),
    Column("provider", String, nullable=False),
    Column("model", String, nullable=False),
    Column("dimensions", Integer, nullable=False),
    Column("values_json", JSON, nullable=False),
    Column("content_hash", String, nullable=False),
    Column("created_at", DateTime(timezone=True), server_default=func.now(), nullable=False),
    Column("updated_at", DateTime(timezone=True), server_default=func.now(), nullable=False),
)
Index(
    "ix_agent_memory_embeddings_memory_model",
    agent_memory_embeddings.c.memory_id,
    agent_memory_embeddings.c.provider,
    agent_memory_embeddings.c.model,
    unique=True,
)
Index(
    "ix_agent_memory_embeddings_user_model",
    agent_memory_embeddings.c.user_id,
    agent_memory_embeddings.c.provider,
    agent_memory_embeddings.c.model,
)

# Evidence is normalized so one memory can be supported by messages from
# multiple conversations without duplicating the memory itself.
agent_memory_evidence = Table(
    "agent_memory_evidence",
    metadata,
    Column("id", String, primary_key=True),
    Column("memory_id", String, nullable=False),
    Column("user_id", String, nullable=False),
    Column("conversation_id", String, nullable=False),
    Column("message_id", String, nullable=True),
    Column("message_index", Integer, nullable=True),
    Column("exact_quote", String, nullable=False),
    Column("observed_at", DateTime(timezone=True), nullable=False),
    Column("created_at", DateTime(timezone=True), server_default=func.now(), nullable=False),
)
Index("ix_agent_memory_evidence_memory", agent_memory_evidence.c.memory_id)
Index(
    "ix_agent_memory_evidence_conversation",
    agent_memory_evidence.c.user_id,
    agent_memory_evidence.c.conversation_id,
)

# User reviews are append-only so later corrections never erase earlier feedback.
agent_memory_reviews = Table(
    "agent_memory_reviews",
    metadata,
    Column("id", String, primary_key=True),
    Column("user_id", String, nullable=False),
    Column("memory_id", String, nullable=False),
    Column("rating", String, nullable=False),
    Column("reasons", JSON, nullable=False, default=list),
    Column("comment", String, nullable=True),
    Column("created_at", DateTime(timezone=True), server_default=func.now(), nullable=False),
    Column("updated_at", DateTime(timezone=True), server_default=func.now(), nullable=False),
)
Index(
    "ix_agent_memory_reviews_user_memory_created",
    agent_memory_reviews.c.user_id,
    agent_memory_reviews.c.memory_id,
    agent_memory_reviews.c.created_at,
)

# Threads represent resumable subjects, not classifications for every message.
# A thread is user-owned and records its first/last session so it may span chats.
conversation_threads = Table(
    "conversation_threads",
    metadata,
    Column("id", String, primary_key=True),
    Column("user_id", String, nullable=False),
    Column("created_in_conversation_id", String, nullable=False),
    Column("last_conversation_id", String, nullable=False),
    Column("title", String, nullable=False),
    Column("summary", String, nullable=False),
    Column("origin", String, nullable=False),
    Column("matching_dimension", String, nullable=True),
    Column("status", String, nullable=False, default="open"),
    Column("depth", String, nullable=False, default="mentioned"),
    Column("user_interest", String, nullable=False, default="unknown"),
    Column("salience", Float, nullable=False, default=0.5),
    Column("next_angle", String, nullable=True),
    Column("first_message_index", Integer, nullable=True),
    Column("last_message_index", Integer, nullable=True),
    Column("closure_reason", String, nullable=True),
    Column("version", Integer, nullable=False, default=1),
    Column("created_at", DateTime(timezone=True), server_default=func.now(), nullable=False),
    Column("updated_at", DateTime(timezone=True), server_default=func.now(), nullable=False),
)
Index(
    "ix_conversation_threads_user_status_updated",
    conversation_threads.c.user_id,
    conversation_threads.c.status,
    conversation_threads.c.updated_at,
)
Index(
    "ix_conversation_threads_last_conversation",
    conversation_threads.c.last_conversation_id,
)

# Records one validated background thread operation exactly once per batch.
thread_operation_applications = Table(
    "thread_operation_applications",
    metadata,
    Column("id", String, primary_key=True),
    Column("user_id", String, nullable=False),
    Column("conversation_id", String, nullable=False),
    Column("batch_key", String, nullable=False),
    Column("operation_fingerprint", String, nullable=False),
    Column("operation_kind", String, nullable=False),
    Column("thread_id", String, nullable=True),
    Column("operation_json", JSON, nullable=False),
    Column("result_json", JSON, nullable=True),
    Column("created_at", DateTime(timezone=True), server_default=func.now(), nullable=False),
)
Index(
    "uq_thread_operation_applications_batch",
    thread_operation_applications.c.user_id,
    thread_operation_applications.c.conversation_id,
    thread_operation_applications.c.batch_key,
    unique=True,
)
Index(
    "ix_thread_operation_applications_user_created",
    thread_operation_applications.c.user_id,
    thread_operation_applications.c.created_at,
)

agent_usage_events = Table(
    "agent_usage_events",
    metadata,
    Column("id", String, primary_key=True),
    Column("user_id", String, nullable=False),
    Column("conversation_id", String, nullable=True),
    Column("request_kind", String, nullable=False),
    Column("provider", String, nullable=False),
    Column("model", String, nullable=True),
    Column("success", Boolean, nullable=False),
    Column("prompt_tokens", Integer, nullable=True),
    Column("completion_tokens", Integer, nullable=True),
    Column("total_tokens", Integer, nullable=True),
    Column("latency_ms", Integer, nullable=True),
    Column("estimated_cost_usd", Float, nullable=True),
    Column("error", String, nullable=True),
    Column("raw_usage_json", JSON, nullable=False),
    Column("created_at", DateTime(timezone=True), server_default=func.now(), nullable=False),
)

public_events = Table(
    "public_events",
    metadata,
    Column("id", String, primary_key=True),
    Column("session_id", String, nullable=False),
    Column("event_name", String, nullable=False),
    Column("path", String, nullable=False),
    Column("referrer", String, nullable=True),
    Column("metadata_json", JSON, nullable=False),
    Column("created_at", DateTime(timezone=True), server_default=func.now(), nullable=False),
)

public_leads = Table(
    "public_leads",
    metadata,
    Column("id", String, primary_key=True),
    Column("session_id", String, nullable=True),
    Column("name", String, nullable=True),
    Column("contact", String, nullable=False),
    Column("channel", String, nullable=False),
    Column("intent", String, nullable=False),
    Column("message", String, nullable=True),
    Column("metadata_json", JSON, nullable=False),
    Column("created_at", DateTime(timezone=True), server_default=func.now(), nullable=False),
)

data_requests = Table(
    "data_requests",
    metadata,
    Column("id", String, primary_key=True),
    Column("user_id", String, nullable=False),
    Column("email", String, nullable=True),
    Column("request_type", String, nullable=False),
    Column("status", String, nullable=False),
    Column("message", String, nullable=True),
    Column("metadata_json", JSON, nullable=False),
    Column("created_at", DateTime(timezone=True), server_default=func.now(), nullable=False),
    Column("updated_at", DateTime(timezone=True), server_default=func.now(), nullable=False),
)

app_events = Table(
    "app_events",
    metadata,
    Column("id", String, primary_key=True),
    Column("user_id", String, nullable=False),
    Column("session_id", String, nullable=True),
    Column("event_name", String, nullable=False),
    Column("page", String, nullable=True),
    Column("target_type", String, nullable=True),
    Column("target_id", String, nullable=True),
    Column("metadata_json", JSON, nullable=False),
    Column("client_created_at", String, nullable=True),
    Column("created_at", DateTime(timezone=True), server_default=func.now(), nullable=False),
)
# Quota queries use this left-to-right key order, followed by a created_at range.
Index(
    "ix_app_events_user_event_created_at",
    app_events.c.user_id,
    app_events.c.event_name,
    app_events.c.created_at,
)

# One screenshot a person added to a message to the team (a bug report): a cleaned image, encrypted
# under the sender. Deleted with their account.
feedback_attachments = Table(
    "feedback_attachments",
    metadata,
    Column("id", String, primary_key=True),
    Column("feedback_id", String, nullable=False),
    Column("user_id", String, nullable=False),
    Column("content_type", String, nullable=False),
    Column("width", Integer, nullable=True),
    Column("height", Integer, nullable=True),
    Column("size_bytes", Integer, nullable=False),
    Column("data", Text, nullable=False),
    Column("created_at", DateTime(timezone=True), server_default=func.now(), nullable=False),
)
Index("ix_feedback_attachments_feedback", feedback_attachments.c.feedback_id)

feedback_submissions = Table(
    "feedback_submissions",
    metadata,
    Column("id", String, primary_key=True),
    Column("user_id", String, nullable=False),
    Column("email", String, nullable=True),
    Column("category", String, nullable=False),
    Column("message", String, nullable=False),
    Column("allow_contact", Boolean, nullable=False),
    Column("status", String, nullable=False),
    Column("metadata_json", JSON, nullable=False),
    Column("created_at", DateTime(timezone=True), server_default=func.now(), nullable=False),
    Column("updated_at", DateTime(timezone=True), server_default=func.now(), nullable=False),
)

agent_context_snapshots = Table(
    "agent_context_snapshots",
    metadata,
    Column("id", String, primary_key=True),
    Column("user_id", String, nullable=False),
    Column("conversation_id", String, nullable=False),
    Column("message_index", Integer, nullable=False),
    Column("summary_json", JSON, nullable=False),
    Column("context_json", JSON, nullable=False),
    Column("created_at", DateTime(timezone=True), server_default=func.now(), nullable=False),
)

agent_traces = Table(
    "agent_traces",
    metadata,
    Column("id", String, primary_key=True),
    Column("user_id", String, nullable=False),
    Column("conversation_id", String, nullable=False),
    Column("turn_index", Integer, nullable=False),
    Column("agent_mode", String, nullable=True),
    Column("agent_tone", String, nullable=True),
    Column("model", String, nullable=True),
    Column("status", String, nullable=False),
    Column("summary_json", JSON, nullable=False),
    Column("created_at", DateTime(timezone=True), server_default=func.now(), nullable=False),
    Column("completed_at", DateTime(timezone=True), nullable=True),
)

agent_trace_steps = Table(
    "agent_trace_steps",
    metadata,
    Column("id", String, primary_key=True),
    Column("trace_id", String, nullable=False),
    Column("user_id", String, nullable=False),
    Column("conversation_id", String, nullable=False),
    Column("step_index", Integer, nullable=False),
    Column("step_name", String, nullable=False),
    Column("status", String, nullable=False),
    Column("metadata_json", JSON, nullable=False),
    Column("created_at", DateTime(timezone=True), server_default=func.now(), nullable=False),
)

agent_eval_runs = Table(
    "agent_eval_runs",
    metadata,
    Column("id", String, primary_key=True),
    Column("suite_name", String, nullable=False),
    Column("provider", String, nullable=False),
    Column("model", String, nullable=True),
    Column("status", String, nullable=False),
    Column("passed", Integer, nullable=False),
    Column("failed", Integer, nullable=False),
    Column("total", Integer, nullable=False),
    Column("metadata_json", JSON, nullable=False),
    Column("created_at", DateTime(timezone=True), server_default=func.now(), nullable=False),
    Column("completed_at", DateTime(timezone=True), nullable=True),
)

agent_eval_case_results = Table(
    "agent_eval_case_results",
    metadata,
    Column("id", String, primary_key=True),
    Column("run_id", String, nullable=False),
    Column("case_id", String, nullable=False),
    Column("status", String, nullable=False),
    Column("failures_json", JSON, nullable=False),
    Column("expected_json", JSON, nullable=False),
    Column("observed_json", JSON, nullable=False),
    Column("trace_count", Integer, nullable=False),
    Column("created_at", DateTime(timezone=True), server_default=func.now(), nullable=False),
)

conversation_context_sources = Table(
    "conversation_context_sources",
    metadata,
    Column("id", String, primary_key=True),
    Column("user_id", String, nullable=False),
    Column("conversation_id", String, nullable=False),
    Column("source_type", String, nullable=False),
    Column("title", String, nullable=False),
    Column("content", String, nullable=False),
    Column("metadata_json", JSON, nullable=False),
    Column("created_at", DateTime(timezone=True), server_default=func.now(), nullable=False),
)

whatsapp_imports = Table(
    "whatsapp_imports",
    metadata,
    Column("id", String, primary_key=True),
    Column("user_id", String, nullable=False),
    Column("conversation_id", String, nullable=False),
    Column("context_source_id", String, nullable=False),
    Column("style_kind", String, nullable=False),
    Column("title", String, nullable=False),
    Column("selected_sender", String, nullable=True),
    Column("metadata_json", JSON, nullable=False),
    Column("created_at", DateTime(timezone=True), server_default=func.now(), nullable=False),
)

whatsapp_messages = Table(
    "whatsapp_messages",
    metadata,
    Column("id", String, primary_key=True),
    Column("import_id", String, nullable=False),
    Column("user_id", String, nullable=False),
    Column("conversation_id", String, nullable=False),
    Column("message_index", Integer, nullable=False),
    Column("sender", String, nullable=False),
    Column("timestamp_text", String, nullable=True),
    Column("content", String, nullable=False),
    Column("metadata_json", JSON, nullable=False),
    Column("created_at", DateTime(timezone=True), server_default=func.now(), nullable=False),
)

whatsapp_chunks = Table(
    "whatsapp_chunks",
    metadata,
    Column("id", String, primary_key=True),
    Column("import_id", String, nullable=False),
    Column("user_id", String, nullable=False),
    Column("conversation_id", String, nullable=False),
    Column("chunk_index", Integer, nullable=False),
    Column("start_message_index", Integer, nullable=False),
    Column("end_message_index", Integer, nullable=False),
    Column("content", String, nullable=False),
    Column("terms_json", JSON, nullable=False),
    Column("embedding_json", JSON, nullable=True),
    Column("metadata_json", JSON, nullable=False),
    Column("created_at", DateTime(timezone=True), server_default=func.now(), nullable=False),
)

whatsapp_people = Table(
    "whatsapp_people",
    metadata,
    Column("id", String, primary_key=True),
    Column("import_id", String, nullable=False),
    Column("user_id", String, nullable=False),
    Column("conversation_id", String, nullable=False),
    Column("sender", String, nullable=False),
    Column("message_count", Integer, nullable=False),
    Column("role", String, nullable=False),
    Column("metadata_json", JSON, nullable=False),
    Column("created_at", DateTime(timezone=True), server_default=func.now(), nullable=False),
)

# Meaning search over stored chats: one vector per chunk of consecutive messages. The vector is
# float32 bytes in base64; content_hash says when a chunk changed and needs a new one.
chat_chunk_embeddings = Table(
    "chat_chunk_embeddings",
    metadata,
    Column("id", String, primary_key=True),
    Column("user_id", String, nullable=False, index=True),
    Column("conversation_id", String, nullable=False, index=True),
    Column("chunk_index", Integer, nullable=False),
    Column("start_index", Integer, nullable=False),
    Column("end_index", Integer, nullable=False),
    Column("provider", String, nullable=False),
    Column("model", String, nullable=False),
    Column("vector", Text, nullable=False),
    Column("content_hash", String, nullable=False),
    Column("updated_at", DateTime(timezone=True), server_default=func.now(), nullable=False),
)

# What Omi made of one uploaded chat (both sides): summary, topics, the other person. Encrypted;
# deleted with the upload.
upload_digests = Table(
    "upload_digests",
    metadata,
    Column("source_id", String, primary_key=True),
    Column("user_id", String, nullable=False, index=True),
    Column("conversation_id", String, nullable=False),
    Column("partner_name", String, nullable=True),
    Column("digest_json", JSON, nullable=False),
    Column("updated_at", DateTime(timezone=True), server_default=func.now(), nullable=False),
)

whatsapp_style_profiles = Table(
    "whatsapp_style_profiles",
    metadata,
    Column("id", String, primary_key=True),
    Column("import_id", String, nullable=False),
    Column("user_id", String, nullable=False),
    Column("conversation_id", String, nullable=False),
    Column("sender", String, nullable=False),
    Column("summary_json", JSON, nullable=False),
    Column("sample_messages_json", JSON, nullable=False),
    Column("metadata_json", JSON, nullable=False),
    Column("created_at", DateTime(timezone=True), server_default=func.now(), nullable=False),
)

user_profiles = Table(
    "user_profiles",
    metadata,
    Column("user_id", String, primary_key=True),
    Column("display_name", String, nullable=True),
    Column("age", Integer, nullable=True),
    Column("gender", String, nullable=True),
    Column("interested_in", String, nullable=True),
    Column("city", String, nullable=True),
    Column("region", String, nullable=True),
    Column("country", String, nullable=True),
    # "ip" while the location is only estimated from the connection; "user" once they set it.
    Column("location_source", String, nullable=True),
    Column("adult_confirmed_at", DateTime(timezone=True), nullable=True),
    Column("phone", String, nullable=True),
    Column("profile_photo_url", String, nullable=True),
    Column("profile_photo_urls", JSON, nullable=True),
    Column("profile_photo_file_name", String, nullable=True),
    Column("profile_photo_file_names", JSON, nullable=True),
    Column("created_at", DateTime(timezone=True), server_default=func.now(), nullable=False),
    Column("updated_at", DateTime(timezone=True), server_default=func.now(), nullable=False),
)

# Durable background work (memory flushes today; follow-ups later). One row per dedupe_key:
# rescheduling moves run_after instead of adding rows, which debounces bursts of activity.
agent_jobs = Table(
    "agent_jobs",
    metadata,
    Column("id", String, primary_key=True),
    Column("kind", String, nullable=False),
    Column("dedupe_key", String, nullable=False, unique=True),
    Column("user_id", String, nullable=False),
    Column("conversation_id", String, nullable=True),
    Column("status", String, nullable=False, default="pending"),
    Column("run_after", DateTime(timezone=True), nullable=False),
    Column("locked_until", DateTime(timezone=True), nullable=True),
    Column("attempts", Integer, nullable=False, default=0),
    Column("last_error", String, nullable=True),
    # Small facts the job needs (a pair id, a day number); never message text.
    Column("payload_json", JSON, nullable=True),
    Column("created_at", DateTime(timezone=True), server_default=func.now(), nullable=False),
    Column("updated_at", DateTime(timezone=True), server_default=func.now(), nullable=False),
)
Index("ix_agent_jobs_due", agent_jobs.c.status, agent_jobs.c.run_after)
Index("ix_agent_jobs_user", agent_jobs.c.user_id)

# Who did what to private data: admin views, deletions, data requests, retention runs.
# Never holds message text or memory content: action names, IDs and counts only.
# Kept when an account is deleted, as the record that the deletion happened.
audit_events = Table(
    "audit_events",
    metadata,
    Column("id", String, primary_key=True),
    Column("actor_id", String, nullable=True),
    # "user", "admin" or "system".
    Column("actor_role", String, nullable=False),
    Column("action", String, nullable=False),
    Column("target_user_id", String, nullable=True),
    Column("target_id", String, nullable=True),
    Column("detail_json", JSON, nullable=False),
    Column("created_at", DateTime(timezone=True), server_default=func.now(), nullable=False),
)
Index("ix_audit_events_created", audit_events.c.created_at)
Index("ix_audit_events_target_user", audit_events.c.target_user_id)

# API timing, one row per instance, route and minute: counts and a latency histogram, never a user or a body.
api_request_stats = Table(
    "api_request_stats",
    metadata,
    Column("id", String, primary_key=True),
    Column("bucket_start", DateTime(timezone=True), nullable=False),
    Column("release", String, nullable=True),
    Column("method", String, nullable=False),
    Column("route", String, nullable=False),
    Column("count", Integer, nullable=False),
    Column("server_errors", Integer, nullable=False),
    Column("client_errors", Integer, nullable=False),
    Column("total_ms", Float, nullable=False),
    Column("max_ms", Float, nullable=False),
    # Counts per upper bound in REQUEST_LATENCY_BOUNDS_MS, the last one open-ended.
    Column("histogram_json", JSON, nullable=False),
    Column("created_at", DateTime(timezone=True), server_default=func.now(), nullable=False),
)
Index("ix_api_request_stats_bucket", api_request_stats.c.bucket_start)

agent_user_settings = Table(
    "agent_user_settings",
    metadata,
    Column("user_id", String, primary_key=True),
    Column("proactive_enabled", Boolean, nullable=False, default=True),
    # IANA name reported by the user's browser, e.g. Asia/Kolkata.
    Column("timezone", String, nullable=True),
    # The reply model the user picked in Profile > Advanced; null uses the app default.
    Column("reply_model", String, nullable=True),
    Column("updated_at", DateTime(timezone=True), server_default=func.now(), nullable=False),
)

# A messaging app chat (Telegram today) linked to an Omiryn account, one per user and channel.
# Messages sent there go to the user's Omi chat.
channel_links = Table(
    "channel_links",
    metadata,
    Column("user_id", String, primary_key=True),
    Column("channel", String, primary_key=True),
    Column("external_chat_id", String, nullable=False),
    # The newest update the bot handled; a webhook delivery Telegram retries is ignored.
    Column("last_update_id", BigInteger, nullable=True),
    Column("created_at", DateTime(timezone=True), server_default=func.now(), nullable=False),
)
Index(
    "ux_channel_links_chat",
    channel_links.c.channel,
    channel_links.c.external_chat_id,
    unique=True,
)

# One-time codes behind "Connect Telegram". Only a hash is stored; a code works once.
channel_link_codes = Table(
    "channel_link_codes",
    metadata,
    Column("code_hash", String, primary_key=True),
    Column("user_id", String, nullable=False),
    Column("channel", String, nullable=False),
    Column("expires_at", DateTime(timezone=True), nullable=False),
    Column("created_at", DateTime(timezone=True), server_default=func.now(), nullable=False),
)

# State that used to live in one server process, kept here so several instances agree.

# A burst: quick messages one messaging-app chat sent since Omi last replied. Whoever holds the
# replier lease answers them together; the others only count their message in.
channel_bursts = Table(
    "channel_bursts",
    metadata,
    Column("channel", String, primary_key=True),
    Column("external_chat_id", String, primary_key=True),
    Column("conversation_id", String, nullable=False),
    Column("arrivals", Integer, nullable=False),
    Column("last_at", DateTime(timezone=True), nullable=False),
    Column("replier_token", String, nullable=True),
    Column("replier_until", DateTime(timezone=True), nullable=True),
    # The last sign the user is still typing (web only); it expires by itself.
    Column("typing_at", DateTime(timezone=True), nullable=True),
    Column("created_at", DateTime(timezone=True), server_default=func.now(), nullable=False),
)

# Message IDs a messaging app already delivered (Meta retries deliveries); answered once.
channel_seen_messages = Table(
    "channel_seen_messages",
    metadata,
    Column("channel", String, primary_key=True),
    Column("message_id", String, primary_key=True),
    Column("created_at", DateTime(timezone=True), server_default=func.now(), nullable=False),
)

# Which chats have a web socket open right now, and on which server instance. Refreshed by a
# heartbeat; a row nobody refreshed is stale after a minute.
live_presence = Table(
    "live_presence",
    metadata,
    Column("instance_id", String, primary_key=True),
    Column("user_id", String, primary_key=True),
    Column("conversation_id", String, primary_key=True),
    Column("seen_at", DateTime(timezone=True), nullable=False),
    Column("created_at", DateTime(timezone=True), server_default=func.now(), nullable=False),
)

# Realtime events every instance appends, so the instance holding a user's socket can push an
# event another instance produced. No chat text: a row about a message says only where it is. Rows
# are read once by each other instance and purged after an hour. On Postgres an insert also sends NOTIFY, so readers wake at once instead of polling.
realtime_events = Table(
    "realtime_events",
    metadata,
    Column("id", Integer, primary_key=True, autoincrement=True),
    Column("instance_id", String, nullable=False),
    Column("event_json", JSON, nullable=False),
    Column("created_at", DateTime(timezone=True), server_default=func.now(), nullable=False),
)

# A match pool: the people one operator matches among (a building, a batch). Members join with
# the pool's code; pairs are what the operator proposed and what came of them.
match_pools = Table(
    "match_pools",
    metadata,
    Column("id", String, primary_key=True),
    Column("name", String, nullable=False),
    Column("join_code", String, nullable=False, unique=True),
    # 0 = Monday ... 6 = Sunday: the fixed day each week pairs are made.
    Column("match_weekday", Integer, nullable=False, server_default="6"),
    Column("created_by", String, nullable=True),
    Column("created_at", DateTime(timezone=True), server_default=func.now(), nullable=False),
)
match_pool_members = Table(
    "match_pool_members",
    metadata,
    Column("pool_id", String, primary_key=True),
    Column("user_id", String, primary_key=True),
    Column("joined_at", DateTime(timezone=True), server_default=func.now(), nullable=False),
    Column("left_at", DateTime(timezone=True), nullable=True),
)
# One proposed pair and what came of it. The compatibility check (reasons, score) is encrypted
# under the first user's key; the operator reads it through the admin view only.
match_pairs = Table(
    "match_pairs",
    metadata,
    Column("id", String, primary_key=True),
    Column("pool_id", String, nullable=False),
    Column("user_a", String, nullable=False),
    Column("user_b", String, nullable=False),
    # proposed, introduced, met, no_show, declined, still_talking
    Column("status", String, nullable=False, server_default="proposed"),
    Column("check_json", JSON, nullable=True),
    # The meet plan (place, time, who has been told and when), encrypted like the check.
    Column("plan_json", JSON, nullable=True),
    Column("introduced_at", DateTime(timezone=True), nullable=True),
    Column("created_by", String, nullable=True),
    Column("created_at", DateTime(timezone=True), server_default=func.now(), nullable=False),
    Column("updated_at", DateTime(timezone=True), server_default=func.now(), nullable=False),
)
Index("ix_match_pairs_pool", match_pairs.c.pool_id)

# The chat between two introduced people. The text is encrypted under the pair's first user's key,
# like the pair's check and plan. Omi never reads it and the operator never sees it.
match_messages = Table(
    "match_messages",
    metadata,
    Column("id", Integer, primary_key=True, autoincrement=True),
    Column("pair_id", String, nullable=False),
    Column("sender_id", String, nullable=False),
    Column("body", String, nullable=False),
    # The app's id for a pending bubble: a retried send is saved once.
    Column("client_id", String, nullable=True),
    # The message this one replies to, in the same pair.
    Column("reply_to_id", Integer, nullable=True),
    Column("created_at", DateTime(timezone=True), server_default=func.now(), nullable=False),
)
Index("ix_match_messages_pair", match_messages.c.pair_id, match_messages.c.id)
# A picture or GIF sent in a pair's chat, one per message. The bytes are kept here, base64 and
# encrypted under the pair's first user's key like the message text: never a public file.
match_media = Table(
    "match_media",
    metadata,
    Column("id", String, primary_key=True),
    Column("pair_id", String, nullable=False),
    Column("message_id", Integer, nullable=False),
    Column("uploader_id", String, nullable=False),
    Column("content_type", String, nullable=False),
    Column("width", Integer, nullable=True),
    Column("height", Integer, nullable=True),
    Column("size_bytes", Integer, nullable=False),
    Column("data", Text, nullable=False),
    Column("created_at", DateTime(timezone=True), server_default=func.now(), nullable=False),
)
Index("ix_match_media_message", match_media.c.message_id)
# One emoji per person per message.
match_reactions = Table(
    "match_reactions",
    metadata,
    Column("message_id", Integer, primary_key=True),
    Column("user_id", String, primary_key=True),
    Column("pair_id", String, nullable=False),
    Column("emoji", String, nullable=False),
    Column("created_at", DateTime(timezone=True), server_default=func.now(), nullable=False),
)
Index("ix_match_reactions_pair", match_reactions.c.pair_id)
# How far each person has read in a pair's chat.
match_chat_reads = Table(
    "match_chat_reads",
    metadata,
    Column("pair_id", String, primary_key=True),
    Column("user_id", String, primary_key=True),
    Column("last_read_id", Integer, nullable=False, server_default="0"),
    Column("read_at", DateTime(timezone=True), server_default=func.now(), nullable=False),
    # Set when this person archived the chat; it leaves their chat list for the Archived group.
    Column("archived_at", DateTime(timezone=True), nullable=True),
)
# One person blocked another: the two are never offered to each other again, in any pool.
match_blocks = Table(
    "match_blocks",
    metadata,
    Column("blocker_id", String, primary_key=True),
    Column("blocked_id", String, primary_key=True),
    Column("pair_id", String, nullable=True),
    Column("created_at", DateTime(timezone=True), server_default=func.now(), nullable=False),
)
# A report for the team. The note is encrypted under the reporter's key; the other person is told nothing.
match_reports = Table(
    "match_reports",
    metadata,
    Column("id", String, primary_key=True),
    Column("pair_id", String, nullable=False),
    Column("reporter_id", String, nullable=False),
    Column("reported_id", String, nullable=False),
    Column("reason", String, nullable=False),
    Column("note", String, nullable=True),
    Column("created_at", DateTime(timezone=True), server_default=func.now(), nullable=False),
    # The team's handling: new, looking (someone is on it) or done, with a short note of what was done.
    Column("review_status", String, nullable=True),
    Column("review_note", String, nullable=True),
    Column("reviewed_by", String, nullable=True),
    Column("reviewed_at", DateTime(timezone=True), nullable=True),
)
# One run of the pick for a pool (match day). A background job does it in passes, so the row says
# where it stands and what came out. Ids, counts and states only: what the judge wrote stays on
# the pairs, encrypted.
match_pick_runs = Table(
    "match_pick_runs",
    metadata,
    Column("id", String, primary_key=True),
    Column("pool_id", String, nullable=False),
    # queued, running, done, failed
    Column("status", String, nullable=False, server_default="queued"),
    Column("progress_json", JSON, nullable=True),
    Column("result_json", JSON, nullable=True),
    Column("error", String, nullable=True),
    Column("created_by", String, nullable=True),
    Column("created_at", DateTime(timezone=True), server_default=func.now(), nullable=False),
    Column("updated_at", DateTime(timezone=True), server_default=func.now(), nullable=False),
    Column("finished_at", DateTime(timezone=True), nullable=True),
)
Index("ix_match_pick_runs_pool", match_pick_runs.c.pool_id, match_pick_runs.c.created_at)

# A short "who this user is" note across all chats, rewritten by background cognition
# and shown to the companion on every reply. Encrypted like other user content.
agent_user_cards = Table(
    "agent_user_cards",
    metadata,
    Column("user_id", String, primary_key=True),
    Column("card", String, nullable=False),
    Column("updated_at", DateTime(timezone=True), server_default=func.now(), nullable=False),
    # When the card was last rewritten from all memories (not patched by one chat).
    Column("rebuilt_at", DateTime(timezone=True), nullable=True),
)

# How the user writes to Omi, as counts (agent.matching.style), for the match judge's pair lines.
# JSON, encrypted like the user card; never shown to a user.
agent_user_style = Table(
    "agent_user_style",
    metadata,
    Column("user_id", String, primary_key=True),
    Column("counts", String, nullable=False),
    Column("message_count", Integer, nullable=False, server_default="0"),
    Column("built_at", DateTime(timezone=True), server_default=func.now(), nullable=False),
)

# Who the user is, for finding people they would enjoy talking to (agent.matching.notes): an open
# list of short notes by kind, each with the user's own messages behind it. JSON, encrypted like the
# user card; never shown to another user.
agent_match_notes = Table(
    "agent_match_notes",
    metadata,
    Column("user_id", String, primary_key=True),
    Column("notes", String, nullable=False),
    Column("note_count", Integer, nullable=False, server_default="0"),
    Column("built_at", DateTime(timezone=True), server_default=func.now(), nullable=False),
)

# The user's friend vibe: one line per compatibility area, written by background cognition from
# what the user said (JSON, encrypted). The milestone is computed from how many areas are filled.
agent_vibe_cards = Table(
    "agent_vibe_cards",
    metadata,
    Column("user_id", String, primary_key=True),
    Column("card", String, nullable=False),
    Column("milestone", String, nullable=False),
    Column("milestone_reached_at", DateTime(timezone=True), nullable=False),
    Column("updated_at", DateTime(timezone=True), server_default=func.now(), nullable=False),
)

# What the companion said itself (opinions, tastes, jokes, promises), so it stays consistent
# and keeps promises. Written by background cognition; text is encrypted.
agent_self_notes = Table(
    "agent_self_notes",
    metadata,
    Column("id", String, primary_key=True),
    Column("user_id", String, nullable=False),
    Column("conversation_id", String, nullable=False),
    Column("message_index", Integer, nullable=False),
    Column("kind", String, nullable=False),
    Column("text", String, nullable=False),
    Column("due_at", DateTime(timezone=True), nullable=True),
    Column("status", String, nullable=False),
    Column("created_at", DateTime(timezone=True), nullable=False),
    Column("updated_at", DateTime(timezone=True), nullable=False),
)
Index("ix_agent_self_notes_user_status", agent_self_notes.c.user_id, agent_self_notes.c.status)

# Things background cognition was unsure about (did a memory change?), for the companion to ask
# when it fits. offered_session/offered_count cap how often one session's replies see it.
agent_open_questions = Table(
    "agent_open_questions",
    metadata,
    Column("id", String, primary_key=True),
    Column("user_id", String, nullable=False),
    Column("conversation_id", String, nullable=False),
    Column("message_index", Integer, nullable=False),
    Column("text", String, nullable=False),
    Column("about_memory_ids", String, nullable=False),
    Column("status", String, nullable=False),
    Column("offered_session", String, nullable=True),
    Column("offered_count", Integer, nullable=False, default=0),
    Column("expires_at", DateTime(timezone=True), nullable=False),
    Column("created_at", DateTime(timezone=True), nullable=False),
    Column("updated_at", DateTime(timezone=True), nullable=False),
)
Index("ix_agent_open_questions_user_status", agent_open_questions.c.user_id, agent_open_questions.c.status)

profile_facts = Table(
    "profile_facts",
    metadata,
    Column("id", String, primary_key=True),
    Column("user_id", String, nullable=False),
    Column("category", String, nullable=False),
    Column("key", String, nullable=False),
    Column("value_json", JSON, nullable=False),
    Column("label", String, nullable=False),
    Column("confidence", Float, nullable=False),
    Column("fact_type", String, nullable=False, default="matching_fact"),
    Column("confidence_state", String, nullable=False, default="active"),
    Column("source_kind", String, nullable=False),
    Column("source_id", String, nullable=True),
    Column("evidence_json", JSON, nullable=False),
    Column("status", String, nullable=False),
    Column("visibility", String, nullable=False),
    Column("used_for_matching", Boolean, nullable=False),
    Column("used_for_chat_context", Boolean, nullable=False, default=False),
    Column("created_at", DateTime(timezone=True), server_default=func.now(), nullable=False),
    Column("updated_at", DateTime(timezone=True), server_default=func.now(), nullable=False),
)

agent_behavior_rules = Table(
    "agent_behavior_rules",
    metadata,
    Column("id", String, primary_key=True),
    Column("user_id", String, nullable=False),
    Column("category", String, nullable=False),
    Column("key", String, nullable=False),
    Column("rule_text", String, nullable=False),
    Column("avoid_text", String, nullable=True),
    Column("prefer_text", String, nullable=True),
    Column("confidence", Float, nullable=False),
    Column("priority", Integer, nullable=False),
    Column("source_kind", String, nullable=False),
    Column("source_id", String, nullable=True),
    Column("evidence_json", JSON, nullable=False),
    Column("status", String, nullable=False),
    Column("created_at", DateTime(timezone=True), server_default=func.now(), nullable=False),
    Column("updated_at", DateTime(timezone=True), server_default=func.now(), nullable=False),
)

data_point_feedback = Table(
    "data_point_feedback",
    metadata,
    Column("id", String, primary_key=True),
    Column("user_id", String, nullable=False),
    Column("profile_fact_id", String, nullable=False),
    Column("rating", String, nullable=False),
    Column("reason", String, nullable=True),
    Column("comment", String, nullable=True),
    Column("metadata_json", JSON, nullable=False),
    Column("created_at", DateTime(timezone=True), server_default=func.now(), nullable=False),
    Column("updated_at", DateTime(timezone=True), server_default=func.now(), nullable=False),
)

data_point_extraction_debug = Table(
    "data_point_extraction_debug",
    metadata,
    Column("id", String, primary_key=True),
    Column("user_id", String, nullable=False),
    Column("source_kind", String, nullable=False),
    Column("source_id", String, nullable=True),
    Column("import_id", String, nullable=True),
    Column("candidate_key", String, nullable=True),
    Column("decision", String, nullable=False),
    Column("candidate_json", JSON, nullable=False),
    Column("review_json", JSON, nullable=False),
    Column("metadata_json", JSON, nullable=False),
    Column("created_at", DateTime(timezone=True), server_default=func.now(), nullable=False),
)

agent_message_feedback = Table(
    "agent_message_feedback",
    metadata,
    Column("id", String, primary_key=True),
    Column("user_id", String, nullable=False),
    Column("conversation_id", String, nullable=False),
    Column("message_index", Integer, nullable=False),
    Column("rating", String, nullable=False),
    Column("reason", String, nullable=True),
    Column("comment", String, nullable=True),
    Column("metadata_json", JSON, nullable=False),
    Column("created_at", DateTime(timezone=True), server_default=func.now(), nullable=False),
)

# "Ask my AI" links (feature name: share). A guest agent answers a visitor from these tables only.

# The owner's card: short lines about themselves. Only approved lines ever reach the guest agent.
share_card_lines = Table(
    "share_card_lines",
    metadata,
    Column("id", String, primary_key=True),
    Column("user_id", String, nullable=False),
    # work or personal
    Column("context", String, nullable=False),
    Column("text", Text, nullable=False),
    # vibe, memory, owner or answer (an answer the owner gave to a passed-on question)
    Column("source_kind", String, nullable=False),
    Column("source_id", String, nullable=True),
    # Only for a section Omi wrote from the owner's messages: its title and its sentences, each
    # with where its proof is (chat and message position, never the message text). Encrypted JSON.
    Column("detail", Text, nullable=True),
    # draft, approved or removed
    Column("status", String, nullable=False),
    Column("created_at", DateTime(timezone=True), server_default=func.now(), nullable=False),
    Column("updated_at", DateTime(timezone=True), server_default=func.now(), nullable=False),
    Column("approved_at", DateTime(timezone=True), nullable=True),
)
Index(
    "ix_share_card_lines_owner",
    share_card_lines.c.user_id,
    share_card_lines.c.context,
    share_card_lines.c.status,
)

# A link the owner hands out. Only a hash of the token is used for lookup; the encrypted copy
# lets the owner copy the link again.
share_links = Table(
    "share_links",
    metadata,
    Column("id", String, primary_key=True),
    Column("user_id", String, nullable=False),
    Column("token_hash", String, nullable=False),
    Column("token_enc", Text, nullable=False),
    Column("context", String, nullable=False),
    Column("label", Text, nullable=False),
    Column("expires_at", DateTime(timezone=True), nullable=False),
    Column("max_questions", Integer, nullable=False),
    Column("question_count", Integer, nullable=False, server_default="0"),
    Column("revoked_at", DateTime(timezone=True), nullable=True),
    Column("created_at", DateTime(timezone=True), server_default=func.now(), nullable=False),
)
Index("ux_share_links_token", share_links.c.token_hash, unique=True)
Index("ix_share_links_owner", share_links.c.user_id)

# One visitor's chat on one link. The visitor has no account; the mark is a keyed hash used
# for limits, never an address.
share_sessions = Table(
    "share_sessions",
    metadata,
    Column("id", String, primary_key=True),
    Column("link_id", String, nullable=False),
    Column("user_id", String, nullable=False),
    Column("visitor_mark", String, nullable=False),
    Column("adult_ok", Boolean, nullable=False),
    Column("messages_json", JSON, nullable=False),
    Column("question_count", Integer, nullable=False, server_default="0"),
    Column("created_at", DateTime(timezone=True), server_default=func.now(), nullable=False),
    Column("updated_at", DateTime(timezone=True), server_default=func.now(), nullable=False),
)
Index("ix_share_sessions_link", share_sessions.c.link_id)
Index("ix_share_sessions_owner", share_sessions.c.user_id)

# Questions a visitor asked to pass on to the owner, and the owner's answer.
share_questions = Table(
    "share_questions",
    metadata,
    Column("id", String, primary_key=True),
    Column("link_id", String, nullable=False),
    Column("session_id", String, nullable=False),
    Column("user_id", String, nullable=False),
    Column("question", Text, nullable=False),
    Column("visitor_name", Text, nullable=True),
    # open, answered or dismissed
    Column("status", String, nullable=False),
    Column("answer", Text, nullable=True),
    Column("created_at", DateTime(timezone=True), server_default=func.now(), nullable=False),
    Column("answered_at", DateTime(timezone=True), nullable=True),
)
Index("ix_share_questions_owner", share_questions.c.user_id, share_questions.c.status)
Index("ix_share_questions_session", share_questions.c.session_id)
