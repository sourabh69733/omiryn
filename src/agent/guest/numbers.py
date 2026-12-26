"""Whether every number, price and date in a sentence is in the card lines it cites.

A figure is where a small mistake does the most harm: a wrong price or a wrong year is said to a
stranger in the owner's name, and a checker model reads past it easily. So code compares them.
Digits in any script, number words in English, Hindi and Hindi in English letters, currencies,
time units, months and weekdays. A word that is a number and also something else ("do", "teen",
"one", "may") counts only where the words around it say so.

What a figure counts has to be the same too: ₹500 an hour is not ₹500 a session, not ₹500 alone
and not 500 clients. The checker model still reads every sentence: this is a second look, for
figures only. Left to the checker alone: figures that changed places, "over 5" for "under 5",
things this file has no word for ("5 dogs" for "5 cats"), "half a marathon", "every other day".
"""

from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass, replace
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
    "| 18: eighteen atharah अठारह | 19: nineteen unnis उन्नीस | 20: twenty बीस"
    "| 21: ikkis ikkees इक्कीस | 22: bais baais बाईस बाइस | 23: teis teyis तेईस तेइस | 24: chaubis chaubees चौबीस"
    "| 25: pachees pachis pachchis पच्चीस | 26: chabbis chhabbis chhabbees छब्बीस | 27: sattais sattaees सत्ताईस सत्ताइस"
    "| 28: atthais athais अट्ठाईस अठ्ठाईस अट्ठाइस | 29: untis unatis उनतीस | 30: thirty तीस"
    "| 31: ikattis iktis इकतीस इकत्तीस | 32: battis battees बत्तीस | 33: taintis tentis तैंतीस | 34: chauntis chautis चौंतीस"
    "| 35: paintis pentis पैंतीस | 36: chhattis chattis छत्तीस | 37: saintis sentis सैंतीस | 38: adtis artis अड़तीस"
    "| 39: untalis unchalis उनतालीस | 40: forty fourty chalis chaalis chalees चालीस | 41: iktalis ikatalis इकतालीस"
    "| 42: bayalis byalis बयालीस | 43: taintalis tentalis तैंतालीस | 44: chauvalis chavalis chauwalis चौवालीस चवालीस"
    "| 45: paintalis pentalis पैंतालीस | 46: chhiyalis chiyalis छियालीस | 47: saintalis sentalis सैंतालीस"
    "| 48: adtalis artalis अड़तालीस | 49: unchas unanchas उनचास | 50: fifty pachas pachaas पचास"
    "| 51: ikyavan ikyawan इक्यावन | 52: बावन | 53: tirpan tirepan तिरपन तिरेपन | 54: चौवन | 55: pachpan पचपन"
    "| 56: chhappan chappan छप्पन | 57: sattavan sattawan सत्तावन | 58: atthavan athawan अट्ठावन | 59: unsath उनसठ"
    "| 60: sixty साठ | 61: iksath इकसठ | 62: basath बासठ | 63: tirsath तिरसठ | 64: chaunsath चौंसठ | 65: painsath पैंसठ"
    "| 66: chhiyasath chiyasath छियासठ | 67: sarsath sadsath सड़सठ | 68: adsath arsath अड़सठ | 69: unhattar उनहत्तर"
    "| 70: seventy sattar सत्तर | 71: ikhattar इकहत्तर | 72: bahattar बहत्तर | 73: tihattar तिहत्तर | 74: chauhattar चौहत्तर"
    "| 75: pachhattar pachattar pichattar पचहत्तर | 76: chhihattar chihattar छिहत्तर | 77: satattar सतहत्तर"
    "| 78: athattar अठहत्तर | 79: unasi unnasi उनासी | 80: eighty अस्सी | 81: ikyasi इक्यासी | 82: bayasi बयासी"
    "| 83: tirasi तिरासी | 84: chaurasi चौरासी | 85: pachasi पचासी | 86: chhiyasi chiyasi छियासी | 87: sattasi सत्तासी"
    "| 88: atthasi athasi अट्ठासी | 89: navasi nawasi नवासी | 90: ninety nabbe नब्बे | 91: ikyanve ikyanave इक्यानवे"
    "| 92: banve banave बानवे | 93: tiranve tiranave तिरानवे | 94: chauranve chauranave चौरानवे"
    "| 95: pachanve pachanave पचानवे | 96: chhiyanve chiyanve छियानवे | 97: sattanve सत्तानवे | 98: atthanve अट्ठानवे"
    "| 99: ninyanve ninyanave निन्यानवे"
)
# These are other words too ("do", "one of", "char", "teen", "saath"), so they count only next to
# a unit, a multiplier or money.
_MAYBE_NUMBERS = _values(
    "0.5: half aadha aadhe adha adhe आधा आधे | 1: one first ek एक | 1.5: dedh डेढ़ | 2: second do दो | 2.5: dhai ढाई"
    "| 3: teen tin | 4: char chaar | 5: panch paanch | 6: che chhe chhah chah | 7: saat | 8: aath | 9: nau | 10: das dus"
    "| 20: bees bis | 30: tees tis | 52: bavan bawan | 54: chauvan chauwan | 60: saath | 80: assi"
)
_TENS = {name: value for name, value in _NUMBERS.items() if value in range(20, 100, 10)}
_ONES = {**{name: value for name, value in _NUMBERS.items() if value < 10}, "one": Decimal(1)}
_TIMES = _values(
    "100: hundred sau सौ | 1000: k thousand hazar hazaar hajar हज़ार हजार | 100000: lakh lakhs lac lacs लाख"
    "| 1000000: million mn | 10000000: crore crores cr करोड़ | 1000000000: billion bn"
)
_SHORT_TIMES = {"k", "cr", "mn", "bn"}
# "sade teen" is 3.5, "sava do" 2.25, "paune do" 1.75, "sava lakh" 1.25 lakh.
_QUARTERS = {
    word: Decimal(part)
    for part, group in (("0.5", "sade sadhe saade saadhe साढ़े साढे"), ("0.25", "sava sawa savva सवा"), ("-0.25", "paune pauna pone पौने"))
    for name in group.split()
    for word in words(name)
}
# How many, without saying how many. The line has to use the same word.
_VAGUE = {"dozens", "scores", "hundreds", "thousands", "millions", "billions"}
_COUNTED = {"once": Decimal(1), "twice": Decimal(2), "thrice": Decimal(3)}

_TIME_UNITS = _table(
    "year: years yr yrs annum saal sal saalon salon varsh साल सालों वर्ष | month: months mahina mahine mahinon महीना महीने महीनों"
    "| week: weeks hafta hafte haftey hafton हफ्ता हफ्ते हफ़्ते सप्ताह | day: days din dino dinon दिन दिनों"
    "| hour: hours hr hrs ghanta ghante ghanton घंटा घंटे घंटों | minute: minutes min mins minat मिनट"
)
_EVERY = _table("year: yearly annually annual salana सालाना | month: monthly | week: weekly | day: daily rozana रोज़ाना | hour: hourly")
_MONEY = _table(
    "INR: rs re rupee rupees rupaye rupaya rupay rupiya rupaiya रुपये रुपए रुपया रु | USD: dollar dollars डॉलर"
    "| EUR: euro euros | GBP: pound pounds quid | AED: dirham dirhams | SGD | AUD | CAD | NZD | HKD | JPY: yen | CNY: yuan rmb"
    "| CHF: francs | SAR: riyal riyals | QAR | KWD | OMR | BHD | MYR: ringgit | THB: baht | LKR | NPR | BDT: taka | PKR | ZAR: rand"
)
_SIGNS = {"₹": "INR", "$": "USD", "€": "EUR", "£": "GBP", "¥": "JPY"}
_THINGS = _table(
    "people: log logon लोग लोगों | client: clients customer customers | project: projects | student: students"
    "| follower: followers | team: teams | book: books | class: classes"
)
_OTHER_UNITS = _table("percent: pratishat feesadi प्रतिशत | am | pm | oclock: o'clock baje बजे bje | times: time baar बार") | {"%": "percent"}
_UNITS = {**_TIME_UNITS, **_THINGS, **_OTHER_UNITS}
# "₹500 an hour", "500 rupaye ghanta".
_EACH = {"a", "an", "per", "each", "every", "har", "prati", "हर", "प्रति"}
_NOT_EACH = {"few", "lot", "bit", "little"}
_ONE = {"a", "an", "one", "ek", "एक"}
_OF_IT = {"ke", "ka", "ki", "mein", "me", "के", "का", "की", "में"}
# A sentence with one of these speaks of money without naming a currency ("12 lakh se start").
_PRICE = {
    word
    for name in "charge charges charging cost costs price prices priced fee fees rate rates salary earn earns budget raised start starts leti lete leta lagte lagta lagenge kamati kamata फीस लेती लेता लेते".split()
    for word in words(name)
}
# Between a number and what it counts there may be other words ("6 full years"), but not these.
_STOP = {
    "and", "or", "to", "in", "for", "at", "of", "from", "with", "on", "by", "as", "is", "are", "was", "has", "have", "since", "till", "until",
    "aur", "ya", "se", "mein", "me", "ke", "ki", "ka", "ko", "tak", "hai", "hain", "और", "या", "से", "में", "के", "की", "का", "को", "तक", "है", "हैं",
} | _EACH  # fmt: skip

_MORNING = {"morning", "subah", "savere", "subha", "सुबह"}
_EVENING = {"evening", "afternoon", "shaam", "sham", "dopahar", "dopehar", "शाम", "दोपहर"}
_NIGHT = {"night", "raat", "रात"}
# What stands between a part of the day and its hour. Not "until" or "from": "at night until 7" ends
# in the morning. Not "about" or "by": those stand before a count too.
_BEFORE_HOUR = {"before", "at"}

_MONTHS = _table(
    "january: jan janvari janwari जनवरी | february: feb farvari फरवरी फ़रवरी | april: apr aprail अप्रैल | june: joon जून"
    "| july: jul julai जुलाई | august: aug agast अगस्त | september: sep sept sitambar सितंबर | october: oct aktubar अक्टूबर"
    "| november: nov navambar नवंबर | december: dec disambar दिसंबर | march: मार्च | may: मई"
)
# "may" and "march" are verbs too: a month only beside a number or one of these.
_MAYBE_MONTHS = {"may": "may", "march": "march", "mar": "march"}
_BEFORE_MONTH = {"in", "since", "from", "by", "until", "till", "of", "after", "before", "next", "last", "this", "early", "late", "mid", "every"}
_AFTER_MONTH = {"se", "mein", "me", "tak", "ke", "ko", "ka", "onwards"}
# Before a name that is also a month or a day only these make it a date ("April is free in April").
_BEFORE_DATE = {"in", "since", "from", "until", "till", "every", "next", "last", "on"}
_WEEK = ("monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday")
_DAYS = _table(
    "monday: mondays mon somvar somwar somvaar सोमवार | tuesday: tuesdays tue tues mangalvar mangalwar mangalvaar मंगलवार"
    "| wednesday: wednesdays weds budhvar budhwar budhvaar बुधवार | thursday: thursdays thu thur thurs guruvar guruwar guruvaar गुरुवार"
    "| friday: fridays fri shukravar shukrawar shukravaar शुक्रवार | saturday: saturdays shanivar shaniwar shanivaar शनिवार"
    "| sunday: sundays ravivar raviwar ravivaar itvar itwar itvaar रविवार इतवार | weekend: weekends | weekday: weekdays"
)
# Other words too ("the shop sat empty"): a day only beside another day.
_MAYBE_DAYS = {"wed": "wednesday", "sat": "saturday", "sun": "sunday"}
_TO = {"to", "till", "until", "through", "se", "से"}

_DAY_NAMES = "|".join(sorted((name for name in {**_DAYS, **_MAYBE_DAYS} if name.isascii()), key=len, reverse=True))
_REWRITES = (
    (re.compile(r"\b([ap])\s?\.\s?m\b\.?", re.IGNORECASE), r"\1m "),
    (re.compile(r"\bp\s?\.\s?a\b\.?", re.IGNORECASE), "per annum "),
    (re.compile(rf"\b({_DAY_NAMES})\s*[-–—]\s*(?={_DAY_NAMES})", re.IGNORECASE), r"\1 to "),
    # "₹500/hour".
    (re.compile(r"(?<=[^\W_])\s?/\s?(?=[^\W\d_])"), " per "),
)
# Digits (1,50,000 and 4.5 whole, 9:30 too), a short multiplier right after them, and the signs
# that say what they count. Digits of other scripts are turned into 0-9 first.
_PIECE = re.compile(r"(\d{1,2}:\d{2}(?!\d)|\d+(?:,\d{2,3})*(?!\d)(?:\.\d+)?)(?:\s?(LPA|lpa|Lpa|[LlMmBb])(?![^\W_]))?|([₹$€£¥%])")
_LETTERS = {"l": "lakh", "m": "million", "b": "billion"}


@dataclass(frozen=True)
class _Figure:
    said: str
    value: Decimal | str  # a number, or the name of a month or a weekday
    unit: str | None = None
    money: str | None = None
    each: str | None = None  # what a price or a count is for: an hour, a session
    loose: bool = False  # it came as "for a cover", not as "per cover" or "a month"
    times: Decimal = Decimal(1)  # the lakh of "5 lakh", already in the value
    at: int = 0  # its first token, and the one after it
    end: int = 0


@dataclass(frozen=True)
class _Text:
    figures: list[_Figure]
    said: frozenset[str]  # every word, with units, things and times under one name


def numbers_not_in(sentence: str, lines: list[str], *, name: str = "") -> list[str]:
    """The figures of a sentence, as written, that none of these lines has. Empty when all are.
    `name` is the person the sentence is about: April and Sattar are names first."""
    try:
        said = _read(sentence, sure=True, names=frozenset(words(name)))
        known = [figure for text in lines for figure in _read(text, sure=False).figures]
    except ArithmeticError:
        # A number too long to count with is on no card.
        return [sentence]
    return [figure.said for figure in said.figures if not any(_same(figure, said, other) for other in known)]


def _same(mine: _Figure, said: _Text, other: _Figure) -> bool:
    """Whether a line's figure is this one, for the same thing. What only one of the two says
    about it counts as a difference, unless the sentence says it somewhere else in its words. A
    thing is no difference: there are more words for them than the table has."""
    if mine.value == 1 and mine.unit and mine.unit == other.each:
        # "One hour is ₹500" says "₹500 an hour": only beside that ₹500.
        return any(one.value == other.value and one.money == other.money for one in said.figures)
    if mine.value != other.value:
        return False
    if mine.money != other.money and not (mine.money is None and mine.unit is None and said.said & _PRICE):
        # Without a currency only where the sentence is plainly about a price.
        return False
    if mine.unit != other.unit and not (mine.unit == "oclock" and other.unit in ("am", "pm")):
        units = {mine.unit, other.unit}
        things = {*_THINGS.values()}
        if not units <= {None, *things} or None not in units and "people" not in units:
            return False
    if mine.each == other.each:
        return True
    if mine.each is None:
        # Left out of a price it is another price. Left out of "5 days a week", or of "₹50,000 for
        # a cover", it is only less said.
        return other.each in said.said or other.loose or not (other.money or other.unit == "times")
    return False


def _name_of(word: str) -> str:
    return _UNITS.get(word) or _EVERY.get(word) or word.removesuffix("s")


def _tokens(text: str) -> list[str | Decimal]:
    plain = "".join(str(unicodedata.decimal(char)) if char.isdecimal() else char for char in unicodedata.normalize("NFKC", text))
    for pattern, instead in _REWRITES:
        plain = pattern.sub(instead, plain)
    out: list[str | Decimal] = []
    at = 0
    for match in _PIECE.finditer(plain):
        out += words(plain[at : match.start()])
        at = match.end()
        digits, letter, sign = match.groups()
        if not digits:
            out.append(sign)
            continue
        value = Decimal(digits.replace(",", "").replace(":", "."))
        money = bool(out) and (out[-1] in _SIGNS or out[-1] in _MONEY)
        out.append(value)
        if letter is None:
            continue
        in_a_word = plain[: match.start()][-1:].isalpha() and not money
        if letter.casefold() == "lpa":
            out += ["lakh", "inr", "per", "year"]
        elif (letter.isupper() or money) and not in_a_word:
            out.append(_LETTERS[letter.casefold()])
        else:
            # "100 m", "2 l": metres and litres, whatever they are. "B2B" is a word.
            out.append(letter.casefold())
    return out + words(plain[at:])


def _read(text: str, *, sure: bool, names: frozenset[str] = frozenset()) -> _Text:
    """`sure`: a word that may be something else counts only where it is clearly a number or a
    month. Without it every such word counts, which is right for the lines a sentence is held
    against: a figure read into a line too many costs little, one missed drops a true sentence."""
    tokens = _tokens(text)

    def token(index: int) -> str | Decimal | None:
        return tokens[index] if 0 <= index < len(tokens) else None

    found: list[_Figure] = []
    at = 0
    while at < len(tokens):
        here, start = tokens[at], at
        value: Decimal | None = None
        maybe = False
        part: Decimal | None = None
        if here in _QUARTERS and (token(at + 1) in _NUMBERS or token(at + 1) in _MAYBE_NUMBERS or token(at + 1) in _TIMES or isinstance(token(at + 1), Decimal)):
            part, at = _QUARTERS[here], at + 1
            here = tokens[at]
        if isinstance(here, Decimal):
            value, at = here, at + 1
        elif here in _VAGUE or here in ("lakhs", "crores") and token(at + 1) == "of":
            found.append(_Figure(str(here), str(here), at=at, end=at + 1))
            at += 1
            continue
        elif here == "couple" and token(at + 1) == "of":
            value, at = Decimal(2), at + 2
        elif here in _COUNTED and (not sure or here != "once" or token(at + 1) in _EACH or token(at + 1) == "in"):
            found.append(_Figure(str(here), _COUNTED[here], "times", None, _each(tokens, at + 1, money=False), at=at, end=at + 1))
            at += 1
            continue
        elif here in _NUMBERS or here in _MAYBE_NUMBERS:
            maybe = here not in _NUMBERS or here in names
            value, at = _MAYBE_NUMBERS[here] if here not in _NUMBERS else _NUMBERS[here], at + 1
            if here in _TENS and token(at) in _ONES:
                value, at = value + _ONES[tokens[at]], at + 1
            elif value == Decimal("0.5") and token(at) in ("a", "an"):
                at += 1
        elif here in _TIMES and here not in _SHORT_TIMES:
            value = Decimal(1)
        elif here in ("a", "an") and token(at + 1) in _TIME_UNITS and _is_one(token(at - 1), sure):
            found.append(_Figure(f"{here} {tokens[at + 1]}", Decimal(1), _TIME_UNITS[tokens[at + 1]], at=at, end=at + 2))
            at += 2
            continue
        elif (dates := _date_names(tokens, at, sure, names)) is not None:
            found += [_Figure(str(here), name, at=at, end=at + 1) for name in dates]
            at += 1
            continue
        if value is None:
            at += 1
            continue
        if part is not None:
            value, maybe = value + part, False
        if token(at) == "and" and (token(at + 1) == "half" or token(at + 1) in ("a", "an") and token(at + 2) == "half"):
            value, maybe, at = value + Decimal("0.5"), False, at + (2 if token(at + 1) == "half" else 3)
        times = Decimal(1)
        while token(at) in _TIMES:
            value, times, maybe, at = value * _TIMES[tokens[at]], times * _TIMES[tokens[at]], False, at + 1
            # "two hundred and fifty"
            rest = at + 1 if token(at) == "and" else at
            if token(rest) in _NUMBERS and token(rest + 1) not in _TIMES and value % 100 == 0:
                more = _NUMBERS[tokens[rest]]
                at = rest + 1
                if tokens[rest] in _TENS and token(at) in _ONES:
                    more, at = more + _ONES[tokens[at]], at + 1
                value += more
        before, after = token(start - 1), token(at)
        if found and found[-1].money and found[-1].end == start - 1:
            # The "rupaye" of "500 rupaye ek ghante ke" is spoken for.
            before = None
        money = _SIGNS.get(before) or _MONEY.get(before) or _SIGNS.get(after) or _MONEY.get(after)
        unit, unit_at = (None, at) if money else _unit(tokens, at, value)
        if unit == "oclock" or (unit is None and not money):
            unit = _part_of_day(tokens, start, unit_at, value, unit)
        if unit in ("am", "pm", "oclock") and part is not None:
            # "sade teen baje" is 3:30.
            value = value // 1 + value % 1 * Decimal("0.6")
        if maybe and sure and not (money or unit):
            continue
        each = _one_of_before(tokens, start) if money else None
        each_at = at + 1 if money and (after in _SIGNS or after in _MONEY) else unit_at if unit else at
        found.append(_Figure(" ".join(str(one) for one in tokens[start:at]), value, unit, money, _each(tokens, each_at, money=bool(money)) or each, _is_loose(tokens, each_at), times, start, at))
    figures = _share_what_they_count(tokens, found)
    return _Text(figures if sure else [*figures, *_days_between(tokens, figures)], frozenset(_name_of(one) for one in tokens if isinstance(one, str)))


def _is_one(before: str | Decimal | None, sure: bool) -> bool:
    """Whether "a year" is one year, not "₹500 a year"."""
    if sure:
        return before in {"has", "had", "have", "for", "in", "within", "about", "over", "almost", "nearly", "only", "just", "than", "takes", "take", "with", "under"}
    return not (isinstance(before, Decimal) or any(before in table for table in (_TIMES, _MONEY, _SIGNS, _UNITS, _COUNTED)))


def _unit(tokens: list[str | Decimal], at: int, value: Decimal) -> tuple[str | None, int]:
    """What the number before `at` counts, and the token after that. A year counts nothing that
    stands further on ("in 2021 she spent months in Goa")."""
    for index in range(at, min(at + (1 if 1900 <= value <= 2100 else 3), len(tokens))):
        one = tokens[index]
        if isinstance(one, Decimal) or one in _STOP and not (one == "per" and index + 1 < len(tokens) and tokens[index + 1] == "cent"):
            break
        if one == "per":
            return "percent", index + 2
        # Further on only things and times count: "5 pm" stands together, and so does "10%".
        if one in _UNITS and (index == at or _UNITS[one] not in _OTHER_UNITS.values()):
            return _UNITS[one], index + 1
        if one in _NUMBERS or one in _MAYBE_NUMBERS or one in _TIMES or one in _SIGNS or one in _MONEY:
            break
    return None, at


def _part_of_day(tokens: list[str | Decimal], start: int, end: int, value: Decimal, unit: str | None) -> str | None:
    """ "shaam 5 baje", "5 in the evening" and "in the evening before 5" are 5 pm."""
    if unit == "oclock":
        near = [*tokens[max(0, start - 3) : start], *tokens[end : end + 3]]
    else:
        near = tokens[end + 2 : end + 3] if tokens[end : end + 2] == ["in", "the"] else tokens[end + 1 : end + 2] if tokens[end : end + 1] == ["at"] else []
        # With nothing after it that it could count: not "in the evening at 2 venues".
        alone = value <= 12 and (end >= len(tokens) or tokens[end] in _STOP - _TO)
        if not near and alone and start >= 2 and tokens[start - 1] in _BEFORE_HOUR:
            near = tokens[start - 2 : start - 1]
    for one in near:
        if one in _MORNING:
            return "am"
        if one in _EVENING:
            return "pm"
        if one in _NIGHT:
            return "am" if value < 6 or value >= 12 else "pm"
    if unit is None and alone and start and tokens[start - 1] == "before":
        # "before nine"
        return "oclock"
    return unit


def _each(tokens: list[str | Decimal], at: int, *, money: bool) -> str | None:
    """What a price or a count is for: the hour of "₹500 an hour"."""
    here = tokens[at] if at < len(tokens) else None
    if here in _EVERY:
        return _EVERY[here]
    if money and here == "for" and at + 1 < len(tokens) and (tokens[at + 1] in _ONE or tokens[at + 1] in _EACH):
        # "₹50,000 for a cover"
        here, at = "per", at + 1
    elif money and here in _ONE and tokens[at + 2 : at + 3] and tokens[at + 2] in _OF_IT:
        # "500 rupaye ek ghante ke"
        here = "per"
    said = here in _EACH
    after = tokens[at + 1] if said and at + 1 < len(tokens) else here
    if isinstance(after, Decimal) or after is None:
        return None
    if after in _TIME_UNITS and (said or money):
        return _TIME_UNITS[after]
    return _name_of(after) if said and (money or here in ("per", "each", "every", "har", "prati")) and after not in _NOT_EACH else None


def _is_loose(tokens: list[str | Decimal], at: int) -> bool:
    return tokens[at : at + 1] == ["for"] and tokens[at + 1 : at + 2] != [] and tokens[at + 2 : at + 3] != [] and tokens[at + 2] not in _TIME_UNITS


def _one_of_before(tokens: list[str | Decimal], start: int) -> str | None:
    """The hour of "one hour costs ₹500" and "ek ghante ke ₹500"."""
    for at in range(start - 1, max(start - 4, 1), -1):
        if tokens[at] in _OF_IT or tokens[at] in ("cost", "costs", "is"):
            return _name_of(tokens[at - 1]) if tokens[at - 2] in _ONE and isinstance(tokens[at - 1], str) else None
    return None


def _share_what_they_count(tokens: list[str | Decimal], figures: list[_Figure]) -> list[_Figure]:
    """In "₹500 to 800", "2 or 3 years" and "9-11 am" one of the two says it for both."""
    out = list(figures)
    for index in range(len(out) - 1):
        one, two = out[index], out[index + 1]
        between = tokens[one.end : two.at]
        if isinstance(one.value, str) or isinstance(two.value, str) or len(between) > 1:
            continue
        a_range = not between or between[0] in _TO
        either = bool(between) and between[0] in ("or", "ya")
        if not a_range and not either and between[0] not in ("and", "aur"):
            continue
        if (a_range or either) and one.times == 1 and one.value < two.value / two.times:
            # "₹5-6 lakh"
            one = replace(one, value=one.value * two.times, times=two.times)
        if not one.money and not one.unit:
            unit = two.unit
            if unit in ("am", "pm") and one.value % 12 > two.value % 12:
                # "10 to 6 pm" starts in the morning.
                unit = "am" if unit == "pm" else "pm"
            one = replace(one, unit=unit, money=two.money)
        elif a_range and one.money and not two.money and not two.unit:
            two = replace(two, money=one.money)
        if one.money and one.money == two.money:
            one, two = replace(one, each=one.each or two.each), replace(two, each=two.each or one.each)
        out[index], out[index + 1] = one, two
    return out


def _days_between(tokens: list[str | Decimal], figures: list[_Figure]) -> list[_Figure]:
    """The days a line means without naming them: "Mon to Fri" has Tuesday and is "weekdays"."""
    days = [figure for figure in figures if figure.value in _WEEK]
    meant: set[str] = set()
    for one, two in zip(days, days[1:], strict=False):
        if two.at - one.end == 1 and tokens[one.end] in _TO:
            first, last = _WEEK.index(one.value), _WEEK.index(two.value)
            meant.update(_WEEK[(first + step) % 7] for step in range((last - first) % 7 + 1))
    said = {figure.value for figure in figures}
    if "weekday" in said:
        meant.update(_WEEK[:5])
    if "weekend" in said:
        meant.update(_WEEK[5:])
    every = meant | said
    meant |= {name for name, group in (("weekday", _WEEK[:5]), ("weekend", _WEEK[5:])) if every >= set(group)}
    return [_Figure(day, day) for day in sorted(meant - said)]


def _date_names(tokens: list[str | Decimal], at: int, sure: bool, names: frozenset[str]) -> list[str] | None:
    """The day or month this word names, None when it is just a word."""
    here = tokens[at]
    name = _DAYS.get(here) or _MAYBE_DAYS.get(here) or _MAYBE_MONTHS.get(here) or _MONTHS.get(here)
    if name is None:
        return None
    before = tokens[at - 1] if at else None
    after = tokens[at + 1] if at + 1 < len(tokens) else None
    beside = isinstance(before, Decimal) or isinstance(after, Decimal)
    if here in names:
        return [name] if beside or before in _BEFORE_DATE else None
    if not sure:
        return [name]
    if here in _MAYBE_DAYS:
        near = [tokens[index] for index in (at - 2, at - 1, at + 1, at + 2) if 0 <= index < len(tokens)]
        return [name] if any(one in _DAYS or one in _MAYBE_DAYS for one in near) else None
    if here in _MAYBE_MONTHS:
        return [name] if beside or before in _BEFORE_MONTH or after in _AFTER_MONTH else None
    return [name]


__all__ = ["numbers_not_in"]
