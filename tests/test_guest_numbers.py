"""Every number, price and date in a sentence for a visitor must be in the lines it cites."""

import unittest

from agent.guest.numbers import numbers_not_in


class NumbersTest(unittest.TestCase):
    def ok(self, sentence: str, *lines: str) -> None:
        self.assertEqual(numbers_not_in(sentence, list(lines)), [], sentence)

    def wrong(self, sentence: str, *lines: str) -> None:
        self.assertNotEqual(numbers_not_in(sentence, list(lines)), [], sentence)

    def test_the_same_number_in_other_words_or_another_language(self) -> None:
        card = "Has worked as a data engineer for six years."
        self.ok("Riya has been a data engineer for 6 years.", card)
        self.ok("Riya chhe saal se data engineer hai.", card)
        self.ok("रिया छह साल से डेटा इंजीनियर है।", card)
        self.ok("रिया ६ साल से डेटा इंजीनियर है।", card)
        self.ok("She has 6 yrs of experience.", card)
        self.ok("Meera charges Rs. 50,000 for a cover.", "Charges ₹50k for a cover.")
        self.ok("Meera 1.5 lakh rupaye leti hai.", "Charges ₹1,50,000 for a book.")
        self.ok("She has twenty-five clients.", "Has 25 clients.")
        self.ok("She has two hundred and fifty students.", "Teaches 250 students.")
        self.ok("Usne do sau logon ko padhaya hai.", "Has taught 200 people.")
        self.ok("She is free on Sundays.", "Is free on Sunday mornings.")
        self.ok("Woh ravivar ko free hai.", "Is free on Sundays.")
        self.ok("She takes book covers from March.", "Is open to book cover work from March.")
        self.ok("She works with B2B shops.", "Works with B2B shops.")
        self.ok("She has a two-year-old cat.", "Has a calm two-year-old cat.")

    def test_a_number_the_lines_do_not_have(self) -> None:
        card = "Has worked as a data engineer for six years."
        self.wrong("Riya has worked for over eight years.", card)
        self.wrong("Riya aath saal se kaam kar rahi hai.", card)
        self.wrong("रिया आठ साल से काम कर रही है।", card)
        self.wrong("She has worked since 2019.", card)
        self.wrong("Meera charges 15,000 rupees.", "Charges ₹50,000 for a cover.")
        self.wrong("First sketches come within three days.", "Sends first sketches within a week.")
        self.wrong("She has 2 clients.")

    def test_the_same_figure_for_something_else(self) -> None:
        self.wrong("She has worked there for 6 months.", "Has worked there for six years.")
        self.wrong("She charges $500.", "Charges ₹500 an hour.")
        self.wrong("She charges ₹500.", "Has 500 students.")
        self.wrong("She charges ₹500 a day.", "Charges ₹500 an hour.")
        self.wrong("She gives 10% off.", "Gives 10 classes.")
        self.wrong("She is free at 10 pm.", "Is free at 10 am.")

    def test_dates(self) -> None:
        self.ok("She is away from 15 March 2027.", "Is away from March 15, 2027.")
        self.wrong("She is away from 16 March.", "Is away from 15 March.")
        self.wrong("She takes covers from May.", "Is open to book cover work from March.")
        self.wrong("She is free on Saturdays.", "Is free on Sundays.")
        self.wrong("Woh shanivar ko free hai.", "Is free on Sundays.")

    def test_words_that_only_look_like_numbers(self) -> None:
        card = "Builds data tools for small shops."
        self.ok("What does she do? She does do data tools.", card)
        self.ok("She is one of the people who build data tools.", card)
        self.ok("Riya ek data engineer hai.", card)
        self.ok("She may build data tools for you.", card)
        self.ok("Riya apne saath kaam karne wale teen ke liye tools banati hai.", card)


if __name__ == "__main__":
    unittest.main()
