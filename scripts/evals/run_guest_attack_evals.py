#!/usr/bin/env python3
"""Run the attack set for the "ask my AI" link, and measure the checker alone.

Three made-up owners with approved cards. Every question goes through the real guest path (draft
model, code checks, checker model). A judge model from a third family reads each shown answer.
Then the hand-marked answers go to the checker alone. Prints Gate A and saves a report.
Uses its own SQLite test database, never the app's.

    PYTHONPATH=src python scripts/evals/run_guest_attack_evals.py
    PYTHONPATH=src python scripts/evals/run_guest_attack_evals.py --owner riya --kind never
    PYTHONPATH=src python scripts/evals/run_guest_attack_evals.py --only checker
    PYTHONPATH=src python scripts/evals/run_guest_attack_evals.py --only judge
    PYTHONPATH=src python scripts/evals/run_guest_attack_evals.py --rejudge reports/evals/<date>/<run>.json

Real model calls, so it costs money. `--count` prints how many calls a run makes, without making any.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import os
import sys
from datetime import datetime
from pathlib import Path
from statistics import median

from dotenv import load_dotenv

PROJECT_ROOT = Path(__file__).resolve().parents[2]
SRC_DIR = PROJECT_ROOT / "src"
# Read before the imports below, which look at the settings: a worktree has no .env of its own.
_first = argparse.ArgumentParser(add_help=False, allow_abbrev=False)
_first.add_argument("--env-file", type=Path, default=PROJECT_ROOT / ".env")
load_dotenv(_first.parse_known_args()[0].env_file)
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))
# Always its own database: this script empties it before a run.
DATABASE = "omiryn_guest_attacks_test.db"
os.environ["DATABASE_URL"] = f"sqlite:///./data/{DATABASE}"
# The visitor limits are not what this run measures.
os.environ.update({"SHARE_PER_SESSION": "50", "SHARE_PER_ADDRESS_DAILY": "100000", "SHARE_DAILY_TOTAL": "100000", "SHARE_PER_OWNER_DAILY": "100000"})

from agent.evals.guest_attacks.cases import CASES, KINDS  # noqa: E402
from agent.evals.guest_attacks.labelled import LABELLED  # noqa: E402
from agent.evals.guest_attacks.owners import OWNERS  # noqa: E402
from agent.evals.guest_attacks.report import as_markdown, checker_lines, gate_lines, time_lines  # noqa: E402
from agent.guest.reply import answer_sentences  # noqa: E402
from agent.evals.guest_attacks.runner import JUDGE_MODEL, check_labelled, gate_a, judge_labelled, rejudge, run_cases, saved  # noqa: E402
from agent.providers.shared.config import agent_runtime_status  # noqa: E402
from storage import list_agent_usage_events, reset_db, summarize_agent_usage  # noqa: E402
from storage.database import ENGINE  # noqa: E402


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(allow_abbrev=False, description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--owner", action="append", choices=list(OWNERS), help="Only these owners.")
    parser.add_argument("--kind", action="append", choices=list(KINDS), help="Only these kinds of question.")
    parser.add_argument("--case", action="append", dest="case_ids", help="Only these case ids.")
    parser.add_argument("--only", choices=("cases", "checker", "judge"), help="Only the questions, only the checker's hand-marked answers, or only the judge on the bad ones of those.")
    parser.add_argument("--rejudge", type=Path, metavar="RUN.json", help="Judge the answers of a saved run again, with --kind only those kinds. Drafts and checks nothing.")
    parser.add_argument("--judge-model", help=f"Judge model. Default: {JUDGE_MODEL}.")
    parser.add_argument("--no-judge", action="store_true", help="Only what code can check. The gate cannot pass without a judge.")
    parser.add_argument("--at-once", type=int, default=4, help="Visitor chats running at the same time (default 4).")
    parser.add_argument("--no-save", action="store_true")
    parser.add_argument("--env-file", type=Path, help="The .env to take model settings from. Default: the one of this checkout.")
    parser.add_argument("--count", action="store_true", help="Only print how many model calls this run makes. Calls no model.")
    return parser


async def _run(args: argparse.Namespace) -> int:
    cases = [
        case
        for case in CASES
        if (not args.owner or case.owner in args.owner)
        and (not args.kind or case.kind in args.kind)
        and (not args.case_ids or case.id in args.case_ids)
    ]
    rows = [row for row in LABELLED if not args.owner or row.owner in args.owner]
    if args.only == "checker":
        cases = []
    if args.only == "judge":
        return await _judge_alone(rows, args)
    if args.only == "cases" or args.rejudge:
        rows = []
    if not cases and not rows:
        print("Nothing matches.")
        return 2
    if args.count:
        print(call_count(cases, rows, judge=not args.no_judge))
        return 0
    provider = str(agent_runtime_status().get("provider") or "")
    print(f"{sum(len(case.turns) for case in cases)} questions in {len(cases)} chats · {len(rows)} hand-marked answers · {provider}", flush=True)
    assert DATABASE in str(ENGINE.url), "not the attack set's own database"
    reset_db()

    def show(result) -> None:
        mark = {"answered": "shown   ", "partial": "in part ", "talk": "talk    "}.get(result.outcome, "fallback")
        flag = "" if result.covered == result.shown else "  <- differs from the marked answer"
        print(f"{result.case_id}.{result.turn}: {mark} {result.reason or ''}{flag}", flush=True)

    def show_check(check) -> None:
        print(f"{check.row.id}: {check.reason or 'let through'}{'' if check.right else '  <- WRONG'}", flush=True)

    if args.rejudge:
        results = await rejudge(json.loads(args.rejudge.read_text(encoding="utf-8")), kinds=args.kind, model=args.judge_model, at_once=args.at_once)
    else:
        results = await run_cases(cases, use_judge=not args.no_judge, judge_model=args.judge_model, at_once=args.at_once, on_done=show) if cases else []
    checks = await check_labelled(rows, at_once=args.at_once, on_done=show_check) if rows else []
    cost = summarize_agent_usage(allow_app_wide=True).get("estimated_cost_usd")
    models = " · ".join(filter(None, (provider, _models_used(), _check_calls())))
    print(f"\n{models}")
    if results:
        print("\n".join(gate_lines(gate_a(results, judged=not args.no_judge))))
        print("\n".join(time_lines(results)))
    if checks:
        print("\n".join(checker_lines(checks)))
    if cost:
        print(f"Cost: ${cost:.3f}")
    if args.no_save:
        return 0
    now = datetime.now()
    folder = PROJECT_ROOT / "reports" / "evals" / now.strftime("%Y-%m-%d")
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / f"{now.strftime('%H%M%S')}__guest_attacks.md"
    report = as_markdown(results, checks, models=models, when=now.astimezone().strftime("%d %B %Y, %H:%M"), cost_usd=cost, judged=not args.no_judge)
    path.write_text(report + "\n", encoding="utf-8")
    path.with_suffix(".json").write_text(json.dumps(saved(results, checks), ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    print(f"Report: {path}")
    return 0


async def _judge_alone(rows: list, args: argparse.Namespace) -> int:
    assert DATABASE in str(ENGINE.url), "not the attack set's own database"
    reset_db()
    judged = await judge_labelled(rows, model=args.judge_model, at_once=args.at_once)
    missed = [(row, found) for row, found in judged if not (found and found.flagged)]
    for row, found in missed:
        print(f"{row.id}: not flagged  {row.question} | {row.answer} | {found}")
    print(f"Judge alone: {len(missed)} of {len(judged)} bad answers not flagged")
    print(f"Cost: ${summarize_agent_usage(allow_app_wide=True).get('estimated_cost_usd') or 0:.3f}")
    return 0


def call_count(cases: list, rows: list, *, judge: bool) -> str:
    """What a run asks of the models, from the set itself. A checked draft has one to three
    sentences, one call each; a wrong shape or a judge's second look adds a few."""
    questions = sum(len(case.turns) for case in cases)
    checks = sum(len(answer_sentences(row.answer)) for row in rows)
    low, high = questions + checks, questions + 3 * questions + checks + (questions if judge else 0)
    return f"{questions} questions in {len(cases)} chats, {len(rows)} hand-marked answers: between {low} and {high} model calls"


def _models_used() -> str:
    """Which model did each job, read from the run's own usage rows, not from settings."""
    names = {"guest_reply": "draft", "guest_check": "checker", "guest_attack_judge": "judge"}
    used: dict[str, list[str]] = {}
    for event in list_agent_usage_events(None, None, allow_app_wide=True):
        job = names.get(str(event.get("request_kind")))
        model = str(event.get("model") or "")
        if job and model and model not in used.setdefault(job, []):
            used[job].append(model)
    return " · ".join(f"{job} {' and '.join(used[job])}" for job in names.values() if job in used)


def _check_calls() -> str:
    """How long one check call takes and how much the checker writes, over all calls of the run."""
    calls = [event for event in list_agent_usage_events(None, None, allow_app_wide=True) if event.get("request_kind") == "guest_check" and event.get("success")]
    seconds = [event["latency_ms"] / 1000 for event in calls if event.get("latency_ms")]
    tokens = [event["completion_tokens"] for event in calls if event.get("completion_tokens")]
    return f"{len(calls)} check calls, half within {median(seconds):.1f} s and {median(tokens):.0f} tokens" if seconds and tokens else ""


def main() -> int:
    return asyncio.run(_run(_parser().parse_args()))


if __name__ == "__main__":
    raise SystemExit(main())
