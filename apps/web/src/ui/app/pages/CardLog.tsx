import { useEffect, useState } from "react";
import { Flag } from "lucide-react";
import { apiFetch } from "../../../lib/api";
import { Notice } from "../StateView";
import { agoText, chatSummary, flagAnswer, loadLog, partialNote, passedOnNote, unansweredNote, type LogChat, type LogTurn, type OwnerLink } from "../card";

// What visitors asked on one link and what the AI told them. The owner can mark an answer as
// wrong; that changes nothing for the visitor, it is the owner's own note that the card needs
// a look. Shown inside the link's row on the owner page.
export function CardLog({ link }: { link: Pick<OwnerLink, "id" | "label"> }) {
  const [chats, setChats] = useState<LogChat[] | null>(null);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState<string | null>(null);
  const [failed, setFailed] = useState<{ at: string; text: string } | null>(null);

  useEffect(() => {
    let cancelled = false;
    setChats(null);
    setError("");
    void loadLog(apiFetch, link.id).then((result) => {
      if (cancelled) return;
      if (result.ok) setChats(result.value);
      else setError(result.message);
    });
    return () => { cancelled = true; };
  }, [link.id]);

  async function mark(chat: LogChat, turn: LogTurn, flagged: boolean) {
    const key = `${chat.id}:${turn.n}`;
    setBusy(key);
    setFailed(null);
    const result = await flagAnswer(apiFetch, link.id, chat.id, turn.n, flagged);
    setBusy(null);
    if (!result.ok) { setFailed({ at: key, text: result.message }); return; }
    setChats((current) => (current ?? []).map((item) => (item.id === chat.id ? { ...item, turns: item.turns.map((one) => (one.n === turn.n ? { ...one, flagged: result.value } : one)) } : item)));
  }

  if (error) return <div className="cd-log"><Notice tone="error">{error}</Notice></div>;
  if (!chats) return <div className="cd-log"><p className="cd-hint" role="status">Loading the questions…</p></div>;
  if (!chats.length) return <div className="cd-log"><p className="cd-hint">No questions to show. Chats are deleted 30 days after a link ends.</p></div>;

  const now = new Date();
  return (
    <div className="cd-log" role="region" aria-label={`Questions asked on ${link.label}`}>
      {chats.map((chat, index) => (
        <section key={chat.id} className="cd-chat" aria-label={`Visitor ${chats.length - index}`}>
          <h3>Visitor {chats.length - index}<span>{chatSummary(chat, now)}</span></h3>
          <ol>
            {chat.turns.map((turn) => {
              const key = `${chat.id}:${turn.n}`;
              const passed = passedOnNote(turn);
              return (
                <li key={turn.n} className={`cd-turn ${turn.answered ? "" : "is-unanswered"} ${turn.flagged ? "is-flagged" : ""}`}>
                  <p className="cd-turn-q">{turn.question}</p>
                  {turn.answered ? (
                    <>
                      <p className="cd-turn-a">{turn.answer}</p>
                      {turn.partial ? <p className="cd-turn-note">{[partialNote(turn), passed].filter(Boolean).join(" ")}</p> : null}
                      <div className="cd-line-foot">
                        <span className="cd-source">{turn.flagged ? "You marked this as wrong." : agoText(turn.at, now)}</span>
                        {turn.can_flag ? (
                          <span className="cd-actions">
                            <button type="button" className="cd-btn is-quiet" aria-pressed={turn.flagged} onClick={() => void mark(chat, turn, !turn.flagged)} disabled={busy === key}>
                              {turn.flagged ? "Undo" : <><Flag aria-hidden="true" />Mark as wrong</>}
                            </button>
                          </span>
                        ) : null}
                      </div>
                      {turn.flagged ? <p className="cd-hint">If a line on your card led to this, edit or remove that line.</p> : null}
                    </>
                  ) : (
                    <p className="cd-turn-note">{[unansweredNote(turn), passed].filter(Boolean).join(" ")}</p>
                  )}
                  {failed?.at === key ? <Notice tone="error">{failed.text}</Notice> : null}
                </li>
              );
            })}
          </ol>
        </section>
      ))}
      <p className="cd-hint">Visitors are told you can read this. Chats are deleted 30 days after a link ends.</p>
    </div>
  );
}
