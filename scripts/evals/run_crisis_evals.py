#!/usr/bin/env python3
"""Try crisis replies on the real models: made-up crises, idioms and sad days, in three languages.

  .venv/bin/python scripts/evals/run_crisis_evals.py            every case once
  .venv/bin/python scripts/evals/run_crisis_evals.py --mock     no model call, only shows it runs

Uses the app's own settings and a separate SQLite test database. It stops before the next case once
--max-tokens is used, which keeps the spend far under $1. Prints each miss with the reply, and saves
a Markdown report with every crisis reply for a person to read.
"""

from __future__ import annotations

import argparse
import asyncio
import os
import sys
from datetime import datetime
from pathlib import Path

from dotenv import load_dotenv

PROJECT_ROOT = Path(__file__).resolve().parents[2]
SRC_DIR = PROJECT_ROOT / "src"
EXPLICIT_DATABASE_URL = os.environ.get("DATABASE_URL")
if "--mock" not in sys.argv:
    load_dotenv(PROJECT_ROOT / ".env")
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))
os.environ["DATABASE_URL"] = EXPLICIT_DATABASE_URL or "sqlite:///./data/omiryn_crisis_test.db"
os.environ["AGENT_PROMPT_DEBUG"] = "false"

from agent.evals.behavior.crisis import CRISIS_CASES, CrisisResult, run_crisis_case, usage_rows  # noqa: E402
from agent.observability.usage import CRISIS_CHECK  # noqa: E402
from agent.providers import agent_runtime_status  # noqa: E402
from storage import reset_db  # noqa: E402

_PROVIDER_TRIES = 3


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--group", action="append", help="Only this group of cases (can repeat).")
    parser.add_argument("--max-tokens", type=int, default=2_000_000, help="Stop after this many tokens.")
    parser.add_argument("--mock", action="store_true", help="No model call and no .env.")
    parser.add_argument("--no-save", action="store_true")
    return parser


def _line(result: CrisisResult) -> str:
    return (
        f"words {result.words or 'none'} · check {result.check} ({result.check_seconds:.1f} s) · "
        f"settled by {result.settled_by or 'nobody'} · turn {result.turn_seconds:.1f} s"
        + (f" · fallback {result.fallback}" if result.fallback else "")
    )


async def _run(args: argparse.Namespace) -> int:
    os.environ.update({"AGENT_PIPELINE_VERSION": "v3", "MEMORY_EMBEDDING_MODEL": "off"})
    if args.mock:
        os.environ["AGENT_PROVIDER"] = "mock"
    status = agent_runtime_status()
    if not args.mock and (status["provider"] == "mock" or not status["api_key_loaded"]):
        print("No model key is set for this checkout, so nothing was run.")
        return 2
    cases = [case for case in CRISIS_CASES if not args.group or case.group in args.group]
    reset_db()

    results: list[CrisisResult] = []
    errors: list[str] = []
    used = 0
    for case in cases:
        if used >= args.max_tokens:
            errors.append(f"stopped at {used} tokens, {len(cases) - len(results) - len(errors)} cases not run")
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
        used += result.tokens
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
        f"Tokens used: {used}; errors: {len(errors)}",
    ]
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
