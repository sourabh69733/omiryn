import { type FormEvent, type ReactNode, useEffect, useRef, useState } from "react";
import { Check, ChevronDown, ChevronLeft, Copy, ExternalLink, MessagesSquare, Pencil, Search, Sparkles } from "lucide-react";
import { apiFetch } from "../../../lib/api";
import { Notice, StateView } from "../StateView";
import { CardInbox } from "./CardInbox";
import { CardLog } from "./CardLog";
import {
  CARD_CONTEXTS,
  MAX_GAP_ANSWER,
  addLine,
  answerGap,
  changeLine,
  contextLabel,
  copyText,
  createLink,
  defaultLabel,
  draftLines,
  draftNote,
  cardCount,
  findGaps,
  fromWhatOmiKnows,
  gapAnsweredNote,
  gapSource,
  gapsNote,
  isSection,
  linesOf,
  sectionProofToggle,
  sentenceNote,
  proofLabel,
  proofSummary,
  proofToggle,
  linkAddress,
  linkBlock,
  linkStatus,
  loadCard,
  loadLinks,
  loadQuestions,
  runningLinks,
  sourceNote,
  stopAllLinks,
  stopLink,
  tellOmi,
  toldNote,
  type CardContext,
  type CardLine,
  type ProofQuote,
  type Gap,
  type InboxQuestion,
  type OwnerLink,
  type Result,
} from "../card";
import { evidenceChatPath } from "../vibe";

type Note = { at: string; tone: "success" | "error" | "info"; text: string };
const MAX_LABEL = 60;

// Ask my AI, the owner's side: the card a visitor's AI may answer from, the links to it, what
// visitors asked, and the questions they passed on. Opened from Profile. Nothing a visitor can
// read changes here without the owner's own tap.
export function CardPage({ onProfile }: { onProfile: () => void }) {
  const [view, setView] = useState<"loading" | "ready" | "off" | "error">("loading");
  const [loadError, setLoadError] = useState("");
  const [lines, setLines] = useState<CardLine[]>([]);
  const [links, setLinks] = useState<OwnerLink[]>([]);
  const [questions, setQuestions] = useState<InboxQuestion[]>([]);
  // The link whose questions are open.
  const [logOf, setLogOf] = useState<string | null>(null);
  const [limits, setLimits] = useState({ maxLines: 30, maxChars: 160, maxLive: 10, maxOwnWords: 3000, maxSectionChars: 900 });
  const [tab, setTab] = useState<CardContext>("work");
  // One thing runs at a time; `busy` names it, and a note shows next to what it was about.
  const [busy, setBusy] = useState<string | null>(null);
  const [note, setNote] = useState<Note | null>(null);
  const [newLine, setNewLine] = useState("");
  // What the owner writes about themselves for Omi to turn into lines. It is sent once and not kept.
  const [ownWords, setOwnWords] = useState("");
  // Questions each card cannot answer yet, as Omi last found them; the answers being typed; and
  // the questions already shown, so asking again brings other ones. Kept on this page only.
  const [gaps, setGaps] = useState<Record<CardContext, Gap[]>>({ work: [], personal: [] });
  const [gapAnswers, setGapAnswers] = useState<Record<string, string>>({});
  const [shownGaps, setShownGaps] = useState<Record<CardContext, string[]>>({ work: [], personal: [] });
  const [label, setLabel] = useState("");
  const [editing, setEditing] = useState<{ id: string; text: string; title?: string } | null>(null);
  // Removing a line and stopping a link take a second tap; this names the one being asked about.
  const [asking, setAsking] = useState<string | null>(null);
  // The line whose proof is open.
  const [openProof, setOpenProof] = useState<string | null>(null);
  const [fresh, setFresh] = useState<string | null>(null);
  const [copied, setCopied] = useState<string | null>(null);

  function load() {
    setView("loading");
    const fail = (failed: { message: string; off?: boolean }) => {
      if (failed.off) setView("off");
      else { setLoadError(failed.message); setView("error"); }
    };
    void Promise.all([loadCard(apiFetch), loadLinks(apiFetch), loadQuestions(apiFetch)]).then(([card, owned, passed]) => {
      if (!card.ok) return fail(card);
      if (!owned.ok) return fail(owned);
      if (!passed.ok) return fail(passed);
      setLines(card.value.lines);
      setLinks(owned.value.links);
      setQuestions(passed.value);
      setLimits({ maxLines: card.value.maxLines, maxChars: card.value.maxChars, maxLive: owned.value.maxLive, maxOwnWords: card.value.maxOwnWords, maxSectionChars: card.value.maxSectionChars });
      setView("ready");
    });
  }
  useEffect(load, []);

  // Links end and questions arrive while the page is open. They are read again when the owner
  // comes back to the tab; what was read before something was changed here is not used, and a
  // failed read leaves what is on screen.
  const changes = useRef(0);
  async function refresh() {
    const before = changes.current;
    const [owned, passed] = await Promise.all([loadLinks(apiFetch), loadQuestions(apiFetch)]);
    if (changes.current !== before) return;
    if (owned.ok) setLinks(owned.value.links);
    if (passed.ok) setQuestions(passed.value);
  }
  useEffect(() => {
    if (view !== "ready") return;
    const back = () => { if (document.visibilityState === "visible") void refresh(); };
    document.addEventListener("visibilitychange", back);
    return () => document.removeEventListener("visibilitychange", back);
  }, [view]);

  async function run<T>(key: string, work: Promise<Result<T>>, done: (value: T) => void) {
    changes.current += 1;
    setBusy(key);
    setNote(null);
    setAsking(null);
    const result = await work;
    changes.current += 1;
    setBusy(null);
    if (result.ok) done(result.value);
    else setNote({ at: key, tone: "error", text: result.message });
  }
  const noteAt = (key: string) => (note?.at === key ? <Notice tone={note.tone}>{note.text}</Notice> : null);
  const replaceLine = (next: CardLine) => setLines((current) => current.map((line) => (line.id === next.id ? next : line)));

  const askDraft = () =>
    run("draft", draftLines(apiFetch, tab), (drafted) => {
      setLines((current) => [...current.filter((line) => line.context !== tab), ...drafted.lines]);
      setNote({ at: "draft", ...draftNote(drafted) });
    });

  function tell(event: FormEvent) {
    event.preventDefault();
    const text = ownWords.trim();
    if (!text) return;
    void run("tell", tellOmi(apiFetch, text), (told) => {
      setLines(told.lines);
      // Kept when nothing came of it, so the owner can change it and try again.
      if (told.added.work + told.added.personal > 0) setOwnWords("");
      setNote({ at: "tell", ...toldNote(told) });
    });
  }

  const dropGap = (context: CardContext, text: string) => {
    setGaps((current) => ({ ...current, [context]: current[context].filter((gap) => gap.text !== text) }));
    setShownGaps((current) => ({ ...current, [context]: [...current[context], text] }));
  };
  function askGaps() {
    const context = tab;
    const skip = [...shownGaps[context], ...gaps[context].map((gap) => gap.text)];
    void run("gaps", findGaps(apiFetch, context, skip), (found) => {
      setShownGaps((current) => ({ ...current, [context]: skip }));
      setGaps((current) => ({ ...current, [context]: found }));
      const said = gapsNote(found.length, skip.length);
      if (said) setNote({ at: "gaps", ...said });
    });
  }
  function answer(gap: Gap) {
    const context = tab;
    const text = (gapAnswers[gap.text] ?? "").trim();
    if (!text) return;
    void run(`gap:${gap.text}`, answerGap(apiFetch, context, gap.text, text), (answered) => {
      setLines((current) => [...current.filter((line) => line.context !== context), ...answered.lines]);
      if (answered.added > 0) {
        dropGap(context, gap.text);
        setGapAnswers((current) => ({ ...current, [gap.text]: "" }));
      }
      // A line was made: say so under the list. None: say why next to the question.
      setNote({ at: answered.added > 0 ? "gaps" : `gap:${gap.text}`, ...gapAnsweredNote(answered) });
    });
  }

  function add(event: FormEvent) {
    event.preventDefault();
    const text = newLine.trim();
    if (!text) return;
    void run("add", addLine(apiFetch, tab, text), (line) => {
      setLines((current) => [...current, line]);
      setNewLine("");
    });
  }

  const approve = (line: CardLine) => run(`line:${line.id}`, changeLine(apiFetch, line.id, { status: "approved" }), replaceLine);
  const remove = (line: CardLine) =>
    run(`line:${line.id}`, changeLine(apiFetch, line.id, { status: "removed" }), () => setLines((current) => current.filter((item) => item.id !== line.id)));
  function saveEdit(line: CardLine) {
    const text = editing?.text.trim();
    const title = editing?.title?.trim();
    if (!text || (isSection(line) && !title)) return;
    const change = { ...(text !== line.text ? { text } : {}), ...(isSection(line) && title !== line.title ? { title } : {}) };
    if (!Object.keys(change).length) { setEditing(null); return; }
    void run(`line:${line.id}`, changeLine(apiFetch, line.id, change), (next) => {
      replaceLine(next);
      setEditing(null);
    });
  }

  function makeLink(event: FormEvent) {
    event.preventDefault();
    void run("link", createLink(apiFetch, tab, label.trim() || defaultLabel(tab, new Date())), (link) => {
      setLinks((current) => [link, ...current]);
      setFresh(link.id);
      setLabel("");
    });
  }
  const stopped = (link: OwnerLink): OwnerLink => ({ ...link, state: link.state === "expired" ? "expired" : "revoked", path: null });
  const stop = async (link: OwnerLink) => {
    const work = stopLink(apiFetch, link.id);
    await run(`link:${link.id}`, work, () => setLinks((current) => current.map((item) => (item.id === link.id ? stopped(item) : item))));
    // Most likely it had ended already: show how it stands now.
    if (!(await work).ok) await refresh();
  };
  const stopAll = () => run("links", stopAllLinks(apiFetch), () => setLinks((current) => current.map((item) => (item.path ? stopped(item) : item))));

  async function copy(link: OwnerLink, address: string) {
    setNote(null);
    if (await copyText(address)) {
      setCopied(link.id);
      window.setTimeout(() => setCopied((current) => (current === link.id ? null : current)), 2500);
      return;
    }
    // Could not reach the clipboard: leave the address selected so it can be copied by hand.
    (document.getElementById(`cd-address-${link.id}`) as HTMLInputElement | null)?.select();
    setNote({ at: `link:${link.id}`, tone: "info", text: "Could not copy by itself. The address is selected: copy it from here." });
  }

  const frame = (body: ReactNode) => (
    <section className="screen cd">
      <button type="button" className="pf-back" onClick={onProfile}><ChevronLeft aria-hidden="true" />Profile</button>
      {body}
    </section>
  );
  if (view === "loading") return frame(<StateView kind="loading" title="Loading your card…" />);
  if (view === "off") return frame(<StateView kind="empty" title="Not switched on yet" detail="Ask my AI links are not available on this server yet." />);
  if (view === "error") return frame(<StateView kind="error" title="Couldn't load your card" detail={loadError} onRetry={load} />);

  const { live, drafts } = linesOf(lines, tab);
  const full = live.length + drafts.length >= limits.maxLines;
  const block = linkBlock(lines, tab, links, limits.maxLive);
  const now = new Date();
  const tabName = contextLabel(tab);

  // What a line of Omi's rests on: one message of the owner's right under it, the rest on a tap.
  // The owner's own messages behind something Omi wrote, with where each was said.
  const quoteList = (quotes: ProofQuote[]) => (
    <ul className="cd-quotes" aria-label="What you said">
      {quotes.map((quote, at) => {
        const where = quote.conversation_id && quote.message_index !== null ? evidenceChatPath({ conversation_id: quote.conversation_id, message_index: quote.message_index }) : null;
        return (
          <li key={at}>
            <span>“{quote.quote}”</span>
            <small>
              {quote.sent_at ? new Date(quote.sent_at).toLocaleDateString(undefined, { day: "numeric", month: "short", year: "numeric" }) : ""}
              {where || quote.shared ? (quote.sent_at ? " · " : "") : ""}
              {where ? <a href={where} onClick={(event) => { event.preventDefault(); openInChat(where); }}>Open in chat</a> : quote.shared ? "From a chat you shared with Omi" : null}
            </small>
          </li>
        );
      })}
    </ul>
  );

  const proofBox = (line: CardLine) => {
    if (!fromWhatOmiKnows(line)) return null;
    const proof = line.proof ?? [];
    const summary = proofSummary(proof);
    const open = openProof === line.id;
    return (
      <div className="cd-proof">
        <p className={`cd-proof-first ${summary.missing ? "is-missing" : ""}`}>{summary.text}</p>
        {proof.length ? (
          <button type="button" className="cd-proof-toggle" aria-expanded={open} onClick={() => setOpenProof(open ? null : line.id)}>{proofToggle(proof, open)}<ChevronDown aria-hidden="true" /></button>
        ) : null}
        {open ? proof.map((item, index) => (
          <div key={index} className="cd-proof-item">
            <p className="cd-proof-source"><b>{proofLabel(item.kind)}:</b> {item.text}</p>
            {item.quotes.length ? (
              quoteList(item.quotes)
            ) : (
              <p className="cd-no-proof">The messages behind this are no longer available.</p>
            )}
          </div>
        )) : null}
      </div>
    );
  };

  // A section's proof: each sentence with the owner's own messages a second model found behind it.
  const sectionProof = (line: CardLine) => {
    const open = openProof === line.id;
    return (
      <div className="cd-proof">
        <button type="button" className="cd-proof-toggle" aria-expanded={open} onClick={() => setOpenProof(open ? null : line.id)}>{sectionProofToggle(line, open)}<ChevronDown aria-hidden="true" /></button>
        {open ? (
          <ol className="cd-sentences">
            {(line.sentences ?? []).map((sentence, index) => (
              <li key={index}>
                <p className="cd-proof-source">{sentence.text}</p>
                {sentence.quotes.length ? (
                  quoteList(sentence.quotes)
                ) : (
                  <p className="cd-no-proof">{sentenceNote(sentence)}</p>
                )}
              </li>
            ))}
          </ol>
        ) : null}
      </div>
    );
  };

  const lineRow = (line: CardLine) => {
    const key = `line:${line.id}`;
    const working = busy === key;
    const section = isSection(line);
    const maxChars = section ? limits.maxSectionChars : limits.maxChars;
    return (
      <li key={line.id} className={`cd-line ${section ? "cd-section" : ""} ${line.status === "draft" ? "is-draft" : ""}`}>
        {editing?.id === line.id ? (
          <form className="cd-line-edit" onSubmit={(event) => { event.preventDefault(); saveEdit(line); }}>
            {section ? (
              <>
                <label className="sr-only" htmlFor={`cd-edit-title-${line.id}`}>Title of this section</label>
                <input id={`cd-edit-title-${line.id}`} className="cd-edit-title" value={editing.title ?? ""} maxLength={48} onChange={(event) => setEditing({ ...editing, title: event.target.value })} />
              </>
            ) : null}
            <label className="sr-only" htmlFor={`cd-edit-${line.id}`}>{section ? "Edit this section" : "Edit this line"}</label>
            <textarea
              id={`cd-edit-${line.id}`}
              value={editing.text}
              maxLength={maxChars}
              rows={section ? 6 : 2}
              autoFocus
              onChange={(event) => setEditing({ ...editing, text: event.target.value })}
              onKeyDown={(event) => { if (event.key === "Enter" && !event.shiftKey) { event.preventDefault(); saveEdit(line); } }}
            />
            {section ? <p className="cd-hint">A sentence you change becomes your own words and no longer shows proof.</p> : null}
            <div className="cd-actions">
              <span className="cd-count">{editing.text.length}/{maxChars}</span>
              <button type="button" className="cd-btn is-quiet" onClick={() => setEditing(null)} disabled={working}>Cancel</button>
              <button type="submit" className="cd-btn" disabled={working || !editing.text.trim() || (section && !editing.title?.trim())}>{working ? "Checking…" : "Save"}</button>
            </div>
          </form>
        ) : (
          <>
            {section ? <h3 className="cd-section-title">{line.title}</h3> : null}
            <p className="cd-line-text">{line.text}</p>
            {section ? sectionProof(line) : proofBox(line)}
            <div className="cd-line-foot">
              <span className="cd-source">{sourceNote(line)}</span>
              {asking === key ? (
                <span className="cd-actions">
                  <span className="cd-ask">{section ? "Remove this section?" : "Remove this line?"}</span>
                  <button type="button" className="cd-btn is-quiet" onClick={() => setAsking(null)}>Keep</button>
                  <button type="button" className="cd-btn is-danger" onClick={() => void remove(line)}>Remove</button>
                </span>
              ) : (
                <span className="cd-actions">
                  <button type="button" className="cd-btn is-quiet" onClick={() => setAsking(key)} disabled={Boolean(busy)}>Remove</button>
                  <button type="button" className="cd-btn is-quiet" onClick={() => { setEditing({ id: line.id, text: line.text, title: line.title }); setAsking(null); setNote(null); }} disabled={Boolean(busy)}><Pencil aria-hidden="true" />Edit</button>
                  {line.status === "draft" ? (
                    <button type="button" className="cd-btn" onClick={() => void approve(line)} disabled={Boolean(busy)}>{working ? "Checking…" : <><Check aria-hidden="true" />Approve</>}</button>
                  ) : null}
                </span>
              )}
            </div>
          </>
        )}
        {noteAt(key)}
      </li>
    );
  };

  const gapRow = (gap: Gap) => {
    const key = `gap:${gap.text}`;
    const working = busy === key;
    const typed = gapAnswers[gap.text] ?? "";
    return (
      <li key={gap.text} className="cd-line cd-gap">
        <p className="cd-line-text">{gap.text}</p>
        <span className="cd-source">{gapSource(gap)}</span>
        <form className="cd-add" onSubmit={(event) => { event.preventDefault(); answer(gap); }}>
          <label className="sr-only" htmlFor={`cd-gap-${gap.text}`}>Your answer to: {gap.text}</label>
          <input id={`cd-gap-${gap.text}`} value={typed} maxLength={MAX_GAP_ANSWER} placeholder="Your answer, in your own words" onChange={(event) => setGapAnswers((current) => ({ ...current, [gap.text]: event.target.value }))} disabled={working || full} />
          <button type="button" className="cd-btn is-quiet" onClick={() => { dropGap(tab, gap.text); setNote(null); }} disabled={Boolean(busy)}>Skip</button>
          <button type="submit" className="cd-btn" disabled={Boolean(busy) || full || !typed.trim()}>{working ? "Omi is writing…" : "Add"}</button>
        </form>
        {noteAt(key)}
      </li>
    );
  };

  const linkRow = (link: OwnerLink) => {
    const key = `link:${link.id}`;
    const status = linkStatus(link, now);
    const address = linkAddress(window.location.origin, link);
    const showLog = logOf === link.id;
    const logButton = link.question_count > 0 ? (
      <button type="button" className="cd-btn is-quiet" aria-expanded={showLog} onClick={() => setLogOf(showLog ? null : link.id)}>
        <MessagesSquare aria-hidden="true" />{showLog ? "Hide questions" : `Questions (${link.question_count})`}
      </button>
    ) : null;
    return (
      <li key={link.id} className={`cd-link ${address ? "" : "is-over"} ${fresh === link.id ? "is-fresh" : ""}`}>
        <div className="cd-link-top">
          <strong>{link.label}</strong>
          <span className="cd-chip">{contextLabel(link.context)}</span>
          <span className={`cd-state is-${link.state}`}>{status.label}</span>
        </div>
        <p className="cd-link-detail">{status.detail}</p>
        {address && link.path ? (
          <>
            <div className="cd-address">
              <input id={`cd-address-${link.id}`} readOnly value={address} aria-label={`Address of ${link.label}`} onFocus={(event) => event.currentTarget.select()} />
              <button type="button" className="cd-btn" onClick={() => void copy(link, address)}>{copied === link.id ? <><Check aria-hidden="true" />Copied</> : <><Copy aria-hidden="true" />Copy</>}</button>
            </div>
            {asking === key ? (
              <div className="cd-actions">
                <span className="cd-ask">Stop this link? It cannot be started again.</span>
                <button type="button" className="cd-btn is-quiet" onClick={() => setAsking(null)}>Keep</button>
                <button type="button" className="cd-btn is-danger" onClick={() => void stop(link)}>Stop</button>
              </div>
            ) : (
              <div className="cd-actions">
                <a className="cd-btn is-quiet" href={link.path} target="_blank" rel="noreferrer"><ExternalLink aria-hidden="true" />See it as a visitor</a>
                {logButton}
                <button type="button" className="cd-btn is-quiet" onClick={() => setAsking(key)} disabled={Boolean(busy)}>{busy === key ? "Stopping…" : "Stop"}</button>
              </div>
            )}
          </>
        ) : logButton ? (
          <div className="cd-actions">{logButton}</div>
        ) : null}
        {noteAt(key)}
        {showLog ? <CardLog link={link} /> : null}
      </li>
    );
  };

  return frame(
    <>
      <header className="cd-intro">
        <h1>Ask my AI</h1>
        <p>Share a link and people can ask an AI about you. It answers only from the lines on your card. It cannot see your chats or your memories.</p>
      </header>

      <CardInbox
        questions={questions}
        onChange={(change) => { changes.current += 1; setQuestions(change); }}
        onLine={(line) => setLines((current) => [...current, line])}
        maxChars={limits.maxChars}
        fallbackContext={tab}
      />

      <div className="cd-tabs" role="tablist" aria-label="Which card">
        {CARD_CONTEXTS.map((context) => (
          <button type="button" role="tab" key={context} aria-selected={tab === context} onClick={() => { setTab(context); setEditing(null); setAsking(null); setNote(null); }}>
            {contextLabel(context)}<span>{linesOf(lines, context).live.length}</span>
          </button>
        ))}
      </div>

      <section className="pf-panel cd-panel" aria-labelledby="cd-live-title">
        <div className="cd-head">
          <h2 id="cd-live-title">On your {tabName} card</h2>
          <span className="cd-count">{cardCount(live)}</span>
        </div>
        {live.length ? <ul className="cd-lines">{live.map(lineRow)}</ul> : <p className="cd-empty">Nothing yet. Approve a section below, or write a line.</p>}
        <form className="cd-add" onSubmit={add}>
          <label className="sr-only" htmlFor="cd-new-line">Write a line for your {tabName} card</label>
          <input id="cd-new-line" value={newLine} maxLength={limits.maxChars} placeholder={tab === "work" ? "Like: I mentor first-time founders on weekends." : "Like: I am always up for a late chai and a long walk."} onChange={(event) => setNewLine(event.target.value)} disabled={full} />
          <button type="submit" className="cd-btn" disabled={full || busy === "add" || !newLine.trim()}>{busy === "add" ? "Checking…" : "Add"}</button>
        </form>
        <p className="cd-hint">{full ? "This card is full. Remove a line to make room." : "A line you write goes on your card at once. Some private topics can never go on a card; you are told if a line touches one."}</p>
        {noteAt("add")}
      </section>

      <section className="pf-panel cd-panel" aria-labelledby="cd-drafts-title">
        <div className="cd-head">
          <h2 id="cd-drafts-title">Drafts from Omi</h2>
        </div>
        <p className="cd-hint">Omi writes your {tabName} card from your own messages to it, as a few short sections. Every sentence shows the messages it is based on. A draft is not on your card until you approve it.</p>
        {drafts.length ? <ul className="cd-lines">{drafts.map(lineRow)}</ul> : null}
        <button type="button" className="cd-btn is-wide" onClick={() => void askDraft()} disabled={full || Boolean(busy)}>
          <Sparkles aria-hidden="true" />{busy === "draft" ? "Omi is reading your messages…" : drafts.some(isSection) ? "Write again" : "Ask Omi to write my card"}
        </button>
        {busy === "draft" ? <p className="cd-hint" role="status">This can take up to a minute.</p> : drafts.some(isSection) ? <p className="cd-hint">Writing again replaces the drafts you have not approved.</p> : null}
        {noteAt("draft")}
        <form className="cd-tell" onSubmit={tell}>
          <label htmlFor="cd-own-words">Tell Omi in your own words</label>
          <textarea
            id="cd-own-words"
            value={ownWords}
            maxLength={limits.maxOwnWords}
            rows={4}
            placeholder="Write or paste a few lines about yourself: what you do, what you enjoy, what you are looking for."
            onChange={(event) => setOwnWords(event.target.value)}
            disabled={busy === "tell"}
          />
          <div className="cd-actions">
            <span className="cd-count">{ownWords.length}/{limits.maxOwnWords}</span>
            <button type="submit" className="cd-btn" disabled={Boolean(busy) || !ownWords.trim()}>{busy === "tell" ? "Omi is writing…" : "Turn into lines"}</button>
          </div>
          <p className="cd-hint">Omi turns it into draft lines and puts each on the card it fits, Work or Personal. Omi does not keep what you write here, only the lines.</p>
          {noteAt("tell")}
        </form>
      </section>

      <section className="pf-panel cd-panel" aria-labelledby="cd-gaps-title">
        <div className="cd-head">
          <h2 id="cd-gaps-title">What your {tabName} card cannot answer</h2>
        </div>
        <p className="cd-hint">Omi can look for questions visitors asked, or would ask, that this card has no answer for. Answer one in your own words and Omi writes it as a draft line. Your answer is not kept, only the line.</p>
        {gaps[tab].length ? <ul className="cd-lines">{gaps[tab].map(gapRow)}</ul> : null}
        <button type="button" className="cd-btn is-wide" onClick={askGaps} disabled={Boolean(busy)}>
          <Search aria-hidden="true" />{busy === "gaps" ? "Omi is looking…" : gaps[tab].length ? "Show other questions" : shownGaps[tab].length ? "Look again" : "Find what is missing"}
        </button>
        {noteAt("gaps")}
      </section>

      <section className="pf-panel cd-panel" aria-labelledby="cd-links-title">
        <div className="cd-head">
          <h2 id="cd-links-title">Your links</h2>
          {runningLinks(links).length > 1 ? (
            asking === "links" ? (
              <span className="cd-actions">
                <span className="cd-ask">Stop every link?</span>
                <button type="button" className="cd-btn is-quiet" onClick={() => setAsking(null)}>Keep</button>
                <button type="button" className="cd-btn is-danger" onClick={() => void stopAll()}>Stop all</button>
              </span>
            ) : (
              <button type="button" className="cd-btn is-quiet" onClick={() => setAsking("links")} disabled={Boolean(busy)}>Stop all</button>
            )
          ) : null}
        </div>
        <p className="cd-hint">A link opens one card. It stops by itself after some days or questions, and you can stop it any time.</p>
        <form className="cd-add" onSubmit={makeLink}>
          <label className="sr-only" htmlFor="cd-label">A name for this link. Only you see it.</label>
          <input id="cd-label" value={label} maxLength={MAX_LABEL} placeholder="Where will it go? Like: Instagram bio" onChange={(event) => setLabel(event.target.value)} disabled={Boolean(block)} />
          <button type="submit" className="cd-btn" disabled={Boolean(block) || Boolean(busy)}>{busy === "link" ? "Creating…" : `Create ${tabName} link`}</button>
        </form>
        <p className="cd-hint">{block ?? "The name is only for you. Visitors never see it."}</p>
        {noteAt("link")}
        {noteAt("links")}
        {links.length ? <ul className="cd-links">{links.map(linkRow)}</ul> : null}
      </section>
    </>,
  );
}

function openInChat(path: string) {
  window.history.pushState({}, "", path);
  window.dispatchEvent(new PopStateEvent("popstate"));
}
