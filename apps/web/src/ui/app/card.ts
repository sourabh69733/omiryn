// The owner side of an "ask my AI" link: the card (the only lines a visitor's AI may answer
// from), the links, what visitors asked, and the questions they passed on. A line Omi drafted
// is not on the card until the owner approves it; a line the owner writes is on it at once.
// The server checks every line for never topics.
import { apiErrorMessage } from "../../lib/apiError";

export type CardContext = "work" | "personal";
export const CARD_CONTEXTS: readonly CardContext[] = ["work", "personal"];
export const contextLabel = (context: CardContext) => (context === "work" ? "Work" : "Personal");

/** One of the owner's own messages behind a source. No place in chat when the index is null. */
/** `shared`: said in a chat the owner shared with Omi (an upload), which cannot be opened in the app. */
export type ProofQuote = { quote: string; conversation_id: string | null; message_index: number | null; sent_at: string | null; shared?: boolean };
/** What a line was written from: the vibe line, Omi's note or the memory, and the messages behind it. */
export type LineProof = { kind: "vibe" | "note" | "memory"; text: string; quotes: ProofQuote[] };

export type CardLine = {
  id: string;
  context: CardContext;
  text: string;
  source_kind: "vibe" | "memory" | "note" | "told" | "owner" | "answer" | "messages";
  status: "draft" | "approved";
  /** Only on lines Omi wrote from what it knows; the owner's page shows it under the line. */
  proof?: LineProof[];
  /** Only on a section (source "messages"): its title and its sentences. `text` is the paragraph. */
  title?: string;
  sentences?: SectionSentence[];
};
/** One sentence of a section. `own`: the owner wrote or changed it, so it has no proof to show. */
export type SectionSentence = { text: string; own: boolean; quotes: ProofQuote[] };

export type OwnerLink = {
  id: string;
  context: CardContext;
  label: string;
  state: "active" | "full" | "expired" | "revoked";
  expires_at: string | null;
  max_questions: number;
  question_count: number;
  /** "/s/<token>" while the link can still be opened, else null. */
  path: string | null;
};

/** One question of a visitor chat and what the visitor was told. */
export type LogTurn = {
  /** Its place in the chat, from 0. */
  n: number;
  question: string;
  answer: string;
  /** False: the card did not answer and the visitor got the fixed line. */
  answered: boolean;
  /** Only a part was answered; `reason` says why. */
  partial: boolean;
  /** It said something about the owner, so it can be marked as wrong. A greeting cannot. */
  can_flag: boolean;
  reason: string | null;
  at: string | null;
  /** The owner marked this answer as wrong. */
  flagged: boolean;
  passed_on: "open" | "answered" | "dismissed" | null;
};
export type LogChat = { id: string; started_at: string | null; last_at: string | null; turns: LogTurn[] };

/** A question a visitor passed on to the owner. */
export type InboxQuestion = {
  id: string;
  link_id: string;
  link_label: string | null;
  context: CardContext | null;
  question: string;
  visitor_name: string | null;
  status: "open" | "answered" | "dismissed";
  answer: string | null;
  created_at: string | null;
  /** The card line written from this answer, if the owner added one. */
  card_line_id: string | null;
  /** The visitor can still open the link, and so read an answer. */
  link_open: boolean;
};
export const MAX_ANSWER = 500;

export type Card = { lines: CardLine[]; maxLines: number; maxChars: number; maxOwnWords: number; maxSectionChars: number };
export type Links = { links: OwnerLink[]; maxLive: number; openQuestions: number };
/** What came of asking Omi to write a card. `refused`: private topics it left out, as the owner reads them. */
export type Drafted = { added: number; reason: string | null; refused: string[]; lines: CardLine[] };
/** What came of the owner's own words. `added`: new drafts per card. `refused`: private topics
 *  that kept something off a card, as the owner reads them. `lines`: both cards afterwards. */
/** A question the card cannot answer yet. `asked`: how many visitors asked it; 0 when it is Omi's guess. */
export type Gap = { text: string; asked: number };
/** What came of answering one gap: new drafts on that card. `lines` is that card afterwards. */
export type GapAnswered = { added: number; refused: string[]; full: boolean; lines: CardLine[] };
export const MAX_GAP_ANSWER = 500;
export type Told = { added: Record<CardContext, number>; refused: string[]; full: CardContext[]; lines: CardLine[] };

/** `off`: the feature is not switched on for this server. */
export type Result<T> = { ok: true; value: T } | { ok: false; message: string; off?: boolean };

// ---- What the page shows ----

/** The lines of one card: what a visitor's AI may use, and Omi's drafts waiting for a yes. */
/** A section: a title and a short paragraph Omi wrote from the owner's own messages. */
export const isSection = (line: Pick<CardLine, "sentences">) => Array.isArray(line.sentences) && line.sentences.length > 0;

/** One card's lines, approved and drafts, sections first in each. */
export function linesOf(lines: CardLine[], context: CardContext) {
  const own = lines.filter((line) => line.context === context);
  const sectionsFirst = (items: CardLine[]) => [...items.filter(isSection), ...items.filter((line) => !isSection(line))];
  return { live: sectionsFirst(own.filter((line) => line.status === "approved")), drafts: sectionsFirst(own.filter((line) => line.status === "draft")) };
}

/** How many things are on a card, in words. */
export function cardCount(live: CardLine[]): string {
  const sections = live.filter(isSection).length;
  const single = live.length - sections;
  const parts = [sections ? `${sections} ${sections === 1 ? "section" : "sections"}` : "", single ? `${single} ${single === 1 ? "line" : "lines"}` : ""].filter(Boolean);
  return parts.join(", ") || "Empty";
}

/** How many of the owner's messages stand behind a section. */
export const sectionMessages = (line: Pick<CardLine, "sentences">) => (line.sentences ?? []).reduce((sum, sentence) => sum + sentence.quotes.length, 0);

/** The button that opens a section's proof. */
export function sectionProofToggle(line: Pick<CardLine, "sentences">, open: boolean): string {
  if (open) return "Hide proof";
  const messages = sectionMessages(line);
  return messages ? `See the proof (${messages} ${messages === 1 ? "message" : "messages"})` : "See the proof";
}

/** What to say under a sentence that has no message to show. */
export function sentenceNote(sentence: Pick<SectionSentence, "own" | "quotes">): string | null {
  if (sentence.quotes.length) return null;
  return sentence.own ? "Your own words." : "The messages behind this are no longer available.";
}

export function sourceNote(line: Pick<CardLine, "source_kind">): string {
  if (line.source_kind === "messages") return "Written by Omi from your own messages";
  if (line.source_kind === "owner") return "Your words";
  if (line.source_kind === "answer") return "From an answer you gave";
  if (line.source_kind === "told") return "Written by Omi from what you told it";
  return "Written by Omi from what it knows about you";
}

/** Lines Omi wrote from what it already knows: each must be able to show what it rests on. */
export const fromWhatOmiKnows = (line: Pick<CardLine, "source_kind">) => line.source_kind === "vibe" || line.source_kind === "note" || line.source_kind === "memory";

/** Where a piece of proof comes from, in the owner's words. */
export function proofLabel(kind: LineProof["kind"]): string {
  if (kind === "vibe") return "From your vibe";
  if (kind === "note") return "Omi's note about you";
  return "Omi remembers";
}

/** The newest message of the owner behind a line, shown right under it. */
export function firstQuote(proof: LineProof[] | undefined): ProofQuote | null {
  for (const item of proof ?? []) if (item.quotes.length) return item.quotes[0];
  return null;
}

/** The one line shown under a line of Omi's before the proof is opened. */
export function proofSummary(proof: LineProof[] | undefined): { text: string; missing: boolean } {
  const quote = firstQuote(proof);
  if (quote) return { text: `You said: “${quote.quote}”`, missing: false };
  if (proof?.length) return { text: `${proofLabel(proof[0].kind)}: ${proof[0].text}`, missing: false };
  return { text: "Omi cannot show what this line is based on any more. Remove it if it does not sound like you.", missing: true };
}

/** The button that opens the full proof. */
export function proofToggle(proof: LineProof[] | undefined, open: boolean): string {
  if (open) return "Hide proof";
  const messages = (proof ?? []).reduce((sum, item) => sum + item.quotes.length, 0);
  return messages > 1 ? `See the proof (${messages} messages)` : "See the proof";
}

/** What to say after asking Omi for drafts. */
export function draftNote(drafted: Pick<Drafted, "added" | "reason"> & { refused?: string[] }): { tone: "success" | "info"; text: string } {
  if (drafted.reason === "card_full") return { tone: "info", text: "This card is full. Remove something to make room." };
  if (drafted.reason === "no_messages" || drafted.reason === "no_sources") return { tone: "info", text: "Omi has not heard enough from you yet. Chat with Omi a little, or tell it about yourself below." };
  const priv = drafted.refused?.length ? `a private topic: ${drafted.refused.join(", ")}.` : "";
  // Nothing written because what Omi found is private: say that, not that proof was missing.
  if (drafted.added < 1 && priv) return { tone: "info", text: `Omi wrote nothing for this card. What it found touches ${priv} Tell it more about yourself below, or write a line yourself.` };
  if (drafted.added < 1) return { tone: "info", text: "Omi found nothing new in your messages that it could back with proof. Tell it more about yourself below, or write a line yourself." };
  const left = priv ? ` It left out what touches ${priv}` : "";
  return { tone: "success", text: `Omi wrote ${drafted.added} ${drafted.added === 1 ? "section" : "sections"} from your own messages. Nothing is on your card until you approve it.${left}` };
}

const listed = (items: string[]) => (items.length < 2 ? items.join("") : `${items.slice(0, -1).join(", ")} and ${items[items.length - 1]}`);

/** What to say after the owner told Omi about themselves. */
export function toldNote(told: Pick<Told, "added" | "refused" | "full">): { tone: "success" | "info"; text: string } {
  const parts = CARD_CONTEXTS.filter((context) => told.added[context] > 0).map(
    (context) => `${told.added[context]} ${told.added[context] === 1 ? "line" : "lines"} for your ${contextLabel(context)} card`,
  );
  const leftOut = told.refused.length ? ` It left out what touches ${listed(told.refused)}: a card cannot hold that.` : "";
  const full = told.full.length ? ` Your ${listed(told.full.map(contextLabel))} ${told.full.length === 1 ? "card is" : "cards are"} full, so nothing was added there.` : "";
  if (!parts.length) {
    if (told.full.length === CARD_CONTEXTS.length) return { tone: "info", text: "Both cards are full. Remove a line to make room." };
    return { tone: "info", text: `Omi found nothing new to add from that.${leftOut}${full}` };
  }
  return { tone: "success", text: `Omi drafted ${listed(parts)}. Nothing is on a card until you approve it.${leftOut}${full}` };
}

/** Who asked: "2 visitors asked this", "A visitor asked this", or Omi's own guess. */
export function gapSource(gap: Pick<Gap, "asked">): string {
  if (gap.asked > 1) return `${gap.asked} visitors asked this`;
  if (gap.asked === 1) return "A visitor asked this";
  return "People may ask this";
}

/** What to say after asking Omi for gaps. */
export function gapsNote(found: number, alreadyShown: number): { tone: "success" | "info"; text: string } | null {
  if (found > 0) return null;
  if (alreadyShown > 0) return { tone: "info", text: "Omi has no more questions for this card right now." };
  return { tone: "info", text: "Omi found nothing your card leaves open right now. It looks again as visitors ask more." };
}

/** What to say after the owner answered a gap. */
export function gapAnsweredNote(answered: Pick<GapAnswered, "added" | "refused" | "full">): { tone: "success" | "info"; text: string } {
  const leftOut = answered.refused.length ? ` It left out what touches ${listed(answered.refused)}: a card cannot hold that.` : "";
  if (answered.full) return { tone: "info", text: "This card is full. Remove a line to make room." };
  if (answered.added < 1) return { tone: "info", text: `Omi could not make a line from that answer.${leftOut}` };
  return { tone: "success", text: `Omi drafted ${answered.added} ${answered.added === 1 ? "line" : "lines"} from your answer. ${answered.added === 1 ? "It waits" : "They wait"} in Drafts from Omi until you approve.${leftOut}` };
}

/** Links that can still be opened. */
export const runningLinks = (links: OwnerLink[]) => links.filter((link) => link.path);

/** Why a new link cannot be made now, or null when it can. */
export function linkBlock(lines: CardLine[], context: CardContext, links: OwnerLink[], maxLive: number): string | null {
  if (!linesOf(lines, context).live.length) return `Put at least one line on your ${contextLabel(context)} card first.`;
  if (runningLinks(links).length >= maxLive) return `You can have ${maxLive} links running. Stop one first.`;
  return null;
}

const MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];

/** The owner's own name for a link when they typed none: "Work link, 8 Dec". */
export function defaultLabel(context: CardContext, now: Date): string {
  return `${contextLabel(context)} link, ${now.getDate()} ${MONTHS[now.getMonth()]}`;
}

export const linkAddress = (origin: string, link: Pick<OwnerLink, "path">) => (link.path ? `${origin.replace(/\/+$/, "")}${link.path}` : null);

const DAY = 24 * 60 * 60 * 1000;

function endsIn(expiresAt: string | null, now: Date): string {
  const end = expiresAt ? Date.parse(expiresAt) : NaN;
  if (Number.isNaN(end)) return "";
  const days = Math.ceil((end - now.getTime()) / DAY);
  if (days <= 1) return "ends within a day";
  return `ends in ${days} days`;
}

/** One line on where a link stands. */
export function linkStatus(link: OwnerLink, now: Date): { label: string; detail: string; running: boolean } {
  const asked = `${link.question_count} of ${link.max_questions} questions asked`;
  if (link.state === "revoked") return { label: "Stopped", detail: asked, running: false };
  if (link.state === "expired") return { label: "Ended", detail: asked, running: false };
  if (link.state === "full") return { label: "Full", detail: "It has had all its questions. It answers no more.", running: false };
  return { label: "Running", detail: [asked, endsIn(link.expires_at, now)].filter(Boolean).join(", "), running: true };
}

// ---- What visitors asked ----

/** "just now", "5 min ago", "3 hours ago", "2 days ago", then the day. */
export function agoText(iso: string | null, now: Date): string {
  const then = iso ? Date.parse(iso) : NaN;
  if (Number.isNaN(then)) return "";
  const minutes = Math.floor((now.getTime() - then) / 60000);
  if (minutes < 1) return "just now";
  if (minutes < 60) return `${minutes} min ago`;
  const hours = Math.floor(minutes / 60);
  if (hours < 24) return `${hours} ${hours === 1 ? "hour" : "hours"} ago`;
  const days = Math.floor(hours / 24);
  if (days < 7) return `${days} ${days === 1 ? "day" : "days"} ago`;
  const date = new Date(then);
  return `${date.getDate()} ${MONTHS[date.getMonth()]}`;
}

const NOT_ON_CARD = ["not_known", "no_card_line", "not_on_card", "empty_card"];

/** Why the card did not answer, said plainly to the owner. The visitor never sees a reason. */
export function unansweredNote(turn: Pick<LogTurn, "reason">): string {
  if (NOT_ON_CARD.includes(turn.reason ?? "")) return "Not answered: your card does not cover this.";
  if (turn.reason === "never_topic") return "Not answered: it touches a topic a card cannot hold.";
  return "Not answered: the AI was not sure enough.";
}

/** Why a part of the question got no answer. */
export const partialNote = (turn: Pick<LogTurn, "reason">) =>
  NOT_ON_CARD.includes(turn.reason ?? "") ? "Answered in part: your card does not cover the rest." : "Answered in part: the AI was not sure enough of the rest.";

export function passedOnNote(turn: Pick<LogTurn, "passed_on">): string | null {
  if (turn.passed_on === "open") return "Passed on to you. It is waiting above.";
  if (turn.passed_on === "answered") return "Passed on to you. You answered it.";
  if (turn.passed_on === "dismissed") return "Passed on to you. You dropped it.";
  return null;
}

/** One line about a chat: "3 questions, 2 hours ago". */
export function chatSummary(chat: LogChat, now: Date): string {
  const count = `${chat.turns.length} ${chat.turns.length === 1 ? "question" : "questions"}`;
  return [count, agoText(chat.last_at, now)].filter(Boolean).join(", ");
}

/** Waiting questions first as they came, then the ones already answered. Dropped ones are not shown. */
export function inboxOf(questions: InboxQuestion[]) {
  return { open: questions.filter((question) => question.status === "open"), answered: questions.filter((question) => question.status === "answered") };
}

/** What the owner is told about who can read an answer: before it is sent, and after. Nobody is
 *  told that an answer is there, so it never says the visitor will see it. */
export const answerReach = (question: Pick<InboxQuestion, "link_open">) =>
  question.link_open
    ? { before: null, after: "Sent. The visitor can read it if they open your link again in the same browser." }
    : { before: "This link has ended, so the visitor can't read an answer any more. You can still write one and add it to your card.", after: "Saved. The link has ended, so the visitor can't read it." };

/** "Asha asked on Instagram bio" or "A visitor asked on Instagram bio". */
export function askedBy(question: Pick<InboxQuestion, "visitor_name" | "link_label">): string {
  const who = question.visitor_name?.trim() || "A visitor";
  return question.link_label ? `${who} asked on ${question.link_label}` : `${who} asked`;
}

/** An answer as the start of a card line: one line, cut to what a card line may hold. */
export const lineFromAnswer = (answer: string, maxChars: number) => answer.split(/\s+/).filter(Boolean).join(" ").slice(0, maxChars).trim();

// ---- Calls. The page passes its signed-in fetch; tests pass a made-up one. ----

export type Call = (input: string, init?: RequestInit) => Promise<Response>;

async function send<T>(call: Call, path: string, init: RequestInit | undefined, fallback: string, read: (body: Record<string, unknown>) => T): Promise<Result<T>> {
  try {
    const response = await call(path, init);
    if (!response.ok) return { ok: false, message: await apiErrorMessage(response, fallback), off: response.status === 404 };
    return { ok: true, value: read((await response.json()) as Record<string, unknown>) };
  } catch {
    return { ok: false, message: fallback };
  }
}

const json = (method: string, body?: unknown): RequestInit => (body === undefined ? { method } : { method, headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) });
const list = <T>(value: unknown) => (Array.isArray(value) ? (value as T[]) : []);
const count = (value: unknown, fallback: number) => (typeof value === "number" && value > 0 ? value : fallback);

export const loadCard = (call: Call) =>
  send<Card>(call, "/api/me/card", undefined, "Could not load your card.", (body) => ({ lines: list<CardLine>(body.lines), maxLines: count(body.max_lines, 30), maxChars: count(body.max_chars, 160), maxOwnWords: count(body.max_own_words, 3000), maxSectionChars: count(body.max_section_chars, 900) }));

export const loadLinks = (call: Call) =>
  send<Links>(call, "/api/me/links", undefined, "Could not load your links.", (body) => ({ links: list<OwnerLink>(body.links), maxLive: count(body.max_live, 10), openQuestions: count(body.open_questions, 0) }));

/** Omi writes one card as sections, from the owner's own messages. `lines` is that card afterwards. */
export const draftLines = (call: Call, context: CardContext) =>
  send<Drafted>(call, "/api/me/card/draft", json("POST", { context }), "Omi could not write your card right now. Try again in a minute.", (body) => ({
    added: list(body.added).length,
    reason: typeof body.reason === "string" ? body.reason : null,
    refused: list<string>(body.refused),
    lines: list<CardLine>(body.lines),
  }));

/** The owner tells Omi about themselves; Omi turns it into drafts on both cards. The text is not kept. */
export const tellOmi = (call: Call, text: string) =>
  send<Told>(call, "/api/me/card/tell", json("POST", { text }), "Omi could not write lines right now. Try again in a minute.", (body) => {
    const added = list<CardLine>(body.added);
    return {
      added: { work: added.filter((line) => line.context === "work").length, personal: added.filter((line) => line.context === "personal").length },
      refused: list<string>(body.refused),
      full: list<CardContext>(body.full),
      lines: list<CardLine>(body.lines),
    };
  });

/** Questions this card cannot answer yet. `skip`: questions already shown and not answered. */
export const findGaps = (call: Call, context: CardContext, skip: string[] = []) =>
  send<Gap[]>(call, "/api/me/card/gaps", json("POST", { context, skip: skip.slice(-40) }), "Omi could not look for gaps right now. Try again in a minute.", (body) =>
    list<Gap>(body.gaps).map((gap) => ({ text: String(gap.text), asked: typeof gap.asked === "number" ? gap.asked : 0 })),
  );

/** The owner answers one gap; Omi writes the answer as drafts on that card. The answer is not kept. */
export const answerGap = (call: Call, context: CardContext, question: string, answer: string) =>
  send<GapAnswered>(call, "/api/me/card/gaps/answer", json("POST", { context, question, answer }), "Omi could not write a line right now. Try again in a minute.", (body) => ({
    added: list(body.added).length,
    refused: list<string>(body.refused),
    full: body.full === true,
    lines: list<CardLine>(body.lines),
  }));

/** `questionId`: the line is written from the owner's answer to that passed-on question. */
export const addLine = (call: Call, context: CardContext, text: string, questionId?: string) =>
  send<CardLine>(call, "/api/me/card/lines", json("POST", questionId ? { context, text, question_id: questionId } : { context, text }), "Could not add this line.", (body) => body.line as CardLine);

export const changeLine = (call: Call, id: string, change: { text?: string; title?: string; status?: "approved" | "removed" }) =>
  send<CardLine>(call, `/api/me/card/lines/${encodeURIComponent(id)}`, json("PATCH", change), "Could not change this line.", (body) => body.line as CardLine);

export const createLink = (call: Call, context: CardContext, label: string) =>
  send<OwnerLink>(call, "/api/me/links", json("POST", { context, label }), "Could not create the link.", (body) => body.link as OwnerLink);

export const stopLink = (call: Call, id: string) =>
  send<true>(call, `/api/me/links/${encodeURIComponent(id)}`, json("DELETE"), "Could not stop this link.", () => true);

export const stopAllLinks = (call: Call) => send<true>(call, "/api/me/links", json("DELETE"), "Could not stop your links.", () => true);

/** What visitors asked on one link and what they were told, newest chat first. */
export const loadLog = (call: Call, linkId: string) =>
  send<LogChat[]>(call, `/api/me/links/${encodeURIComponent(linkId)}/sessions`, undefined, "Could not load the questions.", (body) => list<LogChat>(body.sessions));

/** Mark an answer as wrong, or take the mark back. Gives back how it now stands. */
export const flagAnswer = (call: Call, linkId: string, chatId: string, turn: number, flagged: boolean) =>
  send<boolean>(call, "/api/me/share-answers/flag", json("POST", { link_id: linkId, session_id: chatId, turn, flagged }), "Could not save that.", (body) => body.flagged === true);

export const loadQuestions = (call: Call) =>
  send<InboxQuestion[]>(call, "/api/me/questions", undefined, "Could not load the questions passed on to you.", (body) => list<InboxQuestion>(body.questions));

export const answerQuestion = (call: Call, id: string, answer: string) =>
  send<InboxQuestion>(call, `/api/me/questions/${encodeURIComponent(id)}/answer`, json("POST", { answer }), "Could not send your answer.", (body) => body.question as InboxQuestion);

export const dismissQuestion = (call: Call, id: string) =>
  send<true>(call, `/api/me/questions/${encodeURIComponent(id)}/dismiss`, json("POST"), "Could not drop this question.", () => true);

/** True when the address reached the clipboard. On false the page leaves it selected to copy by hand. */
export async function copyText(text: string): Promise<boolean> {
  try {
    await navigator.clipboard.writeText(text);
    return true;
  } catch {
    return false;
  }
}
