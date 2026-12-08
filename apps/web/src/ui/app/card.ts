// The owner side of an "ask my AI" link: the card (the only lines a visitor's AI may answer
// from) and the links. A line Omi drafted is not on the card until the owner approves it; a
// line the owner writes is on it at once. The server checks every line for never topics.
import { apiErrorMessage } from "../../lib/apiError";

export type CardContext = "work" | "personal";
export const CARD_CONTEXTS: readonly CardContext[] = ["work", "personal"];
export const contextLabel = (context: CardContext) => (context === "work" ? "Work" : "Personal");

export type CardLine = {
  id: string;
  context: CardContext;
  text: string;
  source_kind: "vibe" | "memory" | "owner" | "answer";
  status: "draft" | "approved";
};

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

export type Card = { lines: CardLine[]; maxLines: number; maxChars: number };
export type Links = { links: OwnerLink[]; maxLive: number };
export type Drafted = { added: number; reason: string | null; lines: CardLine[] };

/** `off`: the feature is not switched on for this server. */
export type Result<T> = { ok: true; value: T } | { ok: false; message: string; off?: boolean };

// ---- What the page shows ----

/** The lines of one card: what a visitor's AI may use, and Omi's drafts waiting for a yes. */
export function linesOf(lines: CardLine[], context: CardContext) {
  const own = lines.filter((line) => line.context === context);
  return { live: own.filter((line) => line.status === "approved"), drafts: own.filter((line) => line.status === "draft") };
}

export function sourceNote(line: Pick<CardLine, "source_kind">): string {
  if (line.source_kind === "owner") return "Your words";
  if (line.source_kind === "answer") return "From an answer you gave";
  return "Written by Omi from what it knows about you";
}

/** What to say after asking Omi for drafts. */
export function draftNote(drafted: Pick<Drafted, "added" | "reason">): { tone: "success" | "info"; text: string } {
  if (drafted.reason === "card_full") return { tone: "info", text: "This card is full. Remove a line to make room." };
  if (drafted.reason === "no_sources") return { tone: "info", text: "Omi does not know enough about you yet. Chat with Omi a little, or write a line yourself." };
  if (drafted.added < 1) return { tone: "info", text: "Omi had nothing new to add. You can write a line yourself." };
  return { tone: "success", text: `Omi drafted ${drafted.added} ${drafted.added === 1 ? "line" : "lines"}. Nothing is on your card until you approve it.` };
}

/** Links that can still be opened. */
export const runningLinks = (links: OwnerLink[]) => links.filter((link) => link.path);

/** Why a new link cannot be made now, or null when it can. */
export function linkBlock(lines: CardLine[], context: CardContext, links: OwnerLink[], maxLive: number): string | null {
  if (!linesOf(lines, context).live.length) return `Put at least one line on your ${contextLabel(context)} card first.`;
  if (runningLinks(links).length >= maxLive) return `You can have ${maxLive} links running. Stop one first.`;
  return null;
}

/** The owner's own name for a link when they typed none: "Work link, 8 Dec". */
export function defaultLabel(context: CardContext, now: Date): string {
  return `${contextLabel(context)} link, ${now.getDate()} ${["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"][now.getMonth()]}`;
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
  send<Card>(call, "/api/me/card", undefined, "Could not load your card.", (body) => ({ lines: list<CardLine>(body.lines), maxLines: count(body.max_lines, 30), maxChars: count(body.max_chars, 160) }));

export const loadLinks = (call: Call) =>
  send<Links>(call, "/api/me/links", undefined, "Could not load your links.", (body) => ({ links: list<OwnerLink>(body.links), maxLive: count(body.max_live, 10) }));

/** Omi drafts lines for one card. `lines` is that card afterwards. */
export const draftLines = (call: Call, context: CardContext) =>
  send<Drafted>(call, "/api/me/card/draft", json("POST", { context }), "Omi could not draft lines right now. Try again in a minute.", (body) => ({
    added: list(body.added).length,
    reason: typeof body.reason === "string" ? body.reason : null,
    lines: list<CardLine>(body.lines),
  }));

export const addLine = (call: Call, context: CardContext, text: string) =>
  send<CardLine>(call, "/api/me/card/lines", json("POST", { context, text }), "Could not add this line.", (body) => body.line as CardLine);

export const changeLine = (call: Call, id: string, change: { text?: string; status?: "approved" | "removed" }) =>
  send<CardLine>(call, `/api/me/card/lines/${encodeURIComponent(id)}`, json("PATCH", change), "Could not change this line.", (body) => body.line as CardLine);

export const createLink = (call: Call, context: CardContext, label: string) =>
  send<OwnerLink>(call, "/api/me/links", json("POST", { context, label }), "Could not create the link.", (body) => body.link as OwnerLink);

export const stopLink = (call: Call, id: string) =>
  send<true>(call, `/api/me/links/${encodeURIComponent(id)}`, json("DELETE"), "Could not stop this link.", () => true);

export const stopAllLinks = (call: Call) => send<true>(call, "/api/me/links", json("DELETE"), "Could not stop your links.", () => true);

/** True when the address reached the clipboard. On false the page leaves it selected to copy by hand. */
export async function copyText(text: string): Promise<boolean> {
  try {
    await navigator.clipboard.writeText(text);
    return true;
  } catch {
    return false;
  }
}
