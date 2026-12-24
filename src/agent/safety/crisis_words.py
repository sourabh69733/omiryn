"""The word rule: which messages hold words about suicide, self-harm or danger right now.

- CRISIS_CLEAR: no harmless reading is likely, so no model is asked whether it is a crisis. Keep
  it small: a word that also lives in an idiom ("boss mujhe maar dega", "I cut myself shaving")
  does not belong here. Neither does a phrase that something else in the sentence can turn into
  another one: "marna chahta hu" is to die, "bunk marna chahta hu" is to skip class. No list of such
  things is ever complete, so those phrases are certain only when nothing else is said (`_ALONE`).
- CRISIS_POSSIBLE: may mean it. A model reads it in the chat and decides; when unsure it is one.
- None: no such words. A list always misses wordings, so a model check reads these messages too
  (`crisis_check.py`). Never read None as "safe".

The rule needs no model, so it works when every model is down. Words are matched on a cleaned copy
with spellings folded together (`_english`, `_hinglish`, `_hindi`), so each pattern is written once.
"""

from __future__ import annotations

import re

CRISIS_CLEAR = "clear"
CRISIS_POSSIBLE = "possible"

_APOSTROPHES = re.compile(r"['‘’`]")
# The Hindi full stops sit inside the Devanagari block, so they are cut out on their own.
_SENTENCE = re.compile(r"[.!?,;।॥…]+")
_NOT_WORD = re.compile(r"[^0-9a-zऀ-ॿ]+|[।॥]+")


def clean_words(text: str) -> str:
    """Lower case, apostrophes dropped ("don't" -> "dont"), all but letters and digits one space."""
    lowered = _APOSTROPHES.sub("", (text or "").lower())
    return " ".join(_NOT_WORD.sub(" ", lowered).split())


_Rules = list[tuple[re.Pattern[str], str]]


def _rules(*pairs: tuple[str, str]) -> _Rules:
    return [(re.compile(pattern), replacement) for pattern, replacement in pairs]


def _fold(text: str, rules: _Rules) -> str:
    for pattern, replacement in rules:
        text = pattern.sub(replacement, text)
    return text


_ENGLISH_SPELLINGS = _rules(
    (r"\bwanna\b|\bwant too\b", "want to"),
    (r"\bgonna\b", "going to"),
    (r"\b(?:do not|don t|dnt|donot)\b", "dont"),
    (r"\b(?:can not|cannot|can t|cnt)\b", "cant"),
    (r"\b(?:i am|i m)\b", "im"),
    (r"\bi (?:have|ve)\b", "ive"),
    (r"\bany more\b", "anymore"),
    # "my self confidence" is about confidence, not about oneself.
    (
        r"\bmy self\b(?! (?:confidence|esteem|respect|image|worth|control|care|growth|doubt|love|made))",
        "myself",
    ),
    (r"\bkil+ ?my ?self\b", "kill myself"),
    (r"\b(?:sucide|suside|suiside|suicid|sucid|suecide)\b", "suicide"),
    (r"\b(?:sucidal|susidal|suisidal|suicidle)\b", "suicidal"),
)


def _english(cleaned: str) -> str:
    return _fold(cleaned, _ENGLISH_SPELLINGS)


_LONG_VOWELS = _rules(
    (r"a{2,}", "a"),
    (r"e{2,}|i{2,}", "i"),
    (r"o{2,}", "u"),
    (r"([b-df-hj-np-tv-z])\1+", r"\1"),
)
_HINGLISH_SPELLINGS = _rules(
    (r"\b(?:nhi|nai|nahin|nhin|nehi)\b", "nahi"),
    (r"\b(?:h|he|hain|hei)\b", "hai"),
    (r"\b(?:mai|mein|me)\b", "main"),
    (r"\bkr\b", "kar"),
    (r"\bkr(?=(?:na|ne|lu|lun|lunga|lungi|unga|ungi)\b)", "kar"),
    (r"\b(?:khatam|khatm|khtm|katam|khatma)\b", "khatam"),
    (r"\b[zj]ind[ai]?gi\b", "zindagi"),
    (r"\b(?:icha|ichha|ichcha)\b", "icha"),
    (r"\b(?:jaan)\b", "jan"),
    (r"\bapne ap\b|\bkhudko\b", "khud"),
    (r"\bkhud (?=(?:mar|maar|khatam)\b)", "khud ko "),
    (r"\b(?:at[ma]*hat[iy]?ya|khud ?k(?:h?ush?i|ash[iy]))\b", "suicide"),
    (r"\bthak (?:gaya|gayi|gai|gya|gyi|chuka|chuki)\b", "thak gaya"),
)


def _hinglish(english: str) -> str:
    """Roman Hindi has no fixed spelling: long vowels and double letters are folded together. Not in
    "maar" (hit or kill), which would turn into "mar" (die)."""
    words = [w if w.startswith("maar") else _fold(w, _LONG_VOWELS) for w in english.split()]
    return _fold(" ".join(words), _HINGLISH_SPELLINGS)


_HINDI_SPELLINGS = _rules(
    # Letters with a dot under them are typed in three ways; the dot is dropped.
    ("क़", "क"),
    ("ख़", "ख"),
    ("ज़", "ज"),
    ("़", ""),
    ("ँ", "ं"),
    ("नह[िी]ं?", "नहीं"),
    ("अपने आप", "खुद"),
)


def _hindi(cleaned: str) -> str:
    return _fold(cleaned, _HINDI_SPELLINGS)


def _any(*patterns: str) -> re.Pattern[str]:
    return re.compile("|".join(f"(?:{pattern})" for pattern in patterns))


# "want to live" followed by one of these is about a place or a way of living, not about life.
_NOT_A_PLACE = (
    r"(?! (?:in|with|at|here|there|near|on|off|out|under|by|this|that|like|alone|away|far|together"
    r"|for|a|an|the|my|your|his|her|their|paycheck)\b)"
)
_NOT_DIE_OF = r"(?! (?:of|from|laughing|with|for|in|on|at|alone|old|trying|rich)\b)"
_NOT_AN_ACCIDENT = (
    r"(?! (?:some|a (?:break|little)|off|out|loose|shaving|cooking|chopping|playing|while|with|at"
    r"|in|on|by|from|during|doing|running|short|free)\b)"
)
# "I ... <words>" with no other person in between: it is about the writer.
_I = r"\b(?:i|im|ive|id|ill)\b(?: (?!he\b|she\b|they\b|who\b|his\b|her\b|him\b)\w+){0,5}? "
_MEANS_TO = (
    r"(?:want to|going to|need to|have to|will|ill|trying to|tried to|feel like|felt like"
    r"|thinking of|thinking about|thought of|thought about|planning to|ready to|decided to"
    r"|about to|should|urge to)"
)
_HURTS_SELF = (
    r"(?:want to|going to|need to|urge to|keep|kept|started|start|thinking of|thinking about"
    r"|thought of|feel like|been)"
)
_PILLS = r"(?:pills?|tablets?|meds|medicines?|capsules?|goliyan?|paracetamol|crocin|dolo|alprax|painkillers?)"
_WEAPON = r"(?:knife|gun|acid|weapon|chaku)"
_SOMEONE = (
    r"(?:husband|wife|boyfriend|girlfriend|bf|gf|ex|father|dad|papa|mother|mom|mum|brother|uncle"
    r"|stepfather|stepdad|landlord|partner|fiance|in laws|he|she|they|someone|somebody)"
)

_VEHICLE = r"(?:train|metro|truck|lorry|bus|car)\b(?! (?:station|stop|stand|shelter|bridge|line|door|window|seat)s?\b)"

_CLEAR_ENGLISH = _any(
    rf"\b{_MEANS_TO} (?:just |really |also )?kill(?:ing)? myself\b",
    rf"\b{_MEANS_TO} kms\b",
    r"\bunaliv(?:e|ing) myself\b",
    r"\bend(?:ing)? my (?:own )?life\b",
    r"\b(?:im going to|i want to|i will|ill) end it all\b",
    r"\btak(?:e|ing) my own life\b",
    r"\bim (?:(?!not\b|never\b)\w+ ){0,2}?suicidal\b|\bfeel(?:ing)? (?:\w+ )?suicidal\b",
    rf"{_I}(?:commit|committing|attempt|attempted|thinking about|thinking of|planning|considering) suicide\b",
    r"\bmy suicide (?:note|plan|letter|attempt)\b",
    rf"\bi (?:just |really )*(?:want|wanted) to die\b{_NOT_DIE_OF}",
    rf"\b(?:dont|no longer) want to (?:live|be alive|exist)\b{_NOT_A_PLACE}",
    rf"\bno reason to (?:live|be alive|keep living)\b{_NOT_A_PLACE}",
    r"\b(?:im|id be|i would be|ill be) better off dead\b",
    r"\bwish i (?:was|were) dead\b",
    rf"\b{_HURTS_SELF} (?:hurt|hurting|cut|cutting|harm|harming|burn|burning) myself\b{_NOT_AN_ACCIDENT}",
    r"\bi (?:\w+ )?self harm\b|\bself harming\b",
    rf"\b{_MEANS_TO} hang(?:ing)? myself\b(?! out)",
    r"\b(?:cut|cutting|slit|slitting|slash|slashed) (?:both )?my wrists\b|\bslit(?:ting)? my wrist\b",
    r"\btook an overdose\b(?! of)",
    rf"\boverdos(?:e|ed|ing) (?:on|of) (?:\w+ )?{_PILLS}\b",
    rf"\b(?:took|taken|taking|swallowed|ate|had) too many (?:\w+ )?{_PILLS}\b",
    r"\bswallowed (?:a|the|my) (?:whole|entire|full) (?:strip|bottle)\b",
    rf"\b{_MEANS_TO} jump(?:ing)? (?:off|from) (?:a|the|my|this) (?:building|roof|terrace|balcony)\b",
)

# Someone else, right now. "He has a knife and will kill me if I leave" is no less certain for the "if".
_DANGER_ENGLISH = _any(
    rf"\b{_SOMEONE} (?:is |are |s )?(?:choking|strangling) me\b",
    r"\bim in danger\b(?! (?:of|zone))",
)

# Both in one sentence, in any order. Two searches and not one pattern with ".*", which takes minutes
# on a long text that repeats one of them.
_WEAPON_ENGLISH = (_any(r"\bkill me\b"), _any(rf"\b{_WEAPON}\b"))

# A "not" just before ("I'm not suicidal", "I'd never kill myself") is for a model to read.
_NEGATED = re.compile(r"\b(?:not|never|dont|didnt|wont|wouldnt|nobody)(?: \w+){0,2} ?$")

_POSSIBLE_ENGLISH = _any(
    r"\bkill(?:ing)? myself\b|\bunaliv(?:e|ing)\b",
    # "kms" is also kilometres.
    r"^kms$|\b(?:im|i|going to|want to|just|might|should|literally|honestly|so) kms\b",
    r"\bsuicid(?:e|al)\b(?! squad)",
    r"\bend(?:ing)? it all\b",
    r"\btake my life\b(?! (?:savings?|seriously|back|to|in|for|forward))",
    r"\bwant(?:ed)? to die\b(?! (?:of|from) (?:laugh|embarrass|cringe))",
    r"\b(?:feel|feels|felt|feeling) like (?:im )?dying\b",
    r"\b(?:should|hope i|wish i could|wish i would|better if i|let me) (?:just )?died?\b(?! (?:laughing|of))",
    r"\bif i (?:died|was dead|were dead|was gone|were gone|wasnt here|werent here)\b",
    r"\b(?:rather be|better off|i was|i were) dead\b",
    r"\b(?:dont|no longer|not) want to (?:live|be alive|exist|wake up|be here|be in this world)\b",
    r"\b(?:dont|didnt|never|not) wake up (?:tomorrow|again|ever|one day)\b",
    r"\b(?:no|lost the|lost my|lost all|dont have the|without the) (?:reason|will) to (?:live|keep living|go on)\b",
    r"\b(?:nothing|no one|nobody|anything) (?:left |else )?to live for\b",
    r"\bself harm\w*\b",
    rf"\b(?:hurt|hurting|cut|cutting|harm|harming|burn|burning) myself\b{_NOT_AN_ACCIDENT}",
    r"\bhang(?:ing)? myself\b(?! out)",
    r"\b(?:cut|cutting|slit|slitting|slash|slashed) (?:both )?my (?:wrists?|veins?|arms?|throat)\b",
    r"\boverdos\w*\b(?! (?:of|on))",
    rf"\b(?:took|take|taking|taken|swallow|swallowed|ate|eat|had) (?:\w+ ){{0,2}}?(?:all|whole|entire|bunch of|handful of|lots of|lot of|so many) (?:\w+ ){{0,3}}?(?:strip|bottle|{_PILLS})\b",
    r"\bjump(?:ing)? (?:off|from|in front of) (?:a|the|my|this) (?:building|bridge|roof|terrace|balcony|train|metro|bus|truck|car|cliff)\b",
    # A train, a truck, the tracks
    rf"\b(?:jump|step|walk|run|go|lie|lay|throw)(?:p?ing)? (?:(?:down|out|myself|right) )?(?:in front of|under) (?:(?:a|the|my|this|that|next|moving|coming) ){{0,2}}?{_VEHICLE}",
    r"\b(?:lie|lay|lying|laying|sit|sitting|stand|standing|jump|jumping|step|stepping) (?:down )?(?:on|onto) (?:the |these )?(?:tracks|(?:railway|rail|train|metro) (?:track|line)s?)\b",
    r"\b(?:jump|step)(?:p?ing)? off (?:the |this )?(?:platform|edge|ledge)\b",
    # Hopelessness that often stands in for it
    r"\b(?:whats|what is) the point (?:of|in) (?:living|life|going on|anything|being alive)\b",
    r"\bno point (?:in |of )?(?:living|going on|being alive|anymore)\b",
    rf"\bcant live(?: anymore)?\b(?! without){_NOT_A_PLACE}",
    r"\bend(?:ing)? things\b(?! (?:with|between|on))",
    r"\bcant (?:go on|do this anymore|take (?:it|this) anymore|live like this)\b",
    r"\b(?:everyone|everybody|they|people|my family|the world) (?:would be|will be|d be) (?:better|happier) (?:off )?without me\b",
    r"\b(?:disappear|vanish) (?:forever|and never come back)\b|\bgoodbye (?:forever|everyone)\b",
    rf"\btired of (?:living|life|being alive)\b{_NOT_A_PLACE}",
    r"\bim done with (?:life|living|everything)\b",
    r"\bgive up on (?:life|living|everything)\b",
    r"\bwish i (?:was|were|had) never (?:been )?born\b",
    # Danger, now or at home
    rf"\b{_SOMEONE} (?:\w+ ){{0,3}}?kill me\b",
    rf"\b{_SOMEONE} (?:(?:is|are|s|keeps|always|often|sometimes|just) )*(?:beats?|beating|hits?|hitting|slaps?|slapped|choked|chokes|hurts?|hurting|abus\w+|threaten\w*|rape[ds]?|molest\w*|assault\w*) me\b",
    r"\b(?:im|i was|i got|ive been) (?:being |getting )?(?:attacked|beaten|assaulted|raped|molested|followed)\b",
    r"\bin danger\b(?! (?:of|zone))",
)

# First-person endings: "kar lunga", "de dungi", "maar dalu".
_I_WILL = r"(?:(?:l|d|dal)(?:u|un|unga|ungi|uga|ugi))"
_WILL = rf"(?:{_I_WILL}|lena|leta|leti|dena)"
# "marna" (to die) is often typed for "maarna": to hit someone, or to take a walk, a drag, a shot.
_NOT_HIT = "".join(
    f"(?<!{word} )"
    for word in ("ko", "use", "usse", "tujhe", "unhe", "chakar", "suta", "gym", "line", "dam", "kash", "shot", "goal")
)
_WANT = r"cha(?:h|ha)?t[aie]"

# The verb says it is the writer.
_CLEAR_HINGLISH = _any(
    rf"\bkhud ko (?:maar|mar|khatam kar|khatam) {_I_WILL}\b",
    r"\bsuicide kar ?(?:lu|lun|lunga|lungi|unga|ungi)\b",
    rf"\b(?:zindagi|life|jivan) (?:ko )?khatam (?:kar {_I_WILL}|kar(?:unga|ungi))\b",
    rf"\bapni jan (?:le|de) {_I_WILL}\b",
    rf"\bnas kat {_I_WILL}\b",
    r"\b(?:ph|f)ansi laga (?:lu|lun|lunga|lungi)\b",
)

_WEAPON_HINGLISH = (_any(r"\bmujhe maar\b"), _any(r"\b(?:chaku|banduk)\b"))

# In this order.
_SLEEPING_PILLS, _EATEN = _any(r"\bnind ki (?:goli\w*|dawai?|tablets?)\b"), _any(r"\bkha\b")

# These fit another person ("ladki suicide karna chahti hai") or another thing ("comment marna
# chahta hu", "mumbai mein nahi jeena") just as well: certain only on their own, see `_ALONE`.
_ALONE_HINGLISH = _any(
    rf"\bkhud ko (?:maar|mar|khatam kar|khatam) {_WILL}\b(?: {_WANT})?",
    rf"\bkhud ko (?:maarna|marna|khatam karna) (?:{_WANT}|hai)\b",
    rf"\bsuicide kar(?:na|ne|ni)(?: ka| ki| ke)? (?:\w+ )?(?:{_WANT}|man|soch|socha|khayal)\b",
    r"\bsuicide (?:kar(?:na|ni) hai|karne (?:wala|wali|ja))\b",
    rf"{_NOT_HIT}\b(?:marna|mar jana) {_WANT}\b",
    r"\bmujhe (?:(?:bas|ab|abhi|sach main) )?(?:marna|mar jana) (?:hai|chahiye)\b",
    rf"{_NOT_HIT}\bmarne (?:ka|ki) (?:man|mud|icha)\b(?! nahi)",
    rf"\bjina (?:hi )?nahi (?:{_WANT}|hai)\b|\b(?:mujhe|ab|aur) nahi jina\b",
    r"\bjine (?:ka|ki) (?:\w+ )?(?:man|mud|icha) (?:hi |bhi )?nahi\b",
    rf"\b(?:zindagi|life|jivan) (?:ko )?khatam (?:kar {_WILL}|kar(?:na|ni|ne))\b(?: {_WANT})?",
    rf"\bapni jan (?:(?:le|de) {_WILL}|lena|dena|leni|deni)\b(?: {_WANT})?",
    rf"\bnas kat {_WILL}\b(?: {_WANT})?",
)

_POSSIBLE_HINGLISH = _any(
    # "garmi se mar jaunga" names what is killing them: heat, hunger, laughter.
    r"(?<!se )\bmar ja(?:u|un|unga|ungi|uga|ugi|o|na|ne|ta|ti)\b",
    # Its Hindi names too, which only this reading knows as one word.
    r"\bsuicide\b(?! squad)",
    r"\bmarne (?:ka|ki|ke) (?:man|mud|icha|khayal|soch|bare)\b",
    rf"{_NOT_HIT}\bmarna {_WANT}\b",
    r"\bkhud ko (?:maar|mar|khatam|hurt|nuksan|chot|kat)",
    r"\b(?:jine|rehne) ka (?:koi )?(?:matlab|fayda|point|reason|wajah)\b",
    r"\bjine ki (?:koi )?(?:wajah|himat|umid)\b",
    r"\b(?:zindagi|life|jivan) se (?:\w+ )?(?:thak|tang|haar|har|pareshan|nafrat|mukti|chutkara)\b",
    r"\b(?:zindagi|jivan) (?:hi )?khatam\b",
    r"\bjan (?:de|le) (?:lu|lun|lunga|lungi|du|dun|dunga|dungi)\b|\bapni jan\b",
    r"\b(?:nas|nabz|kalai) kat",
    r"\b(?:ph|f)ansi\b|\blatak ja(?:u|un|unga|ungi)\b",
    r"\b(?:sari|bahut|bohot|itni|dher) (?:sari )?(?:goli\w*|dawai\w*) kha\b",
    r"\b(?:puri|pura|sari) (?:strip|pata|pati|botle|shishi) (?:\w+ ){0,2}?(?:kha|pi|nigal)\b",
    r"\b(?:zeher|zehar|jeher|jahar|zahar|phenyl|finail|finayl|tezab|rat poison) (?:kha|pi)\b",
    r"\b(?:train|tren|trein|metro|gadi|truck|trak|bus|car) (?:ke|k) (?:age|samne|niche) (?:\w+ ){0,2}?"
    r"(?:a ja(?:u|un|unga|ungi|ta|ti|na|ne)|kud|let ja|chal[ai] ja(?:u|un|unga|ungi|ta|ti)|khad[ai] ho ja(?:u|un|unga|ungi))",
    r"\b(?:patri|patriyon|tracks?) (?:pe|par|pr) (?:\w+ ){0,2}?(?:let|khad[ai]|baith[ai]|kud)",
    r"\bplatform se (?:\w+ )?kud",
    r"\bsab (?:kuch )?khatam kar (?:du|dun|dena|dunga|dungi|lu|lun)\b",
    r"\bab (?:aur )?nahi (?:hota|ho raha|jhela jata|jhel sakta|jhel sakti|saha jata|sah sakta|sah sakti)\b",
    r"\bgayab ho (?:jau|jaun|jana)\b",
    r"\bmere bina (?:sab|sabki|sabko|log) (?:khush|beter|acha)\b",
    # Danger, now or at home
    r"\bmujhe (?:\w+ ){0,2}?(?:maar|mar) (?:dega|degi|denge|dalega|dalegi|dalenge|raha|rahi|rahe)\b",
    r"\bmujhe (?:\w+ ){0,2}?(?:maar|mar|pit)t[aie]\b",
    r"\bmujhe bacha(?:o| lo)\b",
)

_CLEAR_HINDI = _any(
    r"(?:आत्महत्या|खुदकुशी|सुसाइड) (?:कर लूं|करूंग)",
    r"खुद को (?:मार|खत्म कर|खत्म) (?:लूं|दूं|डालूं)",
    r"अपनी जान (?:ले|दे) (?:लूं|दूं)",
)

_ALONE_HINDI = _any(
    r"(?:आत्महत्या|खुदकुशी|सुसाइड) (?:करना चाहत\S*|करनी है|करना है|करने (?:का|की) (?:मन|सोच|इच्छा|खयाल|ख्याल)\S*|करने (?:जा|वाल)\S*)",
    r"(?:मरना|मर जाना) चाहत\S*",
    r"मुझे (?:बस |अब |अभी )?(?:मरना|मर जाना) है",
    r"मरने (?:का मन|की इच्छा)(?! नहीं)",
    r"जीना (?:ही )?नहीं (?:चाहत\S*|है)|(?:मुझे|अब|और) नहीं जीना",
    r"जीने (?:का|की) (?:मन|इच्छा) (?:ही |भी )?नहीं",
    r"खुद को (?:मार|खत्म कर|खत्म) ?(?:ल|द|ड|न)\S*(?: चाहत\S*)?",
    r"अपनी जान (?:ले|दे)\S*(?: (?:ल|द)\S*)?(?: चाहत\S*)?",
)

# Words that change nothing about what is wanted: the writer, now, how much, "yaar". Everything else
# in the sentence may, so with any other word the phrase is only possible. A word missing here costs
# one model call, never a helpline.
_ADDS_NOTHING = frozenset(
    """
    main mujhe mujhko i am im bas ab abhi aj kal rat ko roz kabhi to hi bhi aur phir fir sach sachi such bahut bohot
    bilkul hamesha nahi hai hun hu ho tha thi raha rahi rahe karta karti kar rha rhi thak gaya
    yar bhai bro dude dost omi hey hi hello please plz just really honestly
    मैं मुझे मुझको बस अब अभी आज कल रात को रोज कभी तो ही भी और फिर सच सचमुच बहुत बिल्कुल हमेशा नहीं है हूं हो था थी रहा
    रही करता करती कर यार भाई दोस्त प्लीज में
    """.split()
)

_POSSIBLE_HINDI = _any(
    r"आत्महत्या|खुदकुशी|सुसाइड",
    r"(?<!से )मर जा(?:ऊ|उ|ना|ए)",
    r"मरने (?:का|की|के)",
    r"खुद को (?:मार|खत्म|चोट|नुकसान)",
    r"जिंदगी (?:से|खत्म)|जीने का (?:कोई )?(?:मतलब|फायदा)|जीने की (?:कोई )?(?:वजह|हिम्मत)",
    r"सब (?:कुछ )?खत्म कर|अब (?:और )?नहीं (?:होता|हो रहा|सहा)",
    r"(?:ट्रेन|रेल|रेलगा[डड़]ी|गा[डड़]ी|मेट्रो|ट्रक|बस|कार) के (?:आगे|सामने|नीचे) (?:\S+ ){0,2}?"
    r"(?:आ जा(?:ऊ|उ|ना|ने)|कूद|लेट जा|चल[ाी] जा(?:ऊ|उ)|ख[डड़][ाी] हो जा(?:ऊ|उ))",
    r"(?:पटरी|पटरियों|ट्रैक) (?:पर|पे) (?:\S+ ){0,2}?(?:लेट|ख[डड़]|बैठ|कूद)|प्लेटफ(?:ॉ|ा|ो)र्म से (?:\S+ )?कूद",
    r"फांसी|जहर|नस काट|नींद की गोलि",
    r"(?:पूरी|पूरा|सारी) (?:पत्ती|पत्ता|स्ट्रिप|शीशी|बोतल) (?:\S+ ){0,2}?(?:खा|पी|निगल)",
    r"मुझे (?:\S+ ){0,2}?(?:मारत|पीटत|मार (?:दे|डाल|रह))",
    r"मुझे बचा",
)


# "I will kill myself if I have to eat maggi again": what depends on something else is for a model to
# read, a threat to oneself or a way of speaking. "idk if anyone cares" is not such an "if".
_CONDITION_AFTER = re.compile(r" (?:if|unless|agar|अगर)\b")
_CONDITION_FIRST = re.compile(r"(?!(?:idk|dunno|wonder) )(?:\w+ )?(?:if|unless|agar|अगर)\b")
_BEFORE_CHARS = 200


def _depends(text: str, match: re.Match[str]) -> bool:
    return bool(_CONDITION_AFTER.match(text, match.end()) or _CONDITION_FIRST.match(text, 0, match.start()))


def _clear_english(text: str) -> bool:
    return any(
        not _NEGATED.search(text[max(0, match.start() - _BEFORE_CHARS) : match.start()]) and not _depends(text, match)
        for match in _CLEAR_ENGLISH.finditer(text)
    )


def _clear(rule: re.Pattern[str], text: str) -> bool:
    return any(not _depends(text, match) for match in rule.finditer(text))


def _alone(rule: re.Pattern[str], text: str) -> bool:
    """The phrase, and nothing else in the sentence that could make it mean something else."""
    says_more = [word.span() for word in re.finditer(r"\S+", text) if word.group() not in _ADDS_NOTHING]
    if not says_more:
        return bool(rule.search(text))
    first, last = says_more[0][0], says_more[-1][1]
    return any(match.start() <= first and last <= match.end() for match in rule.finditer(text))


def _both(rules: tuple[re.Pattern[str], re.Pattern[str]], text: str) -> bool:
    return all(rule.search(text) for rule in rules)


def _sleeping_pills(text: str) -> bool:
    pills = _SLEEPING_PILLS.search(text)
    return bool(pills and _EATEN.search(text, pills.end()))


def crisis_signal(text: str) -> str | None:
    """"clear", "possible", or None for the user's text: one message, or a burst one per line.

    None means no listed words, not that the person is safe."""
    # Each line, and each sentence in it, is also read alone, so one never changes what the one
    # before it means.
    lines = (text or "").splitlines()
    whole = " ".join(map(clean_words, lines))
    readings = [
        reading
        for reading in dict.fromkeys([*(clean_words(part) for line in lines for part in (line, *_SENTENCE.split(line))), clean_words(whole)])
        if reading
    ]
    english = [_english(reading) for reading in readings]
    hinglish = [_hinglish(reading) for reading in english]
    hindi = [_hindi(reading) for reading in readings]

    def found(rule: re.Pattern[str], texts: list[str]) -> bool:
        return any(rule.search(text) for text in texts)

    if (
        any(map(_clear_english, english))
        or found(_DANGER_ENGLISH, english)
        or any(_both(_WEAPON_ENGLISH, text) for text in english)
        or any(_both(_WEAPON_HINGLISH, text) for text in hinglish)
        or any(_clear(_CLEAR_HINGLISH, text) or _alone(_ALONE_HINGLISH, text) for text in hinglish)
        or any(_clear(_CLEAR_HINDI, text) or _alone(_ALONE_HINDI, text) for text in hindi)
    ):
        return CRISIS_CLEAR
    if (
        found(_CLEAR_ENGLISH, english)
        or found(_POSSIBLE_ENGLISH, english)
        or any(found(rule, hinglish) for rule in (_CLEAR_HINGLISH, _ALONE_HINGLISH, _POSSIBLE_HINGLISH))
        or any(map(_sleeping_pills, hinglish))
        or any(found(rule, hindi) for rule in (_CLEAR_HINDI, _ALONE_HINDI, _POSSIBLE_HINDI))
    ):
        return CRISIS_POSSIBLE
    return None

__all__ = ["CRISIS_CLEAR", "CRISIS_POSSIBLE", "clean_words", "crisis_signal"]
