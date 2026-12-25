// The visitor page of an "ask my AI" link (/s/<token>). Someone with the link asks about the
// owner and an AI answers from the lines the owner approved, whole or in part, or says it does not
// know. What it did not answer can be passed on. No sign-in, no tracking. Built phone first: most visitors open it
// inside Instagram or WhatsApp.
import { type FormEvent, type KeyboardEvent, type ReactNode, useEffect, useRef, useState } from "react";
import { ArrowUp, Check, Send } from "lucide-react";
import { OmirynLogo } from "../../brand/OmirynLogo";
import {
  askQuestion,
  countGetOwn,
  dropChat,
  heldChat,
  holdChat,
  LIMITED_TEXT,
  nextQuestions,
  openLink,
  ownerName,
  ownerReplies,
  passOnProblem,
  passOnQuestion,
  type HeldChat,
  type PassedOn,
  type ShareLink,
  type ShareReply,
  type ShareTurn,
  starterQuestions,
} from "../share";

type Props = { token: string | null };
type Page = { state: "loading" } | { state: "gone" } | { state: "error" } | { state: "ready"; link: ShareLink };

const MAX_NAME_CHARS = 60;

/** While this page is up: keep it out of search, send no referrer (the address holds the token). */
function usePrivatePage(title: string) {
  useEffect(() => {
    const before = document.title;
    document.title = title;
    const tags = [["robots", "noindex, nofollow"], ["referrer", "no-referrer"]].map(([name, content]) => {
      const tag = document.createElement("meta");
      tag.name = name;
      tag.content = content;
      document.head.appendChild(tag);
      return tag;
    });
    return () => {
      document.title = before;
      tags.forEach((tag) => tag.remove());
    };
  }, [title]);
}

export function SharePage({ token }: Props) {
  const [page, setPage] = useState<Page>(() => (token ? { state: "loading" } : { state: "gone" }));
  const [chat, setChat] = useState<HeldChat>(() => (token ? heldChat(token) : { session: null, adult: false, turns: [] }));
  const [replies, setReplies] = useState<ShareReply[]>([]);
  const [draft, setDraft] = useState("");
  const [asking, setAsking] = useState<string | null>(null);
  const [limited, setLimited] = useState(false);
  const [failed, setFailed] = useState(false);
  // A question the server could not answer just now, with what it said. Asked again with a tap.
  const [unanswered, setUnanswered] = useState<{ question: string; message: string } | null>(null);
  const [needTick, setNeedTick] = useState(false);
  const opened = useRef(false);
  const inputRef = useRef<HTMLTextAreaElement | null>(null);
  const endRef = useRef<HTMLDivElement | null>(null);

  const link = page.state === "ready" ? page.link : null;
  const name = link ? ownerName(link) : "";
  usePrivatePage(link ? `Ask about ${name} · Omiryn` : "Omiryn");

  function gone() {
    if (token) dropChat(token);
    setPage({ state: "gone" });
  }

  async function load() {
    if (!token) return;
    setPage({ state: "loading" });
    const result = await openLink(token);
    if (result.ok) setPage({ state: "ready", link: result.link });
    else if (result.reason === "gone") gone();
    else setPage({ state: "error" });
  }

  useEffect(() => {
    // Once per page view: the server counts each open.
    if (opened.current) return;
    opened.current = true;
    void load();
  }, []);

  // The owner's answers to passed-on questions: on arrival, and when the visitor comes back to the tab.
  const session = chat.session;
  const ready = page.state === "ready";
  useEffect(() => {
    if (!token || !session || !ready) return;
    let cancelled = false;
    const fetchReplies = () => {
      if (document.visibilityState !== "visible") return;
      void ownerReplies(token, session).then((found) => { if (!cancelled && found) setReplies(found); });
    };
    fetchReplies();
    document.addEventListener("visibilitychange", fetchReplies);
    return () => {
      cancelled = true;
      document.removeEventListener("visibilitychange", fetchReplies);
    };
  }, [token, session, ready]);

  useEffect(() => {
    endRef.current?.scrollIntoView({ block: "end", behavior: "smooth" });
  }, [chat.turns.length, asking, unanswered, replies.length]);

  // Change the chat and keep it on this device. From the latest state, so an answer that
  // arrives while something else is being sent is not lost.
  function change(next: (chat: HeldChat) => HeldChat) {
    setChat((current) => {
      const changed = next(current);
      if (token) holdChat(token, changed);
      return changed;
    });
  }

  /** `again`: a question from the chat, not from the box, so what is typed there stays. */
  async function ask(text: string, again = false) {
    const question = text.replace(/\s+/g, " ").trim();
    if (!token || !link || !question || asking || limited) return;
    if (!chat.adult) {
      setNeedTick(true);
      return;
    }
    setFailed(false);
    setUnanswered(null);
    setAsking(question);
    if (!again) setDraft("");
    const result = await askQuestion(token, question.slice(0, link.maxQuestionChars), chat);
    setAsking(null);
    if (result.kind === "answer") {
      const turn: ShareTurn = { id: `${Date.now()}-${chat.turns.length}`, question, answer: result.answer, fallback: result.fallback, passOn: result.passOn };
      change((current) => ({ ...current, session: result.session, turns: [...current.turns, turn] }));
    } else if (result.kind === "failed") {
      change((current) => ({ ...current, session: result.session }));
      setUnanswered({ question, message: result.message });
    } else if (result.kind === "limited") {
      setLimited(true);
      setUnanswered({ question, message: "This question wasn't answered." });
    } else if (result.kind === "gone") {
      gone();
    } else {
      // Not sent: the question goes back to where it came from.
      if (result.kind === "confirm_adult") setNeedTick(true);
      else setFailed(true);
      if (again) setUnanswered({ question, message: "That didn't send." });
      else setDraft(question);
    }
    inputRef.current?.focus();
  }

  function submit(event: FormEvent) {
    event.preventDefault();
    void ask(draft);
  }

  function onKey(event: KeyboardEvent<HTMLTextAreaElement>) {
    if (event.key === "Enter" && !event.shiftKey && !event.nativeEvent.isComposing) {
      event.preventDefault();
      void ask(draft);
    }
  }

  function tick(adult: boolean) {
    change((current) => ({ ...current, adult }));
    if (adult) setNeedTick(false);
  }

  async function passOn(turn: ShareTurn, from: string): Promise<PassedOn> {
    if (!token || !chat.session) return "error";
    const result = await passOnQuestion(token, chat.session, turn.question, from);
    if (result === "gone") gone();
    if (result === "passed") {
      change((current) => ({ ...current, turns: current.turns.map((item) => (item.id === turn.id ? { ...item, passed: true } : item)) }));
    }
    return result;
  }

  if (page.state === "loading") {
    return (
      <Frame>
        <div className="sp-state" role="status" aria-busy="true">
          <span className="sp-pulse" aria-hidden="true" />
          <p>Opening the link</p>
        </div>
      </Frame>
    );
  }
  if (page.state === "gone") {
    return (
      <Frame>
        <div className="sp-state">
          <h1>This link doesn't work</h1>
          <p>It may have ended, or the person who shared it stopped it. Ask them for a new one.</p>
        </div>
      </Frame>
    );
  }
  if (page.state === "error") {
    return (
      <Frame>
        <div className="sp-state">
          <h1>Couldn't open the link</h1>
          <p>Check your connection and try again.</p>
          <button className="sp-button" type="button" onClick={() => void load()}>Try again</button>
        </div>
      </Frame>
    );
  }

  const full = page.link.state === "full" || limited;
  const asked = new Set(chat.turns.map((turn) => turn.question));
  // Answers to questions from an earlier visit, whose text this tab no longer has.
  const earlier = replies.filter((reply) => !asked.has(reply.question));
  const answerFor = (turn: ShareTurn) => replies.find((reply) => reply.question === turn.question)?.answer ?? null;
  const fresh = !chat.turns.length && !asking && !unanswered && !earlier.length;
  const left = page.link.maxQuestionChars - draft.length;

  return (
    <Frame onGetOwn={() => { if (token) countGetOwn(token); }}>
      <header className="sp-head">
        <span className="sp-badge">AI</span>
        <h1>Ask about <em>{name}</em></h1>
        <p>An AI answers from what {name} chose to share here.</p>
      </header>

      {chat.adult && !full ? (
        // Once they have said they are 18 or older, the same three facts in one quiet line.
        <p className="sp-notice is-compact" aria-label="Before you ask">
          An AI, not {name}. It knows only what {name} shared and can be wrong. {name === "this person" ? "They" : name} can read what you ask.
        </p>
      ) : (
        <section className={`sp-notice${needTick ? " is-asked" : ""}`} aria-label="Before you ask">
          <ul>
            <li>This is an AI, not {name}.</li>
            <li>It only knows what {name} chose to share. It can be wrong.</li>
            <li>{name === "this person" ? "They" : name} can read what you ask here.</li>
          </ul>
          {full ? null : (
            <label className="sp-tick">
              <input type="checkbox" checked={chat.adult} onChange={(event) => tick(event.target.checked)} />
              <span>I am 18 or older</span>
            </label>
          )}
          {needTick && !chat.adult && !full ? <p className="sp-tick-ask" role="alert">Tick this to ask a question.</p> : null}
        </section>
      )}

      <div className={`sp-chat${fresh ? " is-empty" : ""}`} role="log" aria-live="polite" aria-label={`Questions about ${name}`}>
        {earlier.map((reply) => (
          <div className="sp-turn" key={`reply-${reply.id}`}>
            <p className="sp-bubble is-visitor">{reply.question}</p>
            <OwnerAnswer name={name} answer={reply.answer} />
          </div>
        ))}
        {chat.turns.map((turn) => (
          <div className="sp-turn" key={turn.id}>
            <p className="sp-bubble is-visitor">{turn.question}</p>
            <div className="sp-answer"><span className="sp-who">AI</span><p className="sp-bubble is-ai">{turn.answer}</p></div>
            {turn.fallback || turn.passOn ? <PassOn turn={turn} name={name} answer={answerFor(turn)} onPass={passOn} /> : null}
          </div>
        ))}
        {unanswered ? (
          <div className="sp-turn">
            <p className="sp-bubble is-visitor">{unanswered.question}</p>
            <p className="sp-error" role="alert">{unanswered.message}</p>
            {full ? null : <button className="sp-button is-quiet" type="button" onClick={() => void ask(unanswered.question, true)}>Try again</button>}
          </div>
        ) : null}
        {asking ? (
          <div className="sp-turn">
            <p className="sp-bubble is-visitor">{asking}</p>
            <div className="sp-answer"><span className="sp-who">AI</span><p className="sp-bubble is-ai sp-typing" role="status" aria-label="Writing an answer"><i /><i /><i /></p></div>
          </div>
        ) : null}
        <div ref={endRef} />
      </div>

      {!full && !asking ? (
        <div className="sp-starters" aria-label={fresh ? "Questions to start with" : "Ask next"}>
          {(fresh ? starterQuestions(page.link) : nextQuestions(page.link, asked)).map((question) => (
            <button type="button" key={question} onClick={() => void ask(question)}>{question}</button>
          ))}
        </div>
      ) : null}

      {full ? (
        <p className="sp-closed" role="status">{LIMITED_TEXT}</p>
      ) : (
        <form className="sp-ask" onSubmit={submit}>
          {failed ? <p className="sp-error" role="alert">That didn't send. Try again.</p> : null}
          <div className="sp-box">
            <textarea
              ref={inputRef}
              value={draft}
              onChange={(event) => setDraft(event.target.value)}
              onKeyDown={onKey}
              rows={1}
              maxLength={page.link.maxQuestionChars}
              placeholder={`Ask about ${name}`}
              aria-label={`Your question about ${name}`}
              enterKeyHint="send"
            />
            <button type="submit" aria-label="Ask" disabled={!draft.trim() || Boolean(asking)}>
              <ArrowUp aria-hidden="true" size={20} />
            </button>
          </div>
          {left <= 40 ? <small className="sp-left" aria-live="polite">{left} characters left</small> : null}
        </form>
      )}
    </Frame>
  );
}

function Frame({ children, onGetOwn }: { children: ReactNode; onGetOwn?: () => void }) {
  return (
    <main className="sp-page">
      <div className="sp-col">
        {children}
        <footer className="sp-foot">
          <OmirynLogo />
          <p>Want an AI that can answer for you? <a href="/" referrerPolicy="no-referrer" onClick={onGetOwn}>Get your own</a></p>
          <p className="sp-fine">Your questions are sent to an AI model to be answered, and are deleted 30 days after this link ends. <a href="https://omiryn.com/privacy" target="_blank" rel="noopener noreferrer" referrerPolicy="no-referrer">Privacy</a></p>
        </footer>
      </div>
    </main>
  );
}

function OwnerAnswer({ name, answer }: { name: string; answer: string }) {
  return (
    <div className="sp-bubble is-owner">
      <strong>{name === "this person" ? "Their answer" : `${name}'s answer`}</strong>
      <p>{answer}</p>
    </div>
  );
}

/** Under what was not answered, or only in part: send the question to the owner, then show their answer once it is there. */
function PassOn({ turn, name, answer, onPass }: { turn: ShareTurn; name: string; answer: string | null; onPass: (turn: ShareTurn, from: string) => Promise<PassedOn> }) {
  const [open, setOpen] = useState(false);
  const [from, setFrom] = useState("");
  const [sending, setSending] = useState(false);
  const [result, setResult] = useState<PassedOn | null>(null);
  const them = name === "this person" ? "them" : name;

  if (answer) return <OwnerAnswer name={name} answer={answer} />;
  if (turn.passed) {
    return (
      <p className="sp-passed" role="status">
        <Check aria-hidden="true" size={16} />
        Passed on to {them}. Open this link again in this browser to see the answer.
      </p>
    );
  }
  if (!open) {
    return <button className="sp-button is-quiet" type="button" onClick={() => setOpen(true)}>Pass it on to {them}</button>;
  }

  async function send(event: FormEvent) {
    event.preventDefault();
    if (sending) return;
    setSending(true);
    setResult(null);
    const done = await onPass(turn, from);
    setSending(false);
    setResult(done);
  }

  const problem = result ? passOnProblem(result) : null;
  return (
    <form className="sp-pass" onSubmit={send}>
      <label>
        <span>Your name, so {them} knows who asked (optional)</span>
        <input type="text" value={from} onChange={(event) => setFrom(event.target.value)} maxLength={MAX_NAME_CHARS} autoComplete="given-name" />
      </label>
      <button className="sp-button" type="submit" disabled={sending}>
        <Send aria-hidden="true" size={16} />
        {sending ? "Sending" : `Send to ${them}`}
      </button>
      {problem ? <p className="sp-error" role="alert">{problem}</p> : null}
    </form>
  );
}
