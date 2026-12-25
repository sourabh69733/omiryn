"""The open findings on "ask my AI" links (docs/specs/2026-12-25-guest-answers-v2.md, part B)."""

import unittest

from agent.guest.never import code_findings, without_contact_details


class NamesLikeLinksTest(unittest.TestCase):
    """C3: a degree or a tool is not a link, and a link still is one."""

    def test_names_that_only_look_like_a_site(self) -> None:
        for text in (
            "Has a B.Com from Pune.", "Did an M.Com and then CA.", "Has a B.Com/M.Com.", "Builds with ASP.NET and Socket.io.",
            "Knows asp.net well.", "Lives in Pune.In 2021 moved there.",
        ):
            self.assertEqual(code_findings(text), [], text)
            self.assertEqual(without_contact_details(text), text)

    def test_a_site_a_handle_or_an_address_is_still_found(self) -> None:
        for text in (
            "See riya.in for more.", "Find me on x.com/riya.", "It is at https://Riya.Com today.", "Go to www.Riya.Com now.", "RIYA.COM has it.",
            "Write to riya@example.com.", "I am @riya there.", "socket.io/riya is mine.", "Try riya.b.com or linktr.ee and riya.link.",
        ):
            self.assertEqual(code_findings(text), ["contacts"], text)
            self.assertIn("[contact]", without_contact_details(text))


if __name__ == "__main__":
    unittest.main()
