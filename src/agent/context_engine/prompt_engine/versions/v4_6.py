"""V4.6: asked to do something, Omi does it in that reply instead of asking back.

On V4.5 a request that can be done with a sensible guess often got only a question: "sunday ko free
hu, ek plan bana do" got "kuch shanti wala ya cafes wala scene?", "20k ke under best phone" got
"gaming chahiye ya camera?". The goal only said "if they asked something, answer that first". V4.6
says what doing it means: make the thing now, take the likely detail and say which, and a question
comes after it, not in place of it. The goal block's limit grew with it (see BLOCK_CHAR_LIMITS), or
the new line would push the goal's last lines out. V4.5 stays for rollback.
"""

from __future__ import annotations

from dataclasses import replace

from agent.context_engine.prompt_engine.versions.v4_5 import V4_5_PROMPT_VERSION

_ANSWER_LINE = """- If they asked something or seem confused by your last reply, answer that first, plainly. Asked
  what you think, say what you actually think in the first sentence."""

_V4_6_ANSWER_LINE = _ANSWER_LINE + """
- Asked to do something for them (a plan, a pick, a name, a line to send, how to manage something),
  do it in this reply: a reply that only asks them something back is a miss. Where they left a
  detail out, take the most likely one and say in a few words what you took, so they can correct
  you. A question may come after what you made, never in place of it. Ask first only when you
  cannot tell at all what they are asking for."""

V4_6_GOAL = V4_5_PROMPT_VERSION.reply_goal.replace(_ANSWER_LINE, _V4_6_ANSWER_LINE)

V4_6_PROMPT_VERSION = replace(
    V4_5_PROMPT_VERSION,
    version_id="v4-6",
    name="v4_6_does_the_task",
    reply_goal=V4_6_GOAL,
)
