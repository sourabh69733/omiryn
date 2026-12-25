import unittest

from agent.providers import _parse_json_object


class ExtractionQualityTest(unittest.TestCase):
    def test_extracts_json_from_markdown_response(self) -> None:
        parsed = _parse_json_object(
            '```json\n{"relationship_intent": {"value": "long_term"}}\n```'
        )

        self.assertEqual(parsed["relationship_intent"]["value"], "long_term")


if __name__ == "__main__":
    unittest.main()
