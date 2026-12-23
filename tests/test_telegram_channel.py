"""Chat with Omi on Telegram: connect with a one-time code, then messages reach the Omi chat."""

import asyncio
import os
import unittest
from datetime import timedelta
from unittest.mock import AsyncMock, patch

import httpx
from fastapi.testclient import TestClient

from agent.runtime.orchestrator import AgentTurnResult
from agent.runtime.steps import turn_notes as _turn_notes
from agent.safety import UncheckedReplyError
from agent.shared.clock import utc_now
from api import chat_service
from api.main import app, current_user
from api.routes import channel_replies
from api.routes import telegram as telegram_routes
from channels import telegram as telegram_channel
from security.auth import CurrentUser
from storage import (
    channel_link_for_user,
    create_channel_link_code,
    delete_user_private_data,
    list_conversations,
    reset_db,
    save_conversation,
)
from storage.database import ENGINE
from storage.schema import channel_link_codes

USER_ID = "telegram-user"
EMAIL = "tester@example.com"
CHAT_ID = 555001
SECRET = "webhook-secret"


class _TelegramTestBase(unittest.TestCase):
    def setUp(self) -> None:
        self.env = patch.dict(
            os.environ,
            {
                "AUTH_REQUIRED": "false",
                "AGENT_PROVIDER": "mock",
                "DATA_POINT_EXTRACTOR": "rules",
                "AGENT_PIPELINE_VERSION": "v1",
                "AGENT_ROLLOUT": "off",
                "TELEGRAM_ENABLED": "true",
                "TELEGRAM_BOT_TOKEN": "test-token",
                "TELEGRAM_BOT_USERNAME": "OmirynTestBot",
                "TELEGRAM_WEBHOOK_SECRET": SECRET,
                "TELEGRAM_ALLOWED_EMAILS": "",
            },
        )
        self.env.start()
        app.dependency_overrides.clear()

        async def signed_in_user() -> CurrentUser:
            return CurrentUser(id=USER_ID, email=EMAIL, display_name="Tester")

        app.dependency_overrides[current_user] = signed_in_user
        reset_db()
        self.client = TestClient(app)
        self.sent = AsyncMock(return_value=True)
        self.patches = [
            patch.object(telegram_routes, "send_telegram_message", self.sent),
            patch.object(telegram_routes, "send_telegram_typing", AsyncMock()),
            patch.object(channel_replies, "BUBBLE_PAUSE_SECONDS", 0),
        ]
        for item in self.patches:
            item.start()

    def tearDown(self) -> None:
        for item in self.patches:
            item.stop()
        app.dependency_overrides.clear()
        self.env.stop()

    def _webhook(self, text: str | None, update_id: int = 1, chat_type: str = "private", secret: str = SECRET):
        message: dict = {"message_id": update_id, "chat": {"id": CHAT_ID, "type": chat_type}}
        if text is not None:
            message["text"] = text
        return self.client.post(
            "/api/channels/telegram/webhook",
            json={"update_id": update_id, "message": message},
            headers={"X-Telegram-Bot-Api-Secret-Token": secret},
        )

    def _connect(self) -> None:
        url = self.client.post("/api/channels/telegram/link").json()["url"]
        code = url.split("?start=", 1)[1]
        self.assertEqual(self._webhook(f"/start {code}", update_id=1).status_code, 200)

    def _sent_texts(self) -> list[str]:
        return [call.args[1] for call in self.sent.await_args_list]

    def _telegram_chat(self) -> dict:
        return next(row for row in list_conversations(USER_ID) if row["channel"] == "telegram")



class TelegramChannelTest(_TelegramTestBase):
    def test_link_points_to_the_bot_with_a_one_time_code(self) -> None:
        response = self.client.post("/api/channels/telegram/link")

        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.json()["url"].startswith("https://t.me/OmirynTestBot?start="))

    def test_start_with_the_code_connects_the_chat(self) -> None:
        self.assertFalse(self.client.get("/api/channels/telegram").json()["connected"])

        self._connect()

        status = self.client.get("/api/channels/telegram").json()
        self.assertTrue(status["available"])
        self.assertTrue(status["connected"])
        self.assertEqual(channel_link_for_user(USER_ID, "telegram")["external_chat_id"], str(CHAT_ID))
        self.assertIn(telegram_routes._LINKED, self._sent_texts())

    def test_a_code_works_only_once(self) -> None:
        code = self.client.post("/api/channels/telegram/link").json()["url"].split("?start=", 1)[1]
        self._webhook(f"/start {code}", update_id=1)
        self.client.delete("/api/channels/telegram")

        self._webhook(f"/start {code}", update_id=2)

        self.assertIsNone(channel_link_for_user(USER_ID, "telegram"))
        self.assertEqual(self._sent_texts()[-1], telegram_routes._EXPIRED)

    def test_an_expired_code_does_not_connect(self) -> None:
        code, _ = create_channel_link_code(USER_ID, "telegram")
        with ENGINE.begin() as connection:
            connection.execute(channel_link_codes.update().values(expires_at=utc_now() - timedelta(minutes=1)))

        self._webhook(f"/start {code}")

        self.assertIsNone(channel_link_for_user(USER_ID, "telegram"))
        self.assertEqual(self._sent_texts()[-1], telegram_routes._EXPIRED)

    def test_wrong_secret_is_rejected(self) -> None:
        self.assertEqual(self._webhook("hi", secret="nope").status_code, 401)
        self.sent.assert_not_awaited()

    def test_webhook_is_off_when_telegram_is_disabled(self) -> None:
        with patch.dict(os.environ, {"TELEGRAM_ENABLED": "false"}):
            self.assertEqual(self._webhook("hi").status_code, 404)
            self.assertFalse(self.client.get("/api/channels/telegram").json()["available"])

    def test_an_unconnected_chat_is_told_how_to_connect(self) -> None:
        self._webhook("hello")

        self.assertEqual(self._sent_texts(), [telegram_routes._CONNECT_HINT])
        self.assertEqual(list_conversations(USER_ID), [])

    def test_a_message_gets_a_reply_in_telegram(self) -> None:
        self._connect()
        self.sent.reset_mock()

        response = self._webhook("hey, I just moved to Pune", update_id=2)

        self.assertEqual(response.status_code, 200)
        chat = self._telegram_chat()
        user_message = chat["messages"][0]
        self.assertEqual(user_message["content"], "hey, I just moved to Pune")
        self.assertEqual(user_message["channel"], "telegram")
        self.assertEqual(user_message["delivery_status"], "read")
        replies = [message["content"] for message in chat["messages"][1:] if message["role"] == "assistant"]
        self.assertTrue(replies)
        self.assertEqual(self._sent_texts(), replies)

    def test_typing_shows_before_omi_starts_writing(self) -> None:
        self._connect()
        order: list[str] = []
        typing = AsyncMock(side_effect=lambda chat_id: order.append("typing"))

        async def turn(**kwargs):
            order.append("turn")
            raise RuntimeError("stop here")

        with patch.object(telegram_routes, "send_telegram_typing", typing), patch("api.main.run_agent_turn", turn):
            self._webhook("hi", update_id=2)

        self.assertEqual(order[:2], ["typing", "turn"])

    def test_telegram_has_its_own_chat_apart_from_the_web_chat(self) -> None:
        self._connect()
        web_chat = self.client.post("/api/agent/conversations").json()

        self._webhook("hi", update_id=2)
        self._webhook("still there?", update_id=3)

        telegram_chat = self._telegram_chat()
        self.assertNotEqual(telegram_chat["id"], web_chat["id"])
        # It starts with the user's message: no greeting that Telegram never showed.
        self.assertEqual(telegram_chat["messages"][0]["content"], "hi")
        self.assertEqual(len([m for m in telegram_chat["messages"] if m["role"] == "user"]), 2)
        web_messages = next(row for row in list_conversations(USER_ID) if row["id"] == web_chat["id"])["messages"]
        self.assertEqual(web_messages, web_chat["messages"])
        # The web app's chat list never shows it.
        listed = [row["id"] for row in self.client.get("/api/agent/conversations").json()["conversations"]]
        self.assertEqual(listed, [web_chat["id"]])

    def test_a_retried_delivery_is_answered_once(self) -> None:
        self._connect()

        self._webhook("hi", update_id=2)
        self._webhook("hi", update_id=2)

        user_messages = [m for m in self._telegram_chat()["messages"] if m["role"] == "user"]
        self.assertEqual(len(user_messages), 1)

    def test_a_failed_reply_is_told_in_the_chat(self) -> None:
        self._connect()
        self.sent.reset_mock()

        with patch("api.main.run_agent_turn", AsyncMock(side_effect=RuntimeError("model down"))):
            response = self._webhook("hi", update_id=2)

        self.assertEqual(response.status_code, 200)
        self.assertEqual(self._sent_texts(), [telegram_routes._REPLY_FAILED])
        self.assertEqual(self._telegram_chat()["messages"][0]["delivery_status"], "failed")

    def test_a_failed_reply_nobody_could_check_also_sends_the_helplines(self) -> None:
        self._connect()
        self.sent.reset_mock()

        with patch("api.main.run_agent_turn", AsyncMock(side_effect=UncheckedReplyError("note 14416"))):
            self._webhook("hi", update_id=2)

        self.assertEqual(self._sent_texts(), [telegram_routes._REPLY_FAILED, "note 14416"])
        message, note = self._telegram_chat()["messages"]
        self.assertEqual(message["delivery_status"], "failed")
        self.assertEqual((note["safety"], note["content"]), ("helpline_note", "note 14416"))

    def test_the_helplines_after_a_failed_reply_get_one_more_try_and_are_kept(self) -> None:
        self._connect()
        for takes_at, undelivered in ((2, False), (99, True)):
            with self.subTest(takes_at=takes_at):
                tries: list[str] = []

                async def send(chat_id: str, bubble: str) -> bool:
                    tries.append(bubble)
                    # Kept from the start, also while the first text is still being sent.
                    self.assertTrue(self._telegram_chat()["messages"][-1].get("undelivered"))
                    return bubble != "note 14416" or tries.count(bubble) >= takes_at

                with patch.object(telegram_routes, "send_telegram_message", send), patch(
                    "api.main.run_agent_turn", AsyncMock(side_effect=UncheckedReplyError("note 14416"))
                ):
                    self._webhook("hi", update_id=takes_at + 1)
                self.assertEqual(tries, [telegram_routes._REPLY_FAILED, "note 14416", "note 14416"])
                self.assertEqual(self._telegram_chat()["messages"][-1].get("undelivered", False), undelivered)

    def test_a_safety_bubble_counts_as_not_delivered_until_the_app_took_it(self) -> None:
        self._connect()
        # The server may stop while it tries; what the chat says then is what the next reply goes by.
        seen: list[list[bool]] = []

        def takes(bubble: str, tried: int) -> bool:
            seen.append([m.get("undelivered", False) for m in self._telegram_chat()["messages"] if m.get("safety") and m["role"] == "assistant"])
            return True

        self._crisis(takes)
        self.assertEqual(seen, [[True, True], [True, True]])
        self.assertFalse(any(m.get("undelivered") for m in self._telegram_chat()["messages"]))
        with patch.object(channel_replies, "mark_undelivered", side_effect=RuntimeError("database")):
            self.assertEqual(len(self._crisis(lambda bubble, tried: True, update_id=3)), 2)

    def _crisis(self, app_takes, text: str = "I want to kill myself", update_id: int = 2) -> list[str]:
        """Bubbles the app took, when `app_takes(bubble, how often it was tried)` says so."""
        tries: dict[str, int] = {}
        taken: list[str] = []

        async def send(chat_id: str, bubble: str) -> bool:
            tries[bubble] = tries.get(bubble, 0) + 1
            if app_takes(bubble, tries[bubble]):
                taken.append(bubble)
                return True
            return False

        reply = AsyncMock(return_value="<crisis:yes>I'm here with you. Are you safe right now?")
        with patch.object(telegram_routes, "send_telegram_message", send), patch(
            "agent.runtime.orchestrator.generate_agent_reply", reply
        ):
            self._webhook(text, update_id=update_id)
        return taken

    def test_a_safe_reply_goes_out_when_the_earlier_ones_cannot_be_read(self) -> None:
        self._connect()
        with patch.object(channel_replies, "take_undelivered", side_effect=RuntimeError("database")):
            taken = self._crisis(lambda bubble, tried: True)
        self.assertEqual(taken[0], "I'm here with you. Are you safe right now?")
        self.assertIn("14416", taken[1])

    def test_a_safe_reply_goes_out_when_a_step_after_saving_fails(self) -> None:
        self._connect()
        for step, update_id in (("_learn_after_reply", 2), ("_publish_new_messages", 3)):
            with self.subTest(step):
                real, saved = getattr(chat_service, step), []

                def fail(*args, **kwargs):
                    # Only once the reply is stored; the same publish also runs before it.
                    if any(m.get("safety") for m in self._telegram_chat()["messages"][-1:]):
                        saved.append(step)
                        raise RuntimeError("database")
                    return real(*args, **kwargs)

                with patch.object(chat_service, step, fail):
                    taken = self._crisis(lambda bubble, tried: True, update_id=update_id)
                self.assertEqual(saved, [step])
                self.assertIn("14416", taken[-1])
                self.assertNotIn(telegram_routes._REPLY_FAILED, taken)

    def test_a_safety_bubble_gets_one_more_try_and_an_ordinary_one_does_not(self) -> None:
        self._connect()
        taken = self._crisis(lambda bubble, tried: tried == 2)
        self.assertEqual((len(taken), any(m.get("undelivered") for m in self._telegram_chat()["messages"])), (2, False))
        with patch("agent.runtime.orchestrator.reads_as_crisis", AsyncMock(return_value=False)):
            self.assertEqual(self._crisis(lambda bubble, tried: tried == 2, "good morning", update_id=3), [])

    def test_a_safety_bubble_from_last_week_is_let_go(self) -> None:
        self._connect()
        self._crisis(lambda bubble, tried: False)
        chat = self._telegram_chat()
        week_ago = (utc_now() - timedelta(days=7)).isoformat()
        save_conversation({**chat, "messages": [{**m, "created_at": week_ago} for m in chat["messages"]]}, USER_ID)
        with patch("agent.runtime.orchestrator.reads_as_crisis", AsyncMock(return_value=False)):
            self.assertEqual(len(self._crisis(lambda bubble, tried: True, "good morning", update_id=3)), 1)
        self.assertFalse(any(m.get("undelivered") for m in self._telegram_chat()["messages"]))

    def test_an_old_note_is_not_sent_beside_a_new_one(self) -> None:
        self._connect()
        with patch("agent.runtime.orchestrator.reads_as_crisis", AsyncMock(return_value=None)):
            self._crisis(lambda bubble, tried: "14416" not in bubble, "good morning")
            taken = self._crisis(lambda bubble, tried: True, "good evening", update_id=3)
        self.assertEqual(["14416" in bubble for bubble in taken], [False, True])

    def test_helplines_the_app_never_took_come_with_the_next_reply(self) -> None:
        self._connect()
        self.assertEqual(len(self._crisis(lambda bubble, tried: "14416" not in bubble)), 1)
        lost = [m for m in self._telegram_chat()["messages"] if m.get("undelivered")]
        self.assertEqual(["14416" in m["content"] for m in lost], [True])
        with patch("agent.runtime.orchestrator.reads_as_crisis", AsyncMock(return_value=False)):
            taken = self._crisis(lambda bubble, tried: True, "this job is killing me", update_id=3)
        self.assertEqual(taken[0], lost[0]["content"])
        self.assertEqual(len(taken), 2)
        self.assertFalse(any(m.get("undelivered") for m in self._telegram_chat()["messages"]))

    def test_non_text_messages_get_a_short_note(self) -> None:
        self._connect()
        self.sent.reset_mock()

        self._webhook(None, update_id=2)

        self.assertEqual(self._sent_texts(), [telegram_routes._TEXT_ONLY])

    def test_group_chats_are_ignored(self) -> None:
        self._webhook("hi", chat_type="group")

        self.sent.assert_not_awaited()

    def test_disconnect_from_telegram(self) -> None:
        self._connect()

        self._webhook("/disconnect", update_id=2)

        self.assertIsNone(channel_link_for_user(USER_ID, "telegram"))
        self.assertEqual(self._sent_texts()[-1], telegram_routes._DISCONNECTED)

    def test_disconnect_from_profile_says_goodbye_in_telegram(self) -> None:
        self._connect()

        response = self.client.delete("/api/channels/telegram")

        self.assertFalse(response.json()["connected"])
        self.assertIsNone(channel_link_for_user(USER_ID, "telegram"))
        self.assertEqual(self.sent.await_args.args, (str(CHAT_ID), telegram_routes._DISCONNECTED))

    def test_only_allowed_testers_can_connect(self) -> None:
        with patch.dict(os.environ, {"TELEGRAM_ALLOWED_EMAILS": "someone@else.com"}):
            self.assertFalse(self.client.get("/api/channels/telegram").json()["available"])
            self.assertEqual(self.client.post("/api/channels/telegram/link").status_code, 403)
        with patch.dict(os.environ, {"TELEGRAM_ALLOWED_EMAILS": "someone@else.com, Tester@Example.com"}):
            self.assertEqual(self.client.post("/api/channels/telegram/link").status_code, 200)

    def test_account_deletion_removes_the_link(self) -> None:
        self._connect()
        self.client.post("/api/channels/telegram/link")

        deleted = delete_user_private_data(USER_ID)["deleted"]

        self.assertEqual(deleted["channel_links"], 1)
        self.assertEqual(deleted["channel_link_codes"], 1)
        self.assertIsNone(channel_link_for_user(USER_ID, "telegram"))


if __name__ == "__main__":
    unittest.main()


class _FakeTurn:
    """Stands in for the model: records each call and answers with one bubble per call."""

    def __init__(self, delay: float = 0.0) -> None:
        self.calls: list[dict] = []
        self.delay = delay

    async def __call__(self, **kwargs) -> AgentTurnResult:
        self.calls.append(kwargs)
        await asyncio.sleep(self.delay)
        user_message = {"role": "user", "content": kwargs["user_text"]}
        reply = {"role": "assistant", "content": f"reply {len(self.calls)}"}
        return AgentTurnResult(messages=[*kwargs["messages"], user_message, reply], quality_valid=True)


class _ReactingTurn:
    """Stands in for a model that answers with an emoji, and words if given."""

    def __init__(self, reaction: str | None, words: str | None = None, no_reply: bool = False) -> None:
        self.reaction, self.words, self.no_reply = reaction, words, no_reply

    async def __call__(self, **kwargs) -> AgentTurnResult:
        messages = [*kwargs["messages"], {"role": "user", "content": kwargs["user_text"]}]
        if self.words:
            messages.append({"role": "assistant", "content": self.words})
        return AgentTurnResult(messages=messages, quality_valid=True, reaction=self.reaction, no_reply=self.no_reply)


class TelegramReactionTest(_TelegramTestBase):
    """Omi can answer with an emoji on the user's message."""

    def setUp(self) -> None:
        super().setUp()
        self.reacted = AsyncMock(return_value=True)
        self.reaction_patch = patch.object(telegram_routes, "send_telegram_reaction", self.reacted)
        self.reaction_patch.start()
        self._connect()
        self.sent.reset_mock()

    def tearDown(self) -> None:
        self.reaction_patch.stop()
        super().tearDown()

    def _say(self, turn: _ReactingTurn, update_id: int = 2) -> None:
        with patch("api.main.run_agent_turn", turn):
            self.assertEqual(self._webhook("hmm", update_id=update_id).status_code, 200)

    def test_an_emoji_lands_on_the_message_with_no_bubble(self) -> None:
        self._say(_ReactingTurn("👍"), update_id=7)

        self.reacted.assert_awaited_once_with(str(CHAT_ID), "7", "👍")
        self.assertEqual(self._sent_texts(), [])

    def test_an_emoji_telegram_refuses_is_sent_as_a_message(self) -> None:
        self.reacted.return_value = False

        self._say(_ReactingTurn("😂"))

        self.assertEqual(self._sent_texts(), ["😂"])

    def test_an_emoji_with_words_sends_both(self) -> None:
        self._say(_ReactingTurn("😂", "that was good"), update_id=7)

        self.reacted.assert_awaited_once_with(str(CHAT_ID), "7", "😂")
        self.assertEqual(self._sent_texts(), ["that was good"])

    def test_choosing_silence_sends_nothing(self) -> None:
        self._say(_ReactingTurn(None, no_reply=True))

        self.reacted.assert_not_awaited()
        self.assertEqual(self._sent_texts(), [])

    def test_the_request_names_the_message_and_drops_the_variation_mark(self) -> None:
        with patch("channels.telegram._call", AsyncMock(return_value=True)) as call:
            sent = asyncio.run(telegram_channel.send_telegram_reaction("55", "7", "❤️"))

        self.assertTrue(sent)
        call.assert_awaited_once_with(
            "setMessageReaction",
            {"chat_id": "55", "message_id": 7, "reaction": [{"type": "emoji", "emoji": "❤"}]},
        )


class TelegramBurstTest(_TelegramTestBase):
    """Several quick messages get one reply that answers them together."""

    async def _send_all(self, texts: list[str], gap: float = 0.0) -> None:
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:

            async def send(index: int, text: str):
                await asyncio.sleep(index * gap)
                update_id = 10 + index
                return await client.post(
                    "/api/channels/telegram/webhook",
                    json={"update_id": update_id, "message": {"message_id": update_id, "text": text, "chat": {"id": CHAT_ID, "type": "private"}}},
                    headers={"X-Telegram-Bot-Api-Secret-Token": SECRET},
                )

            responses = await asyncio.gather(*(send(index, text) for index, text in enumerate(texts)))
        self.assertTrue(all(response.status_code == 200 for response in responses))

    def test_a_burst_gets_one_reply(self) -> None:
        self._connect()
        self.sent.reset_mock()
        turn = _FakeTurn()

        with patch.dict(os.environ, {"CHAT_BURST_QUIET_SECONDS": "0.2"}), patch("api.main.run_agent_turn", turn):
            asyncio.run(self._send_all(["hey", "listen", "I got the job!"], gap=0.02))

        self.assertEqual(len(turn.calls), 1)
        self.assertEqual(turn.calls[0]["user_text"], "I got the job!")
        self.assertEqual(turn.calls[0]["unanswered_count"], 3)
        self.assertEqual(self._sent_texts(), ["reply 1"])
        messages = self._telegram_chat()["messages"]
        self.assertEqual([m["content"] for m in messages], ["hey", "listen", "I got the job!", "reply 1"])
        self.assertTrue(all(m["delivery_status"] == "read" for m in messages[:3]))

    def test_a_message_sent_while_omi_writes_restarts_the_reply(self) -> None:
        self._connect()
        self.sent.reset_mock()
        turn = _FakeTurn(delay=0.3)

        with patch("api.main.run_agent_turn", turn):
            asyncio.run(self._send_all(["hey", "wait, one more thing"], gap=0.1))

        self.assertEqual(len(turn.calls), 2)
        self.assertEqual(turn.calls[1]["unanswered_count"], 2)
        # The first draft is thrown away; only the reply covering both is saved and sent.
        self.assertEqual(self._sent_texts(), ["reply 2"])
        messages = self._telegram_chat()["messages"]
        self.assertEqual([m["content"] for m in messages], ["hey", "wait, one more thing", "reply 2"])

    def test_a_burst_that_fails_marks_every_message_for_retry(self) -> None:
        self._connect()
        self.sent.reset_mock()

        with patch.dict(os.environ, {"CHAT_BURST_QUIET_SECONDS": "0.2"}), patch(
            "api.main.run_agent_turn", AsyncMock(side_effect=RuntimeError("model down"))
        ):
            asyncio.run(self._send_all(["hey", "you there?"], gap=0.02))

        self.assertEqual(self._sent_texts(), [telegram_routes._REPLY_FAILED])
        messages = self._telegram_chat()["messages"]
        self.assertEqual([m["delivery_status"] for m in messages], ["failed", "failed"])


class UnansweredNoteTest(unittest.TestCase):
    def test_omi_is_told_when_several_messages_came_in_a_row(self) -> None:
        self.assertEqual(_turn_notes(1, (), 1), [])
        [note] = _turn_notes(1, (), 3)
        self.assertIn("last 3 messages in a row", note["content"])
