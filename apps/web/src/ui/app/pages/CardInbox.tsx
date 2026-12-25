import { type FormEvent, useState } from "react";
import { Check } from "lucide-react";
import { apiFetch } from "../../../lib/api";
import { Notice } from "../StateView";
import {
  MAX_ANSWER,
  addLine,
  answerReach,
  agoText,
  answerQuestion,
  askedBy,
  contextLabel,
  dismissQuestion,
  inboxOf,
  lineFromAnswer,
  type CardContext,
  type CardLine,
  type InboxQuestion,
} from "../card";

type Props = {
  questions: InboxQuestion[];
  /** Change the questions as they are now, not as they were when a call was sent. */
  onChange: (change: (current: InboxQuestion[]) => InboxQuestion[]) => void;
  /** A card line was written from an answer. */
  onLine: (line: CardLine) => void;
  maxChars: number;
  /** The card a line goes to when the question's link is not known any more. */
  fallbackContext: CardContext;
};

// Questions visitors passed on because the card did not cover them. The owner answers in their
// own words: the answer goes to that visitor only, to no model, and on no card unless the owner
// then adds it as a line (which is checked like every line).
export function CardInbox({ questions, onChange, onLine, maxChars, fallbackContext }: Props) {
  const { open, answered } = inboxOf(questions);
  const [drafts, setDrafts] = useState<Record<string, string>>({});
  const [busy, setBusy] = useState<string | null>(null);
  const [note, setNote] = useState<{ at: string; tone: "error" | "success"; text: string } | null>(null);
  const [asking, setAsking] = useState<string | null>(null);
  const [showAnswered, setShowAnswered] = useState(false);
  const [lineFor, setLineFor] = useState<{ id: string; text: string } | null>(null);

  if (!open.length && !answered.length) return null;
  const now = new Date();
  const noteAt = (id: string) => (note?.at === id ? <Notice tone={note.tone}>{note.text}</Notice> : null);
  const replace = (next: InboxQuestion) => onChange((current) => current.map((question) => (question.id === next.id ? next : question)));

  async function send(event: FormEvent, question: InboxQuestion) {
    event.preventDefault();
    const answer = (drafts[question.id] ?? "").trim();
    if (!answer) return;
    setBusy(question.id);
    setNote(null);
    setAsking(null);
    const result = await answerQuestion(apiFetch, question.id, answer);
    setBusy(null);
    if (!result.ok) { setNote({ at: question.id, tone: "error", text: result.message }); return; }
    replace(result.value);
    setShowAnswered(true);
    setNote({ at: question.id, tone: "success", text: answerReach(result.value).after });
  }

  async function drop(question: InboxQuestion) {
    setBusy(question.id);
    setNote(null);
    setAsking(null);
    const result = await dismissQuestion(apiFetch, question.id);
    setBusy(null);
    if (!result.ok) { setNote({ at: question.id, tone: "error", text: result.message }); return; }
    replace({ ...question, status: "dismissed" });
  }

  async function saveLine(event: FormEvent, question: InboxQuestion) {
    event.preventDefault();
    const text = lineFor?.text.trim();
    if (!text) return;
    setBusy(question.id);
    setNote(null);
    const result = await addLine(apiFetch, question.context ?? fallbackContext, text, question.id);
    setBusy(null);
    if (!result.ok) { setNote({ at: question.id, tone: "error", text: result.message }); return; }
    replace({ ...question, card_line_id: result.value.id });
    onLine(result.value);
    setLineFor(null);
  }

  const meta = (question: InboxQuestion) => [askedBy(question), agoText(question.created_at, now)].filter(Boolean).join(", ");

  return (
    <section className="pf-panel cd-panel cd-inbox" aria-labelledby="cd-inbox-title">
      <div className="cd-head">
        <h2 id="cd-inbox-title">Questions for you</h2>
        {open.length ? <span className="cd-badge">{open.length} waiting</span> : null}
      </div>
      <p className="cd-hint">A visitor asked something your card does not cover and passed it on. Your answer goes to that visitor only. They can read it if they open your link again in the same browser, while it runs.</p>

      {open.length ? (
        <ul className="cd-lines">
          {open.map((question) => {
            const draft = drafts[question.id] ?? "";
            const working = busy === question.id;
            return (
              <li key={question.id} className="cd-line">
                <span className="cd-source">{meta(question)}</span>
                <p className="cd-line-text">{question.question}</p>
                {answerReach(question).before ? <p className="cd-hint">{answerReach(question).before}</p> : null}
                <form className="cd-line-edit" onSubmit={(event) => void send(event, question)}>
                  <label className="sr-only" htmlFor={`cd-answer-${question.id}`}>Your answer</label>
                  <textarea id={`cd-answer-${question.id}`} value={draft} maxLength={MAX_ANSWER} rows={2} placeholder="Your answer, in your own words" onChange={(event) => setDrafts((current) => ({ ...current, [question.id]: event.target.value }))} />
                  {asking === question.id ? (
                    <div className="cd-actions">
                      <span className="cd-ask">Drop this question? They are told nothing.</span>
                      <button type="button" className="cd-btn is-quiet" onClick={() => setAsking(null)}>Keep</button>
                      <button type="button" className="cd-btn is-danger" onClick={() => void drop(question)}>Drop</button>
                    </div>
                  ) : (
                    <div className="cd-actions">
                      <span className="cd-count">{draft.length}/{MAX_ANSWER}</span>
                      <button type="button" className="cd-btn is-quiet" onClick={() => setAsking(question.id)} disabled={Boolean(busy)}>Drop</button>
                      <button type="submit" className="cd-btn" disabled={Boolean(busy) || !draft.trim()}>{working ? "Sending…" : "Send answer"}</button>
                    </div>
                  )}
                </form>
                {noteAt(question.id)}
              </li>
            );
          })}
        </ul>
      ) : (
        <p className="cd-empty">Nothing is waiting.</p>
      )}

      {answered.length ? (
        <>
          <button type="button" className="cd-btn is-quiet is-wide" aria-expanded={showAnswered} onClick={() => setShowAnswered((shown) => !shown)}>
            {showAnswered ? "Hide answered" : `Answered (${answered.length})`}
          </button>
          {showAnswered ? (
            <ul className="cd-lines">
              {answered.map((question) => {
                const context = question.context ?? fallbackContext;
                return (
                  <li key={question.id} className="cd-line is-answered">
                    <span className="cd-source">{meta(question)}</span>
                    <p className="cd-line-text">{question.question}</p>
                    <p className="cd-turn-a">{question.answer}</p>
                    {lineFor?.id === question.id ? (
                      <form className="cd-line-edit" onSubmit={(event) => void saveLine(event, question)}>
                        <label className="sr-only" htmlFor={`cd-as-line-${question.id}`}>The line for your {contextLabel(context)} card</label>
                        <textarea id={`cd-as-line-${question.id}`} value={lineFor.text} maxLength={maxChars} rows={2} autoFocus onChange={(event) => setLineFor({ id: question.id, text: event.target.value })} />
                        <div className="cd-actions">
                          <span className="cd-count">{lineFor.text.length}/{maxChars}</span>
                          <button type="button" className="cd-btn is-quiet" onClick={() => setLineFor(null)} disabled={busy === question.id}>Cancel</button>
                          <button type="submit" className="cd-btn" disabled={busy === question.id || !lineFor.text.trim()}>{busy === question.id ? "Checking…" : "Add to card"}</button>
                        </div>
                      </form>
                    ) : (
                      <div className="cd-line-foot">
                        {question.card_line_id ? (
                          <span className="cd-source"><Check aria-hidden="true" />On your {contextLabel(context)} card</span>
                        ) : (
                          <>
                            <span className="cd-source">So the AI can answer this next time:</span>
                            <span className="cd-actions">
                              <button type="button" className="cd-btn is-quiet" onClick={() => { setLineFor({ id: question.id, text: lineFromAnswer(question.answer ?? "", maxChars) }); setNote(null); }} disabled={Boolean(busy)}>Add to {contextLabel(context)} card</button>
                            </span>
                          </>
                        )}
                      </div>
                    )}
                    {noteAt(question.id)}
                  </li>
                );
              })}
            </ul>
          ) : null}
        </>
      ) : null}
    </section>
  );
}
