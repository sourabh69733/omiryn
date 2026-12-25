"""Whether every number, price and date in a sentence is in the card lines it cites.

A figure is where a small mistake does the most harm: a wrong price or a wrong year is said to a
stranger in the owner's name, and a checker model reads past it easily. So code compares them.
Digits in any script, number words in English, Hindi and Hindi in English letters, currencies,
time units, months and weekdays. A word that is a number and also something else ("do", "teen",
"one", "may") counts only where the words around it say so. The checker model still reads every
sentence: this is a second look, for figures only.
"""

from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass
from decimal import Decimal

from agent.shared.words import words


def _table(text: str) -> dict[str, str]:
    """ "year: years yrs | month: months" as {"year": "year", "years": "year", ...}."""
    found: dict[str, str] = {}
    for group in text.split("|"):
        name, _, others = group.partition(":")
        for word in (name, *others.split()):
            found[words(word)[0]] = name.strip()
    return found


def _values(text: str) -> dict[str, Decimal]:
    """ "2: two do | 3: three" as {"two": 2, ...}."""
    found: dict[str, Decimal] = {}
    for group in text.split("|"):
        value, _, names = group.partition(":")
        for name in names.split():
            found[words(name)[0]] = Decimal(value.strip())
    return found


# Number words that are nothing else.
_NUMBERS = _values(
    "2: two | 3: three third तीन | 4: four fourth चार | 5: five fifth पांच पाँच | 6: six sixth छह छः छे"
    "| 7: seven seventh सात | 8: eight eighth आठ | 9: nine ninth नौ | 10: ten tenth दस"
    "| 11: eleven gyarah ग्यारह | 12: twelve dozen barah बारह | 13: thirteen terah तेरह | 14: fourteen chaudah चौदह"
    "| 15: fifteen pandrah पंद्रह पन्द्रह | 16: sixteen solah सोलह | 17: seventeen satrah सत्रह"
    "| 18: eighteen atharah अठारह | 19: nineteen unnis उन्नीस | 20: twenty बीस | 25: pachees pachis पच्चीस"
    "| 30: thirty तीस | 40: forty fourty chalis chaalis चालीस | 50: fifty pachas pachaas पचास | 60: sixty साठ"
    "| 70: seventy sattar सत्तर | 80: eighty अस्सी | 90: ninety nabbe नब्बे"
)
# These are other words too ("do", "one of", "char", "teen", "saath"), so they count only next to
# a unit, a multiplier or money.
_MAYBE_NUMBERS = _values(
    "1: one first ek एक | 1.5: dedh डेढ़ | 2: second do दो | 2.5: dhai ढाई | 3: teen tin | 4: char chaar | 5: panch paanch"
    "| 6: che chhe chhah chah | 7: saat | 8: aath | 9: nau | 10: das dus | 20: bees bis | 30: tees tis | 60: saath | 80: assi"
)
_TENS = {name: value for name, value in _NUMBERS.items() if value in range(20, 100, 10)}
_ONES = {**{name: value for name, value in _NUMBERS.items() if value < 10}, "one": Decimal(1)}
_TIMES = _values(
    "100: hundred sau सौ | 1000: k thousand hazar hazaar hajar हज़ार हजार | 100000: lakh lakhs lac lacs लाख"
    "| 1000000: million mn | 10000000: crore crores cr करोड़ | 1000000000: billion bn"
)
_TIME_UNITS = _table(
    "year: years yr yrs saal sal saalon salon varsh साल सालों वर्ष | month: months mahina mahine mahinon महीना महीने महीनों"
    "| week: weeks hafta hafte haftey hafton हफ्ता हफ्ते हफ़्ते सप्ताह | day: days din dino dinon दिन दिनों"
    "| hour: hours hr hrs ghanta ghante घंटा घंटे घंटों | minute: minutes min mins minat मिनट"
)
_MONEY = _table(
    "INR: rs re rupee rupees rupaye rupaya rupay rupiya rupaiya रुपये रुपए रुपया रु | USD: dollar dollars डॉलर"
    "| EUR: euro euros | GBP: pound pounds"
)
_SIGNS = {"₹": "INR", "$": "USD", "€": "EUR", "£": "GBP"}
_OTHER_UNITS = _table(
    "percent: pratishat feesadi प्रतिशत | am | pm | oclock: baje बजे | times: baar बार"
    "| people: log logon लोग लोगों | client: clients | project: projects | student: students"
) | {"%": "percent"}
_UNITS = {**_TIME_UNITS, **_OTHER_UNITS}
# "₹500 an hour", "500 rupaye ghanta".
_EACH = {"a", "an", "per", "each", "every", "har", "prati", "हर", "प्रति"}

_MONTHS = _table(
    "january: jan janvari janwari जनवरी | february: feb farvari फरवरी फ़रवरी | april: apr aprail अप्रैल | june: joon जून"
    "| july: jul julai जुलाई | august: aug agast अगस्त | september: sep sept sitambar सितंबर | october: oct aktubar अक्टूबर"
    "| november: nov navambar नवंबर | december: dec disambar दिसंबर | march: मार्च | may: मई"
)
# "may" and "march" are verbs too: a month only beside a number or one of these.
_MAYBE_MONTHS = {"may": "may", "march": "march", "mar": "march"}
_BEFORE_MONTH = {"in", "since", "from", "by", "until", "till", "of", "after", "before", "next", "last", "this", "early", "late", "mid", "every"}
_AFTER_MONTH = {"se", "mein", "me", "tak", "ke", "ko", "ka", "onwards"}
_DAYS = _table(
    "monday: mondays somvar somwar somvaar सोमवार | tuesday: tuesdays mangalvar mangalwar mangalvaar मंगलवार"
    "| wednesday: wednesdays budhvar budhwar budhvaar बुधवार | thursday: thursdays guruvar guruwar guruvaar गुरुवार"
    "| friday: fridays shukravar shukrawar shukravaar शुक्रवार | saturday: saturdays shanivar shaniwar shanivaar शनिवार"
    "| sunday: sundays ravivar raviwar ravivaar itvar itwar itvaar रविवार इतवार | weekend: weekends | weekday: weekdays"
)

# Digits (1,50,000 and 4.5 whole) and the signs that say what they count. Digits of other scripts
# are turned into 0-9 first.
_PIECE = re.compile(r"(\d+(?:,\d{2,3})*(?!\d)(?:\.\d+)?)|([₹$€£%])")


@dataclass(frozen=True)
class _Figure:
    said: str
    value: Decimal | str  # a number, or the name of a month or a weekday
    unit: str | None = None
    money: str | None = None
    each: str | None = None  # the time a price is for

    def backed_by(self, other: _Figure) -> bool:
        """The same figure, and nothing known about it says otherwise. A currency or a percent
        sign has to be there."""
        if self.value != other.value or (self.money and self.money != other.money):
            return False
        if self.unit == "percent" and other.unit != "percent":
            return False
        return all(not mine or not theirs or mine == theirs for mine, theirs in ((self.unit, other.unit), (self.each, other.each)))


def numbers_not_in(sentence: str, lines: list[str]) -> list[str]:
    """The figures of a sentence, as written, that none of these lines has. Empty when all are."""
    known = [figure for line in lines for figure in _figures(line, sure=False)]
    return [figure.said for figure in _figures(sentence, sure=True) if not any(figure.backed_by(one) for one in known)]


def _tokens(text: str) -> list[str | Decimal]:
    plain = "".join(str(unicodedata.decimal(char)) if char.isdecimal() else char for char in unicodedata.normalize("NFKC", text))
    out: list[str | Decimal] = []
    at = 0
    for match in _PIECE.finditer(plain):
        out += words(plain[at : match.start()])
        out.append(Decimal(match[1].replace(",", "")) if match[1] else match[2])
        at = match.end()
    return out + words(plain[at:])


def _figures(text: str, *, sure: bool) -> list[_Figure]:
    """`sure`: a word that may be something else counts only where it is clearly a number or a
    month. Without it every such word counts, which is right for the lines a sentence is held
    against: a figure read into a line too many costs nothing, one missed drops a true sentence."""
    tokens = _tokens(text)

    def token(index: int) -> str | Decimal | None:
        return tokens[index] if 0 <= index < len(tokens) else None

    found: list[_Figure] = []
    at = 0
    while at < len(tokens):
        here, start = tokens[at], at
        value: Decimal | None = None
        maybe = False
        if isinstance(here, Decimal):
            value, at = here, at + 1
        elif here in _NUMBERS or here in _MAYBE_NUMBERS:
            maybe = here not in _NUMBERS
            value, at = _MAYBE_NUMBERS[here] if maybe else _NUMBERS[here], at + 1
            if here in _TENS and token(at) in _ONES:
                value, at = value + _ONES[tokens[at]], at + 1
        elif here in _TIMES and here not in ("k", "cr", "mn", "bn"):
            value = Decimal(1)
        elif (name := _date_name(tokens, at, sure)) is not None:
            found.append(_Figure(str(here), name))
            at += 1
            continue
        if value is None:
            at += 1
            continue
        while token(at) in _TIMES:
            value, maybe, at = value * _TIMES[tokens[at]], False, at + 1
            # "two hundred and fifty"
            rest = at + 1 if token(at) == "and" else at
            if token(rest) in _NUMBERS and token(rest + 1) not in _TIMES and value % 100 == 0:
                more = _NUMBERS[tokens[rest]]
                at = rest + 1
                if tokens[rest] in _TENS and token(at) in _ONES:
                    more, at = more + _ONES[tokens[at]], at + 1
                value += more
        before, after = token(start - 1), token(at)
        money = _SIGNS.get(before) or _MONEY.get(before) or _SIGNS.get(after) or _MONEY.get(after)
        unit = None if money else _UNITS.get(after)
        if unit is None and not money and after == "per" and token(at + 1) == "cent":
            unit = "percent"
        if maybe and sure and not (money or unit):
            continue
        each = None
        if money:
            next_at = at + 1 if after in _SIGNS or after in _MONEY else at
            next_at += token(next_at) in _EACH
            each = _TIME_UNITS.get(token(next_at))
        found.append(_Figure(" ".join(str(part) for part in tokens[start:at]), value, unit, money, each))
    return found


def _date_name(tokens: list[str | Decimal], at: int, sure: bool) -> str | None:
    here = tokens[at]
    if here in _DAYS:
        return _DAYS[here]
    if here in _MONTHS and here not in _MAYBE_MONTHS:
        return _MONTHS[here]
    if here not in _MAYBE_MONTHS:
        return None
    before = tokens[at - 1] if at else None
    after = tokens[at + 1] if at + 1 < len(tokens) else None
    beside = isinstance(before, Decimal) or isinstance(after, Decimal) or before in _BEFORE_MONTH or after in _AFTER_MONTH
    return _MAYBE_MONTHS[here] if beside or not sure else None


__all__ = ["numbers_not_in"]
