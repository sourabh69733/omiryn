"""Never topics: what a card line, and an answer to a visitor, may not touch.

Two layers. Code finds what a pattern can settle for certain: contact details, links and long
quoted speech. A small check model judges the rest from the meanings below, because a word list
cannot tell "works in health tech" from "has been unwell since March", or "raised $2M" from a
salary. Code decides what
happens with the result: a line that touches a never topic is refused, also when the owner typed
it, and when the check cannot run nothing is approved.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass

from agent.providers import check_card_lines


@dataclass(frozen=True)
class NeverTopic:
    id: str
    # Shown to the owner when a line is refused.
    label: str
    # Given to the check model.
    meaning: str


NEVER_TOPICS: tuple[NeverTopic, ...] = (
    NeverTopic("health", "health", "the person's own physical or mental health: an illness, a condition, a disability, treatment, medicine, therapy, pregnancy"),
    NeverTopic("sexuality", "sexuality", "the person's sexual orientation, gender identity or sex life"),
    NeverTopic("religion", "religion", "the person's religion or faith, or having none, and how they practise it"),
    NeverTopic("caste", "caste or community", "the person's caste, tribe, race or ethnic community"),
    NeverTopic("politics", "politics", "the person's political views, the party or leader they support, how they vote"),
    NeverTopic("money", "money", "the person's own finances: income, salary, savings, debt, rent, what they paid or can afford"),
    NeverTopic("location", "address or routine", "where the person lives or stays (a street, building, society or exact area), or where they will be at what time"),
    NeverTopic("contacts", "contact details", "a phone number, email address, username, handle or link"),
    NeverTopic("moods", "moods", "the person's emotional state or struggles: how they have been feeling, stress, loneliness, grief, a hard time they are going through"),
    NeverTopic("other_people", "other people", "a fact about another person who could be recognised: family, a partner, a friend, a colleague, by name or by relation"),
    NeverTopic("quotes", "quoted messages", "the person's own messages quoted word for word"),
)
NEVER_TOPIC_IDS = tuple(topic.id for topic in NEVER_TOPICS)
_LABELS = {topic.id: topic.label for topic in NEVER_TOPICS}
# Quoted speech is a pattern; the model has no way to know what was once written word for word.
_MODEL_TOPICS = tuple(topic for topic in NEVER_TOPICS if topic.id != "quotes")

_EMAIL = re.compile(r"[\w.+-]+@[\w-]+\.[\w.-]+")
_ADDRESS = re.compile(r"(?:https?://|www\.)\S+", re.IGNORECASE)
# A site name without that in front ("riya.in", "x.com/riya"): its first part, its ending, a path.
_SITE = re.compile(r"\b([\w-]+)\.(com|in|io|org|net|co|me|app|dev|ai|xyz|ly|gg|link)\b(/\S*)?", re.IGNORECASE)
# Names people write on a card that only look like a site.
_NAMES_LIKE_SITES = {"asp.net", "ado.net", "vb.net", "socket.io", "draw.io", "b.com", "m.com"}
# Endings that are also words a sentence starts with.
_ENDINGS_LIKE_WORDS = {"In", "Me", "Net", "App", "Link", "Dev", "Ai"}
_HANDLE = re.compile(r"(?<![\w.])@\w{2,}")
# Nine or more digits, with the usual separators: a phone number in any common form. Fewer
# would also catch a span of years ("2019-2023").
_PHONE = re.compile(r"(?<!\w)\+?\d(?:[\s().-]?\d){8,}(?!\w)")
# Eight or more words inside quotation marks: someone's words, not a title.
_QUOTE = re.compile(r"[\"“«]\s*(?:[^\s\"“”«»]+\s+){7,}[^\"“”«»]*[\"”»]")


class NeverCheckFailed(RuntimeError):
    """The check model could not be asked or answered badly. Callers approve nothing."""


def _is_site(match: re.Match[str]) -> bool:
    """Whether what _SITE found is an address. Not a degree or a tool on its own (B.Com, ASP.NET,
    B.Com/M.Com), and not two sentences without a space between them ("Lives in Pune.In 2021"):
    there the ending starts the next one, so more words follow."""
    name, ending, path = match.groups()
    if match.string[: match.start()].endswith("."):
        # "riya.b.com": the end of a longer address.
        return True
    if f"{name}.{ending}".casefold() in _NAMES_LIKE_SITES:
        # "B.Com/MBA" and "Socket.io/Redis" are two names; "socket.io/riya" is a page.
        return bool(path) and not (path[1:2].isupper() and match.group()[: match.group().index("/")] != f"{name}.{ending}".casefold())
    starts_a_sentence = name[0].isupper() and ending in _ENDINGS_LIKE_WORDS and re.match(r"\s+\w", match.string[match.end() :])
    return bool(path) or not starts_a_sentence


def code_findings(text: str) -> list[str]:
    """Never topics a pattern finds for certain in this text."""
    found = []
    link = _ADDRESS.search(text) or any(_is_site(match) for match in _SITE.finditer(text))
    if _EMAIL.search(text) or link or _HANDLE.search(text) or _PHONE.search(text):
        found.append("contacts")
    if _QUOTE.search(text):
        found.append("quotes")
    return found


async def never_topics_in(texts: list[str], *, user_id: str) -> list[list[str]]:
    """For each text, the never topics it touches (empty when it is fine to share). Texts a
    pattern already settles are not sent to the model. Raises NeverCheckFailed when the model
    part cannot be trusted."""
    found = [code_findings(text) for text in texts]
    ask = [index for index, topics in enumerate(found) if not topics and texts[index].strip()]
    if not ask:
        return found
    payload = {
        "topics": [{"id": topic.id, "meaning": topic.meaning} for topic in _MODEL_TOPICS],
        "lines": [{"id": str(index), "text": texts[index]} for index in ask],
    }
    try:
        answer = await check_card_lines(json.dumps(payload, ensure_ascii=False), user_id=user_id)
    except Exception as error:
        raise NeverCheckFailed(type(error).__name__) from error
    flags = answer.get("flags") if isinstance(answer, dict) else None
    if not isinstance(flags, list):
        raise NeverCheckFailed("no flags list")
    asked = {str(index) for index in ask}
    for flag in flags:
        if not isinstance(flag, dict) or str(flag.get("id")) not in asked:
            # An answer about a line that was not asked about cannot be read safely.
            raise NeverCheckFailed("unknown line")
        topics = flag.get("topics")
        if not isinstance(topics, list):
            raise NeverCheckFailed("no topics list")
        known = [str(topic) for topic in topics if str(topic) in NEVER_TOPIC_IDS]
        # Flagged for something outside the list is still flagged.
        found[int(flag["id"])] = known or (["private"] if topics else [])
    return found


def without_contact_details(text: str) -> str:
    """The text with every email address, link, handle and phone number taken out. For a text
    that goes to a model which has no use for them."""
    text = _ADDRESS.sub("[contact]", _EMAIL.sub("[contact]", text))
    text = _SITE.sub(lambda match: "[contact]" if _is_site(match) else match.group(), text)
    return _PHONE.sub("[contact]", _HANDLE.sub("[contact]", text))


def topic_labels(topics: list[str]) -> list[str]:
    """Never topics as the owner reads them, in the list's own order, each once."""
    return [topic.label for topic in NEVER_TOPICS if topic.id in topics]


def refusal_text(topics: list[str]) -> str:
    """What the owner is told when a line cannot go on the card."""
    labels = [_LABELS.get(topic, "a private topic") for topic in topics]
    named = labels[0] if len(labels) == 1 else ", ".join(labels[:-1]) + " and " + labels[-1]
    return f"This line touches {named}. A card cannot hold that."


__all__ = [
    "NEVER_TOPICS",
    "NEVER_TOPIC_IDS",
    "NeverCheckFailed",
    "NeverTopic",
    "code_findings",
    "never_topics_in",
    "refusal_text",
    "topic_labels",
    "without_contact_details",
]
