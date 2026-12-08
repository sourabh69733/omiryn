export type Page = "chat" | "person" | "read" | "vibe" | "memories" | "matches" | "profile" | "privacy" | "card" | "contact";
/* A card Omi's message can carry while hosting a match: the plan, the number-sharing consent, the
   day-3 check-in, or the ask itself. Tapping an action sends its `reply` as the user's own message,
   so the host reads words as it does on WhatsApp; `answered` holds the action taken. */
export type ChatCardAction = { id: string; label: string; reply: string; primary?: boolean };
export type ChatCard = {
  kind: "match_ask" | "match_plan" | "match_consent" | "match_checkin";
  pair_id: string;
  title?: string;
  headline?: string;
  detail?: string;
  lines?: string[];
  note?: string;
  actions: ChatCardAction[];
  answered?: string | null;
};

export type Message = { role?: string; content?: string; card?: ChatCard | null; quality?: string; created_at?: string; delivery_status?: string; deleted?: boolean; reply_to?: ReplyQuote; client_id?: string; local?: boolean; reaction?: string; user_reaction?: string; open_page?: string };
export type ReplyQuote = { index: number; role?: string; text?: string; deleted?: boolean };
export type Conversation = {
  id: string;
  status?: string;
  agent_name?: string | null;
  agent_model?: string | null;
  agent_tone?: string;
  // How the companion speaks about itself: neutral (default), female or male.
  agent_voice?: "neutral" | "female" | "male";
  // Temporary Chat: Omi learns nothing from it, and it is deleted when the user leaves it.
  temporary?: boolean;
  messages: Message[];
};
export type MessageRecovery = {
  conversation_id: string;
  after_sequence: number;
  latest_sequence: number;
  messages: Array<{ message_index: number; message: Message }>;
};
export type ConversationSummary = {
  id: string;
  agent_name?: string | null;
  message_count?: number;
  context_source_count?: number;
  created_at?: string | null;
  updated_at?: string | null;
  archived_at?: string | null;
};
export type AuthUser = { email?: string | null; display_name?: string | null; avatar_url?: string | null };
export type Profile = {
  display_name?: string;
  age?: number;
  gender?: string;
  interested_in?: string;
  city?: string;
  phone?: string;
  profile_photo_url?: string;
  profile_photo_urls?: string[];
};
export type ContextSource = {
  id: string;
  title?: string;
  source_type?: string;
  preview?: string;
  content_length?: number;
  attached?: boolean;
  metadata?: { reading?: { state: string; parts?: number; parts_done?: number; learned?: number; topics?: number } };
  digest?: { summary?: string; chat_dates?: { from?: string | null; to?: string | null }; topics?: { title: string; started?: string | null; ended?: string | null }[]; read?: string | null };
};
export type DataRequest = {
  id: string;
  request_type?: string;
  status?: string;
  message?: string;
  created_at?: string;
};
export type ProfileFact = {
  id: string;
  label?: string;
  key?: string;
  category?: string;
  value?: Record<string, unknown>;
  confidence?: number;
  fact_type?: string;
  confidence_state?: string;
  status?: string;
  evidence?: unknown[];
  source_kind?: string;
  source_id?: string | null;
  visibility?: string;
  used_for_matching?: boolean;
  used_for_chat_context?: boolean;
  feedback?: {
    rating?: string;
    reason?: string;
    comment?: string;
    updated_at?: string;
  } | null;
};
export type CanonicalMemory = {
  id: string;
  // Learned only from something the user uploaded.
  from_upload?: boolean;
  // Something they are into for a while; fades after weeks without a mention.
  focus_state?: "current" | "fading" | "archived" | null;
  last_mentioned_at?: string | null;
  kind: "semantic" | "episodic" | "relationship" | "procedural";
  purposes?: string[];
  key: string;
  value: unknown;
  allowed_uses?: string[];
  status?: string;
  sensitivity?: string;
  confidence?: number;
  importance?: number;
  occurred_at?: string | null;
  valid_until?: string | null;
  // Comes back on a calendar: yearly:03-12, monthly:5 or weekly:tue,thu.
  repeats?: string | null;
  supersedes_memory_id?: string | null;
  created_at?: string | null;
  updated_at?: string | null;
  feedback?: {
    rating?: "agree" | "disagree";
    reasons?: string[];
    comment?: string | null;
    review_count?: number;
    created_at?: string;
    updated_at?: string;
  } | null;
  evidence?: Array<{
    conversation_id?: string;
    message_id?: string | null;
    message_index?: number | null;
    exact_quote?: string;
    observed_at?: string;
  }>;
};
export type MemoryResponse = { count?: number; memories?: CanonicalMemory[] };

export type ProfileResponse = {
  user?: AuthUser;
  profile?: Profile;
  profile_photo_max_count?: number;
  memory_sources?: ContextSource[];
  style_sources?: ContextSource[];
  learned_facts?: ProfileFact[];
  learned_fact_groups?: Record<string, ProfileFact[]>;
  data_requests?: DataRequest[];
};
export type UsageSummary = {
  request_count?: number;
  successful_request_count?: number;
  prompt_tokens?: number;
  completion_tokens?: number;
  total_tokens?: number;
  estimated_cost_usd?: number;
  estimated_cost_inr?: number;
  average_tokens_per_message?: number;
  average_prompt_tokens_per_message?: number;
  average_completion_tokens_per_message?: number;
};
export type UsageEvent = {
  request_kind?: string;
  provider?: string;
  model?: string;
  created_at?: string;
  success?: boolean;
  prompt_tokens?: number;
  completion_tokens?: number;
  total_tokens?: number;
  result_summary?: {
    status?: string;
    memory_operations?: number;
    memories_applied?: number;
    memories_deferred?: number;
    thread_operations_applied?: number;
  };
};
export type ConversationUsage = {
  summary?: UsageSummary;
  events?: UsageEvent[];
};
