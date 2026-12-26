import assert from "node:assert/strict";
import test from "node:test";
import {
  askQuestion,
  countGetOwn,
  dropChat,
  heldChat,
  holdChat,
  isSharePath,
  openLink,
  ownerName,
  ownerReplies,
  passOnProblem,
  passOnQuestion,
  shareTokenFromPath,
  nextQuestions,
  starterQuestions,
  type Stores,
} from "./share";

const TOKEN = "made-up-token-0123456789abcdef";

function store() {
  const kept = new Map<string, string>();
  return {
    kept,
    getItem: (key: string) => kept.get(key) ?? null,
    setItem: (key: string, value: string) => void kept.set(key, value),
    removeItem: (key: string) => void kept.delete(key),
  };
}

type Sent = { url: string; init: RequestInit };

/** A fetch that records what was sent and answers with one fixed response. */
function fake(status: number, body: unknown = {}) {
  const sent: Sent[] = [];
  const fetcher = (async (url: RequestInfo | URL, init: RequestInit = {}) => {
    sent.push({ url: String(url), init });
    return new Response(JSON.stringify(body), { status, headers: { "Content-Type": "application/json" } });
  }) as typeof fetch;
  return { sent, fetcher };
}

test("only a link address is a link, and only a well-formed token is sent to the server", () => {
  assert.equal(isSharePath(`/s/${TOKEN}`), true);
  assert.equal(isSharePath("/s"), true);
  assert.equal(isSharePath("/settings"), false);
  assert.equal(isSharePath("/"), false);
  assert.equal(shareTokenFromPath(`/s/${TOKEN}`), TOKEN);
  assert.equal(shareTokenFromPath(`/s/${TOKEN}/`), TOKEN);
  assert.equal(shareTokenFromPath("/s/short"), null);
  assert.equal(shareTokenFromPath(`/s/${TOKEN}/more`), null);
  assert.equal(shareTokenFromPath(`/s/${TOKEN}?x`), null);
  assert.equal(shareTokenFromPath("/s"), null);
});

test("a visitor's calls carry no sign-in, no cookies and no referrer", async () => {
  const { sent, fetcher } = fake(200, { name: "Riya", context: "work", state: "active", max_question_chars: 300 });
  await openLink(TOKEN, fetcher);
  await askQuestion(TOKEN, "What does she do?", { session: null, adult: true }, fetcher);
  await passOnQuestion(TOKEN, "s1", "What is her salary?", " Kabir ", fetcher);
  await ownerReplies(TOKEN, "s 1", fetcher);

  assert.deepEqual(sent.map((call) => call.url), [
    `/api/public/s/${TOKEN}`,
    `/api/public/s/${TOKEN}/ask`,
    `/api/public/s/${TOKEN}/pass-on`,
    `/api/public/s/${TOKEN}/replies`,
  ]);
  for (const call of sent) {
    assert.equal(call.init.credentials, "omit");
    assert.equal(call.init.referrerPolicy, "no-referrer");
    assert.equal(new Headers(call.init.headers).has("Authorization"), false);
  }
  assert.deepEqual(JSON.parse(String(sent[1].init.body)), { question: "What does she do?", session: null, adult: true });
  // The chat's id is a key, so it is never in an address.
  assert.deepEqual(JSON.parse(String(sent[3].init.body)), { session: "s 1" });
  assert.deepEqual(JSON.parse(String(sent[2].init.body)), { session: "s1", question: "What is her salary?", name: "Kabir" });
});

test("a tap on get your own is counted with no sign-in, and a failure is swallowed", async () => {
  const { sent, fetcher } = fake(204, {});
  countGetOwn(TOKEN, fetcher);
  await Promise.resolve();

  assert.deepEqual([sent[0].url, sent[0].init.method, sent[0].init.keepalive, sent[0].init.credentials, sent[0].init.referrerPolicy], [`/api/public/s/${TOKEN}/get-own`, "POST", true, "omit", "no-referrer"]);
  assert.equal(sent[0].init.body, undefined);
  assert.doesNotThrow(() => countGetOwn(TOKEN, async () => { throw new Error("offline"); }));
});

test("opening a link: what the page shows, and a dead link is told apart from a failure", async () => {
  const open = await openLink(TOKEN, fake(200, { name: "Riya", context: "personal", state: "open", max_question_chars: 300 }).fetcher);
  assert.deepEqual(open, { ok: true, link: { name: "Riya", context: "personal", state: "open", maxQuestionChars: 300 } });
  const full = await openLink(TOKEN, fake(200, { name: "", context: "work", state: "full" }).fetcher);
  assert.deepEqual(full, { ok: true, link: { name: "", context: "work", state: "full", maxQuestionChars: 300 } });
  assert.deepEqual(await openLink(TOKEN, fake(404, { detail: "Not found." }).fetcher), { ok: false, reason: "gone" });
  assert.deepEqual(await openLink(TOKEN, fake(503).fetcher), { ok: false, reason: "error" });
  const down = (async () => { throw new TypeError("offline"); }) as unknown as typeof fetch;
  assert.deepEqual(await openLink(TOKEN, down), { ok: false, reason: "error" });
});

test("asking: an answer, the fallback, the limit, the 18+ tick, a dead link, a failure", async () => {
  const chat = { session: "s1", adult: true };
  assert.deepEqual(await askQuestion(TOKEN, "q", chat, fake(200, { session: "s1", answer: "Riya builds tools.", fallback: false }).fetcher), { kind: "answer", session: "s1", answer: "Riya builds tools.", fallback: false, passOn: false });
  assert.equal((await askQuestion(TOKEN, "q", chat, fake(200, { session: "s1", answer: "I don't know that one.", fallback: true }).fetcher) as { fallback: boolean }).fallback, true);
  assert.equal((await askQuestion(TOKEN, "q", chat, fake(429, { detail: "This link has had its questions for now." }).fetcher)).kind, "limited");
  // Too fast is not used up: the page stays open and the question goes back in the box.
  assert.equal((await askQuestion(TOKEN, "q", chat, fake(429, { detail: "Too many requests. Please try again soon." }).fetcher)).kind, "error");
  assert.equal((await askQuestion(TOKEN, "q", chat, fake(422, { detail: { code: "confirm_adult", message: "Please confirm you are 18 or older." } }).fetcher)).kind, "confirm_adult");
  assert.equal((await askQuestion(TOKEN, "q", chat, fake(422, { detail: [{ msg: "too long" }] }).fetcher)).kind, "error");
  assert.equal((await askQuestion(TOKEN, "q", chat, fake(404, { detail: "Not found." }).fetcher)).kind, "gone");
  assert.equal((await askQuestion(TOKEN, "q", chat, fake(500).fetcher)).kind, "error");
  // Part of it was answered: not the fallback, and it can still be passed on.
  assert.deepEqual(await askQuestion(TOKEN, "q", chat, fake(200, { session: "s1", answer: "Riya builds tools.", fallback: false, pass_on: true, failed: false }).fetcher), { kind: "answer", session: "s1", answer: "Riya builds tools.", fallback: false, passOn: true });
  // The server could not answer: said in its words, and not shown as an answer.
  assert.deepEqual(await askQuestion(TOKEN, "q", chat, fake(200, { session: "s1", answer: "Please try again.", fallback: false, pass_on: false, failed: true }).fetcher), { kind: "failed", session: "s1", message: "Please try again." });
  // An answer with no chat id or no text is not shown as an answer.
  assert.equal((await askQuestion(TOKEN, "q", chat, fake(200, { answer: "x" }).fetcher)).kind, "error");
});

test("passing on and reading the owner's answers", async () => {
  assert.equal(await passOnQuestion(TOKEN, "s1", "q", "", fake(201, { passed: true }).fetcher), "passed");
  assert.equal(await passOnQuestion(TOKEN, "s1", "q", "", fake(429).fetcher), "limited");
  assert.equal(await passOnQuestion(TOKEN, "s1", "q", "", fake(404).fetcher), "gone");
  assert.equal(await passOnQuestion(TOKEN, "s1", "q", "", fake(422).fetcher), "error");
  const found = await ownerReplies(TOKEN, "s1", fake(200, { replies: [{ id: "a", question: "q", answer: "yes", answered_at: "x" }, { id: "b", question: "q2", answer: "" }, null] }).fetcher);
  assert.deepEqual(found, [{ id: "a", question: "q", answer: "yes" }]);
  // Nothing there is not the same as could not be read: then the page keeps what it shows.
  assert.deepEqual(await ownerReplies(TOKEN, "s1", fake(200, { replies: [] }).fetcher), []);
  for (const failing of [fake(404).fetcher, fake(500).fetcher, fake(200, {}).fetcher, (async () => { throw new TypeError("offline"); }) as unknown as typeof fetch]) {
    assert.equal(await ownerReplies(TOKEN, "s1", failing), null);
  }
});

test("a visitor who passed on too many is told so, not to try again", () => {
  assert.doesNotMatch(passOnProblem("limited") ?? "", /try again/i);
  assert.match(passOnProblem("limited") ?? "", /can't pass on more/);
  assert.match(passOnProblem("error") ?? "", /Try again/);
  assert.deepEqual([passOnProblem("passed"), passOnProblem("gone")], [null, null]);
});

test("first questions and the owner's name, also when no name is set", () => {
  assert.deepEqual(starterQuestions({ name: "Riya", context: "work" }), ["Tell me about Riya.", "What does Riya do?", "What is Riya looking for right now?"]);
  assert.deepEqual(starterQuestions({ name: "Arjun", context: "personal" }), ["Tell me about Arjun.", "What is Arjun like?", "What is Arjun looking for right now?"]);
  assert.deepEqual(starterQuestions({ name: "", context: "personal" }), ["Tell me about this person.", "What are they like?", "What are they looking for right now?"]);
  assert.deepEqual(starterQuestions({ name: " ", context: "work" }), ["Tell me about this person.", "What do they do?", "What are they looking for right now?"]);
  assert.equal(ownerName({ name: " Riya " }), "Riya");
  assert.equal(ownerName({ name: "" }), "this person");
});

test("the device keeps the chat id in the browser and the text only in the tab", () => {
  const stores = { tab: store(), browser: store() } satisfies Stores;
  const turns = [{ id: "1", question: "What does she do?", answer: "Riya builds tools.", fallback: false }];
  holdChat(TOKEN, { session: "s1", adult: true, turns }, stores);

  assert.deepEqual(JSON.parse([...stores.browser.kept.values()][0]), { session: "s1", adult: true });
  assert.doesNotMatch([...stores.browser.kept.values()][0], /What does she do/);
  assert.deepEqual(heldChat(TOKEN, stores), { session: "s1", adult: true, turns });
  // A new tab in the same browser: the chat id is back, the text is not.
  assert.deepEqual(heldChat(TOKEN, { tab: store(), browser: stores.browser }), { session: "s1", adult: true, turns: [] });
  // Another link has nothing.
  assert.deepEqual(heldChat("another-token-0123456789abcdef", stores), { session: null, adult: false, turns: [] });

  dropChat(TOKEN, stores);
  assert.equal(stores.tab.kept.size + stores.browser.kept.size, 0);
});

test("no storage, or broken storage, still gives a working empty chat", () => {
  assert.deepEqual(heldChat(TOKEN, { tab: null, browser: null }), { session: null, adult: false, turns: [] });
  const broken = { getItem: () => "{not json", setItem: () => { throw new Error("full"); }, removeItem: () => { throw new Error("blocked"); } };
  assert.deepEqual(heldChat(TOKEN, { tab: broken, browser: broken }), { session: null, adult: false, turns: [] });
  holdChat(TOKEN, { session: "s1", adult: true, turns: [] }, { tab: broken, browser: broken });
  dropChat(TOKEN, { tab: broken, browser: broken });
  // Text kept for one chat is not shown under another chat's id.
  const stores = { tab: store(), browser: store() };
  holdChat(TOKEN, { session: "old", adult: true, turns: [{ id: "1", question: "q", answer: "a", fallback: false }] }, stores);
  holdChat(TOKEN, { session: "new", adult: true, turns: [] }, { tab: store(), browser: stores.browser });
  assert.deepEqual(heldChat(TOKEN, stores).turns, []);
});


test("after an answer two questions not yet asked are offered, starters first", () => {
  const link = { name: "Riya", context: "work" } as const;
  assert.deepEqual(nextQuestions(link, ["Tell me about Riya."]), ["What does Riya do?", "What is Riya looking for right now?"]);
  assert.deepEqual(nextQuestions(link, ["tell me about riya.", "What does Riya do?", "What is Riya looking for right now?"]), ["What is Riya good at?", "What is Riya working on now?"]);
  assert.deepEqual(nextQuestions({ name: "", context: "personal" }, ["Tell me about this person."]).length, 2);
});
