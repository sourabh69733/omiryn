"""A reply the model wrote in Hindi script reaches the user as Hinglish a person can read."""

from __future__ import annotations

import re
import unittest

from agent.context_engine.policy import split_assistant_reply
from agent.context_engine.policy.script import normalize_assistant_script

_READABLE = {
    # The silent "a" inside and at the end of words is not written.
    "घर की याद आना सच में बहुत भारी होता है": "ghar ki yaad aana sach mein bahut bhari hota hai",
    "मुझे लगता है समझना चाहिए": "mujhe lagta hai samajhna chahiye",
    "कमरा साफ़ करना मतलब सुकून": "kamra saaf karna matlab sukoon",
    "सुनकर अपना बचपन याद आया": "sunkar apna bachpan yaad aaya",
    "दोस्त के साथ रात भर बात की": "dost ke saath raat bhar baat ki",
    # It is written where it is heard.
    "मित्र, सत्य और समय": "mitra, satya aur samay",
    # Letters the old table did not have, which were left in Hindi script inside the word.
    "कॉम्बिनेशन और ऑफिस": "kombineshan aur ofis",
    "थोड़ी दौड़, पढ़ाई और बड़ा सड़क": "thodi daud, padhai aur bada sadak",
    "ज्ञान और क्षमा": "gyaan aur kshama",
    "हाँ, मैं यहीं हूँ।": "haan, main yahin hoon.",
    "दिसंबर में लंबा सफ़र": "disambar mein lamba safar",
    "लिए गए, आए, गई, जाइए, भाई, कोई": "liye gaye, aaye, gayi, jaiye, bhai, koi",
    "अच्छा, बच्चा, चिट्ठी": "achha, baccha, chitthi",
    "१४ तारीख़": "14 tareekh",
    "दोपहर में": "dopehar mein",
}


class ReplyScriptTest(unittest.TestCase):
    def test_hindi_script_becomes_readable_hinglish(self) -> None:
        for hindi, hinglish in _READABLE.items():
            with self.subTest(hindi=hindi):
                self.assertEqual(normalize_assistant_script(hindi), hinglish)

    def test_both_ways_of_storing_a_dotted_letter_read_the_same(self) -> None:
        self.assertEqual(normalize_assistant_script("थोड़ी"), "thodi")
        self.assertEqual(normalize_assistant_script("थोड़ी"), "thodi")

    def test_no_hindi_letter_is_ever_left(self) -> None:
        every_sign = " ".join(f"क{chr(code)}" for code in range(0x0900, 0x0980))
        self.assertIsNone(re.search(r"[ऀ-ॿ]", normalize_assistant_script(every_sign)))

    def test_english_words_names_and_numbers_stay_as_written(self) -> None:
        self.assertEqual(
            normalize_assistant_script("Priya के साथ coffee पी? See you at 5:30 in Koramangala... ok 😂"),
            "Priya ke saath coffee pi? See you at 5:30 in Koramangala... ok 😂",
        )

    def test_the_two_scripts_never_join_into_one_word(self) -> None:
        self.assertEqual(normalize_assistant_script("Rahulने officeमें 10बजे"), "Rahul ne office mein 10 baje")

    def test_a_link_still_opens_the_same_page(self) -> None:
        for link in ("https://hi.wikipedia.org/wiki/दीपावली", "www.example.in/समाचार?पृष्ठ=२"):
            with self.subTest(link=link):
                self.assertEqual(normalize_assistant_script(f"यह देखो {link}। अच्छा है"), f"yeh dekho {link}. achha hai")

    def test_text_without_hindi_script_is_untouched(self) -> None:
        text = "Coffee pe chalte hain ?  ok"
        self.assertEqual(normalize_assistant_script(text), text)

    def test_the_bubbles_and_line_breaks_survive(self) -> None:
        self.assertEqual(split_assistant_reply("ठीक है।<next_message>कल मिलते हैं!"), ["theek hai.", "kal milte hain!"])
        self.assertEqual(normalize_assistant_script("पहला काम\nदूसरा काम"), "pehla kaam\ndoosra kaam")


if __name__ == "__main__":
    unittest.main()
