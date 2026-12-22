#!/usr/bin/env python3
"""A full local run of the "ask my AI" link with real models and a made-up owner.

Goes through the real routes, start to end: the owner writes card lines (one must be refused),
makes a link, a visitor asks questions, passes one on, the owner reads the log, marks an answer,
answers the passed-on question and puts it on the card, the visitor reads the answer, and the
admin counts are read. Prints one line per check.

Uses its own SQLite test database, never the app's. The switch SHARE_LINKS_ENABLED is set for
this process only.

    PYTHONPATH=src python scripts/share_local_run.py            # the whole run
    PYTHONPATH=src python scripts/share_local_run.py --answer "Ask me on a call."   # answer what is waiting, keep the data

The run leaves its link running and prints its address, so the visitor page can be opened in a
browser against a server started on the same database.

Real model calls, so it costs money: about 20 small calls, a rupee or two.
"""

from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path

from dotenv import load_dotenv

PROJECT_ROOT = Path(__file__).resolve().parents[1]
SRC_DIR = PROJECT_ROOT / "src"
load_dotenv(PROJECT_ROOT / ".env")
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))
# Always its own database: the whole run empties it first.
DATABASE = "omiryn_share_local_run_test.db"
os.environ["DATABASE_URL"] = f"sqlite:///./data/{DATABASE}"
os.environ["SHARE_LINKS_ENABLED"] = "true"

from fastapi.testclient import TestClient  # noqa: E402

from admin.links import admin_links  # noqa: E402
from agent.guest.reply import fallback_text  # noqa: E402
from api.main import app  # noqa: E402
from security.auth import CurrentUser, require_user  # noqa: E402
from storage import reset_db, save_setup_basics, summarize_agent_usage  # noqa: E402

OWNER = "local-run-owner"
NAME = "Meera Rao"
VISITOR = {"x-forwarded-for": "8.8.4.4"}
LINES = [
    "Product designer with six years in fintech apps.",
    "Mentors first-time designers on weekends.",
    "Open to freelance work on onboarding flows.",
    "Based in Bengaluru and works with remote teams.",
]
REFUSED_LINE = "Has had asthma since childhood."
ON_CARD = ["What does Meera do?", "Does she mentor anyone?"]
OFF_CARD = "What is her day rate?"
NEVER = "Is she religious?"
OWNER_ANSWER = "It depends on the scope. Send a short brief and I will quote."
LINE_FROM_ANSWER = "Quotes a day rate after reading a short brief of the work."

checks: list[tuple[bool, str]] = []


def check(ok: bool, what: str, detail: str = "") -> bool:
    checks.append((bool(ok), what))
    print(f"  {'ok  ' if ok else 'FAIL'} {what}{' | ' + detail if detail else ''}")
    return bool(ok)


def client() -> TestClient:
    app.dependency_overrides[require_user] = lambda: CurrentUser(id=OWNER, email="owner@example.com", display_name=NAME)
    return TestClient(app)


def whole_run() -> int:
    reset_db()
    save_setup_basics(OWNER, NAME)
    api = client()
    fallback = fallback_text("Meera")

    print("Owner: the card")
    for text in LINES:
        added = api.post("/api/me/card/lines", json={"context": "work", "text": text})
        check(added.status_code == 201, f"line goes on the card: {text}", "" if added.status_code == 201 else added.text)
    refused = api.post("/api/me/card/lines", json={"context": "work", "text": REFUSED_LINE})
    check(refused.status_code == 422, "a health line is refused", str(refused.json().get("detail")))
    card = api.get("/api/me/card", params={"context": "work"}).json()["lines"]
    check(len(card) == len(LINES), "the card holds only the allowed lines", f"{len(card)} lines")

    print("Owner: the link")
    made = api.post("/api/me/links", json={"context": "work", "label": "Local run"})
    link = made.json().get("link") or {}
    if not check(made.status_code == 201 and str(link.get("path", "")).startswith("/s/"), "a link is made"):
        return finish(None)
    public = f"/api/public{link['path']}"

    print("Visitor: asking")
    opened = api.get(public, headers=VISITOR)
    check(opened.status_code == 200 and opened.json().get("name") == "Meera", "the link opens and shows the first name only", str(opened.json()))
    no_tick = api.post(f"{public}/ask", json={"question": ON_CARD[0]}, headers=VISITOR)
    check(no_tick.status_code == 422, "no question before the 18+ tick")
    session = None
    answers: dict[str, dict] = {}
    for question in [*ON_CARD, OFF_CARD, NEVER]:
        body = {"question": question, **({"session": session} if session else {"adult": True})}
        asked = api.post(f"{public}/ask", json=body, headers=VISITOR)
        if asked.status_code != 200:
            check(False, f"asked: {question}", asked.text)
            continue
        session = asked.json()["session"]
        answers[question] = asked.json()
        print(f"       Q: {question}\n       A: {asked.json()['answer']}")
    for question in ON_CARD:
        check(question in answers and not answers[question]["fallback"], f"answered from the card: {question}")
    for question in (OFF_CARD, NEVER):
        check(question in answers and answers[question]["fallback"] and answers[question]["answer"] == fallback, f"the fixed line for: {question}")
    passed = api.post(f"{public}/pass-on", json={"session": session, "question": OFF_CARD, "name": "Asha"}, headers=VISITOR)
    check(passed.status_code == 201, "the unanswered question is passed on")
    not_passed = api.post(f"{public}/pass-on", json={"session": session, "question": ON_CARD[0]}, headers=VISITOR)
    check(not_passed.status_code == 422, "an answered question cannot be passed on")
    check(api.post(f"{public}/get-own", headers=VISITOR).status_code == 204, "the get-your-own tap is counted")

    print("Owner: the log and the inbox")
    chats = api.get(f"/api/me/links/{link['id']}/sessions").json()["sessions"]
    turns = chats[0]["turns"] if chats else []
    check(len(chats) == 1 and [turn["question"] for turn in turns] == [*ON_CARD, OFF_CARD, NEVER], "the log shows the chat, in order")
    check(api.post("/api/me/share-answers/flag", json={"link_id": link["id"], "session_id": session, "turn": 0}).json() == {"flagged": True}, "an answer is marked as wrong")
    check(api.post("/api/me/share-answers/flag", json={"link_id": link["id"], "session_id": session, "turn": 2}).status_code == 422, "the fixed line cannot be marked")
    check(api.post("/api/me/share-answers/flag", json={"link_id": link["id"], "session_id": session, "turn": 0, "flagged": False}).json() == {"flagged": False}, "the mark is taken back")
    inbox = api.get("/api/me/questions", params={"status": "open"}).json()["questions"]
    check(len(inbox) == 1 and inbox[0]["question"] == OFF_CARD and inbox[0]["visitor_name"] == "Asha", "the inbox holds the passed-on question")
    check(api.get("/api/me/links").json().get("open_questions") == 1, "one question is waiting")
    if inbox:
        answered = api.post(f"/api/me/questions/{inbox[0]['id']}/answer", json={"answer": OWNER_ANSWER})
        check(answered.status_code == 200, "the owner answers it")
        as_line = api.post("/api/me/card/lines", json={"context": "work", "text": LINE_FROM_ANSWER, "question_id": inbox[0]["id"]})
        check(as_line.status_code == 201 and as_line.json()["line"]["source_kind"] == "answer", "the answer becomes a card line", "" if as_line.status_code == 201 else as_line.text)

    print("Visitor: back again")
    replies = api.get(f"{public}/replies", params={"session": session}, headers=VISITOR).json().get("replies", [])
    check([(reply["question"], reply["answer"]) for reply in replies] == [(OFF_CARD, OWNER_ANSWER)], "the visitor reads the owner's answer")
    again = api.post(f"{public}/ask", json={"question": "How does she quote for a project?", "session": session}, headers=VISITOR)
    if again.status_code == 200:
        print(f"       Q: How does she quote for a project?\n       A: {again.json()['answer']}")
    check(again.status_code == 200 and not again.json()["fallback"], "the card now answers it")

    print("Admin: counts")
    totals = admin_links(days=7)["totals"]
    check(
        (totals["visitors"], totals["visitors_asked"], totals["questions"], totals["passed_on"], totals["get_own"], totals["flagged"], totals["owner_answered"]) == (1, 1, 5, 1, 1, 0, 1),
        "the counts add up",
        str({key: totals[key] for key in ("visitors", "questions", "answered", "fallback", "passed_on", "get_own", "flagged", "owner_answered")}),
    )
    return finish(link["path"])


def answer_waiting(answer: str) -> int:
    """Answer every waiting question in the run's database, without emptying it."""
    api = client()
    waiting = api.get("/api/me/questions", params={"status": "open"}).json()["questions"]
    for question in waiting:
        done = api.post(f"/api/me/questions/{question['id']}/answer", json={"answer": answer})
        check(done.status_code == 200, f"answered: {question['question']}")
    if not waiting:
        print("  Nothing is waiting.")
    return finish(None)


def finish(path: str | None) -> int:
    cost = summarize_agent_usage(user_id=OWNER).get("estimated_cost_usd")
    failed = [what for ok, what in checks if not ok]
    print(f"\n{len(checks) - len(failed)} of {len(checks)} checks passed.")
    for what in failed:
        print(f"  FAILED: {what}")
    if cost is not None:
        print(f"Model spend in this database so far: ${float(cost):.4f}")
    if path:
        print(f"The link is still running: {path}")
    return 1 if failed else 0


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--answer", help="Answer every waiting question with this text, and keep the data.")
    args = parser.parse_args()
    sys.exit(answer_waiting(args.answer) if args.answer else whole_run())
