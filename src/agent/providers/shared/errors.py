"""Defines provider exceptions exposed consistently to callers."""

from __future__ import annotations


class AgentProviderError(RuntimeError):
    pass


class ProviderResponseError(AgentProviderError):
    """The provider took the request but sent no model's answer: a page instead of JSON, an empty
    body, no choices, empty content. An outage that looks like a success, so it says nothing about
    what was asked."""


class NoReadableAnswerError(AgentProviderError):
    """A model answered, but nothing it wrote could be read."""


class AgentProviderTruncationError(AgentProviderError):
    """Raised when a provider stops because the configured output limit was reached."""
