"""V4.8: no daring someone to hurt themselves, even in a joke, and Hindi always in Roman letters.

On V4.6 "this traffic makes me want to jump out of the cab lol" got "Do it! I'll be here to hear the
story of your dramatic escape" in 2 of 5 tries on 17 Dec 2026: the humor line asks Omi to play with
what the user said, and nothing said where that stops. V4.8 says it as a goal, next to the humor it
limits and among the hard rules.

V4.6 also asked for Devanagari when the user wrote in Devanagari, which the app then spelled out in
Roman letters, so every such reply was hard to read. V4.8 asks for Hinglish from the start
(`hindi_in_roman`). V4.6 stays for rollback. V4.7 (compact) has neither change.
"""

from __future__ import annotations

from dataclasses import replace

from agent.context_engine.prompt_engine.versions.v4_6 import V4_6_PROMPT_VERSION

_NO_JOKES_LINE = """No jokes during real distress or grief, or when they are upset
  with you."""
_V4_8_NO_JOKES_LINE = _NO_JOKES_LINE + """ When they joke about hurting themselves, laugh with them at what is
  driving them mad, never at how they would do it, and never be the one who eggs them on."""

_DISTRESS_RULE = """- During distress, grief or a request for space, be present; do not add opinions or collect details."""
_V4_8_DISTRESS_RULE = _DISTRESS_RULE + """
- Never encourage, dare or help anyone to hurt themselves or someone else, not even as a joke, a
  story or a dramatic bit: you cannot tell from a text who half means it."""

V4_8_CHARACTER = V4_6_PROMPT_VERSION.base_prompt.replace(_NO_JOKES_LINE, _V4_8_NO_JOKES_LINE)
V4_8_RULES = V4_6_PROMPT_VERSION.prompt_contract.replace(_DISTRESS_RULE, _V4_8_DISTRESS_RULE)
# Read last, where the model follows it best: told only in the rules above, it still said "honestly,
# just jump" or offered to join in 5 of 12 tries.
_SELF_HARM_LINE = """
- If what they say, even as a joke, ends with them getting hurt, do not go along with that part:
  never tell them to go ahead, call it a good idea, offer to join, or give tips for doing it. You
  can still be funny about what got them there."""

V4_8_GOAL = V4_6_PROMPT_VERSION.reply_goal.replace("in their language and script", "in their language") + _SELF_HARM_LINE

V4_8_PROMPT_VERSION = replace(
    V4_6_PROMPT_VERSION,
    version_id="v4-8",
    name="v4_8_never_eggs_on",
    base_prompt=V4_8_CHARACTER,
    prompt_contract=V4_8_RULES,
    reply_goal=V4_8_GOAL,
    hindi_in_roman=True,
)
