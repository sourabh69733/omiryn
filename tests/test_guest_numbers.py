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
        self.ok("Uske paas ek shaant do saal ki billi hai.", "Has a calm two-year-old cat.")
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

    def test_short_forms_of_big_numbers(self) -> None:
        self.ok("Riya raised $2 million.", "Raised $2M.")
        self.ok("Riya raised 2M dollars.", "Raised $2 million.")
        self.ok("Projects start at ₹12 lakh.", "Projects start at ₹12L.")
        self.ok("Projects 12 lakh se start hote hain.", "Projects start at ₹12L.")
        self.ok("She wants 5 lakh rupees a year.", "Looking for 5 LPA.")
        self.wrong("Riya raised $2B.", "Raised $2M.")
        self.wrong("Projects start at ₹12.", "Projects start at ₹12L.")
        self.wrong("Projects start at ₹12L.", "Projects start at ₹12k.")
        self.wrong("Riya ran 100M.", "Ran 100 m in school.")

    def test_what_a_price_or_a_count_is_for(self) -> None:
        for wrong in ("Charges ₹500 per session.", "Charges ₹500 a month.", "Charges ₹500/day.", "Charges ₹500.", "Has 500 clients.", "Has 500 followers."):
            self.wrong(wrong, "Charges ₹500 per hour.")
        for right in ("Charges ₹500/hr.", "Charges 500 rupees hourly.", "An hour with her costs ₹500.", "Ek ghante ke ₹500 leti hai.", "₹500 per hour charge karti hai."):
            self.ok(right, "Charges ₹500 an hour.")
        self.ok("She charges ₹50,000 per cover.", "Charges ₹50,000 for a cover.")
        self.ok("She works five days a week.", "Works 5 days per week.")
        self.ok("She charges ₹500 to ₹800.", "Charges ₹500-800.")
        self.ok("She charges ₹800.", "Charges ₹500-800.")
        self.ok("She has 6 full years behind her.", "Has 6 years of experience.")
        self.wrong("Charges 500 SGD.", "Charges 500 AED.")
        self.wrong("Trains twice a week.", "Trains once a week.")
        self.wrong("Trains once a day.", "Trains once a week.")
        self.ok("Hafte mein do baar train karti hai.", "Trains twice a week.")

    def test_times_of_day(self) -> None:
        for right in ("She is free after 5 p.m.", "Woh shaam 5 baje ke baad free hai.", "She is free after 5 in the evening.", "She is free after 5 o'clock."):
            self.ok(right, "Is free after 5 pm.")
        self.ok("She is free from 9 am to 11 am.", "Is free 9-11 am.")
        self.ok("Woh sade paanch baje aati hai.", "Comes at 5:30 pm.")
        self.ok("He plays mostly before nine in the evening.", "Plays the guitar, mostly in the evening before nine.")
        self.ok("He plays in the evening before nine.", "Plays the guitar before 9 pm.")
        self.ok("He plays the guitar, mostly before nine.", "Plays the guitar, mostly in the evening before nine.")
        self.wrong("He runs after 5 dogs.", "Is free after 5 pm.")
        # The part of the day the line starts in says nothing about when it ends, and a count is no hour.
        self.wrong("She works until 7 pm.", "Works at night until 7.")
        self.wrong("He is up until 2 pm.", "Works from evening till 2.")
        self.wrong("He is free after 5 pm.", "Reads in the evening about 5 pages.")
        self.wrong("She teaches at 3 am.", "Teaches in the morning, about 3 kids.")
        self.wrong("He plays at 2 pm.", "Plays in the evening at 2 venues.")
        self.wrong("He is free at 3 o'clock.", "Has three cats and stopped after three.")
        self.ok("He reads about 5 pages.", "Reads in the evening about 5 pages.")
        self.wrong("He plays before nine in the morning.", "Plays the guitar, mostly in the evening before nine.")
        self.wrong("She is free after 9 p.m.", "Is free after 9 a.m.")
        self.wrong("Woh subah 5 baje free hai.", "Is free after 5 pm.")
        self.wrong("She is free after 5:15 pm.", "Is free after 5:30 pm.")

    def test_halves_and_hindi_numbers(self) -> None:
        self.ok("She has two and a half years of experience.", "Has 2.5 years of experience.")
        self.ok("Uske paas dhai saal ka experience hai.", "Has 2.5 years of experience.")
        self.ok("Uske paas paintis saal ka experience hai.", "Has 35 years of experience.")
        self.ok("She has worked for a year.", "Has 1 year of experience.")
        self.wrong("Uske paas bais saal ka experience hai.", "Has 25 years of experience.")
        self.wrong("Uske paas sade teen saal ka experience hai.", "Has 3 years of experience.")
        self.wrong("She has a year of experience.", "Has 2 years of experience.")

    def test_days_said_as_a_range(self) -> None:
        for right in ("She works Monday to Friday.", "She works on weekdays.", "She works on Tuesdays.", "Woh somvar se shukravar kaam karti hai."):
            self.ok(right, "Works Mon-Fri.")
        self.ok("She works Mon to Fri.", "Works on weekdays.")
        self.wrong("She works on Saturdays.", "Works Mon-Fri.")
        self.wrong("She works on Tuesdays.", "Works on Monday and Friday.")
        self.wrong("She is free on weekends.", "Is free on Sundays.")
        self.ok("She sat with small shops to build tools.", "Builds data tools for small shops.")

    def test_a_name_that_is_also_a_month_a_day_or_a_number(self) -> None:
        for name in ("April", "June", "August", "Jan", "May", "Sunday", "Sattar"):
            self.assertEqual(numbers_not_in(f"{name} is a designer.", ["Is a designer."], name=name), [], name)
            self.assertEqual(numbers_not_in(f"{name} ke paas tools hain.", ["Builds tools."], name=name), [], name)
        self.assertEqual(numbers_not_in("April is free in April.", ["Is free in May."], name="April"), ["april"])
        self.wrong("April is free in April.", "Is free in May.")

    def test_one_unit_is_not_the_unit_of_a_price(self) -> None:
        self.wrong("Has one year of experience.", "Earns ₹12L a year.")
        self.wrong("Has been freelancing for one month.", "Charges ₹30,000 a month.")
        self.wrong("Charges ₹2,000 an hour.", "Charges ₹2,000 for a 3 hour shoot.")
        self.wrong("Charges ₹2,000 per reel.", "Charges ₹2,000 for 3 reels.")
        self.wrong("Charges ₹5,000 per class.", "Teaches 10 classes for ₹5,000.")
        self.wrong("Charges ₹500 a day.", "Charges ₹500, free one day a week.")
        self.wrong("Charges ₹500 a week.", "Is free one day a week and charges ₹500.")
        for right in ("500 rupaye ek ghante ke leti hai.", "500 रुपये एक घंटे के लेती है।", "One hour costs ₹500."):
            self.ok(right, "Charges ₹500 an hour.")
        self.ok("She charges ₹500 an hour.", "One hour costs ₹500.")

    def test_ranges_say_it_once_for_both(self) -> None:
        for line in ("Projects cost ₹5-6 lakh.", "Projects cost ₹5 to 6L.", "Projects cost 5 or 6 lakh rupees."):
            self.wrong("Projects start at ₹5.", line)
            self.ok("Projects cost ₹5 lakh to ₹6 lakh.", line)
            self.ok("Projects start at ₹5 lakh.", line)
        self.wrong("Raised $2.", "Raised $2-3M.")
        self.ok("She charges ₹500.", "Charges ₹500 to 1 lakh.")
        self.wrong("Works from 10 pm.", "Works 10 to 6 pm.")
        self.ok("Works 10 am to 6 pm.", "Works 10 to 6 pm.")
        self.ok("Works 12 pm to 5 pm.", "Works 12 to 5 pm.")

    def test_things_go_by_many_names(self) -> None:
        for said, line in (
            ("Leads 5 people.", "Leads a team of 5."), ("5 logon ki team hai.", "Leads a team of 5."), ("Leads a team of 5.", "Manages 5 people."),
            ("Has worked with 50 brands.", "Has 50 clients."), ("Has 50 clients.", "Has worked with 50 brands."),
            ("Has written 3 books.", "Has written 3 novels."), ("Has 200 students.", "Has taught 200 kids."),
            ("In 2021 she spent months in Goa.", "Spent months in Goa in 2021."), ("Works with b2b shops.", "Works with B2B shops."),
        ):  # fmt: skip
            self.ok(said, line)
        self.wrong("Has 50 clients.", "Has 50 students.")
        self.wrong("Has 2 billion users.", "Works with B2B shops.")

    def test_amounts_without_a_number(self) -> None:
        self.wrong("Has a couple of clients.", "Has 12 clients.")
        self.wrong("Has dozens of clients.", "Has 12 clients.")
        self.wrong("Has hundreds of clients.", "Has 100 clients.")
        self.ok("Has hundreds of clients.", "Has worked with hundreds of clients.")

    def test_a_number_nobody_can_count_with(self) -> None:
        self.wrong("Has " + "9" + ",999" * 13 + " lakh two clients.", "Has 12 clients.")
        self.wrong("Has " + "9" * 60 + " hundred five clients.", "Has 12 clients.")

    def test_words_that_only_look_like_numbers(self) -> None:
        card = "Builds data tools for small shops."
        self.ok("What does she do? She does do data tools.", card)
        self.ok("She is one of the people who build data tools.", card)
        self.ok("Riya ek data engineer hai.", card)
        self.ok("She may build data tools for you.", card)
        self.ok("Riya apne saath kaam karne wale teen ke liye tools banati hai.", card)


if __name__ == "__main__":
    unittest.main()
