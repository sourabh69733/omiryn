"""A bubble is sent again only when the messaging app surely did not take it. No real request."""

import asyncio
import os
import unittest
from unittest.mock import patch

import httpx

from channels import sending
from channels.telegram import send_telegram_message, send_telegram_typing
from channels.whatsapp import send_whatsapp_message

_CLIENT = httpx.AsyncClient


class SendingTest(unittest.TestCase):
    def _send(self, answers: list, send=send_telegram_message, *args) -> tuple[bool | None, int]:
        """What the sender says, and how many requests it made. The last answer repeats."""
        self.bodies: list[str] = []

        def app(request: httpx.Request) -> httpx.Response:
            answer = answers[min(len(self.bodies), len(answers) - 1)]
            self.bodies.append(request.content.decode())
            if isinstance(answer, Exception):
                raise answer
            return httpx.Response(answer)

        def client(**kwargs) -> httpx.AsyncClient:
            return _CLIENT(transport=httpx.MockTransport(app), **kwargs)

        env = {"TELEGRAM_BOT_TOKEN": "t", "WHATSAPP_ACCESS_TOKEN": "t", "WHATSAPP_PHONE_NUMBER_ID": "1"}
        with patch.dict(os.environ, env), patch.object(sending.httpx, "AsyncClient", client), patch.object(sending, "SEND_AGAIN_AFTER_SECONDS", (0, 0, 0)):
            return asyncio.run(send(*(args or ("55", "Are you safe right now?")))), len(self.bodies)

    def test_a_busy_or_unreachable_app_is_tried_again(self) -> None:
        for send in (send_telegram_message, send_whatsapp_message):
            for first in (429, 502, httpx.ConnectError("no"), httpx.ConnectTimeout("no")):
                with self.subTest(send=send.__name__, first=str(first)):
                    self.assertEqual(self._send([first, first, 200], send), (True, 3))
        self.assertEqual(self._send([503]), (False, 4))

    def test_a_message_the_app_may_have_taken_is_not_repeated(self) -> None:
        self.assertEqual(self._send([httpx.ReadTimeout("slow")]), (False, 1))

    def test_a_refusal_is_not_repeated(self) -> None:
        self.assertEqual(self._send([403]), (False, 1))

    def test_only_the_part_that_failed_goes_again(self) -> None:
        self.assertEqual(self._send([200, 429, 200], send_telegram_message, "55", "a" * 4000 + "b"), (True, 3))
        self.assertEqual(["aaa" in body for body in self.bodies], [True, False, False])

    def test_typing_is_never_tried_again(self) -> None:
        self.assertEqual(self._send([429], send_telegram_typing, "55")[1], 1)


if __name__ == "__main__":
    unittest.main()
