# Spec: Reply backup on a second provider

Goal: When the reply model times out or fails, the single backup try can go to a model on a different provider, chosen by a new `AGENT_REPLY_FALLBACK_PROVIDER` setting.
Serves: not stated (there is no docs/needs.md)
Measured by: the `agent.reply.fallback` log line names the backup provider and model, and the chat_reply usage event for the backup call records that provider.
Not in scope: the guest reply path (`src/agent/guest/`, a risky path), extraction and other non-reply calls, more than one backup try, picking a backup by health or cost, Claude's server-side fallback in `claude.py`.
Checks (each is pass or fail):
  1. With `AGENT_PROVIDER=deepinfra` and `AGENT_REPLY_FALLBACK_PROVIDER=fireworks` (key set), a `httpx.ReadTimeout` on the first call leads to a second `provider_chat` call with `provider="fireworks"` and that provider's default model (`FIREWORKS_MODEL`). The reply is returned.
  2. If `AGENT_REPLY_FALLBACK_MODEL` is also set, that model is sent on the backup provider.
  3. An `AgentProviderError`, such as HTTP 5xx, on the first call also uses the backup provider. An `AgentProviderTruncationError` is still raised with no backup call.
  4. If the backup provider is unknown, is `mock`, is the same as `AGENT_PROVIDER`, or has no API key loaded, the code keeps today's same-provider behaviour (for deepinfra, the known-fast Llama 3.1 model) and logs a warning.
  5. `AGENT_REPLY_FALLBACK_MODEL=off` turns off every backup, including a cross-provider one.
  6. If the backup provider fails too, the error is raised after exactly 2 calls in total.
  7. If the primary model is Claude and its call fails, the backup goes to the backup provider when one is set and usable.
  8. With `AGENT_REPLY_FALLBACK_PROVIDER` unset, all existing tests in `tests/test_reply_failure.py` and `tests/test_claude_reply.py` pass unchanged.
Tests to write first:
  - tests/test_reply_failure.py::ReplyFallbackTest::test_a_timeout_goes_to_the_backup_provider_default_model: proves check 1
  - tests/test_reply_failure.py::ReplyFallbackTest::test_the_backup_provider_uses_the_configured_fallback_model: proves check 2
  - tests/test_reply_failure.py::ReplyFallbackTest::test_a_provider_error_uses_the_backup_provider_but_truncation_does_not: proves check 3
  - tests/test_reply_failure.py::ReplyFallbackTest::test_an_unusable_backup_provider_keeps_the_same_provider_backup: proves check 4 (one subTest per case)
  - tests/test_reply_failure.py::ReplyFallbackTest::test_off_disables_the_backup_provider: proves check 5
  - tests/test_reply_failure.py::ReplyFallbackTest::test_a_failing_backup_provider_raises_after_two_calls: proves check 6
  - tests/test_claude_reply.py::test_a_failed_claude_reply_goes_to_the_backup_provider: proves check 7
  - existing tests run as they are: proves check 8
Files to touch:
  - src/agent/providers/companion/service.py: add `reply_fallback_target(provider, model) -> (provider, model) | None`, call it with the chosen provider, and add the backup provider to the log line
  - tests/test_reply_failure.py, tests/test_claude_reply.py: the new tests
  - .env.example: comment out `# AGENT_REPLY_FALLBACK_PROVIDER=fireworks` next to the fallback model line
  - scripts/gcp/gcp-env.example, scripts/gcp/gcp-deploy.sh, scripts/gcp/gcp-sync-cloud-run-env.sh: pass the new setting through, the same way as `AGENT_REPLY_FALLBACK_MODEL`
  - docs/diagrams/agent-map.html, docs/progress.md: describe the reply backup
Risks: none from the Risky paths list. The backup provider receives the same prompt and chat history (private user text), so a second company now sees chats when a backup happens. The privacy wording and production-security-checklist may need a line. Groq ignores `response_format`, so a Groq backup may return a different shape.
Questions for you:
  1. When the backup provider has no key, should we use today's same-provider backup (planned) or skip the backup?
  2. Should the backup cover Claude too? Today `AGENT_REPLY_FALLBACK_MODEL=claude-...` already sends the backup to Claude, so planned is no new "anthropic" provider name.
  3. Does sending chats to a second provider need new privacy wording before this goes live?
