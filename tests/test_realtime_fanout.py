"""An event published on one instance reaches a socket open on another, and the rows between them
hold no chat text (docs/specs/2026-12-25-realtime-events-without-text.md)."""

import asyncio
import json
import os
import unittest
from collections.abc import Callable
from datetime import timedelta
from unittest.mock import patch

from agent.proactive.service import deliver_messages
from agent.shared.clock import utc_now
from api import chat_service
from api.models import AgentConversation
from realtime.contracts import conversation_event, user_event
from realtime.fanout import RealtimeFanout
from realtime.hub import InMemoryRealtimeHub
from security.auth import CurrentUser
from storage import (
    append_realtime_event,
    clear_omi_data,
    delete_conversation,
    delete_conversation_messages,
    delete_user_private_data,
    get_conversation,
    purge_expired_records,
    realtime_events_after,
    reset_db,
    save_conversation,
    save_setup_basics,
    schema,
)
from storage.database import ENGINE

USER_ID = "fanout-user"
USER = CurrentUser(id=USER_ID, email="a@example.com")
CHAT = "fanout-chat"
SECRET = "I smoke a pack a day"
MESSAGES = [
    {"role": "assistant", "content": "Hey, what is new?", "created_at": "2026-12-25T10:00:00+00:00"},
    {"role": "user", "content": SECRET, "created_at": "2026-12-25T10:01:00+00:00", "delivery_status": "sending", "client_id": "sent-by-phone", "reply_to": {"index": 0, "text": "Hey, what is new?"}},
    {"role": "assistant", "content": "Thanks for telling me", "created_at": "2026-12-25T10:02:00+00:00", "open_page": "privacy", "user_reaction": "\U0001f525"},
]


def _chat(chat: str = CHAT, *, temporary: bool = False) -> AgentConversation:
    save_conversation({"id": chat, "status": "active", "messages": [dict(message) for message in MESSAGES], "temporary": temporary}, USER_ID)
    return AgentConversation.model_validate(get_conversation(chat, USER_ID))


def _rows() -> list[dict]:
    return [event for _, event in realtime_events_after(0, exclude_instance="none")]


async def _until(done: Callable[[], bool]) -> None:
    for _ in range(500):
        if done():
            return
        await asyncio.sleep(0.02)


def _old_row(index: int = 1) -> dict:
    """What an instance from before this change stores: the text is in it."""
    return conversation_event(
        "message.created", CHAT, sequence=index, payload={"conversation_id": CHAT, "message_index": index, "message": dict(MESSAGES[index])}
    ).as_dict()


class _Socket:
    def __init__(self) -> None:
        self.received: list[dict] = []

    async def send_json(self, payload: dict) -> None:
        self.received.append(payload)


async def _instance(name: str) -> tuple[InMemoryRealtimeHub, RealtimeFanout, _Socket]:
    hub = InMemoryRealtimeHub(name)
    fanout = RealtimeFanout(hub)
    hub.attach_fanout(fanout)
    socket = _Socket()
    connection = await hub.register(socket, USER_ID)
    await hub.subscribe(connection, "conversation", CHAT)
    await fanout.drain()  # the first read only marks where this instance starts
    return hub, fanout, socket


async def _publish(hub: InMemoryRealtimeHub, conversation: AgentConversation, start: int = 0) -> None:
    with patch.object(chat_service, "realtime_hub", hub):
        await chat_service._publish_new_messages(conversation, start)


async def _react(hub: InMemoryRealtimeHub, conversation: AgentConversation, emoji: str | None, index: int = 0) -> None:
    with patch.object(chat_service, "realtime_hub", hub):
        await chat_service.set_user_reaction(conversation, USER, index, emoji)


class FanoutTest(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self) -> None:
        reset_db()
        self.conversation = _chat()

    async def test_an_event_from_another_instance_reaches_the_local_socket(self) -> None:
        hub_a, fanout_a, socket_a = await _instance("a")
        hub_b, fanout_b, socket_b = await _instance("b")

        await hub_a.publish(conversation_event("message.created", CHAT, sequence=2, payload={"message_index": 2}))

        self.assertEqual([event["sequence"] for event in socket_a.received], [2])
        self.assertEqual(socket_b.received, [])
        self.assertEqual(await fanout_b.drain(), 1)
        self.assertEqual([(event["type"], event["sequence"]) for event in socket_b.received], [("message.created", 2)])
        # Reading again delivers nothing twice, and A never gets its own event back.
        self.assertEqual(await fanout_b.drain(), 0)
        self.assertEqual(await fanout_a.drain(), 0)
        self.assertEqual(len(socket_a.received), 1)

    async def test_a_started_reader_delivers_the_first_event_after_it_started(self) -> None:
        """The reader marks its start when it starts, so the first event is never skipped."""
        hub_a = InMemoryRealtimeHub("a")
        hub_a.attach_fanout(RealtimeFanout(hub_a))
        hub_b = InMemoryRealtimeHub("b")
        fanout_b = RealtimeFanout(hub_b, poll_seconds=0.05)
        hub_b.attach_fanout(fanout_b)
        socket_b = _Socket()
        connection = await hub_b.register(socket_b, USER_ID)
        await hub_b.subscribe(connection, "conversation", CHAT)
        fanout_b.start()
        await _until(lambda: fanout_b._last_id is not None)

        await hub_a.publish(conversation_event("agent.typing", CHAT, payload={"active": True}))
        await _until(lambda: bool(socket_b.received))
        await fanout_b.stop()
        self.assertEqual([event["type"] for event in socket_b.received], ["agent.typing"])

    async def test_events_before_an_instance_started_are_not_replayed(self) -> None:
        append_realtime_event("old-instance", conversation_event("message.created", CHAT, sequence=1).as_dict())
        hub_b, fanout_b, socket_b = await _instance("b")
        self.assertEqual(await fanout_b.drain(), 0)
        self.assertEqual(socket_b.received, [])

    async def test_switched_off_means_no_rows(self) -> None:
        hub_a, fanout_a, socket_a = await _instance("a")
        with patch.dict(os.environ, {"REALTIME_FANOUT": "off"}):
            await hub_a.publish(conversation_event("message.created", CHAT, sequence=1))
        self.assertEqual(realtime_events_after(0, exclude_instance="none"), [])
        self.assertEqual(len(socket_a.received), 1)

    async def test_a_bad_row_is_skipped(self) -> None:
        hub_b, fanout_b, socket_b = await _instance("b")
        append_realtime_event("a", {"type": "message.created"})
        append_realtime_event("a", conversation_event("agent.typing", CHAT).as_dict())
        self.assertEqual(await fanout_b.drain(), 1)
        self.assertEqual(socket_b.received[0]["type"], "agent.typing")


class NoTextTest(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self) -> None:
        reset_db()
        save_setup_basics(USER_ID, "Asha")
        self.conversation = _chat()

    async def test_no_row_holds_anything_of_a_message(self) -> None:
        hub, _, _ = await _instance("a")
        await _publish(hub, self.conversation)
        await _react(hub, self.conversation, "\U0001f525")
        with patch("agent.proactive.service.realtime_hub", hub):
            nudge = {"role": "assistant", "content": "How did the exam go?", "created_at": "2026-12-25T11:00:00+00:00"}
            self.assertTrue(await deliver_messages(USER_ID, CHAT, expected_count=len(MESSAGES), new_messages=[nudge]))
        rows = _rows()
        self.assertEqual(len(rows), 5)
        stored = json.dumps(rows, ensure_ascii=False)
        for held in (SECRET, "Hey, what is new?", "Thanks for telling me", "How did the exam go?", "\U0001f525", "privacy", "sent-by-phone", "assistant"):
            self.assertNotIn(held, stored)

    async def test_a_row_about_a_message_makes_the_app_on_an_old_instance_fetch_it(self) -> None:
        """An instance from before this change pushes the row as it is."""
        hub, _, _ = await _instance("a")
        await _publish(hub, self.conversation, 2)
        await _react(hub, self.conversation, None)
        for row in _rows():
            self.assertEqual((row["type"], row["scope"], row["scope_id"], row["sequence"], row["version"]), ("realtime.connected", "conversation", CHAT, None, 1))

    async def test_both_instances_push_the_same_events(self) -> None:
        for temporary in (False, True):
            with self.subTest(temporary=temporary):
                reset_db()
                conversation = _chat(temporary=temporary)
                hub_a, _, socket_a = await _instance("a")
                _, fanout_b, socket_b = await _instance("b")
                await _publish(hub_a, conversation)
                await _react(hub_a, conversation, "\U0001f525")
                await _react(hub_a, conversation, None)
                await hub_a.publish(conversation_event("vibe.milestone", CHAT, payload={"milestone": "forming", "previous": "starting"}))
                await hub_a.publish(user_event("match.message", USER_ID, payload={"pair_id": "p", "message_id": 4}))
                await fanout_b.drain()
                self.assertEqual(len(socket_a.received), 7)
                # The first reaction was taken back before the other instance read it.
                socket_a.received[3]["payload"]["user_reaction"] = None
                self.assertEqual(socket_b.received, socket_a.received)

    async def test_a_reaction_reaches_the_other_instance(self) -> None:
        hub_a, _, _ = await _instance("a")
        _, fanout_b, socket_b = await _instance("b")
        for emoji in ("\U0001f525", None):
            await _react(hub_a, self.conversation, emoji)
            await fanout_b.drain()
            self.assertEqual((socket_b.received[-1]["type"], socket_b.received[-1]["payload"]["user_reaction"]), ("message.user_reaction", emoji))

    async def test_what_was_deleted_while_an_event_waited_is_not_pushed(self) -> None:
        ways = {
            "message": lambda: delete_conversation_messages(USER_ID, CHAT, [1]),
            "chat": lambda: delete_conversation(CHAT, USER_ID),
            "clear": lambda: clear_omi_data(USER_ID),
            "account": lambda: delete_user_private_data(USER_ID),
        }
        for row in ("new", "old"):
            for how, delete in ways.items():
                with self.subTest(how, row=row):
                    reset_db()
                    save_setup_basics(USER_ID, "Asha")
                    conversation = _chat()
                    hub_a, _, _ = await _instance("a")
                    _, fanout_b, socket_b = await _instance("b")
                    if row == "new":
                        await _publish(hub_a, conversation, 1)
                    else:
                        append_realtime_event("a", _old_row(1))
                        append_realtime_event("a", _old_row(2))
                    await hub_a.publish(conversation_event("agent.typing", CHAT, payload={"active": False}))
                    delete()
                    await fanout_b.drain()
                    expected = [("message.created", 2), ("agent.typing", None)] if how == "message" else [("agent.typing", None)]
                    self.assertEqual([(event["type"], event["sequence"]) for event in socket_b.received], expected)
                    self.assertNotIn(SECRET, json.dumps(socket_b.received))

    async def test_a_reaction_on_a_message_that_is_gone_is_not_pushed(self) -> None:
        hub_a, _, _ = await _instance("a")
        _, fanout_b, socket_b = await _instance("b")
        await _react(hub_a, self.conversation, "\U0001f525")
        delete_conversation_messages(USER_ID, CHAT, [0])
        self.assertEqual(await fanout_b.drain(), 0)
        self.assertEqual(socket_b.received, [])

    async def test_the_text_in_a_row_of_an_old_instance_is_never_pushed(self) -> None:
        _, fanout_b, socket_b = await _instance("b")
        row = _old_row(1)
        row["payload"]["message"]["content"] = "what an old row says"
        append_realtime_event("a", row)
        append_realtime_event("a", conversation_event("message.user_reaction", CHAT, payload={"conversation_id": CHAT, "message_index": 2, "user_reaction": "\U0001f44d"}).as_dict())
        self.assertEqual(await fanout_b.drain(), 2)
        self.assertEqual(socket_b.received[0]["payload"]["message"]["content"], SECRET)
        self.assertEqual(socket_b.received[1]["payload"]["user_reaction"], "\U0001f525")

    async def test_a_chat_is_read_only_for_its_owner_with_the_chat_open(self) -> None:
        hub_a, _, _ = await _instance("a")
        hub_b = InMemoryRealtimeHub("b")
        fanout_b = RealtimeFanout(hub_b)
        await hub_b.register(_Socket(), USER_ID)  # online, in no chat
        await fanout_b.drain()
        await _publish(hub_a, self.conversation, 2)
        with patch("storage.get_conversation", side_effect=AssertionError("read")):
            self.assertEqual(await fanout_b.drain(), 0)

        stranger = _Socket()
        await hub_b.subscribe(await hub_b.register(stranger, "someone-else"), "conversation", CHAT)
        await _publish(hub_a, self.conversation, 2)
        self.assertEqual(await fanout_b.drain(), 0)
        self.assertEqual(stranger.received, [])

    async def test_a_chat_that_cannot_be_read_does_not_stop_the_rest(self) -> None:
        hub_a, _, _ = await _instance("a")
        _, fanout_b, socket_b = await _instance("b")
        await _publish(hub_a, self.conversation, 2)
        await hub_a.publish(conversation_event("agent.typing", CHAT, payload={"active": False}))
        with patch("storage.get_conversation", side_effect=RuntimeError(SECRET)) as load, self.assertLogs("realtime.fanout", "WARNING") as logs:
            self.assertEqual(await fanout_b.drain(), 2)
        self.assertEqual([event["type"] for event in socket_b.received], ["realtime.connected", "agent.typing"])
        self.assertNotIn(SECRET, "".join(logs.output))
        self.assertEqual(load.call_count, 2)

    async def test_a_load_that_fails_once_is_tried_again(self) -> None:
        hub_a, _, _ = await _instance("a")
        _, fanout_b, socket_b = await _instance("b")
        await _publish(hub_a, self.conversation, 2)
        with patch("storage.get_conversation", side_effect=[RuntimeError("gone away"), get_conversation(CHAT, USER_ID)]):
            await fanout_b.drain()
        self.assertEqual([(event["type"], event["sequence"]) for event in socket_b.received], [("message.created", 2)])

    async def test_a_slow_socket_does_not_hold_up_the_others(self) -> None:
        """Else a push could begin long after the message was loaded, and deleted."""
        class Stuck(_Socket):
            async def send_json(self, payload: dict) -> None:
                self.received.append(payload)
                await taken.wait()

        taken, hub, sockets = asyncio.Event(), InMemoryRealtimeHub("a"), [Stuck(), Stuck()]
        for socket in sockets:
            await hub.subscribe(await hub.register(socket, USER_ID), "conversation", CHAT)
        push = asyncio.create_task(hub.publish_local(conversation_event("agent.typing", CHAT)))
        for _ in range(20):
            await asyncio.sleep(0)
        begun = [len(socket.received) for socket in sockets]
        taken.set()
        self.assertEqual((begun, await push), ([1, 1], 2))

    async def test_rows_go_after_an_hour_and_text_of_old_instances_after_a_minute(self) -> None:
        def add(event: dict, minutes: float) -> int:
            row_id = append_realtime_event("a", event)
            with ENGINE.begin() as connection:
                connection.execute(schema.realtime_events.update().where(schema.realtime_events.c.id == row_id).values(created_at=utc_now() - timedelta(minutes=minutes)))
            return row_id

        typing = conversation_event("agent.typing", CHAT, payload={"active": True}).as_dict()
        reaction = conversation_event("message.user_reaction", CHAT, payload={"message_index": 2, "user_reaction": "x"}).as_dict()
        for name in ("reader starts", "daily run"):
            with self.subTest(name):
                reset_db()
                add(typing, 61), add(_old_row(), 2), add(reaction, 2)
                kept = [add(typing, 59), add(_old_row(), 0.5)]
                if name == "daily run":
                    self.assertEqual(purge_expired_records()["realtime_events"], 3)
                else:
                    fanout = RealtimeFanout(InMemoryRealtimeHub("b"), poll_seconds=0.02)
                    fanout.start()
                    await _until(lambda: len(_rows()) == len(kept))
                    await fanout.stop()
                self.assertEqual([row_id for row_id, _ in realtime_events_after(0, exclude_instance="none")], kept)

    async def test_the_cleanup_runs_every_few_minutes_also_after_an_error(self) -> None:
        waits: list[float] = []

        async def wait(seconds: float) -> None:
            waits.append(seconds)
            if len(waits) == 3:
                raise asyncio.CancelledError

        fanout = RealtimeFanout(InMemoryRealtimeHub("b"))
        with (
            patch("realtime.fanout.asyncio.sleep", wait),
            patch("storage.purge_realtime_events", side_effect=[0, RuntimeError("down"), 0]) as purge,
            self.assertLogs("realtime.fanout", "WARNING"),
            self.assertRaises(asyncio.CancelledError),
        ):
            await fanout._cleanup_loop()
        self.assertEqual((purge.call_count, waits), (3, [300.0] * 3))

    async def test_nothing_is_pushed_inside_a_transaction(self) -> None:
        hub_a, _, _ = await _instance("a")
        hub_b, fanout_b, _ = await _instance("b")
        await _publish(hub_a, self.conversation, 2)
        pushed: list[int] = []

        async def push(_event: object) -> int:
            pushed.append(ENGINE.pool.checkedout())
            return 1

        with patch.object(hub_b, "publish_local", push):
            await fanout_b.drain()
        self.assertEqual(pushed, [0])


if __name__ == "__main__":
    unittest.main()
