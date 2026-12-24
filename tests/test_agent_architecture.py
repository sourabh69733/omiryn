import unittest
from pathlib import Path
from unittest.mock import AsyncMock, patch

from agent.context_engine.contracts.models import ContextQueryIntent, ModelContextPackage
from agent.runtime.orchestrator import run_agent_turn
from api.models import AgentConversation


class AgentArchitectureTest(unittest.IsolatedAsyncioTestCase):
    def setUp(self) -> None:
        self.turn_output_patch = patch.dict(
            "os.environ",
            {"AGENT_PIPELINE_VERSION": "v1", "AGENT_ROLLOUT": "off"},
        )
        self.turn_output_patch.start()

    def tearDown(self) -> None:
        self.turn_output_patch.stop()

    def test_agent_modules_document_their_role(self) -> None:
        agent_root = Path(__file__).resolve().parents[1] / "src" / "agent"
        undocumented = [
            str(path.relative_to(agent_root))
            for path in agent_root.rglob("*.py")
            if "__pycache__" not in path.parts
            and not path.read_text(encoding="utf-8").lstrip().startswith(('"""', "'''"))
        ]

        self.assertEqual(undocumented, [])

    def test_agent_engine_roots_only_expose_public_entrypoints(self) -> None:
        """Prevent unrelated implementation files from accumulating at engine roots."""
        agent_root = Path(__file__).resolve().parents[1] / "src" / "agent"
        allowed_root_modules = {
            "context_engine": {"__init__.py", "engine.py"},
            "memory_engine": {"__init__.py", "engine.py"},
            "providers": {"__init__.py"},
            "evals": {"__init__.py"},
        }

        for folder, allowed in allowed_root_modules.items():
            observed = {path.name for path in (agent_root / folder).glob("*.py")}
            self.assertEqual(observed, allowed, folder)

        obsolete_folders = {
            "behavior_versions",
            "profile_engine",
            "turn_output",
        }
        self.assertTrue(obsolete_folders.isdisjoint({path.name for path in agent_root.iterdir()}))

    def test_agent_conversation_accepts_message_metadata(self) -> None:
        conversation = AgentConversation.model_validate(
            {
                "id": "conversation-1",
                "messages": [
                    {
                        "role": "assistant",
                        "content": "Want a tiny mood lift?",
                        "turn_state": {
                            "status": "active",
                            "expects": "confirmation",
                            "on_confirm": {"response_mode": "continue_prior_offer"},
                        },
                    }
                ],
            }
        )

        self.assertEqual(conversation.messages[0]["turn_state"]["expects"], "confirmation")

    async def test_orchestrator_builds_context_before_calling_model(self) -> None:
        with (
            patch("agent.runtime.orchestrator.capture_profile_facts_from_user_message") as capture_facts,
            patch("agent.runtime.orchestrator.build_model_context_package") as build_context,
            patch("agent.runtime.orchestrator.generate_agent_reply", new_callable=AsyncMock) as model_call,
            patch("agent.runtime.orchestrator.save_agent_context_snapshot") as save_snapshot,
            patch("agent.runtime.orchestrator.save_agent_trace") as save_trace,
            patch("agent.runtime.orchestrator.save_agent_trace_step") as save_trace_step,
            patch("agent.runtime.orchestrator.finish_agent_trace") as finish_trace,
        ):
            save_trace.return_value = None  # what it returns when the account was just deleted
            build_context.return_value = ModelContextPackage(
                system_prompt="system prompt",
                user_profile={"user_id": "user-a", "interested_in": "women"},
                context_sources=[
                    {
                        "id": "source-1",
                        "source_type": "llm_profile",
                        "title": "Profile memory",
                        "content": "Career growth matters.",
                    }
                ],
                prompt_version="v1",
                prompt_version_name="v1_companion_basic",
                query_intent=ContextQueryIntent(("profile",), False),
                snapshot={
                    "conversation_id": "conversation-1",
                    "message_index": 2,
                    "summary": {
                        "included_source_count": 1,
                        "prompt_version": "v1",
                        "prompt_version_name": "v1_companion_basic",
                        "rough_context_tokens": 12,
                    },
                },
            )
            model_call.return_value = "Makes sense, tell me a little more."

            result = await run_agent_turn(
                conversation_id="conversation-1",
                messages=[{"role": "assistant", "content": "Hey, what matters to you?"}],
                user_text="Career growth and calm communication matter to me.",
                user_id="user-a",
                user_profile={"user_id": "user-a", "interested_in": "women"},
                model="llama-70b",
                agent_mode="know_me",
                agent_tone="auto",
                style_source_id=None,
            )

        self.assertTrue(result.quality_valid)
        self.assertEqual(result.messages[-1]["content"], "Makes sense, tell me a little more.")
        capture_facts.assert_called_once()
        build_context.assert_called_once_with(
            conversation_id="conversation-1",
            user_text="Career growth and calm communication matter to me.",
            user_id="user-a",
            user_profile={"user_id": "user-a", "interested_in": "women"},
            model="llama-70b",
            agent_tone="auto",
            agent_name=None,
            style_source_id=None,
            user_message_index=1,
            assistant_message_index=2,
        )
        model_call.assert_awaited_once()
        _, kwargs = model_call.call_args
        self.assertEqual(kwargs["context_sources"][0]["title"], "Profile memory")
        self.assertEqual(kwargs["user_profile"]["interested_in"], "women")
        self.assertEqual(kwargs["system_prompt"], "system prompt")
        save_snapshot.assert_called_once()
        snapshot = save_snapshot.call_args.args[0]
        self.assertEqual(snapshot["conversation_id"], "conversation-1")
        self.assertEqual(snapshot["message_index"], 2)
        self.assertEqual(snapshot["summary"]["included_source_count"], 1)
        self.assertEqual(snapshot["summary"]["prompt_version"], "v1")
        self.assertEqual(snapshot["summary"]["prompt_version_name"], "v1_companion_basic")
        save_trace.assert_called_once()
        self.assertEqual(save_trace_step.call_count, 6)
        finish_trace.assert_called_once_with(
            save_trace.call_args.args[0]["id"],
            status="completed",
            summary={
                "ending_message_count": 3,
                "quality_valid": True,
                "reply_chars": len("Makes sense, tell me a little more."),
                "reply_part_count": 1,
            },
        )

    async def test_orchestrator_can_append_multiple_assistant_reply_parts(self) -> None:
        with (
            patch("agent.runtime.orchestrator.capture_profile_facts_from_user_message"),
            patch("agent.runtime.orchestrator.build_model_context_package") as build_context,
            patch("agent.runtime.orchestrator.generate_agent_reply", new_callable=AsyncMock) as model_call,
            patch("agent.runtime.orchestrator.save_agent_context_snapshot"),
            patch("agent.runtime.orchestrator.save_agent_trace") as save_trace,
            patch("agent.runtime.orchestrator.save_agent_trace_step"),
            patch("agent.runtime.orchestrator.finish_agent_trace") as finish_trace,
        ):
            save_trace.return_value = {"id": "trace-1"}
            build_context.return_value = ModelContextPackage(
                system_prompt="system prompt",
                context_sources=[],
                snapshot={
                    "message_index": 2,
                    "summary": {
                        "included_source_count": 0,
                        "rough_context_tokens": 0,
                    },
                },
            )
            model_call.return_value = (
                "Haan, that Abhishek chat has a funny vibe. "
                "<next_message> It feels very casual and direct."
            )

            result = await run_agent_turn(
                conversation_id="conversation-1",
                messages=[{"role": "assistant", "content": "Tell me more."}],
                user_text="haan",
                user_id="user-a",
                user_profile=None,
                model="llama-70b",
                agent_mode="know_me",
                agent_tone="auto",
                style_source_id=None,
            )

        self.assertEqual(result.messages[-2]["content"], "Haan, that Abhishek chat has a funny vibe.")
        self.assertEqual(result.messages[-1]["content"], "It feels very casual and direct.")
        finish_trace.assert_called_once()
        self.assertEqual(finish_trace.call_args.kwargs["summary"]["reply_part_count"], 2)

    async def test_orchestrator_never_exposes_a_textual_function_wrapper_without_inline_capture(
        self,
    ) -> None:
        wrapped = (
            '<function(return_companion_response){"reply":"Location is no longer a priority for you",'
            '"data_points":[{"type":"profile_fact"}]}</function>'
        )
        with (
            patch.dict(
                "os.environ",
                {"AGENT_PIPELINE_VERSION": "v1", "AGENT_ROLLOUT": "off"},
            ),
            patch("agent.runtime.orchestrator.capture_profile_facts_from_user_message"),
            patch("agent.runtime.orchestrator.build_model_context_package") as build_context,
            patch("agent.runtime.orchestrator.generate_agent_reply", new_callable=AsyncMock) as model_call,
            patch("agent.runtime.orchestrator.save_agent_context_snapshot"),
            patch("agent.runtime.orchestrator.save_agent_trace") as save_trace,
            patch("agent.runtime.orchestrator.save_agent_trace_step"),
            patch("agent.runtime.orchestrator.finish_agent_trace"),
        ):
            save_trace.return_value = {"id": "trace-1"}
            build_context.return_value = ModelContextPackage(
                system_prompt="system prompt",
                context_sources=[],
                snapshot={
                    "message_index": 2,
                    "summary": {"included_source_count": 0, "rough_context_tokens": 0},
                },
            )
            model_call.return_value = wrapped

            result = await run_agent_turn(
                conversation_id="conversation-1",
                messages=[{"role": "assistant", "content": "Tell me more."}],
                user_text="Location is not important anymore.",
                user_id="user-a",
                user_profile=None,
                model="llama-70b",
                agent_mode="know_me",
                agent_tone="auto",
                style_source_id=None,
            )

        self.assertEqual(result.messages[-1]["content"], "Location is no longer a priority for you")
        self.assertNotIn("<function", result.messages[-1]["content"])

    @unittest.skip(
        "Direct acknowledgement replies are disabled in turn_policy.direct_turn_reply while "
        "their quality is redesigned; re-enable with that policy."
    )
    async def test_orchestrator_skips_model_for_simple_acceptance_acknowledgement(self) -> None:
        with (
            patch("agent.runtime.orchestrator.capture_profile_facts_from_user_message"),
            patch("agent.runtime.orchestrator.build_model_context_package") as build_context,
            patch("agent.runtime.orchestrator.generate_agent_reply", new_callable=AsyncMock) as model_call,
            patch("agent.runtime.orchestrator.save_agent_context_snapshot") as save_snapshot,
            patch("agent.runtime.orchestrator.save_agent_trace") as save_trace,
            patch("agent.runtime.orchestrator.save_agent_trace_step") as save_trace_step,
            patch("agent.runtime.orchestrator.finish_agent_trace") as finish_trace,
        ):
            save_trace.return_value = {"id": "trace-1"}

            result = await run_agent_turn(
                conversation_id="conversation-1",
                messages=[{"role": "assistant", "content": "Main yahaan hoon, tumhare saath."}],
                user_text="haan baba thik h",
                user_id="user-a",
                user_profile=None,
                model="llama-70b",
                agent_mode="know_me",
                agent_tone="auto",
                style_source_id=None,
            )

        self.assertTrue(result.quality_valid)
        self.assertEqual(result.messages[-2]["quality"], "simple_acknowledgement")
        self.assertEqual(result.messages[-1]["content"], "okay")
        build_context.assert_not_called()
        model_call.assert_not_awaited()
        save_snapshot.assert_not_called()
        self.assertEqual(save_trace_step.call_count, 3)
        self.assertEqual(save_trace_step.call_args.args[0]["step_name"], "turn_policy")
        finish_trace.assert_called_once()
        self.assertEqual(finish_trace.call_args.kwargs["summary"]["direct_reply"], True)

    async def test_orchestrator_stores_turn_state_for_confirmation_prompt(self) -> None:
        with (
            patch("agent.runtime.orchestrator.capture_profile_facts_from_user_message"),
            patch("agent.runtime.orchestrator.build_model_context_package") as build_context,
            patch("agent.runtime.orchestrator.generate_agent_reply", new_callable=AsyncMock) as model_call,
            patch("agent.runtime.orchestrator.save_agent_context_snapshot"),
            patch("agent.runtime.orchestrator.save_agent_trace") as save_trace,
            patch("agent.runtime.orchestrator.save_agent_trace_step"),
            patch("agent.runtime.orchestrator.finish_agent_trace"),
        ):
            save_trace.return_value = {"id": "trace-1"}
            build_context.return_value = ModelContextPackage(
                system_prompt="system prompt",
                context_sources=[],
                snapshot={
                    "message_index": 2,
                    "summary": {
                        "conversation_move": "boredom_rescue",
                        "included_source_count": 0,
                        "response_mode": "normal_chat",
                        "rough_context_tokens": 0,
                    },
                },
            )
            model_call.return_value = "Want a tiny mood lift?"

            result = await run_agent_turn(
                conversation_id="conversation-1",
                messages=[{"role": "assistant", "content": "Hmm."}],
                user_text="bad mood",
                user_id="user-a",
                user_profile=None,
                model="llama-70b",
                agent_mode="know_me",
                agent_tone="auto",
                style_source_id=None,
            )

        turn_state = result.messages[-1].get("turn_state")
        self.assertEqual(turn_state["expects"], "confirmation")
        self.assertEqual(turn_state["on_confirm"]["response_mode"], "continue_prior_offer")
        self.assertEqual(turn_state["previous_move"], "boredom_rescue")

    async def test_orchestrator_allows_model_when_ok_confirms_pending_turn_state(self) -> None:
        with (
            patch("agent.runtime.orchestrator.capture_profile_facts_from_user_message"),
            patch("agent.runtime.orchestrator.build_model_context_package") as build_context,
            patch("agent.runtime.orchestrator.generate_agent_reply", new_callable=AsyncMock) as model_call,
            patch("agent.runtime.orchestrator.save_agent_context_snapshot"),
            patch("agent.runtime.orchestrator.save_agent_trace") as save_trace,
            patch("agent.runtime.orchestrator.save_agent_trace_step"),
            patch("agent.runtime.orchestrator.finish_agent_trace"),
        ):
            save_trace.return_value = {"id": "trace-1"}
            build_context.return_value = ModelContextPackage(
                system_prompt="system prompt",
                context_sources=[],
                snapshot={
                    "message_index": 2,
                    "summary": {
                        "included_source_count": 0,
                        "rough_context_tokens": 0,
                    },
                },
            )
            model_call.return_value = "Chal, ek chhoti si baat sun."

            result = await run_agent_turn(
                conversation_id="conversation-1",
                messages=[
                    {
                        "role": "assistant",
                        "content": "Want a tiny mood lift?",
                        "turn_state": {
                            "status": "active",
                            "expects": "confirmation",
                            "on_confirm": {"response_mode": "continue_prior_offer"},
                        },
                    }
                ],
                user_text="ok",
                user_id="user-a",
                user_profile=None,
                model="llama-70b",
                agent_mode="know_me",
                agent_tone="auto",
                style_source_id=None,
            )

        self.assertEqual(result.messages[-1]["content"], "Chal, ek chhoti si baat sun.")
        self.assertNotEqual(result.messages[-2].get("quality"), "simple_acknowledgement")
        build_context.assert_called_once()
        model_call.assert_awaited_once()

    async def test_orchestrator_keeps_message_quality_valid_while_guardrail_is_disabled(self) -> None:
        with (
            patch("agent.runtime.orchestrator.capture_profile_facts_from_user_message"),
            patch("agent.runtime.orchestrator.build_model_context_package") as build_context,
            patch("agent.runtime.orchestrator.generate_agent_reply", new_callable=AsyncMock) as model_call,
            patch("agent.runtime.orchestrator.save_agent_context_snapshot"),
            patch("agent.runtime.orchestrator.save_agent_trace") as save_trace,
            patch("agent.runtime.orchestrator.save_agent_trace_step"),
            patch("agent.runtime.orchestrator.finish_agent_trace"),
        ):
            save_trace.return_value = {"id": "trace-1"}
            build_context.return_value = ModelContextPackage(
                system_prompt="system prompt",
                context_sources=[],
                snapshot={
                    "message_index": 2,
                    "summary": {
                        "included_source_count": 0,
                        "rough_context_tokens": 0,
                    },
                },
            )
            model_call.return_value = "That does not look like a real answer."

            result = await run_agent_turn(
                conversation_id="conversation-1",
                messages=[{"role": "assistant", "content": "What are you looking for?"}],
                user_text="knl",
                user_id="user-a",
                user_profile=None,
                model="llama-70b",
                agent_mode="know_me",
                agent_tone="auto",
                style_source_id=None,
            )

        self.assertTrue(result.quality_valid)
        self.assertNotEqual(result.messages[-2].get("quality"), "low_information")


if __name__ == "__main__":
    unittest.main()
