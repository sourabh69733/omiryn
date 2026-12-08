import assert from "node:assert/strict";
import test from "node:test";
import {
  addLine,
  changeLine,
  createLink,
  defaultLabel,
  draftLines,
  draftNote,
  linesOf,
  linkAddress,
  linkBlock,
  linkStatus,
  loadCard,
  loadLinks,
  runningLinks,
  sourceNote,
  stopAllLinks,
  stopLink,
  type Call,
  type CardLine,
  type OwnerLink,
} from "./card";

const line = (id: string, over: Partial<CardLine> = {}): CardLine => ({ id, context: "work", text: `Line ${id}`, source_kind: "memory", status: "approved", ...over });
const link = (id: string, over: Partial<OwnerLink> = {}): OwnerLink => ({
  id,
  context: "work",
  label: `Link ${id}`,
  state: "active",
  expires_at: "2026-12-15T06:00:00+00:00",
  max_questions: 100,
  question_count: 12,
  path: `/s/token-${id}`,
  ...over,
});
const NOW = new Date("2026-12-08T06:00:00Z");

type Sent = { path: string; init?: RequestInit };

/** A signed-in fetch that records what was sent and answers with one fixed response. */
function fake(status: number, body: unknown = {}) {
  const sent: Sent[] = [];
  const call: Call = async (path, init) => {
    sent.push({ path, init });
    return new Response(JSON.stringify(body), { status, headers: { "Content-Type": "application/json" } });
  };
  return { sent, call };
}

test("a card is split into what is live and what waits for a yes, one context at a time", () => {
  const lines = [line("a"), line("b", { status: "draft" }), line("c", { context: "personal" }), line("d", { context: "personal", status: "draft" })];
  const work = linesOf(lines, "work");
  assert.deepEqual(work.live.map((item) => item.id), ["a"]);
  assert.deepEqual(work.drafts.map((item) => item.id), ["b"]);
  assert.deepEqual(linesOf(lines, "personal").live.map((item) => item.id), ["c"]);
});

test("a line says whose words it is", () => {
  assert.equal(sourceNote(line("a", { source_kind: "owner" })), "Your words");
  assert.match(sourceNote(line("a", { source_kind: "memory" })), /Written by Omi/);
  assert.match(sourceNote(line("a", { source_kind: "vibe" })), /Written by Omi/);
});

test("after a draft the owner is told what happened, and that nothing is live yet", () => {
  assert.match(draftNote({ added: 3, reason: null }).text, /drafted 3 lines\. Nothing is on your card until you approve/);
  assert.match(draftNote({ added: 1, reason: null }).text, /drafted 1 line\./);
  assert.equal(draftNote({ added: 0, reason: null }).tone, "info");
  assert.match(draftNote({ added: 0, reason: "no_sources" }).text, /does not know enough/);
  assert.match(draftNote({ added: 0, reason: "card_full" }).text, /full/);
});

test("a link needs one live line on its own card, and there is a cap on running links", () => {
  const drafts = [line("a", { status: "draft" }), line("b", { context: "personal" })];
  assert.match(linkBlock(drafts, "work", [], 10) ?? "", /at least one line on your Work card/);
  assert.equal(linkBlock(drafts, "personal", [], 10), null);
  const two = [link("1"), link("2"), link("3", { state: "revoked", path: null })];
  assert.equal(runningLinks(two).length, 2);
  assert.match(linkBlock([line("a")], "work", two, 2) ?? "", /2 links running/);
  assert.equal(linkBlock([line("a")], "work", two, 3), null);
});

test("a link with no name gets one from its card and the day", () => {
  assert.equal(defaultLabel("work", new Date(2026, 11, 8)), "Work link, 8 Dec");
  assert.equal(defaultLabel("personal", new Date(2027, 0, 21)), "Personal link, 21 Jan");
});

test("a running link has an address; a stopped one has none", () => {
  assert.equal(linkAddress("https://app.example.com/", link("1")), "https://app.example.com/s/token-1");
  assert.equal(linkAddress("https://app.example.com", link("1", { path: null })), null);
});

test("a link says where it stands", () => {
  assert.deepEqual(linkStatus(link("1"), NOW), { label: "Running", detail: "12 of 100 questions asked, ends in 7 days", running: true });
  assert.match(linkStatus(link("1", { expires_at: "2026-12-08T18:00:00+00:00" }), NOW).detail, /ends within a day/);
  assert.equal(linkStatus(link("1", { state: "revoked", path: null }), NOW).label, "Stopped");
  assert.equal(linkStatus(link("1", { state: "expired", path: null }), NOW).label, "Ended");
  const full = linkStatus(link("1", { state: "full", question_count: 100 }), NOW);
  assert.equal(full.label, "Full");
  assert.equal(full.running, false);
});

test("the card and the links load with their limits", async () => {
  const card = await loadCard(fake(200, { lines: [line("a")], max_lines: 30, max_chars: 160 }).call);
  assert.deepEqual(card, { ok: true, value: { lines: [line("a")], maxLines: 30, maxChars: 160 } });
  const owned = await loadLinks(fake(200, { links: [link("1")], max_live: 10 }).call);
  assert.equal(owned.ok && owned.value.maxLive, 10);
});

test("a server with the feature off is told apart from a failure", async () => {
  const off = await loadCard(fake(404, { detail: "Not found." }).call);
  assert.equal(!off.ok && off.off, true);
  const down = await loadCard(fake(503, { detail: "Try later." }).call);
  assert.deepEqual(down, { ok: false, message: "Try later.", off: false });
  const broken = await loadCard(async () => { throw new Error("offline"); });
  assert.deepEqual(broken, { ok: false, message: "Could not load your card." });
});

test("each change sends the right call", async () => {
  const drafted = fake(200, { added: [line("b", { status: "draft" })], skipped: 1, reason: null, lines: [line("a"), line("b", { status: "draft" })] });
  const result = await draftLines(drafted.call, "work");
  assert.equal(result.ok && result.value.added, 1);
  assert.equal(result.ok && result.value.lines.length, 2);
  assert.equal(drafted.sent[0].path, "/api/me/card/draft");
  assert.equal(drafted.sent[0].init?.body, JSON.stringify({ context: "work" }));

  const added = fake(201, { line: line("c", { source_kind: "owner" }) });
  await addLine(added.call, "personal", "I run on weekends.");
  assert.equal(added.sent[0].init?.method, "POST");
  assert.equal(added.sent[0].init?.body, JSON.stringify({ context: "personal", text: "I run on weekends." }));

  const changed = fake(200, { line: line("a") });
  await changeLine(changed.call, "a/b", { status: "approved" });
  assert.equal(changed.sent[0].path, "/api/me/card/lines/a%2Fb");
  assert.equal(changed.sent[0].init?.method, "PATCH");

  const made = fake(201, { link: link("9") });
  const created = await createLink(made.call, "work", "Topmate bio");
  assert.equal(created.ok && created.value.path, "/s/token-9");
  assert.equal(made.sent[0].init?.body, JSON.stringify({ context: "work", label: "Topmate bio" }));

  const one = fake(200, { stopped: 1 });
  await stopLink(one.call, "9");
  assert.deepEqual([one.sent[0].path, one.sent[0].init?.method], ["/api/me/links/9", "DELETE"]);
  const all = fake(200, { stopped: 2 });
  await stopAllLinks(all.call);
  assert.deepEqual([all.sent[0].path, all.sent[0].init?.method], ["/api/me/links", "DELETE"]);
});

test("a line the card cannot hold comes back with the server's own words", async () => {
  const refused = await addLine(fake(422, { detail: "This line touches health. A card cannot hold that." }).call, "work", "x");
  assert.deepEqual(refused, { ok: false, message: "This line touches health. A card cannot hold that.", off: false });
});
