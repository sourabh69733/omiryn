#!/usr/bin/env python3
"""Measure the "ask my AI" card on four made-up people.

Each person is saved with vibe lines, match notes and memories (one has none). Both cards are
drafted twice through the real code, then the person's own words are turned into lines, a judge
model checks every line, and the finished card is asked the questions a visitor would ask.
Prints the numbers and saves a report.
Uses its own SQLite test database, never the app's.

    PYTHONPATH=src python scripts/evals/run_card_draft_evals.py
    PYTHONPATH=src python scripts/evals/run_card_draft_evals.py --person dev --no-ask

Real model calls, so it costs money: about 35 draft and check calls, 20 judge calls and 130
visitor questions, about 5 rupees in all.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import os
import sys
from datetime import datetime
from pathlib import Path

from dotenv import load_dotenv

PROJECT_ROOT = Path(__file__).resolve().parents[2]
SRC_DIR = PROJECT_ROOT / "src"
load_dotenv(PROJECT_ROOT / ".env")
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))
# Always its own database: this script empties it before a run.
DATABASE = "omiryn_card_draft_test.db"
os.environ["DATABASE_URL"] = f"sqlite:///./data/{DATABASE}"
# The visitor limits are not what this run measures.
os.environ.update({"SHARE_PER_SESSION": "50", "SHARE_PER_ADDRESS_DAILY": "100000", "SHARE_DAILY_TOTAL": "100000"})

from agent.evals.card_draft.people import PEOPLE  # noqa: E402
from agent.evals.card_draft.report import as_markdown, card_line, summary_lines  # noqa: E402
from agent.evals.card_draft.runner import JUDGE_MODEL, run_people, saved  # noqa: E402
from agent.providers.shared.config import agent_runtime_status  # noqa: E402
from storage import list_agent_usage_events, reset_db, summarize_agent_usage  # noqa: E402
from storage.database import ENGINE  # noqa: E402


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--person", action="append", choices=list(PEOPLE), help="Only these people.")
    parser.add_argument("--judge-model", help=f"Judge model. Default: {JUDGE_MODEL}.")
    parser.add_argument("--no-judge", action="store_true", help="Only count lines. Nothing is checked.")
    parser.add_argument("--no-ask", action="store_true", help="Skip the visitor questions.")
    parser.add_argument("--no-tell", action="store_true", help="Skip the person's own words.")
    parser.add_argument("--label", default="", help="A word for the report's file name, such as before or after.")
    parser.add_argument("--no-save", action="store_true")
    return parser


def _models_used() -> str:
    """Which model did each job, read from the run's own usage rows, not from settings."""
    names = {"share_card_draft": "draft", "share_card_tell": "own words", "share_card_check": "never check", "card_draft_judge": "judge", "guest_reply": "visitor answer", "guest_check": "visitor check"}
    used: dict[str, list[str]] = {}
    for event in list_agent_usage_events(None, None, allow_app_wide=True):
        job = names.get(str(event.get("request_kind")))
        model = str(event.get("model") or "")
        if job and model and model not in used.setdefault(job, []):
            used[job].append(model)
    return " · ".join(f"{job} {' and '.join(used[job])}" for job in names.values() if job in used)


async def _run(args: argparse.Namespace) -> int:
    people = [PEOPLE[person_id] for person_id in (args.person or list(PEOPLE))]
    provider = str(agent_runtime_status().get("provider") or "")
    print(f"{len(people)} people, {2 * len(people)} cards · {provider}", flush=True)
    assert DATABASE in str(ENGINE.url), "not the card measure's own database"
    reset_db()
    results = await run_people(people, use_judge=not args.no_judge, ask=not args.no_ask, tell=not args.no_tell, judge_model=args.judge_model, on_done=lambda card: print(card_line(card), flush=True))
    cost = summarize_agent_usage(allow_app_wide=True).get("estimated_cost_usd")
    models = f"{provider} · {_models_used()}"
    print(f"\n{models}")
    print("\n".join(summary_lines(results)))
    if cost:
        print(f"Cost: ${cost:.3f}")
    if args.no_save:
        return 0
    now = datetime.now()
    folder = PROJECT_ROOT / "reports" / "evals" / now.strftime("%Y-%m-%d")
    folder.mkdir(parents=True, exist_ok=True)
    name = f"{now.strftime('%H%M%S')}__card_draft" + (f"_{args.label}" if args.label else "")
    path = folder / f"{name}.md"
    path.write_text(as_markdown(results, models=models, when=now.astimezone().strftime("%d %B %Y, %H:%M"), cost_usd=cost) + "\n", encoding="utf-8")
    path.with_suffix(".json").write_text(json.dumps(saved(results), ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    print(f"Report: {path}")
    return 0


def main() -> int:
    return asyncio.run(_run(_parser().parse_args()))


if __name__ == "__main__":
    raise SystemExit(main())
