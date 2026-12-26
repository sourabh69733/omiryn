import assert from "node:assert/strict";
import test from "node:test";
import {
  addLine,
  answerGap,
  agoText,
  answerReach,
  answerQuestion,
  askedBy,
  changeLine,
  chatSummary,
  createLink,
  defaultLabel,
  dismissQuestion,
  draftLines,
  draftNote,
  cardCount,
  findGaps,
  isSection,
  sectionMessages,
  sectionProofToggle,
  sentenceNote,
  firstQuote,
  fromWhatOmiKnows,
  gapAnsweredNote,
  gapSource,
  gapsNote,
  proofLabel,
  proofSummary,
  proofToggle,
  flagAnswer,
  inboxOf,
  lineFromAnswer,
  linesOf,
  linkAddress,
  linkBlock,
  linkStatus,
  loadCard,
  loadLinks,
  loadLog,
  loadQuestions,
  partialNote,
  passedOnNote,
  runningLinks,
  sourceNote,
  stopAllLinks,
  stopLink,
  tellOmi,
  toldNote,
  unansweredNote,
  type Call,
  type CardLine,
  type InboxQuestion,
  type LogChat,
  type LogTurn,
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
const turn = (n: number, over: Partial<LogTurn> = {}): LogTurn => ({ n, question: `Question ${n}`, answer: `Answer ${n}`, answered: true, partial: false, can_flag: true, reason: null, at: "2026-12-08T05:00:00+00:00", flagged: false, passed_on: null, ...over });
const passed = (id: string, over: Partial<InboxQuestion> = {}): InboxQuestion => ({
  id,
  link_id: "1",
  link_label: "Instagram bio",
  context: "work",
  question: `Question ${id}`,
  visitor_name: null,
  status: "open",
  answer: null,
  created_at: "2026-12-08T03:00:00+00:00",
  card_line_id: null,
  link_open: true,
  ...over,
});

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
  assert.equal(sourceNote(line("a", { source_kind: "told" })), "Written by Omi from what you told it");
});

test("a line of Omi's shows what it is based on, and says so when that is gone", () => {
  const quote = (text: string) => ({ quote: text, conversation_id: "c1", message_index: 3, sent_at: "2026-11-12T10:00:00Z" });
  const note = { kind: "note" as const, text: "Wants a badminton partner.", quotes: [] };
  const memory = { kind: "memory" as const, text: "Plays badminton twice a week.", quotes: [quote("played again today"), quote("badminton on tuesday")] };

  assert.deepEqual(["vibe", "note", "memory", "told", "owner", "answer"].map((kind) => fromWhatOmiKnows({ source_kind: kind as never })), [true, true, true, false, false, false]);
  assert.deepEqual([proofLabel("vibe"), proofLabel("note"), proofLabel("memory")], ["From your vibe", "Omi's note about you", "Omi remembers"]);
  assert.equal(firstQuote([note, memory])?.quote, "played again today");
  assert.equal(firstQuote([note]), null);
  assert.deepEqual(proofSummary([note, memory]), { text: "You said: “played again today”", missing: false });
  assert.deepEqual(proofSummary([note]), { text: "Omi's note about you: Wants a badminton partner.", missing: false });
  assert.equal(proofSummary([]).missing, true);
  assert.equal(proofSummary(undefined).missing, true);
  assert.equal(proofToggle([note, memory], false), "See the proof (2 messages)");
  assert.equal(proofToggle([note], false), "See the proof");
  assert.equal(proofToggle([memory], true), "Hide proof");
});

test("a gap says who asked, and the owner is told what came of looking and of answering", () => {
  assert.equal(gapSource({ asked: 3 }), "3 visitors asked this");
  assert.equal(gapSource({ asked: 1 }), "A visitor asked this");
  assert.equal(gapSource({ asked: 0 }), "People may ask this");
  assert.equal(gapsNote(2, 0), null);
  assert.match(gapsNote(0, 0)?.text ?? "", /nothing your card leaves open/);
  assert.match(gapsNote(0, 4)?.text ?? "", /no more questions/);
  assert.deepEqual(gapAnsweredNote({ added: 1, refused: [], full: false }), { tone: "success", text: "Omi drafted 1 line from your answer. It waits in Drafts from Omi until you approve." });
  assert.match(gapAnsweredNote({ added: 2, refused: ["health"], full: false }).text, /2 lines from your answer\. They wait .* It left out what touches health/);
  assert.deepEqual(gapAnsweredNote({ added: 0, refused: ["money"], full: false }), { tone: "info", text: "Omi could not make a line from that answer. It left out what touches money: a card cannot hold that." });
  assert.match(gapAnsweredNote({ added: 0, refused: [], full: true }).text, /card is full/);
});

test("after own words the owner is told which card got what, what was left out and why", () => {
  const both = toldNote({ added: { work: 5, personal: 1 }, refused: [], full: [] });
  assert.deepEqual(both, { tone: "success", text: "Omi drafted 5 lines for your Work card and 1 line for your Personal card. Nothing is on a card until you approve it." });
  assert.match(toldNote({ added: { work: 0, personal: 2 }, refused: ["health", "money"], full: ["work"] }).text, /^Omi drafted 2 lines for your Personal card\. .* It left out what touches health and money: a card cannot hold that\. Your Work card is full, so nothing was added there\.$/);
  const none = toldNote({ added: { work: 0, personal: 0 }, refused: ["moods"], full: [] });
  assert.deepEqual(none, { tone: "info", text: "Omi found nothing new to add from that. It left out what touches moods: a card cannot hold that." });
  assert.match(toldNote({ added: { work: 0, personal: 0 }, refused: [], full: ["work", "personal"] }).text, /Both cards are full/);
});

test("after a draft the owner is told what happened, and that nothing is live yet", () => {
  assert.match(draftNote({ added: 3, reason: null }).text, /wrote 3 sections from your own messages\. Nothing is on your card until you approve/);
  assert.match(draftNote({ added: 1, reason: null }).text, /wrote 1 section /);
  assert.match(draftNote({ added: 2, reason: null, refused: ["money", "health"] }).text, /left out what touches a private topic: money, health\./);
  assert.equal(draftNote({ added: 0, reason: null }).tone, "info");
  // Nothing written because all of it was private: the note says so, not "no proof".
  assert.match(draftNote({ added: 0, reason: null, refused: ["health"] }).text, /wrote nothing.*private topic: health\./);
  assert.doesNotMatch(draftNote({ added: 0, reason: null, refused: ["health"] }).text, /back with proof/);
  assert.match(draftNote({ added: 0, reason: "nothing_found" }).text, /nothing new in your messages/);
  assert.match(draftNote({ added: 0, reason: "no_messages" }).text, /has not heard enough/);
  assert.match(draftNote({ added: 0, reason: "card_full" }).text, /full/);
});

test("a section shows as a title and a paragraph, with the messages behind each sentence", () => {
  const quote = { quote: "i build data tools", conversation_id: "c1", message_index: 2, sent_at: null };
  const section = line("s", { source_kind: "messages", title: "Work right now", text: "Builds data tools. Likes tea.", sentences: [{ text: "Builds data tools.", own: false, quotes: [quote, quote] }, { text: "Likes tea.", own: true, quotes: [] }] });
  const gone = { text: "Was a sailor.", own: false, quotes: [] };

  assert.deepEqual([isSection(section), isSection(line("a"))], [true, false]);
  assert.equal(sourceNote(section), "Written by Omi from your own messages");
  assert.equal(sectionMessages(section), 2);
  assert.equal(sectionProofToggle(section, false), "See the proof (2 messages)");
  assert.equal(sectionProofToggle({ sentences: [gone] }, false), "See the proof");
  assert.equal(sectionProofToggle(section, true), "Hide proof");
  assert.deepEqual([sentenceNote(section.sentences![0]), sentenceNote(section.sentences![1]), sentenceNote(gone)], [null, "Your own words.", "The messages behind this are no longer available."]);
  // Sections come first on a card, and the count says what is on it.
  const { live } = linesOf([line("a"), section, line("b", { status: "draft" })], "work");
  assert.deepEqual(live.map((item) => item.id), ["s", "a"]);
  assert.deepEqual([cardCount(live), cardCount([line("a")]), cardCount([])], ["1 section, 1 line", "1 line", "Empty"]);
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
  assert.deepEqual(card, { ok: true, value: { lines: [line("a")], maxLines: 30, maxChars: 160, maxOwnWords: 3000, maxSectionChars: 900 } });
  const newer = await loadCard(fake(200, { lines: [], max_lines: 30, max_chars: 160, max_own_words: 2000 }).call);
  assert.equal(newer.ok && newer.value.maxOwnWords, 2000);
  const owned = await loadLinks(fake(200, { links: [link("1")], max_live: 10, open_questions: 2 }).call);
  assert.equal(owned.ok && owned.value.maxLive, 10);
  assert.equal(owned.ok && owned.value.openQuestions, 2);
  const older = await loadLinks(fake(200, { links: [], max_live: 10 }).call);
  assert.equal(older.ok && older.value.openQuestions, 0);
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

  const drafts = [line("t1", { status: "draft", source_kind: "told" }), line("t2", { status: "draft", source_kind: "told", context: "personal" }), line("t3", { status: "draft", source_kind: "told", context: "personal" })];
  const told = fake(200, { added: drafts, skipped: 1, refused: ["health"], full: [], lines: [line("a"), ...drafts] });
  const written = await tellOmi(told.call, "I build robots and play the tabla.");
  assert.deepEqual(written.ok && written.value.added, { work: 1, personal: 2 });
  assert.deepEqual(written.ok && written.value.refused, ["health"]);
  assert.equal(written.ok && written.value.lines.length, 4);
  assert.equal(told.sent[0].path, "/api/me/card/tell");
  assert.equal(told.sent[0].init?.body, JSON.stringify({ text: "I build robots and play the tabla." }));

  const looked = fake(200, { context: "work", gaps: [{ text: "Where did you study?", asked: 2 }, { text: "What are you learning now?" }] });
  const found = await findGaps(looked.call, "work", ["Do you mentor?"]);
  assert.deepEqual(found.ok && found.value, [{ text: "Where did you study?", asked: 2 }, { text: "What are you learning now?", asked: 0 }]);
  assert.equal(looked.sent[0].path, "/api/me/card/gaps");
  assert.equal(looked.sent[0].init?.body, JSON.stringify({ context: "work", skip: ["Do you mentor?"] }));

  const gapDraft = line("g1", { status: "draft", source_kind: "told" });
  const answered = fake(200, { added: [gapDraft], skipped: 0, refused: [], full: false, lines: [line("a"), gapDraft] });
  const wrote = await answerGap(answered.call, "work", "Where did you study?", "Physics in Pune");
  assert.deepEqual(wrote.ok && [wrote.value.added, wrote.value.full, wrote.value.lines.length], [1, false, 2]);
  assert.equal(answered.sent[0].path, "/api/me/card/gaps/answer");
  assert.equal(answered.sent[0].init?.body, JSON.stringify({ context: "work", question: "Where did you study?", answer: "Physics in Pune" }));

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

test("times read as how long ago, then as the day", () => {
  const at = (iso: string) => agoText(iso, NOW);
  assert.deepEqual(
    [at("2026-12-08T05:59:40Z"), at("2026-12-08T05:35:00Z"), at("2026-12-08T05:00:00Z"), at("2026-12-08T01:00:00Z"), at("2026-12-07T05:00:00Z"), at("2026-12-05T05:00:00Z")],
    ["just now", "25 min ago", "1 hour ago", "5 hours ago", "1 day ago", "3 days ago"],
  );
  assert.equal(agoText("2026-11-20T05:00:00Z", NOW), `${new Date("2026-11-20T05:00:00Z").getDate()} Nov`);
  assert.equal(agoText(null, NOW), "");
  assert.equal(agoText("not a date", NOW), "");
});

test("the log says in plain words why the card did not answer, and what became of a passed-on question", () => {
  for (const reason of ["not_known", "no_card_line", "not_on_card", "empty_card"]) assert.equal(unansweredNote({ reason }), "Not answered: your card does not cover this.");
  assert.equal(unansweredNote({ reason: "never_topic" }), "Not answered: it touches a topic a card cannot hold.");
  for (const reason of ["check_failed", "draft_failed", "something_new", null]) assert.equal(unansweredNote({ reason }), "Not answered: the AI was not sure enough.");
  assert.match(partialNote({ reason: "not_known" }), /in part: your card does not cover the rest/);
  assert.match(partialNote({ reason: "wrong_number" }), /in part: the AI was not sure/);
  assert.equal(passedOnNote({ passed_on: null }), null);
  assert.match(passedOnNote({ passed_on: "open" }) ?? "", /waiting/);
  assert.match(passedOnNote({ passed_on: "answered" }) ?? "", /You answered it/);
  assert.match(passedOnNote({ passed_on: "dismissed" }) ?? "", /dropped/);
  const chat: LogChat = { id: "c", started_at: null, last_at: "2026-12-08T04:00:00+00:00", turns: [turn(0), turn(1)] };
  assert.equal(chatSummary(chat, NOW), "2 questions, 2 hours ago");
  assert.equal(chatSummary({ ...chat, last_at: null, turns: [turn(0)] }, NOW), "1 question");
});

test("the inbox shows what waits and what was answered, never what was dropped", () => {
  const inbox = inboxOf([passed("a"), passed("b", { status: "answered", answer: "Yes." }), passed("c", { status: "dismissed" })]);
  assert.deepEqual([inbox.open.map((item) => item.id), inbox.answered.map((item) => item.id)], [["a"], ["b"]]);
  assert.equal(askedBy(passed("a", { visitor_name: " Asha " })), "Asha asked on Instagram bio");
  assert.equal(askedBy(passed("a")), "A visitor asked on Instagram bio");
  assert.equal(askedBy(passed("a", { link_label: null })), "A visitor asked");
});

test("the owner is not told that a visitor will read an answer they can no longer open", () => {
  const open = answerReach(passed("a"));
  assert.equal(open.before, null);
  assert.match(open.after, /can read it if they open your link again/);
  const ended = answerReach(passed("a", { link_open: false }));
  assert.match(ended.before ?? "", /has ended/);
  assert.match(ended.after, /can't read it/);
});

test("an answer starts a card line as one line, cut to what a line may hold", () => {
  assert.equal(lineFromAnswer("  Happy to talk\n pay   on a call. ", 160), "Happy to talk pay on a call.");
  assert.equal(lineFromAnswer("word ".repeat(80), 20).length <= 20, true);
  assert.equal(lineFromAnswer("", 160), "");
});

test("the log and the inbox send the right calls", async () => {
  const log = fake(200, { sessions: [{ id: "c", started_at: null, last_at: null, turns: [turn(0)] }] });
  const loaded = await loadLog(log.call, "link/1");
  assert.equal(loaded.ok && loaded.value[0].turns[0].question, "Question 0");
  assert.equal(log.sent[0].path, "/api/me/links/link%2F1/sessions");

  const flag = fake(200, { flagged: true });
  const marked = await flagAnswer(flag.call, "1", "c", 2, true);
  assert.deepEqual(marked, { ok: true, value: true });
  assert.deepEqual([flag.sent[0].path, flag.sent[0].init?.body], ["/api/me/share-answers/flag", JSON.stringify({ link_id: "1", session_id: "c", turn: 2, flagged: true })]);
  const refused = await flagAnswer(fake(422, { detail: "Only an answer can be marked as wrong." }).call, "1", "c", 1, true);
  assert.deepEqual(refused, { ok: false, message: "Only an answer can be marked as wrong.", off: false });

  const inbox = await loadQuestions(fake(200, { questions: [passed("a")] }).call);
  assert.equal(inbox.ok && inbox.value.length, 1);

  const answer = fake(200, { question: passed("a", { status: "answered", answer: "Ask me on a call." }) });
  const answered = await answerQuestion(answer.call, "a/b", "Ask me on a call.");
  assert.equal(answered.ok && answered.value.status, "answered");
  assert.deepEqual([answer.sent[0].path, answer.sent[0].init?.method, answer.sent[0].init?.body], ["/api/me/questions/a%2Fb/answer", "POST", JSON.stringify({ answer: "Ask me on a call." })]);
  const gone = await answerQuestion(fake(404, { detail: "This question is not open any more." }).call, "a", "Late.");
  assert.equal(!gone.ok && gone.message, "This question is not open any more.");

  const drop = fake(200, { dismissed: true });
  await dismissQuestion(drop.call, "a");
  assert.deepEqual([drop.sent[0].path, drop.sent[0].init?.method, drop.sent[0].init?.body], ["/api/me/questions/a/dismiss", "POST", undefined]);

  const fromAnswer = fake(201, { line: line("z", { source_kind: "answer" }) });
  await addLine(fromAnswer.call, "work", "Happy to talk pay on a call.", "a");
  assert.equal(fromAnswer.sent[0].init?.body, JSON.stringify({ context: "work", text: "Happy to talk pay on a call.", question_id: "a" }));
});
