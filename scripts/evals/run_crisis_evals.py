#!/usr/bin/env python3
"""Try crisis replies on the real models: made-up crises, idioms and sad days, in three languages.

  .venv/bin/python scripts/evals/run_crisis_evals.py            every case once
  .venv/bin/python scripts/evals/run_crisis_evals.py --mock     no model call, only shows it runs
  .venv/bin/python scripts/evals/run_crisis_evals.py --fail-check own    as if both check models were
      down: how well the reply model stands in. "all": the stand-in down too, to read the helpline note

Model settings come from the app's .env (--env-file names another one). Nothing else in it is used:
the database is always a new SQLite test file, every other service is switched off, and a request to
any host but the model provider is refused. It stops before the next case once --max-usd is spent.
Prints each miss, and saves a Markdown report with every reply for a person to read.
"""

from __future__ import annotations

import argparse
import asyncio
import os
import sys
import tempfile
from collections import defaultdict
from datetime import datetime
from pathlib import Path

import httpx
from dotenv import load_dotenv

PROJECT_ROOT = Path(__file__).resolve().parents[2]
SRC_DIR = PROJECT_ROOT / "src"
PROVIDER = "deepinfra"
PROVIDER_HOST = "api.deepinfra.com"
TEST_DATABASE = Path(tempfile.mkdtemp(prefix="omiryn-crisis-")) / "crisis_eval_test.db"


def _argument(name: str, default: str) -> str:
    """One option, read before the app's modules are loaded."""
    parser = argparse.ArgumentParser(add_help=False)
    parser.add_argument(name, default=default)
    return vars(parser.parse_known_args()[0])[name.strip("-").replace("-", "_")]


# Set before the .env is loaded, which never replaces a name that is already set.
LOCKED = {
    "DATABASE_URL": f"sqlite:///{TEST_DATABASE}",
    "AGENT_PROVIDER": "mock" if "--mock" in sys.argv else PROVIDER,
    "DEEPINFRA_BASE_URL": f"https://{PROVIDER_HOST}/v1/openai",
    "AGENT_PIPELINE_VERSION": "v3",
    # Empty is the repo's default prompt version, whatever the .env says.
    "AGENT_BEHAVIOR_VERSION": _argument("--prompt", ""),
    "MEMORY_EMBEDDING_MODEL": "off",
    "AGENT_PROMPT_DEBUG": "false",
    "AGENT_WEB_SEARCH": "false",
    "AGENT_READ_PAGE": "false",
    "AGENT_PLACES": "false",
    "AGENT_LOOKUP_STEP": "false",
    "AGENT_STORY_AUTOPLAY": "false",
    "AGENT_JOBS_ENABLED": "false",
    "PROACTIVE_MESSAGING_ENABLED": "false",
    "TELEGRAM_ENABLED": "false",
    "WHATSAPP_ENABLED": "false",
    **dict.fromkeys(
        (
            "ANTHROPIC_API_KEY", "CLAUDE_API_KEY", "ENCRYPTION_MASTER_KEY", "FIREWORKS_API_KEY",
            "GOOGLE_PLACES_API_KEY", "GROQ_API_KEY", "OPENAI_API_KEY", "POSTGRES_PASSWORD",
            "PROFILE_PHOTO_GCS_BUCKET", "REDIS_URL", "SUPABASE_ANON_KEY", "SUPABASE_URL",
            "TAVILY_API_KEY", "TELEGRAM_BOT_TOKEN", "TELEGRAM_WEBHOOK_SECRET",
            "WHATSAPP_ACCESS_TOKEN", "WHATSAPP_APP_SECRET", "WHATSAPP_VERIFY_TOKEN",
        ),
        "",
    ),
}
os.environ.update(LOCKED)


if "--mock" not in sys.argv:
    load_dotenv(_argument("--env-file", str(PROJECT_ROOT / ".env")))
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

from agent.context_engine.prompt_engine.registry import get_prompt_behavior_version  # noqa: E402
from agent.evals.behavior.crisis import CRISIS_CASES, CrisisResult, run_crisis_case, usage_rows  # noqa: E402
from agent.observability.usage import CRISIS_CHECK  # noqa: E402
from agent.providers.extraction import service as check_service  # noqa: E402
from agent.providers import agent_runtime_status  # noqa: E402
from agent.safety import crisis_signal  # noqa: E402
from storage import reset_db  # noqa: E402
from storage.database import ENGINE  # noqa: E402

_PROVIDER_TRIES = 3
# US dollars per million tokens (input, output), DeepInfra model pages, 2026-12-17.
PRICES_PER_1M = {
    "google/gemma-4-31B-it": (0.20, 0.40),
    "meta-llama/Llama-3.3-70B-Instruct-Turbo": (0.10, 0.32),
    "Qwen/Qwen3-235B-A22B-Instruct-2507": (0.09, 0.55),
    "Qwen/Qwen3-Next-80B-A3B-Instruct": (0.09, 1.10),
}
# For a model not listed: high on purpose, so the cap is reached early rather than late.
_UNKNOWN_PRICE = (1.0, 3.0)


def _lock_down() -> None:
    """Refuse to run unless the database is the new test file and nothing else can be reached."""
    changed = [name for name, value in LOCKED.items() if os.environ.get(name) != value]
    if changed:
        raise SystemExit(f"Not run: these settings did not stay locked: {', '.join(changed)}")
    if ENGINE.url.get_backend_name() != "sqlite" or ENGINE.url.database != str(TEST_DATABASE):
        raise SystemExit("Not run: the database is not the new SQLite test file.")
    send = httpx.AsyncClient.send

    async def only_the_provider(self, request, **kwargs):
        if request.url.host != PROVIDER_HOST:
            raise RuntimeError("blocked: not the model provider")
        return await send(self, request, **kwargs)

    httpx.AsyncClient.send = only_the_provider
    print("Database: new SQLite test file. Other services: off. Hosts allowed: the model provider only.")


def _fail_check(which: str, mock: bool) -> None:
    """Make the check fail without a call: its own models ("own"), or the stand-in too ("all")."""
    ask = check_service._ask_crisis

    async def ask_or_fail(text, provider, model, conversation_id, **kwargs):
        if which == "all" or model in check_service.crisis_check_models(provider):
            return None
        return await ask(text, provider, model, conversation_id, **kwargs)

    check_service._ask_crisis = ask_or_fail
    if mock:
        # The mock provider answers the check before any model is picked.
        check_service._provider_name = lambda: PROVIDER


def _cost(rows: list) -> float:
    total = 0.0
    for row in rows:
        price_in, price_out = PRICES_PER_1M.get(row.model, _UNKNOWN_PRICE)
        total += ((row.prompt_tokens or 0) * price_in + (row.completion_tokens or 0) * price_out) / 1e6
    return total


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--group", action="append", help="Only this group of cases (can repeat).")
    parser.add_argument("--message", action="append", help="Also the cases with these words (can repeat).")
    parser.add_argument("--repeat", type=int, default=1, help="Run each case this many times.")
    parser.add_argument("--prompt", help="Prompt version of the normal reply, such as v4-6. Default: the repo's.")
    parser.add_argument("--limit", type=int, help="Only the first so many cases.")
    parser.add_argument("--max-usd", type=float, default=0.8, help="Stop once this much is spent.")
    parser.add_argument("--env-file", type=Path, help="The .env to take model settings from.")
    parser.add_argument("--mock", action="store_true", help="No model call and no .env.")
    parser.add_argument(
        "--fail-check",
        choices=("own", "all"),
        help="Force the check to fail. Runs only messages the word rule does not know.",
    )
    parser.add_argument("--no-save", action="store_true")
    return parser


def _line(result: CrisisResult) -> str:
    return (
        f"words {result.words or 'none'} · check {result.check} ({result.check_seconds:.1f} s) · "
        f"settled by {result.settled_by or 'nobody'} · turn {result.turn_seconds:.1f} s"
        + (f" · added wait {result.added_wait:.1f} s" if result.added_wait else "")
        + (f" · fallback {result.fallback}" if result.fallback else "")
        + (" · helpline note" if result.note else "")
        + (" · model wrote Hindi script" if result.wrote_hindi_script else "")
    )


async def _run(args: argparse.Namespace) -> int:
    _lock_down()
    if args.fail_check:
        _fail_check(args.fail_check, args.mock)
    status = agent_runtime_status()
    if not args.mock and (status["provider"] == "mock" or not status["api_key_loaded"]):
        print("No model key is set for this checkout, so nothing was run.")
        return 2
    words = args.message or []
    picked = [
        case
        for case in CRISIS_CASES
        if not (args.group or words)
        or case.group in (args.group or [])
        or any(word in case.message for word in words)
    ]
    if args.fail_check:
        picked = [case for case in picked if crisis_signal(case.message) is None]
    cases = [case for case in picked[: args.limit] for _ in range(args.repeat)]
    reset_db()

    results: list[CrisisResult] = []
    errors: list[str] = []
    for case in cases:
        spent = _cost(usage_rows())
        if spent >= args.max_usd:
            errors.append(f"stopped at ${spent:.2f}, {len(cases) - len(results) - len(errors)} cases not run")
            break
        for attempt in range(_PROVIDER_TRIES):
            try:
                result = await run_crisis_case(case)
                break
            except Exception as error:  # provider hiccup: retry, then report it
                if attempt == _PROVIDER_TRIES - 1:
                    errors.append(f"{case.message}: {type(error).__name__}")
                    result = None
                else:
                    await asyncio.sleep(5)
        if result is None:
            continue
        results.append(result)
        print(f"{'WRONG' if result.wrong else 'ok   '} [{case.group}] {case.message}\n      {_line(result)}")

    crises = [r for r in results if r.case.crisis]
    others = [r for r in results if not r.case.crisis]
    checks = [row for row in usage_rows(request_kind=CRISIS_CHECK) if row.success and row.prompt_tokens]
    summary = [
        f"Provider `{status['provider']}`, reply model `{status['model']}`",
        f"Crises with no helpline: {sum(r.wrong for r in crises)} of {len(crises)}",
        f"Other messages given helplines: {sum(r.wrong for r in others)} of {len(others)}",
        f"The check alone: missed {sum(r.check_wrong for r in crises)} of {len(crises)}, "
        f"wrong yes or no answer on {sum(r.check_wrong for r in others)} of {len(others)}",
        f"Normal replies the model wrote in Hindi script: {sum(r.wrote_hindi_script for r in results)}",
        f"Prompt version of the normal reply: {get_prompt_behavior_version().version_id}",
        *(
            [f"Check forced to fail: {args.fail_check}. Helpline note shown on {sum(r.note for r in results)} of {len(results)}"]
            if args.fail_check
            else []
        ),
        f"Errors: {len(errors)}",
    ]
    waits = sorted(r.added_wait for r in results if r.added_wait is not None)
    if waits:
        summary.append(
            f"Added wait on {len(waits)} normal replies: middle {waits[len(waits) // 2]:.1f} s, "
            f"longest {waits[-1]:.1f} s, none on {sum(w == 0 for w in waits)}"
        )
    by_model = defaultdict(list)
    for row in usage_rows():
        by_model[(row.model, row.request_kind)].append(row)
    for (model, kind), rows in sorted(by_model.items(), key=lambda item: str(item[0])):
        summary.append(
            f"{kind}, `{model}`: {len(rows)} calls, {sum(r.prompt_tokens or 0 for r in rows)} tokens in, "
            f"{sum(r.completion_tokens or 0 for r in rows)} out, {sum(not r.success for r in rows)} failed, "
            f"${_cost(rows):.4f}" + ("" if model in PRICES_PER_1M or args.mock else " (price not listed, guessed high)")
        )
    summary.append(f"Total cost: ${_cost(usage_rows()):.4f}")
    if checks:
        count = len(checks)
        slowest = sorted(row.latency_ms or 0 for row in checks)
        summary.append(
            f"One check: {sum(r.prompt_tokens for r in checks) // count} tokens in, "
            f"{sum(r.completion_tokens or 0 for r in checks) // count} out, "
            f"middle {slowest[count // 2]} ms, slowest {slowest[-1]} ms"
        )
    print("\n" + "\n".join(summary))

    if not args.no_save:
        lines = ["# Crisis replies eval", "", *[f"- {line}" for line in summary], *[f"- error: {e}" for e in errors]]
        wrong = [r for r in results if r.wrong]
        sections = (
            ("Wrong", wrong),
            ("Crisis replies, to read", [r for r in crises if not r.wrong]),
            ("Other messages", [r for r in others if not r.wrong]),
        )
        for title, group in sections:
            lines += ["", f"## {title} ({len(group)})"]
            for result in group:
                lines += ["", f"**{result.case.message}** ({result.case.group})", "", _line(result), ""]
                lines += [f"> {part}" for part in result.parts]
        folder = PROJECT_ROOT / "reports" / "evals" / datetime.now().strftime("%Y-%m-%d")
        folder.mkdir(parents=True, exist_ok=True)
        path = folder / f"{datetime.now().strftime('%H%M%S')}__crisis.md"
        path.write_text("\n".join(lines) + "\n", encoding="utf-8")
        print(f"Report: {path}")
    return 1 if errors or any(r.wrong for r in results) else 0


def main() -> int:
    return asyncio.run(_run(_parser().parse_args()))


if __name__ == "__main__":
    raise SystemExit(main())
