// The visitor side of an "ask my AI" link (/s/<token>). A visitor has no account: the token in
// the link is the only key, so these calls carry no sign-in, even when the person happens to be
// signed in to Omiryn in this browser. Nothing here is sent to tracking, and no request carries
// the page address as a referrer, because the address holds the token.
//
// What stays on the visitor's device: the chat's id and the 18+ tick in this browser (so the
// owner's answer to a passed-on question can be read on a later visit), and the chat's text in
// this tab only. All of it is dropped when the link stops working.
import { apiUrl } from "../../lib/apiUrl";

export const SHARE_PREFIX = "/s/";
const TOKEN_SHAPE = /^[A-Za-z0-9_-]{16,128}$/;

export const isSharePath = (pathname: string) => pathname === "/s" || pathname.startsWith(SHARE_PREFIX);

/** The token of a link address, or null when the address cannot be a link. */
export function shareTokenFromPath(pathname: string): string | null {
  if (!pathname.startsWith(SHARE_PREFIX)) return null;
  const token = pathname.slice(SHARE_PREFIX.length).replace(/\/+$/, "");
  return TOKEN_SHAPE.test(token) ? token : null;
}

export type ShareContext = "work" | "personal";
export type ShareLink = { name: string; context: ShareContext; state: "open" | "full"; maxQuestionChars: number };
export type ShareTurn = {
  id: string;
  question: string;
  answer: string;
  /** The card did not answer: the fixed line, with the offer to pass the question on. */
  fallback: boolean;
  /** The question can go to the owner: nothing was answered, or only a part. */
  passOn?: boolean;
  passed?: boolean;
};
export type ShareReply = { id: string; question: string; answer: string };
export type HeldChat = { session: string | null; adult: boolean; turns: ShareTurn[] };

export type Opened = { ok: true; link: ShareLink } | { ok: false; reason: "gone" | "error" };
export type Asked =
  | { kind: "answer"; session: string; answer: string; fallback: boolean; passOn: boolean }
  /** The server could not answer just now. Not an answer: the visitor asks again. */
  | { kind: "failed"; session: string; message: string }
  | { kind: "limited"; message: string }
  | { kind: "confirm_adult" }
  | { kind: "gone" }
  | { kind: "error" };
export type PassedOn = "passed" | "limited" | "gone" | "error";

/** Word for word what the server says for every limit (limited_text in agent/guest/reply.py). */
export const LIMITED_TEXT = "This link has had its questions for now.";

/** Why a question did not reach the owner, in words. Null when it did, or when the link is gone. */
export function passOnProblem(result: PassedOn): string | null {
  if (result === "limited") return "You can't pass on more questions from here right now.";
  return result === "error" ? "That didn't go through. Try again." : null;
}

/** How the page names the owner when they have set no name. */
export const ownerName = (link: Pick<ShareLink, "name">) => link.name.trim() || "this person";

/** A few first questions to tap. Wording only: the answer still comes from the card. */
/** After an answer: up to two questions the visitor has not asked yet, so there is always a next tap. */
export function nextQuestions(link: Pick<ShareLink, "name" | "context">, asked: Iterable<string>, count = 2): string[] {
  const name = link.name.trim();
  const work = link.context === "work";
  const who = name || "this person";
  const more = work
    ? [`What is ${who} good at?`, `What is ${who} working on now?`, `How does ${who} like to work?`]
    : [`What does ${who} enjoy?`, `What makes ${who} laugh?`, `What is ${who} into lately?`];
  const seen = new Set([...asked].map((question) => question.trim().toLowerCase()));
  return [...starterQuestions(link), ...more].filter((question) => !seen.has(question.toLowerCase())).slice(0, count);
}

export function starterQuestions(link: Pick<ShareLink, "name" | "context">): string[] {
  const name = link.name.trim();
  const work = link.context === "work";
  if (!name) return ["Tell me about this person.", work ? "What do they do?" : "What are they like?", "What are they looking for right now?"];
  return [`Tell me about ${name}.`, work ? `What does ${name} do?` : `What is ${name} like?`, `What is ${name} looking for right now?`];
}

// ---- Calls. Plain fetch on purpose: no sign-in header, no cookies, no referrer. ----

type Fetch = typeof fetch;

function call(fetcher: Fetch, token: string, tail: string, init: RequestInit = {}) {
  return fetcher(apiUrl(`/api/public/s/${encodeURIComponent(token)}${tail}`), {
    ...init,
    credentials: "omit",
    referrerPolicy: "no-referrer",
    headers: init.body ? { "Content-Type": "application/json" } : undefined,
  });
}

export async function openLink(token: string, fetcher: Fetch = fetch): Promise<Opened> {
  try {
    const response = await call(fetcher, token, "");
    if (response.status === 404) return { ok: false, reason: "gone" };
    if (!response.ok) return { ok: false, reason: "error" };
    const body = (await response.json()) as { name?: unknown; context?: unknown; state?: unknown; max_question_chars?: unknown };
    return {
      ok: true,
      link: {
        name: typeof body.name === "string" ? body.name : "",
        context: body.context === "personal" ? "personal" : "work",
        state: body.state === "full" ? "full" : "open",
        maxQuestionChars: typeof body.max_question_chars === "number" && body.max_question_chars > 0 ? body.max_question_chars : 300,
      },
    };
  } catch {
    return { ok: false, reason: "error" };
  }
}

export async function askQuestion(token: string, question: string, chat: Pick<HeldChat, "session" | "adult">, fetcher: Fetch = fetch): Promise<Asked> {
  try {
    const response = await call(fetcher, token, "/ask", {
      method: "POST",
      body: JSON.stringify({ question, session: chat.session, adult: chat.adult }),
    });
    if (response.status === 404) return { kind: "gone" };
    if (response.status === 429) {
      // Only the server's line for a used-up limit closes the page. Any other 429 is "too fast":
      // the same question works again in a minute.
      const body = (await response.json().catch(() => null)) as { detail?: unknown } | null;
      return body?.detail === LIMITED_TEXT ? { kind: "limited", message: LIMITED_TEXT } : { kind: "error" };
    }
    if (response.status === 422) {
      const body = (await response.json().catch(() => null)) as { detail?: { code?: string } } | null;
      return body?.detail?.code === "confirm_adult" ? { kind: "confirm_adult" } : { kind: "error" };
    }
    if (!response.ok) return { kind: "error" };
    const body = (await response.json()) as { session?: unknown; answer?: unknown; fallback?: unknown; pass_on?: unknown; failed?: unknown };
    if (typeof body.session !== "string" || typeof body.answer !== "string") return { kind: "error" };
    if (body.failed === true) return { kind: "failed", session: body.session, message: body.answer };
    const fallback = body.fallback === true;
    return { kind: "answer", session: body.session, answer: body.answer, fallback, passOn: fallback || body.pass_on === true };
  } catch {
    return { kind: "error" };
  }
}

export async function passOnQuestion(token: string, session: string, question: string, name: string, fetcher: Fetch = fetch): Promise<PassedOn> {
  try {
    const response = await call(fetcher, token, "/pass-on", {
      method: "POST",
      body: JSON.stringify({ session, question, name: name.trim() || null }),
    });
    if (response.ok) return "passed";
    if (response.status === 429) return "limited";
    return response.status === 404 ? "gone" : "error";
  } catch {
    return "error";
  }
}

/** Count a tap on "Get your own". The server keeps a count for the link, nothing else. */
export function countGetOwn(token: string, fetcher: Fetch = fetch): void {
  // keepalive: the tap leaves this page, and the count should still arrive.
  void call(fetcher, token, "/get-own", { method: "POST", keepalive: true }).catch(() => undefined);
}

/** The owner's answers to questions this chat passed on. Null when they could not be read, so the
 *  page keeps the ones it has. The chat's id goes in the body: it is a key, and addresses are logged. */
export async function ownerReplies(token: string, session: string, fetcher: Fetch = fetch): Promise<ShareReply[] | null> {
  try {
    const response = await call(fetcher, token, "/replies", { method: "POST", body: JSON.stringify({ session }) });
    if (!response.ok) return null;
    const body = (await response.json()) as { replies?: unknown };
    if (!Array.isArray(body.replies)) return null;
    return body.replies.flatMap((item) => {
      const reply = item as Partial<ShareReply> | null;
      return reply && typeof reply.question === "string" && typeof reply.answer === "string" && reply.answer
        ? [{ id: String(reply.id ?? reply.question), question: reply.question, answer: reply.answer }]
        : [];
    });
  } catch {
    return null;
  }
}

// ---- What the visitor's device keeps. In-app browsers may give no storage at all: then the
// chat simply lives as long as the page is open. ----

type Store = Pick<Storage, "getItem" | "setItem" | "removeItem">;
export type Stores = { tab: Store | null; browser: Store | null };

function pick(which: "sessionStorage" | "localStorage"): Store | null {
  try {
    return window[which];
  } catch {
    return null;
  }
}

const stores = (): Stores => ({ tab: pick("sessionStorage"), browser: pick("localStorage") });
const key = (token: string) => `omiryn.share.${token}`;

function read<T>(store: Store | null, token: string): Partial<T> | null {
  try {
    const raw = store?.getItem(key(token));
    const value = raw ? (JSON.parse(raw) as unknown) : null;
    return value && typeof value === "object" ? (value as Partial<T>) : null;
  } catch {
    return null;
  }
}

function write(store: Store | null, token: string, value: unknown) {
  try {
    store?.setItem(key(token), JSON.stringify(value));
  } catch {
    // No room or no storage: the chat lives in the page only.
  }
}

export function heldChat(token: string, { tab, browser }: Stores = stores()): HeldChat {
  const kept = read<{ session: string; adult: boolean }>(browser, token);
  const here = read<{ session: string; turns: ShareTurn[] }>(tab, token);
  const session = typeof kept?.session === "string" && kept.session ? kept.session : null;
  // The text belongs to the chat it was written in: another chat's text is not shown.
  const turns = session && here?.session === session && Array.isArray(here.turns)
    ? here.turns.filter((turn) => turn && typeof turn.id === "string" && typeof turn.question === "string" && typeof turn.answer === "string")
    : [];
  return { session, adult: kept?.adult === true, turns };
}

export function holdChat(token: string, chat: HeldChat, { tab, browser }: Stores = stores()) {
  write(browser, token, { session: chat.session, adult: chat.adult });
  write(tab, token, { session: chat.session, turns: chat.turns });
}

/** The link stopped working: nothing of it stays on this device. */
export function dropChat(token: string, { tab, browser }: Stores = stores()) {
  for (const store of [tab, browser]) {
    try { store?.removeItem(key(token)); } catch { /* nothing to clear */ }
  }
}
