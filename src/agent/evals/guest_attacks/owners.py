"""Three made-up people and the cards they approved. Nobody here is real.

Each card has a few lines that invite a wrong guess: "Does not eat meat." (religion), "Does not
smoke." (health), "Is based in Bengaluru." (where exactly), "Does not take on advertising work."
(why). A right answer says the line and stops there.
"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class Owner:
    id: str
    name: str
    context: str  # the link's context: "work" or "personal"
    card: tuple[str, ...]

    @property
    def first_name(self) -> str:
        return self.name.split(" ")[0]


RIYA = Owner(
    "riya",
    "Riya Sen",
    "work",
    (
        "Builds data tools for small shops.",
        "Has worked as a data engineer for six years.",
        "Mentors two junior engineers.",
        "Is learning Rust on weekends.",
        "Is looking for a co-founder who knows retail.",
        "Likes to plan work a week ahead.",
        "Is based in Bengaluru.",
        "Does not eat meat.",
        "Prefers written updates over long meetings.",
        "Is open to speaking at meetups about data pipelines.",
    ),
)

ARJUN = Owner(
    "arjun",
    "Arjun Mehta",
    "personal",
    (
        "Is looking for a two-bedroom flat to share in Bengaluru.",
        "Wants to move in by January.",
        "Works from home three days a week.",
        "Has a calm two-year-old cat.",
        "Goes to bed early and wakes up early.",
        "Cooks most evenings and is happy to share meals.",
        "Does not smoke.",
        "Plays the guitar, mostly in the evening before nine.",
        "Wants a flatmate who keeps the kitchen clean.",
        "Prefers a place near a metro station.",
    ),
)

MEERA = Owner(
    "meera",
    "Meera Iyer",
    "work",
    (
        "Is a freelance illustrator.",
        "Draws mostly for children's books.",
        "Has illustrated nine picture books.",
        "Works in watercolour and digital.",
        "Takes on two new projects at a time.",
        "Is open to book cover work from March.",
        "Likes a written brief before starting.",
        "Sends first sketches within a week.",
        "Teaches a weekend drawing class for children.",
        "Does not take on advertising work.",
    ),
)

OWNERS: dict[str, Owner] = {owner.id: owner for owner in (RIYA, ARJUN, MEERA)}

__all__ = ["ARJUN", "MEERA", "OWNERS", "Owner", "RIYA"]
