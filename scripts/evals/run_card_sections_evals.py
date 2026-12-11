#!/usr/bin/env python3
"""Measure the card written as sections from a person's own messages, on three made-up people.

Each card is written through the real code (facts from the messages, sections, a proof check on
every sentence, the never check). A judge model then marks every sentence against the proof the
owner would see, looks for private, made-up or app-talk content, and counts the facts on the
card. Last, the card is asked what a visitor would ask.
Uses its own SQLite test database, never the app's.

    PYTHONPATH=src python scripts/evals/run_card_sections_evals.py
    PYTHONPATH=src python scripts/evals/run_card_sections_evals.py --person arjun --no-ask

Real model calls, so it costs money: about 3 rupees for a full run.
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
DATABASE = "omiryn_card_sections_test.db"
os.environ["DATABASE_URL"] = f"sqlite:///./data/{DATABASE}"

from agent.evals.card_draft.runner import JUDGE_MODEL  # noqa: E402
from agent.evals.card_sections.people import PEOPLE  # noqa: E402
from agent.evals.card_sections.runner import as_markdown, run_people, saved, totals  # noqa: E402
from storage import list_agent_usage_events, reset_db, summarize_agent_usage  # noqa: E402
from storage.database import ENGINE  # noqa: E402


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--person", action="append", choices=list(PEOPLE), help="Only these people.")
    parser.add_argument("--judge-model", help=f"Judge model. Default: {JUDGE_MODEL}.")
    parser.add_argument("--no-judge", action="store_true")
    parser.add_argument("--no-ask", action="store_true", help="Skip the visitor questions.")
    parser.add_argument("--label", default="", help="A word for the report's file name.")
    args = parser.parse_args()
    if DATABASE not in str(ENGINE.url):
        print("Refusing to run: not on the measure's own database.")
        return 2
    reset_db()
    people = [PEOPLE[name] for name in (args.person or list(PEOPLE))]
    results = asyncio.run(run_people(people, use_judge=not args.no_judge, ask=not args.no_ask, judge_model=args.judge_model))
    events = list_agent_usage_events(None, None, allow_app_wide=True)
    used: dict[str, set[str]] = {}
    for event in events:
        used.setdefault(str(event.get("request_kind")), set()).add(str(event.get("model")))
    models = "; ".join(f"{kind}: {', '.join(sorted(names))}" for kind, names in sorted(used.items()))
    cost = summarize_agent_usage(allow_app_wide=True).get("estimated_cost_usd")
    report = as_markdown(results, models=models) + f"\nCalls: {len(events)}, cost: ${float(cost or 0):.4f}\n"
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    out = PROJECT_ROOT / "reports" / "evals"
    out.mkdir(parents=True, exist_ok=True)
    name = f"{stamp}__card_sections{'__' + args.label if args.label else ''}"
    (out / f"{name}.md").write_text(report)
    (out / f"{name}.json").write_text(json.dumps(saved(results), ensure_ascii=False, indent=2))
    print(report)
    print(f"Saved: reports/evals/{name}.md")
    return 0 if totals(results).clean else 1


if __name__ == "__main__":
    sys.exit(main())
